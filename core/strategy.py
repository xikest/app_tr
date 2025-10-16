import pandas as pd
import numpy as np
from abc import ABC, abstractmethod
from scipy.optimize import minimize 
from scipy.cluster.hierarchy import linkage
from scipy.spatial.distance import squareform

class WeightCalculator:
    def calculate_weights(self, method: str, price_data: pd.DataFrame, **kwargs) -> pd.Series:
        """
        주어진 방식에 따라 자산의 비중을 계산합니다.

        Args:
            method (str): 비중 계산 방식 ('risk_parity', 'momentum').
            price_data (pd.DataFrame): 자산의 일별 가격 데이터.
            **kwargs: 각 방식에 필요한 추가 파라미터.

        Returns:
            pd.Series: 각 자산의 계산된 비중.
        """
        if price_data.empty:
            return pd.Series(dtype=float)
        
        calculators = {
            'risk_parity': self._risk_parity_weight,
            'momentum': self._momentum_weight,
            'max_sharpe': self._max_sharpe_weight,
            'max_sortino': self._max_sortino_weight,
            'hrp': self._hrp_weight,                    
            'equal_weight': self._equal_weight
        }
        
        if method not in calculators:
            raise ValueError(f"지원하지 않는 비중 계산 방식입니다: {method}")
            
        return calculators[method](price_data, **kwargs)
  

    def _hrp_weight(self, price_data: pd.DataFrame, **kwargs) -> pd.Series:
        
        def _get_sorted_index(link, assets):
            n_items = len(assets)
            # 클러스터 ID(n_items 이상)를 자산 인덱스 리스트로 매핑
            cluster_map = {i: [i] for i in range(n_items)}
            
            for i, row in enumerate(link):
                cluster_id = n_items + i
                merged_cluster = cluster_map[int(row[0])] + cluster_map[int(row[1])]
                cluster_map[cluster_id] = merged_cluster
                
            # 마지막 클러스터(모든 자산 포함)의 순서가 최종 정렬 순서
            sorted_indices = cluster_map[max(cluster_map.keys())]
            return [assets[i] for i in sorted_indices]
        
        def _get_recursive_weights(assets, cov):
            def _get_cluster_var(cov, cluster_assets):
                cov_slice = cov.loc[cluster_assets, cluster_assets]
                weights = 1 / np.diag(cov_slice)
                weights /= weights.sum()
                return np.dot(weights.T, np.dot(cov_slice, weights))   
            
            if len(assets) == 1:
                return pd.Series(1.0, index=assets)
            
            mid = len(assets) // 2
            left_cluster = assets[:mid]
            right_cluster = assets[mid:]
            
            left_var = _get_cluster_var(cov, left_cluster)
            right_var = _get_cluster_var(cov, right_cluster)
            
            alloc_factor = 1 - left_var / (left_var + right_var) if (left_var + right_var) != 0 else 0.5
            
            left_weights = _get_recursive_weights(left_cluster, cov) * alloc_factor
            right_weights = _get_recursive_weights(right_cluster, cov) * (1 - alloc_factor)
            
            return pd.concat([left_weights, right_weights])

        returns = price_data.pct_change().dropna()
        if len(returns) < 2: 
            return pd.Series(0, index=price_data.columns, dtype=float)
        
        corr, cov = returns.corr(), returns.cov()
        corr = corr.fillna(0)
        
        dist = np.sqrt((1 - corr) / 2)
        link = linkage(squareform(dist), 'single')
        sorted_assets = _get_sorted_index(link, returns.columns)
        weights = _get_recursive_weights(sorted_assets, cov)
        return weights.sort_index()

    def _risk_parity_weight(self, price_data: pd.DataFrame, **kwargs) -> pd.Series:
        """
        간단한 역변동성 가중치로 리스크 패리티를 근사합니다.
        변동성이 낮은 자산에 더 높은 비중을 할당합니다.
        """
        returns = price_data.pct_change().dropna()
        if returns.empty or len(returns) < 2:
            return pd.Series(0, index=price_data.columns, dtype=float)
        
        # 연율화 변동성 계산
        volatility = returns.std() * np.sqrt(252)
        
        # 변동성이 0인 경우를 대비하여 아주 작은 값을 더해줌
        weights = 1 / (volatility + 1e-10) 
        normalized_weights = weights / weights.sum()
        return normalized_weights

    def _equal_weight(self, price_data: pd.DataFrame, **kwargs) -> pd.Series:
        """
        모든 자산에 동일한 비중(1/n)을 할당합니다.
        """
        n_assets = len(price_data.columns)
        if n_assets == 0:
            return pd.Series(dtype=float)
        weights = pd.Series(1 / n_assets, index=price_data.columns)
        return weights
    
    def _momentum_weight(self, price_data: pd.DataFrame, **kwargs) -> pd.Series:
        """
        모멘텀 스코어를 계산하여 비중을 결정합니다.
        과거 수익률이 높은 자산에만 투자합니다.
        """
        lookback_period = kwargs.get('lookback_period', 252) # 기본값: 1년 (약 252 거래일)
        
        if len(price_data) < lookback_period:
            return pd.Series(0, index=price_data.columns, dtype=float)
            
        # 지정된 기간 동안의 수익률(모멘텀) 계산
        returns = price_data.iloc[-1] / price_data.iloc[-lookback_period] - 1
        
        # 모멘텀이 양수인 자산만 필터링
        positive_momentum = returns[returns > 0]
        
        if positive_momentum.empty:
            return pd.Series(0, index=price_data.columns, dtype=float)
            
        # 모멘텀 스코어에 비례하여 가중치 부여
        weights = positive_momentum / positive_momentum.sum()
        
        # 전체 자산에 대한 Series로 정렬하여 반환
        return weights.reindex(price_data.columns, fill_value=0)

    def _max_sharpe_weight(self, price_data: pd.DataFrame, **kwargs) -> pd.Series:
        """
        샤프 지수를 최대화하는 포트폴리오 비중을 계산합니다.
        scipy.optimize를 사용하여 최적의 가중치를 찾습니다.
        """
        returns = price_data.pct_change().dropna()
        if len(returns) < 2:
            return pd.Series(0, index=price_data.columns, dtype=float)

        n_assets = len(returns.columns)
        mean_returns = returns.mean()
        cov_matrix = returns.cov()
        risk_free_rate = kwargs.get('risk_free_rate', 0.0) # 무위험 수익률 (기본값 0)

        # 목적 함수: 샤프 지수의 음수 값을 반환 (최소화 -> 최대화)
        def neg_sharpe_ratio(weights):
            p_returns = np.sum(mean_returns * weights) * 252
            p_volatility = np.sqrt(np.dot(weights.T, np.dot(cov_matrix, weights))) * np.sqrt(252)
            if p_volatility == 0: return -np.inf
            return -(p_returns - risk_free_rate) / p_volatility

        # 제약 조건: 모든 가중치의 합은 1
        constraints = ({'type': 'eq', 'fun': lambda x: np.sum(x) - 1})
        # 가중치 범위: 0과 1 사이 (공매도 없음)
        bounds = tuple((0, 1) for asset in range(n_assets))
        # 초기 추정 가중치: 동일 가중
        initial_weights = np.array(n_assets * [1. / n_assets])

        # 최적화 실행
        opt_result = minimize(neg_sharpe_ratio, initial_weights, method='SLSQP', bounds=bounds, constraints=constraints)
        
        optimal_weights = pd.Series(opt_result.x, index=returns.columns)
        return optimal_weights

    def _max_sortino_weight(self, price_data: pd.DataFrame, **kwargs) -> pd.Series:
        """
        소르티노 지수를 최대화하는 포트폴리오 비중을 계산합니다.
        하락 변동성만을 위험으로 간주합니다.
        """
        returns = price_data.pct_change().dropna()
        if len(returns) < 2:
            return pd.Series(0, index=price_data.columns, dtype=float)

        n_assets = len(returns.columns)
        mean_returns = returns.mean()
        risk_free_rate = kwargs.get('risk_free_rate', 0.0)

        # 목적 함수: 소르티노 지수의 음수 값 반환
        def neg_sortino_ratio(weights):
            p_returns_annual = np.sum(mean_returns * weights) * 252
            
            # 포트폴리오의 일별 수익률 계산
            portfolio_daily_returns = np.dot(returns, weights)
            # 목표 수익률(MAR) 이하의 수익률만 필터링 (여기서는 무위험 수익률을 MAR로 사용)
            downside_returns = portfolio_daily_returns[portfolio_daily_returns < (risk_free_rate / 252)]
            # 하방 편차 계산
            downside_deviation = np.std(downside_returns) * np.sqrt(252)
            
            if downside_deviation == 0: return -np.inf
            return -(p_returns_annual - risk_free_rate) / downside_deviation

        # 제약 조건과 범위는 샤프 지수와 동일
        constraints = ({'type': 'eq', 'fun': lambda x: np.sum(x) - 1})
        bounds = tuple((0, 1) for asset in range(n_assets))
        initial_weights = np.array(n_assets * [1. / n_assets])

        # 최적화 실행
        opt_result = minimize(neg_sortino_ratio, initial_weights, method='SLSQP', bounds=bounds, constraints=constraints)
        
        optimal_weights = pd.Series(opt_result.x, index=returns.columns)
        return optimal_weights

class BaseStrategy(ABC):
    """모든 포트폴리오 전략의 기반이 되는 추상 클래스."""
    def __init__(self):
        self.weight_calculator = WeightCalculator()
        
    @abstractmethod
    def get_allocation(self, historical_prices: pd.DataFrame) -> pd.Series:
        """목표 자산 배분 비중을 계산합니다."""
        pass

    @abstractmethod
    def should_rebalance(self, current_weights: pd.Series, target_weights: pd.Series) -> tuple[bool, str]:
        """리밸런싱 실행 여부를 결정합니다."""
        pass


class PortfolioStrategy(BaseStrategy):
    """
    다양한 가중치 계산 방식을 파라미터로 받아 실행하는 범용 포트폴리오 전략 클래스.
    """
    def __init__(self, method: str, rebalance_threshold: float = 0.05, **kwargs):
        """
        전략을 초기화합니다.

        Args:
            method (str): WeightCalculator에서 사용할 가중치 계산 방식.
                          (예: 'risk_parity', 'momentum', 'max_sharpe', 'hrp')
            rebalance_threshold (float): 리밸런싱을 결정하는 비중 오차 임계치.
            **kwargs: 각 가중치 계산 방식에 필요한 추가 파라미터.
                      (예: lookback_period=252 for 'momentum')
        """
        super().__init__()
        self.method = method
        self.rebalance_threshold = rebalance_threshold
        self.strategy_params = kwargs  # 전략별 추가 파라미터를 저장

    def get_allocation(self, historical_prices: pd.DataFrame) -> pd.Series:
        """선택된 가중치 계산 방식으로 목표 비중을 계산합니다."""
        return self.weight_calculator.calculate_weights(
            self.method,
            historical_prices,
            **self.strategy_params # 저장해둔 추가 파라미터를 전달
        )

    def should_rebalance(self, current_weights: pd.Series, target_weights: pd.Series) -> tuple[bool, str]:
        """
        현재 비중과 목표 비중의 차이가 임계치를 초과하는지 확인하여
        리밸런싱 여부를 결정합니다. (모든 전략에 공통으로 사용)
        """
        aligned_current, aligned_target = current_weights.align(target_weights, join='outer', fill_value=0)
        weight_diff = np.abs(aligned_current - aligned_target)
        
        if not weight_diff.empty and weight_diff.max() > self.rebalance_threshold:
            reason = f"리밸런싱 필요: 최대 비중 오차 {weight_diff.max():.2%} > 임계치 {self.rebalance_threshold:.2%}"
            return True, reason
        
        return False, "리밸런싱 불필요: 비중 오차 양호"


