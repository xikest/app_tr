import datetime
from typing import Dict, Optional
import numpy as np
import pandas as pd
from core import AccountMonitor,Trader, RiskManager, MarketRegimeDetector
from infra import MarketDataFeeder, ApiClientBase
from core.riskmanager import AIVolatilityPredictor, RiskMetrics
from core.strategy import BaseStrategy, PortfolioStrategy
from dataclasses import dataclass, field
from tools.gcp.cloud_storage import ParquetHandler
import logging

logger = logging.getLogger(__name__)

LOOKBACK:int = 365

@dataclass
class PortfolioProfile:
    weights: pd.Series = field(default_factory=pd.Series)
    portfolio_return: Optional[float] = None
    portfolio_volatility: Optional[float] = None
    sharpe: Optional[float] = None
    var: Optional[float] = None
    risk_contributions: Dict[str, float] = field(default_factory=dict)

class PortfolioManager:
    def __init__(self,universe_map:dict, 
                 api_client:ApiClientBase, 
                 storage_handler:ParquetHandler=None,
                 regime_benchmark_symbol={"069500":"KODEX 200"}, 
                 gemini_api_key:str=None, 
                 gemini_model: str = "gemini-2.5-flash", 
                 rebalance_threshold:float=0.05, 
                 enable_only_hrp:bool=False):
        
        trading_currency:str = api_client.get_trading_currency()
        api_type:str = api_client.get_api_type()
        
        
        
        self.trader = Trader(api_client=api_client)
        self.risk_manager = RiskManager(AIVolatilityPredictor(gemini_api_key=gemini_api_key, gemini_model=gemini_model))
        self.account_monitor = AccountMonitor(api_client=api_client, 
                                      storage_handler=storage_handler)
        self.market_index_prices = MarketDataFeeder(regime_benchmark_symbol).get_price_data(period_days=365)
        
        symbols_of_holdings:list = self.account_monitor.get_symbols_from_holding()
        symbols_of_universe:dict = universe_map[api_type][trading_currency] 
        
        self.holdings = {
            "holdings_prices": MarketDataFeeder(symbols = symbols_of_holdings, 
                                                trading_currency=trading_currency).get_price_data(period_days=LOOKBACK).ffill().dropna(axis=1),
            "weights_of_holdings":  self.account_monitor.get_equity_portfolio_weights()}
        self.universe_prices = MarketDataFeeder(symbols = symbols_of_universe, 
                                                trading_currency=trading_currency).get_price_data(period_days=LOOKBACK).ffill().dropna(axis=1)
        self.market_regime_detector = MarketRegimeDetector()
        
        bull_method = 'hrp' if enable_only_hrp else 'max_sortino'
        self.strategies = {
            'BULL_TREND': PortfolioStrategy(method='hrp'),
            'BEAR_TREND': PortfolioStrategy(method='hrp'),
            'SIDEWAYS': PortfolioStrategy(method='hrp')
        }

        self.rebalance_threshold = rebalance_threshold  # 5% 비중 차이 발생 시 리밸런싱
        logger.info("PortfolioManager 초기화 완료.")
           
    def execute_rebalance(self):
        logger.info(f"[PortfolioManager] 리밸런싱 실행 요청.")
        logger.info(f"[PortfolioManager] 시장 Regime 진단 실행.")   
        current_regime = self.market_regime_detector.get_current_regime(self.market_index_prices)
        active_strategy:BaseStrategy = self.strategies.get(current_regime) # TRENDING or SIDEWAYS
        logger.info(f"[PortfolioManager] 현재 시장 Regime: {current_regime}, 선택된 전략: {active_strategy.__class__.__name__ if active_strategy else '없음'}")

        # 2. 계좌 상태 조회
        default_cash_ratio_limit = self.account_monitor.get_default_cash_ratio_limit()
        current_holdings_df = self.account_monitor.get_current_holdings_summary()
        
# --- 3. 리포트 생성 및 리밸런싱 여부 판단 ---

        rebalance_report = self.generate_rebalance_report(active_strategy)
        current_profile:PortfolioProfile = rebalance_report.get('current', {})
        target_profile:PortfolioProfile = rebalance_report.get('target', {})
        should_rebalance, reason = self._should_rebalance(current_profile=current_profile, target_profile=target_profile)

        if should_rebalance:
            logger.info(f"리밸런싱 실행 결정: {reason}")
            final_target_allocation_for_rebalance = target_profile.weights
        else:
            logger.info(f"리밸런싱 보류: {reason}")
            final_target_allocation_for_rebalance = current_profile.weights  
        equity_limit_ratio = 1 - default_cash_ratio_limit


        # 5. 주문 생성 및 실행
        current_prices = {s: float(self.trader.get_stock_price(s)) for s in final_target_allocation_for_rebalance.keys()}
        equity_amount_limit = equity_limit_ratio * self.account_monitor.get_portfolio_value().get('total', 0.0)

        # 8. 주문 생성
        all_orders = self._get_trade_orders(
            target_allocation=final_target_allocation_for_rebalance,
            equity_amount_limit = equity_amount_limit,
            current_holdings=current_holdings_df,
            current_prices=current_prices,)

        if not all_orders:
            logger.info("생성된 주문 없음. 리밸런싱 종료.")
            return

        sell_orders = [o for o in all_orders if o.get('type') == 'sell']
        buy_orders = [o for o in all_orders if o.get('type') == 'buy']
        self.trader.cancel_all_orders()

        # 1. 매도 주문 전송
        for order in sell_orders:
            symbol = order['symbol']
            qty = order.get('quantity')
            price = order.get('price')
            if qty <= 0:
                logger.warning(f"{symbol} 매도 수량 유효하지 않음: {qty}")
                continue
            res = self.trader.execute_sell_order(symbol=symbol, target_qty=qty, target_price=0, order_style='중간가')
            logger.debug(f"매도 주문 번호: {res.get('ODNO')}, 주문 시간: {res.get('ORD_TMD')}")

        # 3. 현금 상태 최신화
        available_cash = self.account_monitor.get_available_cash()
        refreshed_buy_orders = self._generate_buy_orders(buy_orders, available_cash)
            
        # 5. 매수 주문 전송
        for order in refreshed_buy_orders:
            symbol = order['symbol']
            qty = order['quantity']
            price = order['price']
            res = self.trader.execute_buy_order(symbol=symbol, target_qty=qty, target_price=0, order_style='중간가')
            logger.debug(f"매수 주문 번호: {res.get('ODNO')}, 주문 시간: {res.get('ORD_TMD')}")
        # self.account_monitor._refresh_account_state()
        logger.info("리밸런싱 진행 중.")

        return {
            'orders': {
                'sell': sell_orders,
                'buy': refreshed_buy_orders
                }}

    def _get_trade_orders(self, target_allocation: pd.Series, equity_amount_limit: float, current_holdings: pd.DataFrame, current_prices: dict ) -> list:

        if target_allocation.empty:
            logger.info("목표 할당량 정보 부족, 주문 생성 불가.")
            return []
        if current_holdings is None or current_holdings.empty:
            current_holdings = pd.DataFrame(columns=['symbol', 'quantity'])
            logger.warning("current_holdings가 None이므로 빈 DataFrame으로 초기화되었습니다.")
        if not current_prices:
            logger.error("현재가 정보 부족, 주문 생성 불가.")
            return []
        logger.info(f"[PortfolioStrategy] 매매 주문 생성 시작.")
        
        target_amounts = (target_allocation * equity_amount_limit)
        holding_map = dict(zip(current_holdings['symbol'], current_holdings['quantity']))
        orders = []
        for symbol, target_amount in target_amounts.items():
            price = current_prices.get(symbol)
            if price is None or price <= 0:
                continue
            target_qty = int(target_amount / price)
            current_qty = holding_map.pop(symbol, 0)
            net_qty = target_qty - current_qty
            logger.debug(f"{symbol} 목표금액: {target_amount}, 현재가: {price}, 목표수량: {target_qty}, 보유수량: {current_qty}, 순매수수량: {net_qty} /n 비중 {round(target_allocation.get(symbol, 0) * 100, 1)}% 할당")
            if target_qty == 0:
                logger.warning(f"최소 주문 금액 부족")
            else:
                adj_order = {
                    'type': 'buy' if net_qty > 0 else 'sell',
                    'symbol': symbol,
                    'quantity': abs(net_qty),
                    'price':price}
                orders.append(adj_order)

        for symbol, qty in holding_map.items():
            price = current_prices.get(symbol)
            orders.append({'type': 'sell', 'symbol': symbol, 'quantity': qty, 'price':price})
        logger.info(f"최종 생성된 주문: {orders}")
        return orders

    def generate_rebalance_report(self, active_strategy: BaseStrategy ) -> Dict[str, Dict]:
        holdings_prices = self.holdings.get('holdings_prices')
        universe_prices = self.universe_prices
        
        if not holdings_prices.empty and not universe_prices.empty:
            common_idx = holdings_prices.index.intersection(universe_prices.index)
            holdings_prices = holdings_prices.loc[common_idx]
            universe_prices  = universe_prices.loc[common_idx]
        
        weights_of_holdings = self.holdings.get('weights_of_holdings')
        weights_of_target = active_strategy.get_allocation(universe_prices)
        
        target_prices = universe_prices[list(weights_of_target.keys())]
        
        holdings_profile = self._build_portfolio_profile(
            weights=weights_of_holdings,
            returns_df=holdings_prices.pct_change().dropna())
        target_profile = self._build_portfolio_profile(
            weights=weights_of_target,
            returns_df=target_prices.pct_change().dropna())
    
        report = {
            'as_of': datetime.datetime.now().isoformat(),
            'current': holdings_profile,
            'target': target_profile
        }
        return report

    def _build_portfolio_profile(self, returns_df: pd.DataFrame, weights: pd.Series, enable_prediction:bool = False) -> dict[str, object]:
        
        if weights.empty or returns_df.empty:
            return PortfolioProfile()

                
        normalized_weights = weights.astype(float) / weights.sum()
        subset_returns = returns_df[normalized_weights.index]
        
        self.risk_manager.set_lookback( max(2, min(60, len(subset_returns))) )
        monitor_result:RiskMetrics = self.risk_manager.monitor(subset_returns, weights, enable_prediction = enable_prediction)

        return PortfolioProfile(
            weights=weights,
            portfolio_return=monitor_result.portfolio_return_predicted,
            portfolio_volatility=monitor_result.predicted_volatility_predicted,
            sharpe=monitor_result.sharpe_ratio_predicted,
            var=monitor_result.var_predicted,
            risk_contributions=monitor_result.risk_contributions_predicted
        )
        


    def _calculate_risk_profile(self, returns_df: pd.DataFrame, weights: pd.Series) -> Dict[str, object]:
        metrics = {
            'sharpe': None,
            'var': None,
            'risk_contributions': {},
            'portfolio_volatility': None,
            'portfolio_return': None
        }

        if returns_df.empty or weights.empty:
            return metrics

        try:
            self.risk_manager.set_lookback( max(2, min(60, len(returns_df))) )
            monitor_result:RiskMetrics = self.risk_manager.monitor(returns_df, weights)
            
            return {
                'sharpe': monitor_result.sharpe_ratio,
                'var': monitor_result.var,
                'risk_contributions': monitor_result.risk_contributions,
                'portfolio_volatility': monitor_result.portfolio_volatility,
                'portfolio_return': monitor_result.portfolio_return
            }
        except Exception as exc:
            logger.warning(f"[PortfolioManager] 오류: {exc}")

    def _should_rebalance(self, current_profile: PortfolioProfile, target_profile: PortfolioProfile) -> tuple[bool, str]:
        """
        현재와 목표 포트폴리오 프로필을 받아 리밸런싱 여부를 결정합니다.
        Manager의 중앙화된 리밸런싱 정책을 따릅니다.
        """
        current_weights = current_profile.weights
        target_weights = target_profile.weights
        
        if current_weights.empty and not target_weights.empty:
            return True, "리밸런싱 필요: 현재 포트폴리오가 비어있으나 목표 비중 존재"
        if not current_weights.empty and target_weights.empty:
            return True, "리밸런싱 필요: 목표 비중이 없어 전량 매도 필요"
        if current_weights.empty and target_weights.empty:
            return False, "리밸런싱 불필요: 현재와 목표 비중 모두 비어있음"

        aligned_current, aligned_target = current_weights.align(target_weights, join='outer', fill_value=0)
        weight_diff = np.abs(aligned_current - aligned_target)
        
        if not weight_diff.empty and weight_diff.max() > self.rebalance_threshold:
            reason = f"리밸런싱 필요: 최대 비중 오차 {weight_diff.max():.2%} > 임계치 {self.rebalance_threshold:.2%}"
            return True, reason
        
        return False, "리밸런싱 불필요: 비중 오차 양호"

    def _log_rebalance_report(self, label: str, report: Dict[str, Dict]):
        if not report:
            logger.info(f"[PortfolioManager] {label} 리밸런싱 리포트 없음.")
            return

        logger.info(f"[PortfolioManager] {label} 리밸런싱 리포트 (기준시간: {report.get('as_of')})")
        for key in ('current', 'target'):
            profile = report.get(key, {})
            pred_metrics = profile.get('predicted_metrics')

            log_msg = (
                f"    - {key} (과거) | 기대수익: {profile.get('expected_return'):.4f} | 변동성: {profile.get('volatility'):.4f} | "
                f"샤프: {profile.get('sharpe'):.2f} | VaR: {profile.get('var'):.2f}"
            )
            logger.info(log_msg)

            if pred_metrics:
                pred_log_msg = (
                    f"      ┗ (AI예측) | 변동성: {pred_metrics.volatility:.4f} | "
                    f"샤프: {pred_metrics.sharpe_ratio:.2f} | VaR: {pred_metrics.var:.2f}"
                )
                logger.info(pred_log_msg)

    def _compare_reports(self, before: Dict[str, Dict], after: Dict[str, Dict]) -> Dict[str, float | None]:
        metrics = ['expected_return', 'volatility', 'sharpe', 'var']
        comparison = {}
        before_current = before.get('current', {}) if before else {}
        after_current = after.get('current', {}) if after else {}

        for metric in metrics:
            pre_value = before_current.get(metric)
            post_value = after_current.get(metric)
            if pre_value is not None and post_value is not None:
                comparison[metric] = float(post_value) - float(pre_value)
            else:
                comparison[metric] = None
        return comparison            

    def _generate_buy_orders(self, buy_orders, available_cash):
        orders = []
        for order in buy_orders:
            symbol = order['symbol']
            price = order['price']
            qty = order['quantity']
            max_qty = int(available_cash // price)
            order_qty = min(qty, max_qty)
            if order_qty > 0:
                orders.append({
                    'symbol': symbol,
                    'price': price,
                    'quantity': order_qty
                })
                available_cash -= order_qty * price
        return orders
 