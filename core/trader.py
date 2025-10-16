import datetime
from infra import ApiClientBase
import logging

logger = logging.getLogger(__name__)

class Trader:
    def __init__(self, api_client:ApiClientBase):
        self.api_client = api_client
        
        self.market_close_time = datetime.time(15, 30) # 장 마감 시간 (예: 15시 30분)
        self.force_action_time = datetime.time(15, 20) # 장 마감 10분 전 강제 매수/매도 시작 시간
        logger.debug("Trader 초기화 완료.")

    def _order(self, symbol: str, order_type: str, qty: int, target_price: int, order_style: str = "지정가"):
        logger.debug(f"주문 시도: 종목={symbol}, 타입={order_type}, 수량={qty}, 가격={target_price}, 스타일={order_style}")
        # 실제 주문 API 호출
        try:
            res = self.api_client.place_cash_order(
                stock_code=symbol,
                order_type=order_type,
                order_style=order_style,
                order_quantity=str(qty), # API는 문자열 수량/가격 필요
                order_price=str(target_price)
            )
            print(res)
            order_no = res.get('order_no')
            return_msg = res.get('return_msg')
            
            if order_no:
                logger.debug(f"{order_type.upper()} 주문 접수 번호: {order_no}: {return_msg}")
            else:
                logger.error(f"{order_type.upper()} 주문 실패: {return_msg}")
            return res # 주문 결과 반환 (주문 번호, 체결 수량 등 확인용)
        except Exception as e:
            logger.error(f"주문 중 예외 발생: {e}", exc_info=True)
            return {"error": str(e)}

    def get_stock_price(self, symbol: str = "319640") -> int:
        return self.api_client.get_current_stock_price(symbol=symbol)

    def execute_buy_order(self, symbol: str, target_qty: int, target_price: int, order_style:str='중간가') -> dict:
        current_time = datetime.datetime.now().time()
        logger.debug(f"[{current_time}] 매수 주문 실행 시작: {symbol}, 목표 수량: {target_qty}, 목표 가격: {target_price}")
        res = self._order(symbol=symbol, order_type='buy', qty=target_qty, target_price=target_price, order_style=order_style)
        return res
        
    def execute_sell_order(self, symbol: str, target_qty: int, target_price: int,order_style:str='중간가') -> dict:
        current_time = datetime.datetime.now().time()
        logger.debug(f"[{current_time}] 매도 주문 실행 시작: {symbol}, 목표 수량: {target_qty}, 목표 가격: {target_price}")
        res = self._order(symbol=symbol, order_type='sell', qty=target_qty, target_price=target_price, order_style=order_style)
        return res
    
    def cancel_all_orders(self) -> dict:

        try:
            open_orders = self.api_client.get_amend_cancel_possible_orders()

        except Exception as e:
            logger.error(f"[{datetime.datetime.now().time()}] 미체결 주문 조회 중 오류 발생: {e}", exc_info=True)
            return {}

        for _, row in open_orders.iterrows():
            self.cancel_order(order_no=row['odno'], qty=row['ord_qty'], order_orgno=row['orgn_odno'] , stock_code=row['stk_cd'])



        return open_orders

    def cancel_order(self, order_no: str,  qty: int, order_orgno: str, stock_code: str) -> dict:
        """
        특정 미체결 주문을 취소합니다.
        :param order_no: 원주문번호
        :param order_orgno: 주문이 접수된 영업점 코드 (API 응답에서 'ord_gno_brno' 필드)
        :param qty: 취소할 수량 (미체결 잔량)
        :return: 취소 결과 딕셔너리
        """
        current_time = datetime.datetime.now().time()
        logger.debug(f"[{current_time}] 주문번호 {order_no} 취소 시도. 수량: {qty}주")
        
        try:
            res = self.api_client.cancel_order(
                original_order_no=order_no, 
                order_quantity=str(qty), # 취소할 수량
                stock_code = stock_code,
                order_org_no_for_kis=order_orgno
            )
            
     
            if res.get('msg_cd') == "SYS_ERR":
                logger.error(f"[{current_time}] 주문 취소 실패 (API 오류): 주문번호 {order_no}, 오류: {res.get('msg1', '알 수 없는 오류')}")
                return {"status": "failed", "message": res.get('msg1', '알 수 없는 오류'), "order_result": res}
            else:
                logger.debug(f"[{current_time}] 주문 취소 성공: 주문번호 {order_no}, 결과: {res}")
                return {"status": "success", "message": "주문 취소 성공", "order_result": res}
        except Exception as e:
            logger.error(f"[{current_time}] 주문 취소 중 예외 발생: 주문번호 {order_no}, 오류: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}







 



    # def _get_current_bid_ask_info(self, symbol: str) -> dict:
    #     """
    #     주식현재가 호가/예상체결 API에서 매도/매수 1호가를, 
    #     주식현재가 시세 API에서 호가 단위를 가져와 반환합니다.
    #     """
    #     ask_price_1 = 0
    #     bid_price_1 = 0
    #     tick_unit = 0

    #     # KisApiClient의 메서드를 직접 호출
    #     try:
    #         asking_price_data_df = self.api_client.get_inquire_asking_price_exp_ccn(stock_code=symbol)
            
    #         if not asking_price_data_df.empty:
    #             if 'askp1' in asking_price_data_df.columns and 'bidp1' in asking_price_data_df.columns:
    #                 ask_price_1 = int(asking_price_data_df['askp1'].iloc[0]) # 매도1호가
    #                 bid_price_1 = int(asking_price_data_df['bidp1'].iloc[0]) # 매수1호가
    #             else:
    #                 logger.warning(f"[{datetime.datetime.now().time()}] 호가/예상체결 API 응답에 'askp1' 또는 'bidp1' 필드가 없습니다. {symbol}")
    #         else:
    #             logger.warning(f"[{datetime.datetime.now().time()}] 호가/예상체결 API 응답 데이터가 비어있습니다. {symbol}")

    #     except Exception as e:
    #         logger.error(f"[{datetime.datetime.now().time()}] 호가/예상체결 정보 조회 중 오류 발생 ({symbol}): {e}", exc_info=True)
    #         # 오류 발생 시 기본값 0 유지

    #     # 주식현재가 시세 API (FHKST01010100)에서 호가 단위(aspr_unit) 가져오기
    #     try:
    #         stock_data_df = self.api_client.get_current_stock_price(stock_code=symbol)
            
    #         # DataFrame이 비어있지 않고, 'aspr_unit' 컬럼이 있는지 확인
    #         if not stock_data_df.empty and 'aspr_unit' in stock_data_df.columns:
    #             # 'aspr_unit' 컬럼의 첫 번째 요소를 명시적으로 가져와 정수로 변환
    #             tick_unit = int(stock_data_df['aspr_unit'].iloc[0]) 
    #         else:
    #             logger.warning(f"[{datetime.datetime.now().time()}] 주식현재가 시세 API에서 호가 단위(aspr_unit)를 찾을 수 없습니다. {symbol}")
    #             # 호가 단위를 못 찾았다면, 일반적인 규칙에 따라 기본값을 설정 (예: 100원 단위)
    #             # 이 부분은 종목의 가격대에 따라 달라질 수 있으니 주의
    #             if ask_price_1 > 50000: # 예시: 5만원 이상은 100원 단위
    #                 tick_unit = 100
    #             elif ask_price_1 > 10000: # 예시: 1만원 이상 5만원 이하는 50원 단위
    #                 tick_unit = 50
    #             elif ask_price_1 > 5000: # 예시: 5천원 이상 1만원 이하는 10원 단위
    #                 tick_unit = 10 
    #             else: # 그 외는 5원 또는 1원 단위
    #                 tick_unit = 5 # 또는 1
    #             logger.debug(f"[{datetime.datetime.now().time()}] {symbol} 호가 단위를 {tick_unit}원으로 추정합니다.")
            
    #         # 만약 ask_price_1이나 bid_price_1이 아직 0이라면, inquire_price에서 가져온 현재가로 채워넣기
    #         # (호가/예상체결 API 호출이 실패했을 경우의 대비)
    #         if ask_price_1 == 0 and not stock_data_df.empty and 'stck_prpr' in stock_data_df.columns:
    #             ask_price_1 = int(stock_data_df['stck_prpr'].iloc[0])
    #         if bid_price_1 == 0 and not stock_data_df.empty and 'stck_prpr' in stock_data_df.columns:
    #             bid_price_1 = int(stock_data_df['stck_prpr'].iloc[0])

    #     except Exception as e:
    #         logger.error(f"[{datetime.datetime.now().time()}] 주식현재가 시세 정보 조회 중 오류 발생 ({symbol}): {e}", exc_info=True)
    #         # 오류 발생 시 기본값 유지 (호가단위 0 또는 추정값)

    #     # 최종 반환
    #     if ask_price_1 == 0 or bid_price_1 == 0:
    #         logger.warning(f"[{datetime.datetime.now().time()}] {symbol}의 유효한 호가 정보를 가져오지 못했습니다. 매매에 주의하세요.")
    #         # 이 경우 매매를 중단하거나, 이전 가격 사용 등 추가적인 오류 처리 로직 필요
            
    #     return {
    #         'ask_price_1': ask_price_1,
    #         'bid_price_1': bid_price_1,
    #         'tick_unit': tick_unit
    #     }
        
        


    # def amend_order(self, symbol: str, order_no: str, order_orgno: str, order_type: str, new_qty: int, new_price: int) -> dict:
    #     """
    #     특정 미체결 주문을 정정합니다.
    #     :param symbol: 종목 코드
    #     :param order_no: 원주문번호
    #     :param order_orgno: 주문이 접수된 영업점 코드 (API 응답에서 'ord_gno_brno' 필드)
    #     :param order_type: 'buy' 또는 'sell' (로그를 위해 사용)
    #     :param new_qty: 정정할 새로운 수량 (미체결 잔량 내에서)
    #     :param new_price: 정정할 새로운 가격
    #     :return: 정정 결과 딕셔너리
    #     """
    #     current_time = datetime.datetime.now().time()
    #     logger.debug(f"[{current_time}] {symbol} 주문번호 {order_no} ({order_type.upper()}) 정정 시도. 수량: {new_qty}주, 가격: {new_price}원")

    #     try:
    #         res = self.api_client.amend_or_cancel_order(
    #             krx_forwarding_order_org_no=order_orgno, 
    #             original_order_no=order_no, 
    #             order_division="00", # 지정가 (정정 시에도 원래 주문의 주문구분과 동일하게 설정)
    #             amend_cancel_division_code="01", # 01: 정정, 02: 취소
    #             order_quantity=str(new_qty), # 정정할 수량
    #             order_price=str(new_price), # 새로운 가격
    #             qty_all_order_yn="N" # 지정 수량 정정
    #         )

    #         if res.get('msg_cd') == "SYS_ERR":
    #             logger.error(f"[{current_time}] 주문 정정 실패 (API 오류): {symbol} 주문번호 {order_no}, 오류: {res.get('msg1', '알 수 없는 오류')}")
    #             return {"status": "failed", "message": res.get('msg1', '알 수 없는 오류'), "order_result": res}
    #         else:
    #             logger.debug(f"[{current_time}] 주문 정정 성공: {symbol} 주문번호 {order_no} -> {new_price}원, 결과: {res}")
    #             return {"status": "success", "message": "주문 정정 성공", "order_result": res}
    #     except Exception as e:
    #         logger.error(f"[{current_time}] 주문 정정 중 예외 발생: {symbol} 주문번호 {order_no}, 오류: {e}", exc_info=True)
    #         return {"status": "error", "message": str(e)}

