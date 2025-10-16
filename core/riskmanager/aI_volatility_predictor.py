import pandas as pd
import numpy as np
from typing import Dict
from pydantic import BaseModel
from google import genai
import logging

logger = logging.getLogger(__name__)

class VolatilityPredictionSchema(BaseModel):
    predicted_volatility: float

class AIVolatilityPredictor:
    """
    AI 모델(Gemini)을 사용하여 포트폴리오 내 각 자산의 미래 변동성을 예측합니다.
    """
    def __init__(self, gemini_api_key: str, gemini_model:str="gemini-2.5-flash", lookback: int = 20):
        """
        Args:
            gemini_api_key (str): Gemini API 인증을 위한 API 키.
            lookback (int): 예측에 사용할 과거 수익률 기간 (일).
        """
        self.lookback = lookback
        self.model = gemini_model
        
        if gemini_api_key:
            self.client  = genai.Client(api_key=gemini_api_key)
            self.api_enabled = True
            logger.debug(f"AIVolatilityPredictor 초기화 완료. (AI 예측 활성화)")
        else:
            self.client = None
            self.api_enabled = False
            logger.warning(f"AIVolatilityPredictor 초기화 완료. (경고: API 키가 없어 AI 예측 비활성화됨)")

    def _get_prediction_from_gemini(self, asset_name: str, return_sequence: list, news_summary: str = "") -> tuple:
        prompt = f"""
        당신은 체계적이고 데이터 기반의 분석을 수행하는 계량 분석가(Quant)입니다. 당신의 임무는 감정을 배제하고, 제공된 데이터를 통해 다음 거래일의 변동성을 예측하는 것입니다.

        [분석 대상]
        - 자산명: {asset_name}
        - 최근 {len(return_sequence)}일간 수익률 시계열: {return_sequence}
        - 시장 관련 뉴스 요약: "{news_summary if news_summary else '제공된 뉴스 없음'}"

        [분석 절차]
        1.  **정량적 분석 (Quantitative Analysis):** 먼저, `수익률 시계열` 데이터의 통계적 특성을 분석합니다. 최근 수익률의 절대값 크기, 변동성 군집(volatility clustering) 현상, 이상치(outlier) 존재 여부를 확인하세요.
        2.  **정성적 분석 (Qualitative Analysis):** 다음으로, `뉴스 요약`이 시장 심리에 미칠 영향을 평가합니다. 해당 뉴스가 불확실성을 높이는지, 낮추는지, 아니면 중립적인지 판단하세요.
        3.  **종합 결론 (Synthesis):** 위 1, 2단계 분석을 종합하여 `predicted_volatility`를 최종적으로 예측합니다.

        [출력]
        분석 절차에 따라 최종적으로 도출된 결론을 아래 JSON 형식으로만 반환하세요. 다른 어떤 텍스트도 추가하지 마세요.
        """
        try:
            response = self.client.models.generate_content(model=self.model, contents=prompt,
                                                               config={
            "response_mime_type": "application/json",
            "response_schema": VolatilityPredictionSchema,
            },)
            return response.parsed

        except Exception as e:
            logger.error(f"Gemini 예측 실패: {e}")
            return None

    def predict_for_portfolio(self, returns: pd.DataFrame) -> Dict[str, VolatilityPredictionSchema]:
        """
        포트폴리오 전체 수익률 데이터를 받아, 각 자산별 변동성 예측을 수행합니다.

        Args:
            returns (pd.DataFrame): 포트폴리오의 전체 자산별 일간 수익률 데이터.

        Returns:
            Dict[str, VolatilityPredictionSchema]: 자산 이름을 key로, 예측 결과 객체를 value로 갖는 딕셔너리.
        """
        logger.info(f"포트폴리오 변동성 예측 시작...")
        ai_credibility = 0.5
        predictions = {}
        for asset_name in returns.columns:
            asset_series = returns[asset_name].dropna()
            
            # 1. 데이터 유효성 검사 및 Fallback(대체) 로직
            if len(asset_series) < self.lookback:
                logger.warning(f"{asset_name}의 데이터({len(asset_series)}일)가 부족하여 과거 변동성을 사용합니다.")
                fallback_vol = asset_series.std() if len(asset_series) > 1 else 0.0
                predictions[asset_name] =fallback_vol
                continue

            # 2. API 호출을 위한 데이터 준비
            recent_returns = asset_series.tail(self.lookback).tolist()
            if self.api_enabled and len(asset_series) >= self.lookback:
                
                # 3. AI 모델 호출 및 결과 처리
                volatility_prediction:VolatilityPredictionSchema = self._get_prediction_from_gemini(asset_name, recent_returns)
                if volatility_prediction:

                    ai_forecast = volatility_prediction.predicted_volatility
                    historical_vol = np.std(recent_returns) # 기준선: 과거 변동성

                    # 신뢰도 가중치를 적용하여 최종 변동성 계산
                    final_volatility = (ai_credibility * ai_forecast) + ((1 - ai_credibility) * historical_vol)
                    predictions[asset_name] = final_volatility
                    logger.debug(f"{asset_name}: 예측 완료 (원본: {ai_forecast:.4f}, 최종: {final_volatility:.4f})")
                    continue
            
            
            fallback_reason = "API 키 없음" if not self.api_enabled else f"데이터 부족({len(asset_series)}일)" if len(asset_series) < self.lookback else "API 예측 실패"
            logger.debug(f"{asset_name}: Fallback 사용. (사유: {fallback_reason})")
            fallback_vol = asset_series.std() if len(asset_series) > 1 else 0.0
            predictions[asset_name] = fallback_vol

        logger.debug(f"포트폴리오 변동성 예측 완료. 총 {len(predictions)}개 자산.")
        return predictions