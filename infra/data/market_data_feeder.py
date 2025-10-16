import datetime
import pandas as pd
import FinanceDataReader as fdr
import logging

logger = logging.getLogger(__name__)

class MarketDataFeeder:
    def __init__(self, symbols: dict|list, trading_currency: str = 'krw'):
        """
        시장 데이터를 공급하는 클래스.
        Args:
            universe_json_path (str): 종목 유니버스 JSON 파일 경로.
        """
        if isinstance(symbols, dict):
            self.universe_map = symbols
            self.symbols = list(self.universe_map.keys())
        elif isinstance(symbols,list):
            self.symbols = symbols
        else:
            raise ValueError("must need symbols or universe_map")
        
        if trading_currency == 'krw':
            self.data_src='naver'
        elif trading_currency == 'usd':
            self.data_src='yahoo'
        elif trading_currency == 'jpy':
            self.data_src='tse'
        elif trading_currency == 'hsd':
            self.data_src='hkes'
            

    def get_price_data(self, period_days: int = 120, to_name: bool = False) -> pd.DataFrame:
        """
        유니버스에 포함된 종목들의 과거 종가 데이터를 가져옵니다.
        Args:
            period_days (int): 가져올 과거 데이터 기간 (일수).
            to_name (bool): 컬럼 이름을 종목 코드가 아닌 종목명으로 변경할지 여부.
        Returns:
            pd.DataFrame: 각 종목의 종가 데이터를 포함하는 DataFrame.
                          데이터를 가져오지 못한 종목은 제외됩니다.
        """
        logger.info(f"Fetching {period_days} days of price data for {len(self.symbols)} symbols from {self.data_src}.")
        start_date = (datetime.datetime.today() - datetime.timedelta(days=period_days + 30)).strftime('%Y-%m-%d') 
        price_df = pd.DataFrame()
        
        fetched_symbols = []
        for symbol in self.symbols:
            try:
                # FinanceDataReader는 보통 종목 코드만 인자로 받습니다.
                # data_source를 명시하여 FinanceDataReader의 특정 소스를 사용할 수 있습니다.
                df = fdr.DataReader(symbol=f"{self.data_src}:{symbol}", start=start_date)
                if not df.empty:
                    price_df[symbol] = df['Close']
                    fetched_symbols.append(symbol)
                else:
                    logger.warning(f"{symbol} 데이터가 비어 있습니다.")
            except Exception as e:
                logger.error(f"{symbol} 가격 데이터 조회 실패: {e}")
        
        # 실제 데이터가 있는 종목만 필터링
        price_df = price_df[fetched_symbols]
        
        # 마지막 유효한 시점부터 period_days만큼만 유지
        if not price_df.empty:
            price_df = price_df.tail(period_days)

        if to_name:
            price_df.rename(columns=self.universe_map, inplace=True)
        
        logger.info(f"가격 데이터 조회 완료. Shape: {price_df.shape}")
        return price_df
    
    
    def get_current_prices(self, symbols: list[str]) -> dict:
        """
        주어진 종목들의 현재가(또는 최신 종가)를 조회합니다.
        get_price_data에서 가져온 최신 데이터를 활용합니다.
        실제 시스템에서는 실시간 시세 API를 통해 현재가를 가져오는 것이 이상적입니다.
        Args:
            symbols (list[str]): 현재가를 조회할 종목 코드 리스트.
        Returns:
            dict: {종목코드: {'price': 현재가}} 딕셔너리.
                  만약 데이터가 없는 종목은 딕셔너리에 포함되지 않습니다.
        """
        logger.info(f"Fetching current prices for {len(symbols)} symbols.")
        current_prices_dict = {}

        latest_prices_df = self.get_price_data(period_days=1, to_name=False)

        if latest_prices_df.empty:
            logger.warning("최신 가격 데이터를 가져오지 못했습니다.")
            return {}

        for symbol in symbols:
            if symbol in latest_prices_df.columns:
                # latest_prices_df는 이미 마지막 1일치 데이터만 가지고 있으므로 .iloc[-1]은 필요 없음
                # 단일 행 DataFrame에서 특정 컬럼의 값을 가져옴
                current_price = latest_prices_df[symbol].iloc[0] # 단일 행이므로 .iloc[0] 사용
                current_prices_dict[symbol] = float(current_price)
            else:
                logger.warning(f"{symbol} 데이터가 유니버스에 없거나 최신 데이터가 없습니다.")
        logger.info(f"현재가 조회 완료. {len(current_prices_dict)}개 종목.")
        return current_prices_dict

    def get_symbol_name(self, ticker: str) -> str:
        """종목 코드로 종목명을 가져옵니다."""
        return self.universe_map.get(ticker, "Unknown")