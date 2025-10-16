import numpy as np
import pandas as pd
from dataclasses import dataclass
from .aI_volatility_predictor import AIVolatilityPredictor
import logging

logger = logging.getLogger(__name__)

@dataclass
class RiskMetrics:
    """계산된 리스크 지표를 담는 데이터 클래스."""
    portfolio_return_predicted: float
    predicted_volatility_predicted: float
    sharpe_ratio_predicted: float
    var_predicted: float
    risk_contributions_predicted: pd.Series

class RiskManager:
    """현재 및 미래 시나리오 리스크를 분석하고 종합 보고서를 생성합니다."""
    
    def __init__(self, vol_estimator: AIVolatilityPredictor, ):
        self.vol_estimator = vol_estimator
        logger.debug(f"RiskManager 초기화 완료.")


    def _calculate_metrics(self, returns: pd.DataFrame, predictions: dict = None) -> RiskMetrics:
        """공분산 행렬을 입력받아 모든 리스크 지표를 계산합니다."""
        def _create_covariance_matrix(returns: pd.DataFrame, predictions: dict = None) -> pd.DataFrame:
            """
            공분산 행렬을 생성합니다.

            - predictions가 None이면, 과거 수익률 데이터만으로 공분산 행렬을 생성합니다.
            - predictions가 제공되면, 과거 상관관계와 예측 변동성을 결합하여 새로운 공분산 행렬을 생성합니다.
            """
            # predictions 인자가 없거나 None이면 과거 데이터 기반 공분산 행렬 반환
            if predictions is None:
                return returns.cov()
            
            # predictions 인자가 있으면 예측 변동성을 결합하여 공분산 행렬 재구성
            else:
                corr_matrix = returns.corr()
                pred_vols = pd.Series({asset: predicted_volatility for asset, predicted_volatility in predictions.items()})
                
                # 공통 자산으로 정렬
                common_assets = list(set(corr_matrix.columns) & set(pred_vols.index))
                corr_matrix = corr_matrix.loc[common_assets, common_assets]
                pred_vols = pred_vols.loc[common_assets]
                
                # D' * C * D' 계산 (D': 예측 표준편차의 대각 행렬, C: 상관 행렬)
                new_std_devs_matrix = np.diag(pred_vols.values)
                scaled_cov_np = new_std_devs_matrix @ corr_matrix.values @ new_std_devs_matrix
                
                return pd.DataFrame(scaled_cov_np, index=common_assets, columns=common_assets)
        
        cov_matrix = _create_covariance_matrix(returns, predictions)
        daily_vol  = np.sqrt(self.weights.T @ cov_matrix @ self.weights)
        daily_return  = (self.asset_returns * self.weights).sum()

        annual_trading_days = 252
        port_return = daily_return * annual_trading_days
        port_vol = daily_vol * np.sqrt(annual_trading_days)
        
        if port_vol > 0:
            sharpe = (port_return - self.risk_free_rate) / port_vol
            var = -1.645 * port_vol
            # 리스크 기여도 계산
            marginal_contrib = cov_matrix @ self.weights
            risk_contrib_raw = self.weights * marginal_contrib / port_vol
            risk_contributions = risk_contrib_raw / risk_contrib_raw.sum()
        else:
            sharpe, var = np.nan, 0.0
            risk_contributions = pd.Series(0.0, index=self.weights.index)

        return RiskMetrics(
            portfolio_return_predicted=port_return,
            predicted_volatility_predicted=port_vol,
            sharpe_ratio_predicted=sharpe,
            var_predicted=var,
            risk_contributions_predicted=risk_contributions
        )
        
    def monitor(self, returns: pd.DataFrame, weights: pd.Series, risk_free_rate: float = 0.02, enable_prediction: bool = True) -> RiskMetrics:
        """전체 리스크 분석 워크플로우를 실행하고 종합 보고서를 반환합니다."""
        self.weights = weights / weights.sum() # 가중치 정규화
        self.asset_returns = returns.mean()
        self.risk_free_rate = risk_free_rate
        
        try:
            if enable_prediction:
                predictions = self.vol_estimator.predict_for_portfolio(returns)
            else:
                predictions = None
            predicted_metrics:RiskMetrics = self._calculate_metrics(returns, predictions)
        except Exception as e:
            logger.error(f"리스크 분석 중 오류 발생: {e}")
            return None
        return predicted_metrics
        
    def set_lookback(self, lookback: int):
        """
        예측에 사용할 과거 수익률 기간을 설정합니다.

        Args:
            lookback (int): 예측에 사용할 과거 수익률 기간 (일).
        """
        self.vol_estimator.lookback = lookback
