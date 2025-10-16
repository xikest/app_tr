import os
from datetime import datetime, timedelta
import logging
from ..api_base import ApiConfig
logger = logging.getLogger(__name__)


class KiwoomConfig(ApiConfig):
    def __init__(self, api_type='kiwoom1', trading_currency='krw'):
        super().__init__(api_type, trading_currency)

        suffix = api_type.upper()

        app_key_env = f"KIWOOM_APP_KEY_{suffix}"
        secret_key_env = f"KIWOOM_SECRET_KEY_{suffix}"

        self._app_key = os.getenv(app_key_env)
        self._app_secret = os.getenv(secret_key_env)
        
        if not self._app_key or not self._app_secret:
            raise ValueError(f"환경 변수 '{app_key_env}' 또는 '{secret_key_env}'를 찾을 수 없습니다.")
                
        self._base_url = "https://api.kiwoom.com",

        
                # TR ID 매핑 (이전과 동일)
        self._tr_ids = {
            # 조회 TR ID
            'inquire_balance_equity': "kt00018",
            'inquire_balance_cash': "kt00001",
            'inquire_price': "ka10004",
            'inquire_asking_price_exp_ccn': "ka10004",
            'inquire_psbl_rvsecncl': "ka10075",

            # 주문 TR ID
            'order_cash_buy': "kt10000",
            'order_cash_sell': "kt10001",
            'order_amend': "kt10002",
            'order_cancel': "kt10003" }
        self.token_endpoint = '/oauth2/token'
        
    def get_acc_idx(self):
        return self._account_number[:4]
    
    def get_token_request_info(self):
        headers = {"Content-Type": "application/json;charset=UTF-8"}
        data = {
            "grant_type": "client_credentials",
            "appkey": self._app_key,
            "secretkey": self._app_secret,
        }
        return self.token_endpoint, headers, data

    def parse_token_response(self, token_data: dict):
        token = token_data.get("token")
        expiry_str = token_data.get("expires_dt")

        if expiry_str:
            expiry = datetime.strptime(expiry_str, "%Y%m%d%H%M%S")
        else:
            expiry = datetime.now() + timedelta(hours=6)

        return token, expiry

    # def get_base_url(self) -> str:
    #     base_url = self._base_url
    #     logging.debug(f"[KiwoomConfig] Base URL: {base_url}")
    #     return base_url
    
    # def _validate_required_env(self, env_name: str, value: str):
    #     if not value:
    #         raise ValueError(f"환경 변수 '{env_name}'이(가) 설정되지 않았습니다.")
    #     logging.debug(f"환경 변수 '{env_name}' 로드 완료.")
        
        
