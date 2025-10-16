import os
from datetime import datetime, timedelta
import logging
from ..api_base import ApiConfig
logger = logging.getLogger(__name__)


class KisConfig(ApiConfig):
    def __init__(self, api_type='kis1', trading_currency='krw'):
        super().__init__(api_type, trading_currency)
        suffix = api_type.upper()
        self._app_key = os.getenv(f"APP_KEY_{suffix}")
        self._app_secret = os.getenv(f"APP_SECRET_{suffix}")
        self._account_number = os.getenv(f"ACCOUNT_NUMBER_{suffix}")
        
        self._account_product_code = "01"
        if not all([self._app_key, self._app_secret, self._account_number]):
            raise ValueError(f"'{suffix}' 계정의 필수 환경 변수(앱키, 시크릿, 계좌번호)가 설정되지 않았습니다.")

        self._base_url = "https://openapi.koreainvestment.com:9443"

        self._tr_ids = {
            # 조회 TR ID
            'inquire_balance_krw': "TTTC8434R",
            'inquire_balance_cash_krw': "TTTC0869R",
            'inquire_balance_overseas_cash': "TTTC2101R",
            'inquire_balance_overseas_equity': "TTTS3012R",
            'inquire_price': "FHKST01010100",
            'inquire_price_periods': "FHKST03010100",
            'inquire_price_periods_overseas': "HHDFS76240000",            'inquire_asking_price_exp_ccn': "FHKST01010200",
            'inquire_asking_price_overseas': "HHDFS76200200",
            'inquire_psbl_rvsecncl': "TTTC0084R", 
            'inquire_period_trade_profit':"TTTC8708R", 
            'inquire_balance_rlz_pl': "TTTC8494R", 
            'inquire_intgr_margin':  "TTTC0869R", 
            'inquire_account_balance': "CTRP6548R", 
            # 주문 TR ID
            'order_cash_buy_krw': "TTTC0012U",
            'order_cash_sell_krw':"TTTC0011U", 
            'order_cancel_krw': "TTTC0013U",
            'order_cancel_usd': "TTTT1004U", 
            'order_cancel_hkd': "TTTS1003U", 
            'order_cancel_jpy': "TTTS0309U", 
            'order_cash_buy_overseas': "TTTT1002U ",
            'order_cash_sell_overseas': "TTTT1006U "
            # 'order_cancel_overseas': "TTTC0013U", 'mock': "VTTC0013U"},
        }
    
    def get_account_number(self) -> str:
        return self._account_number

    def get_account_product_code(self) -> str:
        """현재 설정된 is_mock 값에 따라 KIS 계좌상품코드를 반환합니다."""
        if not self._account_product_code:
            raise ValueError(f"계좌상품코드가 설정되지 않았습니다.")
        return self._account_product_code

    def get_token_request_info(self):
        endpoint = "/oauth2/tokenP"  
        headers = {"Content-Type": "application/json;charset=UTF-8"}
        data = {
            "grant_type": "client_credentials",
            "appkey": self._app_key,
            "appsecret": self._app_secret}
        return endpoint, headers, data

    def parse_token_response(self, token_data: dict):
        token =  token_data.get("access_token")
        expiry_str = token_data.get("access_token_token_expired")
        if expiry_str:
            expiry = datetime.strptime(expiry_str, "%Y-%m-%d %H:%M:%S")
        else:
            expires_in_seconds = token_data.get("expires_in", 86400)
            expiry = datetime.now() + timedelta(seconds=expires_in_seconds)
        return token, expiry
