import os
import json
from datetime import datetime
from .http_request_handler import HttpRequestHandler
from .api_base import ApiConfig
import logging

logger = logging.getLogger(__name__)


class AuthManager:
    def __init__(self, config:ApiConfig):
        self.config = config
        self.access_token = None
        self.token_expiry_time = None
        self.api_type = config.get_api_type()
        self.http = HttpRequestHandler(config.get_base_url(), timeout=getattr(config, 'request_timeout', 10))

    def is_token_valid(self):
        return self.access_token and self.token_expiry_time and datetime.now() < self.token_expiry_time

    def request_access_token(self) -> str:
        token, expiry = self._load_token()
        if token and expiry and datetime.now() < expiry:
            self.access_token = token
            self.token_expiry_time = expiry
            logger.info(f"[{self.api_type}] 기존 토큰 재사용. 만료: {self.token_expiry_time}")
            return self.access_token

        logger.info(f"[{self.api_type}] 새 접근 토큰 요청")
        return self._request_token()

    def _request_token(self) -> str:
        endpoint, headers, data = self.config.get_token_request_info()
        token_data = self.http.send("POST", endpoint, headers, data)
        if not token_data:
            return None
        try:
            self.access_token, self.token_expiry_time = self.config.parse_token_response(token_data)
        except Exception as e:
            logger.error(f"[{self.api_type}] 토큰 파싱 실패: {e}")
            return None


        if self.access_token:
            logger.info(f"[{self.api_type}] 토큰 발급 성공. 만료: {self.token_expiry_time}")
            self._save_token(self.access_token, self.token_expiry_time)
            return self.access_token
        else:
            logger.error(f"[{self.api_type}] 응답에 토큰이 없습니다: {token_data}")
            return None

    def _get_token_file_path(self) -> str:
        return f"auth_tokens_{self.api_type}.json"

    def _save_token(self, token: str, expiry_time: datetime):
        token_data = {
            "access_token": token,
            "expiry_time": expiry_time.isoformat()
        }
        file_path = self._get_token_file_path()
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(token_data, f, indent=4)
            logger.info(f"접근 토큰 저장: {file_path}")
        except Exception as e:
            logger.error(f"토큰 저장 오류: {e}")

    def _load_token(self):
        file_path = self._get_token_file_path()
        if not os.path.exists(file_path):
            return None, None
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                token_data = json.load(f)
            token = token_data.get("access_token")
            expiry = datetime.fromisoformat(token_data.get("expiry_time"))
            logger.info(f"토큰 로드 성공: {file_path}")
            return token, expiry
        except Exception as e:
            logger.error(f"토큰 로드 오류: {e}")
            os.remove(file_path)
            return None, None