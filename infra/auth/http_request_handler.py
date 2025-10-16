import requests
import json
from urllib.parse import urljoin
import logging

logger = logging.getLogger(__name__)

class HttpRequestHandler:
    def __init__(self, base_url: str, timeout: int = 10):
        self.base_url = base_url
        self.timeout = timeout

    def send(self, method: str, endpoint: str, headers: dict, data: dict = None) -> dict:
        url = urljoin(self.base_url, endpoint)
        # logger.debug(f"[HTTP] URL: {url}")
        # logger.debug(f"[HTTP] Method: {method}")
        # logger.debug(f"[HTTP] Headers: {headers}")
        # if data:
            # logger.debug(f"[HTTP] Payload: {json.dumps(data, indent=2, ensure_ascii=False)}")

        try:
            if method.upper() == 'GET':
                response = requests.get(url, headers=headers, params=data, timeout=self.timeout)
            elif method.upper() == 'POST':
                response = requests.post(url, headers=headers, json=data, timeout=self.timeout)
            else:
                raise ValueError(f"[HTTP] 지원하지 않는 HTTP 메서드입니다: {method}")

            logger.debug(f"[HTTP] Status Code: {response.status_code}")
            response.raise_for_status()

            try:
                return response.json()
            except json.JSONDecodeError:
                logger.warning(f"[HTTP] 응답을 JSON으로 파싱하지 못함. Raw response: {response.text}")
                return {"raw": response.text}

        except requests.exceptions.RequestException as e:
            logger.error(f"[HTTP] 요청 실패: {e}")
            if e.response is not None:
                logger.error(f"[HTTP] 응답 상태코드: {e.response.status_code}")
                logger.error(f"[HTTP] 응답 본문: {e.response.text}")
            return None
