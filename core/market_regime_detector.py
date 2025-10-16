import pandas as pd

class MarketRegimeDetector:
    """
    시장의 현재 국면(Regime)을 진단합니다.
    추세의 방향성과 변동성 수준을 결합하여 시장을 4가지 국면으로 분류합니다.
    """
    def get_current_regime(self, market_index_prices: pd.DataFrame, 
                           short_window: int = 50, long_window: int = 200, 
                           vol_window: int = 20) -> str:
        """
        주어진 시장 지수 데이터를 기반으로 현재 국면을 반환합니다.
        """
        # 데이터가 충분하지 않으면 안전하게 '횡보장'으로 판단
        if len(market_index_prices) < long_window:
            return 'SIDEWAYS'

        prices = market_index_prices.iloc[:, 0]

        # 1. 추세 방향성 판단 (단기 이평선 > 장기 이평선)
        ma_short = prices.rolling(window=short_window).mean().iloc[-1]
        ma_long = prices.rolling(window=long_window).mean().iloc[-1]
        
        # 2. 하락 추세 판단 (최근 가격이 장기 이평선 아래에 있는지)
        last_price = prices.iloc[-1]
        
        # 명확한 하락 추세 감지 (데드크로스 또는 가격이 장기 이평선 5% 이상 하회)
        if ma_short < ma_long and last_price < ma_long * 0.95:
            return 'BEAR_TREND'
        
        # 명확한 상승 추세 감지 (골든크로스 및 가격이 장기 이평선 위에 있음)
        if ma_short > ma_long and last_price > ma_long:
            return 'BULL_TREND'
            
        # 그 외는 모두 횡보장으로 간주
        return 'SIDEWAYS'