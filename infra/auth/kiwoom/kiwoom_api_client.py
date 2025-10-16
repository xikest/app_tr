import pandas as pd
from ..api_base import ApiClientBase
from .kiwoom_config import KiwoomConfig as Config
import logging

logger = logging.getLogger(__name__)

class KiwoomApiClient(ApiClientBase):
    """
    키움(KIWOOM) REST API 호출을 담당하는 클라이언트입니다.
    """
    def __init__(self, config: Config, access_token: str, trading_currency:str='krw'):
        super().__init__(config, access_token, trading_currency)
        logger.info("KiwoomApiClient 초기화 완료.")
        

    def _get_api_specific_headers(self, tr_id: str) -> dict:
        """KIWOOM API에 필요한 추가 헤더를 반환합니다."""
        headers = {
            "authorization": f"Bearer {self.access_token}",
            "cont-yn": "N",
            "next-key":  "",
            "api-id": tr_id
        }
        logging.debug(f"API Specific Headers for {tr_id}: {headers}") # 추가 로그
        return headers
    
    def get_account_balance(self) -> pd.DataFrame:
        # account_number = self._config.get_account_number()
        logging.debug(f"KIWOOM 계좌 잔고 조회 요청")
        if self._trading_currency == 'krw':
            endpoint = "/api/dostk/acnt"
            
            tr_id = self._config.get_tr_id('inquire_balance_equity') 
            data = {
                "qry_tp": '2',  #1:합산, 2:개별
                "dmst_stex_tp": "KRX" #KRX:한국거래소,NXT:넥스트트레이드
            }
            res = self._send_request('POST', endpoint, tr_id=tr_id, data=data)
            df = pd.DataFrame(res.get('acnt_evlt_remn_indv_tot')).apply(lambda x: pd.to_numeric(x, errors='coerce'))
            principal_invested = df['pur_pric'].mul(df['rmnd_qty']).sum()
            equity_value = df['cur_prc'].mul(df['rmnd_qty']).sum()
            
            
            tr_id = self._config.get_tr_id('inquire_balance_cash') 
            data = {
                "qry_tp": '2',  #3:추정조회, 2:일반조회
            }
            res = self._send_request('POST', endpoint, tr_id=tr_id, data=data)
            available_cash = int(float(res.get("ord_alow_amt", 0))) #주문가능금액
            

        return pd.DataFrame({'principal_invested': float(principal_invested),'available_cash': float(available_cash), 'equity_value': float(equity_value)}, index=[0])



    def get_account_holding(self, product_code: str = "01") -> pd.DataFrame:
        tr_id = self._config.get_tr_id('inquire_balance_equity')
        logging.debug(f"KIWOOM 계좌 잔고 조회 요청. TR ID: {tr_id}")
        endpoint = "/api/dostk/acnt"
        req_data = {
            "qry_tp": '2',  # 1:합산, 2:개별
            "dmst_stex_tp": "KRX"  # KRX:한국거래소,NXT:넥스트트레이드
        }
        res = self._send_request('POST', endpoint, tr_id=tr_id, data=req_data)
        
        # 1. API 응답에서 보유 종목 리스트를 가져옵니다.
        holdings_list = res.get("acnt_evlt_remn_indv_tot", [])

        # 2. 보유 종목이 없는 경우, 정의된 컬럼을 가진 빈 DataFrame을 반환합니다. (핵심 수정 사항)
        final_columns = ['symbol', '종목명', 'quantity', 'average_price', 'current_price', '평가금액', 'holding_value', '평가 손익률(%)']
        if not holdings_list:
            logger.info("보유 주식이 없습니다. 빈 DataFrame을 반환합니다.")
            return pd.DataFrame(columns=final_columns)

        # 3. 보유 종목이 있는 경우, 기존 로직을 수행합니다.
        data = pd.DataFrame(holdings_list)
        data = data.rename(columns={
            'stk_cd': 'symbol',
            'stk_nm': '종목명',
            'rmnd_qty': 'quantity',
            'pur_pric': '평균매입가',
            'cur_prc': '현재가',
            'evlt_amt': '평가금액'
        })

        numeric_cols = ['quantity', '평균매입가', '현재가', '평가금액']
        data[numeric_cols] = data[numeric_cols].apply(pd.to_numeric, errors='coerce').fillna(0.0)
        data['symbol'] = data['symbol'].str.upper().str.lstrip('A')
        
        return data

  
    def get_pnl(self) -> dict:
        account_balance = self.get_account_balance()
        return_ratio = (1-account_balance['principal_invested'].div(account_balance['equity_value']))
        return return_ratio

    


        
    def place_cash_order(
        self,
        stock_code: str,          # 종목코드
        order_type: str,          # "buy" 또는 "sell"
        order_style: str,      # 중간가, 지정가, 시장가  
        order_quantity: str,      # 주문수량 (ORD_QTY) - String 타입
        order_price: str,         # 주문단가 (ORD_UNPR) - String 타입, 시장가는 "0"
        conditional_price: str = "", # 조건가격 (CNDT_PRIC) - N, 스탑지정가 등
        exchange_id_division_code: str = "KRX" # KRX,NXT,SOR
    ) -> dict:
        """
        국내 주식 현금 매수 또는 매도 주문을 실행하는 API를 호출합니다.
        """
        order_style_dict = {
            "중간가": "29",
            "지정가": "0",
            "시장가": "3"
        }
        # 주문구분 - 0:보통 , 3:시장가 , 5:조건부지정가 , 81:장마감후시간외 , 61:장시작전시간외, 62:시간외단일가 , 6:최유리지정가 , 7:최우선지정가 , 10:보통(IOC) , 13:시장가(IOC) , 16:최유리(IOC) , 20:보통(FOK) , 23:시장가(FOK) , 26:최유리(FOK) , 28:스톱지정가,29:중간가,30:중간가(IOC),31:중간가(FOK)
        order_division = order_style_dict.get(order_style)
        
        endpoint = "/api/dostk/ordr"
        
        # TR ID 결정 (Config에서 동적으로 가져오기) (변경 없음)
        if order_type == "sell":
            tr_id = self._config.get_tr_id('order_cash_sell')
        elif order_type == "buy":
            tr_id = self._config.get_tr_id('order_cash_buy')
        else:
            logger.error(f"유효하지 않은 주문 타입: {order_type}. '매수' 또는 '매도'를 사용해주세요.")
            return {} # None 대신 빈 딕셔너리 반환

        logger.info(f"주식 현금 {order_type} 주문을 요청합니다. (TR ID: {tr_id})")
        
        request_body = {
            "dmst_stex_tp": exchange_id_division_code,
            "stk_cd": stock_code,
            "ord_qty": order_quantity,
            "ord_uv": order_price,
            "trde_tp": order_division,
            "cond_uv": conditional_price,

        }
        

        # 빈 문자열 값 제거
        final_request_body = {k: v for k, v in request_body.items() if v != ""}

        res = self._send_request('POST', endpoint, tr_id, data=final_request_body)
        # result = res.get('output', {}) # output이 없는 경우 빈 딕셔너리 반환
        return {"order_no" : res.get('ord_no', None),
                "return_msg" : res.get('return_msg')}


    def get_amend_cancel_possible_orders(
        self,
        inquiry_division_1: str="0", # 조회구분1 (INQR_DVSN_1) - "0": 전체, "1": 종목
        inquiry_division_2: str="0", # 조회구분2 (INQR_DVSN_2) - "0": 전체, "1": 매도, "2": 매수
        stk_cd: str = "", # 연속조회검색조건100 (CTX_AREA_FK100) - 최초 조회 시 공란
        stex_tp: str = "0"
    ) -> pd.DataFrame: 


        try:
            tr_id = self._config.get_tr_id('inquire_psbl_rvsecncl') # Config에서 TR ID 가져오기
        except ValueError as e:
            logger.error(f"정정/취소 가능 주문 조회 오류: {e}")
            return pd.DataFrame() # 오류 발생 시 빈 DataFrame 반환

        endpoint = "/api/dostk/acnt"

        logger.info(f"주식 정정/취소 가능 주문 조회를 요청합니다. (TR ID: {tr_id})")

        query_params = {
            "all_stk_tp": inquiry_division_1,
            "trde_tp": inquiry_division_2,
            "stk_cd": stk_cd,
            "stex_tp": stex_tp
        }
        
        output = self._send_request('POST', endpoint, tr_id, data=query_params)
        output = pd.DataFrame(output.get('oso'))
        open_orders = output[['orig_ord_no', 'ord_qty', 'ord_no' , 'stk_cd']].rename(columns={'orig_ord_no': 'orgn_odno', 'ord_qty': 'ord_qty', 'ord_no': 'odno', 'stk_cd': 'stk_cd'})
        return open_orders
        

    def get_current_stock_price(self, stock_code: str, ) -> int:
        res = self.get_inquire_asking_price_exp_ccn(stock_code=stock_code)
        try:
            buy_fpr_bid = abs(float(res.get('buy_fpr_bid', {})))
            sell_fpr_ask = abs(float(res.get('sel_fpr_bid', {})))
        except ValueError as e:
            logger.error(f"[{self._now_kst().time()}] 호가/예상체결 정보 숫자 변환 중 오류 발생 ({stock_code}): {e}")
        return (buy_fpr_bid + sell_fpr_ask)/2


    def get_inquire_asking_price_exp_ccn(self, stock_code: str) -> pd.DataFrame: 
        if self._trading_currency == 'krw':       
            endpoint = "/api/dostk/mrkcond"
            tr_id = self._config.get_tr_id('inquire_asking_price_exp_ccn') 

            logger.debug(f"주식 현재가 시세 조회를 요청합니다. (TR ID: {tr_id})")

            query_params = {
                "stk_cd": stock_code
            }
            
            res = self._send_request('POST', endpoint, tr_id, data=query_params)
            
            return pd.DataFrame(res, index=[0])
        else:
            raise ValueError("메서드 없음")

    def cancel_order(
        self,
        original_order_no: str, # 원주문번호 (ORGN_ODNO)
        order_quantity: str,      # 주문수량 (ORD_QTY)
        stock_code:str,
        order_org_no_for_kis: str=None, # 한국거래소전송주문조직번호 (KRX_FWDG_ORD_ORGNO)
    ) -> dict:



        endpoint = "/api/dostk/ordr"
        tr_id = self._config.get_tr_id('order_cancel')
        request_body = {
            "orig_ord_no": original_order_no,
            "stk_cd": stock_code,
            "cncl_qty": order_quantity,
            "dmst_stex_tp": "KRX"
            }  
            
        
        logger.info(f"주식 취소 주문을 요청합니다. (TR ID: {tr_id})")
        
        final_request_body = {k: v for k, v in request_body.items() if v != ""}

        res = self._send_request('POST', endpoint, tr_id, data=final_request_body)
        return res
