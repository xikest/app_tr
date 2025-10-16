from abc import ABC, abstractmethod
from datetime import datetime
from zoneinfo import ZoneInfo
from .http_request_handler import HttpRequestHandler
import logging
logger = logging.getLogger(__name__)

  
class ApiConfig(ABC):
    def __init__(self, api_type:str, trading_currency:str):
        self._api_type = api_type
        self._trading_currency = trading_currency
        self._base_url = None
        
    def get_api_type(self) -> str:
        return self._api_type
    
    def get_trading_currency(self) -> str:
        return self._trading_currency

    def get_base_url(self) -> str: 
        return self._base_url
    
    def get_tr_id(self, api_name: str) -> str: 
        tr_id = self._tr_ids.get(api_name)
        if not tr_id:
            raise ValueError(f"정의되지 않은 API 이름: {api_name}")
        else:
            return tr_id
        
    @abstractmethod
    def get_account_number(self) -> str:
        pass

    @abstractmethod
    def get_token_request_info(self) -> tuple:
        pass

    @abstractmethod
    def parse_token_response(self, token_data: dict) -> tuple:
        pass
       
class ApiClientBase(ABC):
    def __init__(self, config:ApiConfig, access_token: str):
        self._config = config
        self._trading_currency = config.get_trading_currency()
        self._http = HttpRequestHandler(config.get_base_url(), getattr(config, 'request_timeout', 10))
        self._base_headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json;charset=UTF-8"}

    def _now_kst(self):
        return datetime.now(ZoneInfo("Asia/Seoul"))

    def _send_request(self, method: str, endpoint: str, tr_id: str, data: dict = None, headers: dict = None) -> dict:
        _headers = self._base_headers.copy()
        _headers.update(self._get_api_specific_headers(tr_id))
        if headers:
            _headers.update(headers)

        raw = self._http.send(method, endpoint, _headers, data)
        if raw is None:
            return None

        if "error_code" in raw and raw["error_code"] != "0":
            logger.error(f"응답 오류: {raw.get('error_description')} (코드: {raw.get('error_code')})")
            return None
        return raw
   
    def get_api_type(self) -> str:
        return self._config.get_api_type()
    
    def get_trading_currency(self) -> str:
        return self._config.get_trading_currency()

    def get_acc_idx(self):
        return self._config.get_account_number()[:4]
    
    @abstractmethod
    def _get_api_specific_headers(self, tr_id:str) -> dict:
        headers = {}
        return headers
    
    @abstractmethod
    def get_account_balance(self) -> dict:
        pass

    @abstractmethod
    def place_cash_order(self) -> dict:
        pass

    @abstractmethod
    def get_amend_cancel_possible_orders(self) -> dict:
        pass

    @abstractmethod
    def get_current_stock_price(self) -> dict:
        pass

    def get_inquire_asking_price_exp_ccn(self) -> dict:
        pass