from fastapi import FastAPI, status, HTTPException
import os
import datetime
import json
from infra import TelegramNotifier, setup_logging
from core.portfolio_manager import PortfolioManager
from core.portfolio_analyzer import PortfolioAnalyzer
from infra.auth import KisApiClient, KiwoomApiClient, KisConfig, KiwoomConfig, AuthManager
from tools.gcp.cloud_storage import ParquetHandler
from infra.data.info_idx import plot_shr_idx
import logging

logger = logging.getLogger(__name__)
setup_logging("info")

app = FastAPI()

API_CLIENT_MAP = {
    "kis": (KisConfig, KisApiClient),
    "kiwoom": (KiwoomConfig, KiwoomApiClient),
}

class TradingService:
    def __init__(self, api_type: str = None, trading_currency: str = None, universe_json_path: str = "universe.json"):
        self.tele_token = os.getenv("trader_bot_token")
        self.tele_chat_id = os.getenv("trader_chat_id")
        self.gemini_api_key = os.getenv("gemini_api_key")
        self.gemini_model = os.getenv("gemini_model_for_prediction")
        
        if not self.tele_token or not self.tele_chat_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="환경변수 (TELEGRAM_TOKEN 또는 TELEGRAM_CHAT_ID)가 설정되지 않았습니다.")

        storage_handler = ParquetHandler(bucket_name="pf_collection", credentials_file="storage-service.json")
        self.notifier = TelegramNotifier(token=self.tele_token, chat_id=self.tele_chat_id)

        if api_type and trading_currency:
            universe_map = self._load_json_universe(universe_json_path)
            
            base_api_type = "kis" if "kis" in api_type else "kiwoom" if "kiwoom" in api_type else None
            
            if not base_api_type:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"지원하지 않는 api_type: {api_type}")

            ConfigClass, ApiClientClass = API_CLIENT_MAP[base_api_type]
            
            config = ConfigClass(api_type=api_type, trading_currency=trading_currency)
            access_token = AuthManager(config=config).request_access_token()
            api_client = ApiClientClass(config=config, access_token=access_token)

            self.portfolio_manager = PortfolioManager(
                api_client=api_client,
                storage_handler=storage_handler,
                universe_map=universe_map,
                gemini_api_key=self.gemini_api_key,
                enable_only_hrp=True
            )
            self.portfolio_analyzer = PortfolioAnalyzer(api_client=api_client, storage_handler=storage_handler)
        else:
            logger.info("API 클라이언트가 설정되지 않았습니다.")

    def _load_json_universe(self, path: str) -> dict:
        """JSON 파일에서 종목 유니버스 정보를 로드합니다."""
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            logger.error(f"[!] 유니버스 파일 '{path}'을 찾을 수 없습니다. 빈 유니버스로 시작합니다.")
            return {}
        except json.JSONDecodeError:
            logger.error(f"[!] 유니버스 파일 '{path}'의 JSON 형식이 잘못되었습니다. 빈 유니버스로 시작합니다.")
            return {}

    def rebalance(self):
        try:
            self.portfolio_manager.execute_rebalance()
            return {"status": "success"}
        except Exception as e:
            logger.error(f"[{datetime.datetime.now().time()}] 리밸런싱 오류: {e}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

    def send_portfolio_history(self):
        image_bytes = self.portfolio_analyzer.plot_portfolio_history(byte=True)
        self.notifier.send_image(image_bytes=image_bytes)
        return {"status": "success", "message": "포트폴리오 히스토리 알림 전송 완료"}

    def send_holdings_breakdown(self):
        image_bytes = self.portfolio_analyzer.plot_portfolio_holding(byte=True)
        self.notifier.send_image(image_bytes=image_bytes)
        return {"status": "success", "message": "보유 종목 상세 알림 전송 완료"}

    def send_shr_idx(self):
        image_bytes = plot_shr_idx(byte=True)
        self.notifier.send_image(image_bytes=image_bytes)
        return {"status": "success", "message": "쉴러지수 전송 완료"}


@app.get("/idx/shr")
def get_shr_index():
    """쉴러 지수 이미지를 전송합니다."""
    return TradingService().send_shr_idx()

@app.get("/rebalance/{api_type}/{trading_currency}")
def trigger_rebalance(api_type: str, trading_currency: str):
    """지정된 계정의 포트폴리오 리밸런싱을 실행합니다."""
    return TradingService(api_type=api_type, trading_currency=trading_currency).rebalance()

@app.get("/account/holdings-breakdown/{api_type}/{trading_currency}")
def trigger_holdings_breakdown(api_type: str, trading_currency: str):
    """지정된 계정의 보유 종목 상세 현황 이미지를 전송합니다."""
    return TradingService(api_type=api_type, trading_currency=trading_currency).send_holdings_breakdown()

@app.get("/account/portfolio_history/{api_type}/{trading_currency}")
def trigger_portfolio_history(api_type: str, trading_currency: str):
    """지정된 계정의 포트폴리오 누적 수익률 이미지를 전송합니다."""
    return TradingService(api_type=api_type, trading_currency=trading_currency).send_portfolio_history()