
import pandas as pd
from ..api_base import ApiClientBase
from .kis_config import KisConfig as Config
import logging

logger = logging.getLogger(__name__)

MARKET_MAP = {
    "USD": "NAS",  # 미국
    "HKD": "SEHK",  # 홍콩
    "JPY": "TKSE"   # 일본
}

class KisApiClient(ApiClientBase):
    """
    한국투자증권(KIS) REST API 호출을 담당하는 클라이언트입니다.
    """
    def __init__(self, config: Config, access_token: str):
        super().__init__(config, access_token)
        logger.info("KisApiClient 초기화 완료.")

    def _get_api_specific_headers(self, tr_id: str) -> dict:
        """KIS API에 필요한 추가 헤더를 반환합니다."""
        headers = {
            "custtype": "P",
            "appkey": self._config._app_key,   
            "appsecret": self._config._app_secret, 
            "tr_id": tr_id
        }
        logger.debug(f"API Specific Headers for {tr_id}: {headers}") 
        return headers


    def get_account_balance(self, product_code: str = "01" ) -> pd.DataFrame:
        market_map = {
            "USD": "NYSE",  # 미국
            "HKD": "SEHK",  # 홍콩
            "JPY": "TKSE"   # 일본
        }   
        logger.debug(f"KIS 계좌 잔고 조회 요청")
        account_number = self._config.get_account_number()
        if self._trading_currency == 'krw':
            tr_id = self._config.get_tr_id(f'inquire_balance_cash_{self._trading_currency}')
            endpoint = "/uapi/domestic-stock/v1/trading/intgr-margin"
            query_params = { 
                "CANO": account_number, 
                "ACNT_PRDT_CD": product_code, 
                "CMA_EVLU_AMT_ICLD_YN": "N",       
                "WCRC_FRCR_DVSN_CD": "02",             
                "FWEX_CTRT_FRCR_DVSN_CD": "02",    
                }    
            res = self._send_request('GET', endpoint, tr_id, data=query_params)
            output = res.get("output", {})
            available_cash = int(float(output.get("stck_cash_ord_psbl_amt", 0)))

            tr_id = self._config.get_tr_id(f'inquire_balance_{self._trading_currency}')
            endpoint = "/uapi/domestic-stock/v1/trading/inquire-balance"
            query_params = { 
                "CANO": account_number, 
                "ACNT_PRDT_CD": product_code, 
                "INQR_DVSN": "01",       # 조회구분 (01: 대출일별, 02: 종목별) - KIS 문서 확인
                "PDNO": "",              # 종목번호 
                "AFHR_FLPR_YN": "N",     # 시간외단일가, 거래소여부 (N: 기본값)
                "OFL_YN": "",            # 오프라인여부 (공란(Default)이므로 빈 문자열)
                "UNPR_DVSN": "01",       # 단가구분 (01: 기본값)
                "FUND_STTL_ICLD_YN": "N",# 펀드결제분포함여부 (N: 포함하지 않음)
                "FNCG_AMT_AUTO_RDPT_YN": "N",# 융자금액자동상환여부 (N: 기본값)
                "PRCS_DVSN": "00",       # 처리구분 (00: 전일매매포함)
                "CTX_AREA_FK100": "",    # 연속조회검색조건100 (최초 조회 시 공란)
                "CTX_AREA_NK100": "" }    # 연속조회키100 (최초 조회 시 공란)
            res = self._send_request('GET', endpoint, tr_id, data=query_params)
            df = pd.DataFrame(res.get('output1')).apply(lambda x: pd.to_numeric(x, errors='coerce'))
            if df.empty:
                principal_invested = 0
                equity_value = 0   
            else:
                principal_invested = df['pchs_avg_pric'].mul(df['hldg_qty']).sum()
                equity_value = df['prpr'].mul(df['hldg_qty']).sum()
        else:
            loc_map = {
                "USD": "미국",  # 미국
                "HKD": "홍콩",  # 홍콩
                "JPY": "일본"   # 일본
            }   

            tr_id = self._config.get_tr_id('inquire_balance_overseas_cash')
            endpoint = "/uapi/overseas-stock/v1/trading/foreign-margin"
            query_params = { # GET 요청이므로 data 대신 query_params 사용
                "CANO": account_number, 
                "ACNT_PRDT_CD": "01", }
            res = self._send_request('GET', endpoint, tr_id, data=query_params)
            data = pd.DataFrame(res.get("output", {}))
            if 'crcy_cd' in data.columns:
                data['crcy_cd'] = data['crcy_cd'].str.upper()
            trading_currency = self._trading_currency.upper()
            available_cash = data.loc[((data['crcy_cd'] == trading_currency) & (data['natn_name'] == loc_map.get(trading_currency))), 'frcr_gnrl_ord_psbl_amt']
            
            tr_id = self._config.get_tr_id('inquire_balance_overseas_equity')
            endpoint = "/uapi/overseas-stock/v1/trading/inquire-balance"
            query_params = { # GET 요청이므로 data 대신 query_params 사용
                "CANO": account_number, 
                "ACNT_PRDT_CD": product_code, 
                "OVRS_EXCG_CD": f"{market_map.get(self._trading_currency.upper())}", #해외거래소코드, NASD : 나스닥 SEHK : 홍콩 TKSE : 도쿄
                "TR_CRCY_CD": f"{self._trading_currency.upper()}", #거래통화코드, USD : 미국달러 HKD : 홍콩달러 CNY : 중국위안화 JPY : 일본엔화 VND : 베트남동
                "CTX_AREA_FK200": "",    # 연속조회검색조건100 (최초 조회 시 공란)
                "CTX_AREA_NK200": ""  }   # 연속조회키100 (최초 조회 시 공란)

            res = self._send_request('GET', endpoint, tr_id, data=query_params)

            df = pd.DataFrame(res.get("output1", {})).apply(lambda x: pd.to_numeric(x, errors='coerce'))
            if df.empty:
                principal_invested = 0
                equity_value = 0   
            else:
                principal_invested = df['pchs_avg_pric'].mul(df['ovrs_cblc_qty']).sum()
                equity_value = df['now_pric2'].mul(df['ovrs_cblc_qty']).sum()
        return pd.DataFrame({'principal_invested': float(principal_invested),'available_cash': float(available_cash), 'equity_value': float(equity_value)}, index=[0])

    def get_account_holding(self, product_code: str = "01" ) -> pd.DataFrame:
        market_map = {
            "USD": "NYSE",  # 미국
            "HKD": "SEHK",  # 홍콩
            "JPY": "TKSE"   # 일본
        }   
        account_number:Config = self._config.get_account_number()
        if self._trading_currency == 'krw':
            tr_id = self._config.get_tr_id(f'inquire_balance_{self._trading_currency}')
            endpoint = "/uapi/domestic-stock/v1/trading/inquire-balance"
            query_params = { # GET 요청이므로 data 대신 query_params 사용
                "CANO": account_number, 
                "ACNT_PRDT_CD": product_code, 
                "INQR_DVSN": "01",       # 조회구분 (01: 대출일별, 02: 종목별) - KIS 문서 확인
                "PDNO": "",              # 종목번호 
                "AFHR_FLPR_YN": "N",     # 시간외단일가, 거래소여부 (N: 기본값)
                "OFL_YN": "",            # 오프라인여부 (공란(Default)이므로 빈 문자열)
                "UNPR_DVSN": "01",       # 단가구분 (01: 기본값)
                "FUND_STTL_ICLD_YN": "N",# 펀드결제분포함여부 (N: 포함하지 않음)
                "FNCG_AMT_AUTO_RDPT_YN": "N",# 융자금액자동상환여부 (N: 기본값)
                "PRCS_DVSN": "00",       # 처리구분 (00: 전일매매포함)
                "CTX_AREA_FK100": "",    # 연속조회검색조건100 (최초 조회 시 공란)
                "CTX_AREA_NK100": ""  }   # 연속조회키100 (최초 조회 시 공란)
            res = self._send_request('GET', endpoint, tr_id, data=query_params)
            output = res.get("output1", [])
            if not output:
                logger.warning("조회된 잔고 데이터가 없습니다.")
                return pd.DataFrame(columns=[
                    'symbol', '종목명', 'quantity', '평균매입가',
                    '현재가', '평가금액'])
                
            column_mapping = {
                'pdno': 'symbol',
                'prdt_name': '종목명',
                'hldg_qty': 'quantity',
                'pchs_avg_pric': '평균매입가',
                'prpr': '현재가',
                'evlu_amt': '평가금액', }
            # numeric_cols = ['quantity', '평균매입가', '현재가', '평가금액' ]
            # data = (
            #     pd.DataFrame(output)
            #     .rename(columns=column_mapping)
            #     .apply(lambda x: pd.to_numeric(x, errors='coerce') if x.name in numeric_cols else x)
            #     .fillna(0))
            # final_columns = ['symbol', '종목명', 'quantity', '평균매입가','현재가', '평가금액']
            # return data[final_columns]     
        else:    
            tr_id = self._config.get_tr_id('inquire_balance_overseas_equity')
            endpoint = "/uapi/overseas-stock/v1/trading/inquire-balance"
            query_params = { # GET 요청이므로 data 대신 query_params 사용
                "CANO": account_number, 
                "ACNT_PRDT_CD": product_code, 
                "OVRS_EXCG_CD": f"{market_map.get(self._trading_currency.upper())}", #해외거래소코드, NASD : 나스닥 SEHK : 홍콩 TKSE : 도쿄
                "TR_CRCY_CD": f"{self._trading_currency.upper()}", #거래통화코드, USD : 미국달러 HKD : 홍콩달러 CNY : 중국위안화 JPY : 일본엔화 VND : 베트남동
                "CTX_AREA_FK200": "",    # 연속조회검색조건100 (최초 조회 시 공란)
                "CTX_AREA_NK200": ""  }   # 연속조회키100 (최초 조회 시 공란)
            res = self._send_request('GET', endpoint, tr_id, data=query_params)
            output = res.get("output1", [])
            if not output:
                logger.warning("조회된 잔고 데이터가 없습니다.")
                return pd.DataFrame(columns=[
                    'symbol', '종목명', 'quantity', '평균매입가', '현재가', '평가금액'])
            column_mapping = {
                'ovrs_pdno': 'symbol',
                'ovrs_item_name': '종목명',
                'ovrs_cblc_qty': 'quantity',
                'pchs_avg_pric': '평균매입가',
                'now_pric2': '현재가',
                'ovrs_stck_evlu_amt': '평가금액'}
            
        numeric_cols = ['quantity', '평균매입가', '현재가','평가금액']
        # data[numeric_cols] = data[numeric_cols].apply(pd.to_numeric, errors='coerce').fillna(0.0)
        # data['symbol'] = data['symbol'].str.upper()            data = (
        data = (
            pd.DataFrame(output)
            .rename(columns=column_mapping)
            .apply(lambda x: pd.to_numeric(x, errors='coerce') if x.name in numeric_cols else x)
            .fillna(0))
        final_columns = ['symbol', '종목명', 'quantity', '평균매입가','현재가', '평가금액']
        return data[final_columns]
    
    def get_pnl(self) -> dict:
        account_balance = self.get_account_balance()
        return_ratio = (1-account_balance['principal_invested'].div(account_balance['equity_value']))
        return return_ratio

    def place_cash_order(
        self,
        stock_code: str,          # 종목코드 (PDNO)
        order_type: str,          # "buy" 또는 "sell"
        order_style: str,      # 중간가, 지정가, 시장가
        order_quantity: str,      # 주문수량 (ORD_QTY) - String 타입
        order_price: str,         # 주문단가 (ORD_UNPR) - String 타입, 시장가는 "0"
    ) -> dict:
        market_map = {
            "USD": "NYSE",  # 미국
            "HKD": "SEHK",  # 홍콩
            "JPY": "TKSE"   # 일본
        }   
        account_number = self._config.get_account_number() # Config에서 계좌번호 가져오기
        product_code = self._config.get_account_product_code() # Config에서 상품코드 가져오기

        
        if self._trading_currency == 'krw':
            sell_type: str = "01@일반매도", # 매도유형 (SLL_TYPE) - 매도 주문 시 사용, 기본값 "01@일반매도"
            
            order_style_dict = {
                "중간가": "21",
                "지정가": "00",
                "시장가": "01"
            }
            order_division = order_style_dict.get(order_style)
            if not order_division:
                logger.error(f"유효하지 않은 주문 스타일: {order_style}")
                return {"error": "Invalid order style"}
            

            endpoint = "/uapi/domestic-stock/v1/trading/order-cash"
            
            if order_type == "sell":
                api_id = self._config.get_tr_id(f'order_cash_sell_{self._trading_currency}')
            elif order_type == "buy":
                api_id = self._config.get_tr_id(f'order_cash_buy_{self._trading_currency}')
            else:
                logger.error(f"유효하지 않은 주문 타입: {order_type}. '매수' 또는 '매도'를 사용해주세요.")
                return {} 

            logger.info(f"주식 현금 {order_type} 주문을 요청합니다. (TR ID: {api_id})")


            request_body = {
                "CANO": account_number,
                "ACNT_PRDT_CD": product_code,
                "PDNO": stock_code,
                "ORD_DVSN": order_division,
                "ORD_QTY": order_quantity,
                "ORD_UNPR": order_price,
                "CNDT_PRIC": "", # 조건가격 (CNDT_PRIC) - N, 스탑지정가 등
                "EXCG_ID_DVSN_CD": "KRX"            }
        else:

            endpoint = "/uapi/overseas-stock/v1/trading/order"
            
            if order_type == "sell":
                api_id = self._config.get_tr_id(f'order_cash_sell_{self._trading_currency}')
            elif order_type == "buy":
                api_id = self._config.get_tr_id(f'order_cash_buy_{self._trading_currency}')
            else:
                logger.error(f"유효하지 않은 주문 타입: {order_type}. '매수' 또는 '매도'를 사용해주세요.")
                return {} 

            logger.info(f"주식 현금 {order_type} 주문을 요청합니다. (TR ID: {api_id})")


            request_body = {
                "CANO": account_number,
                "ACNT_PRDT_CD": product_code,
                "OVRS_EXCG_CD": f"{market_map.get(self._trading_currency.upper())}", #해외거래소코드, NASD : 나스닥 SEHK : 홍콩 TKSE : 도쿄
                "PDNO": stock_code,
                "ORD_QTY": order_quantity,
                "OVRS_ORD_UNPR": order_price,
                "CTAC_TLNO":"" ,
                "MGCO_APTM_ODNO": "",
                "ORD_SVR_DVSN_CD": "0", # 주문서비스구분코드, 01: 일반
                "ORD_DVSN":"32",
                "START_TIME": "",
                "END_TIME": "",
                "ALGO_ORD_TMD_DVSN_CD": ""}
        if order_type == "sell":
            request_body["SLL_TYPE"] = sell_type
            
        final_request_body = {k: v for k, v in request_body.items() if v != ""}

        res = self._send_request('POST', endpoint, api_id, data=final_request_body)
        result = res.get('output', {}) 
    
        return {"order_no" : result.get('ODNO', None),
                "return_msg" : res.get('msg1', None)}
 
    def get_current_stock_price(self, symbol: str) -> int:
        market_map = { "USD": "NAS",  # 미국
                      "HKD": "HKS",  # 홍콩
                      "JPY": "TSE"}    # 일본
        if self._trading_currency == 'krw':
            res = self.get_inquire_asking_price_exp_ccn(symbol=symbol)
            try:
                buy_fpr_bid = abs(float(res.get('bidp1', {})))
                sell_fpr_ask = abs(float(res.get('askp1', {})))
            except ValueError as e:
                logger.error(f"[{self._now_kst().time()}] 호가/예상체결 정보 숫자 변환 중 오류 발생 ({symbol}): {e}")
            return (buy_fpr_bid + sell_fpr_ask)/2
        else:
            endpoint = "/uapi/overseas-price/v1/quotations/price-detail"
            api_id = self._config.get_tr_id('inquire_asking_price_overseas') # Config에서 TR ID 가져오기
            logger.info(f"주식 현재가 호가/예상체결 시세 조회를 요청합니다. (TR ID: {api_id})")
            query_params = {
                "AUTH": "",
                "EXCD": f"{market_map.get(self._trading_currency.upper())}",
                "SYMB": symbol
                }
            res = self._send_request('GET', endpoint, api_id, data=query_params)
            return pd.DataFrame([res.get('output', {})])['last'] #현재가

    def get_inquire_asking_price_exp_ccn(self, symbol: str ) -> pd.DataFrame:
        if self._trading_currency == 'krw':        
            endpoint = "/uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn"
            api_id = self._config.get_tr_id('inquire_asking_price_exp_ccn') # Config에서 TR ID 가져오기
            logger.info(f"주식 현재가 호가/예상체결 시세 조회를 요청합니다. (TR ID: {api_id})")
            query_params = {
                "FID_COND_MRKT_DIV_CODE": "J",
                "FID_INPUT_ISCD": symbol}
            res = self._send_request('GET', endpoint, api_id, data=query_params)
            return pd.DataFrame([res.get('output1', {})])
        else:
            logger.error("해외 주식의 경우, get_inquire_asking_price_exp_ccn 메서드는 지원되지 않습니다. get_current_stock_price 메서드를 사용하세요.")
            return pd.DataFrame()
            
    def get_amend_cancel_possible_orders(self) -> pd.DataFrame: 
        try:
            account_number = self._config.get_account_number() # Config에서 계좌번호 가져오기
            product_code = self._config.get_account_product_code() # Config에서 상품코드 가져오기
            api_id = self._config.get_tr_id('inquire_psbl_rvsecncl') # Config에서 TR ID 가져오기

            if self._trading_currency == 'krw':
                endpoint = "/uapi/domestic-stock/v1/trading/inquire-psbl-rvsecncl"
                logger.info(f"주식 정정/취소 가능 주문 조회를 요청합니다. (TR ID: {api_id})")
                query_params = {
                    "CANO": account_number, 
                    "ACNT_PRDT_CD": product_code,
                    "CTX_AREA_FK100": "",
                    "CTX_AREA_NK100": "",
                    "INQR_DVSN_1": "0", # 조회구분1 (INQR_DVSN_1) - "0": 주문, "1": 종목
                    "INQR_DVSN_2": "0" # 조회구분2 (INQR_DVSN_2) - "0": 전체, "1": 매도, "2": 매수
                }
                
                res = self._send_request('GET', endpoint, api_id, data=query_params)
                output = res.get('output', [])
                output = pd.DataFrame(output)
                if output.empty:
                    output = pd.DataFrame(columns=["orgn_odno","ord_qty","odno","stk_cd"])
                rename_map = {
                    "orig_ord_no": "orgn_odno",
                    "ord_qty": "ord_qty",
                    "ord_no": "odno",
                    "stk_cd": "pdno" #종목 코드
                }
                output = output.rename(columns=rename_map)
                open_orders = output.reindex(columns=["orgn_odno","ord_qty","odno","stk_cd"]).fillna("")
            else:
                endpoint = "/uapi/overseas-stock/v1/trading/inquire-nccs"
                logger.info(f"주식 정정/취소 가능 주문 조회를 요청합니다. (TR ID: {api_id})")
                query_params = {
                    "CANO": account_number, 
                    "ACNT_PRDT_CD": product_code,
                    "OVRS_EXCG_CD":f"{MARKET_MAP.get(self._trading_currency.upper())}", #해외거래소코드, NASD : 나스닥 SEHK : 홍콩 TKSE : 도쿄
                    "SORT_SQN":"DS",
                    "CTX_AREA_FK200": "",
                    "CTX_AREA_NK200": "",
                }
                
                res = self._send_request('GET', endpoint, api_id, data=query_params)
                output = res.get('output', [])
                output = pd.DataFrame(output)
                if output.empty:
                    output = pd.DataFrame(columns=["orgn_odno","ord_qty","odno","stk_cd"])
                rename_map = {
                    "orig_ord_no": "orgn_odno",
                    "ord_qty": "nccs_qty",
                    "ord_no": "odno",
                    "stk_cd": "pdno" #종목 코드
                }
                output = output.rename(columns=rename_map)
                open_orders = output.reindex(columns=["orgn_odno","ord_qty","odno","stk_cd"]).fillna("")
            return open_orders
        except ValueError as e:
            logger.error(f"정정/취소 가능 주문 조회 오류: {e}")
            return pd.DataFrame() 
       
    def cancel_order(
        self,
        original_order_no: str, # 원주문번호 (ORGN_ODNO)
        order_quantity: str,      # 주문수량 (ORD_QTY)
        stock_code:str,
        order_org_no_for_kis: str # 한국거래소전송주문조직번호 (KRX_FWDG_ORD_ORGNO)
    ) -> dict:
        market_map = {
            "USD": "NASD",  # 미국
            "HKD": "SEHK",  # 홍콩
            "JPY": "TKSE"   # 일본
        }   
        account_number = self._config.get_account_number() # Config에서 계좌번호 가져오기
        product_code = self._config.get_account_product_code() # Config에서 상품코드 가져오기
        if self._trading_currency == 'krw':  
            endpoint = "/uapi/domestic-stock/v1/trading/order-rvsecncl"
            
            api_id = self._config.get_tr_id(f'order_cancel_{self._trading_currency}') # Config에서 TR ID 가져오기
            logger.info(f"주식 취소주문 을 요청합니다. (TR ID: {api_id})")

            request_body = {
                "CANO": account_number,
                "ACNT_PRDT_CD": product_code,
                "KRX_FWDG_ORD_ORGNO": order_org_no_for_kis,
                "ORGN_ODNO": original_order_no,
                "ORD_DVSN": "00", # 지정가 (취소 시 일반적으로 "00"을 사용하거나 주문 시 사용했던 주문 구분을 따름)
                "RVSE_CNCL_DVSN_CD": "02",
                "ORD_QTY": order_quantity,
                "ORD_UNPR": "0", # 취소 시 가격은 의미 없음
                "QTY_ALL_ORD_YN": "N", # 지정 수량 취소
                "CNDT_PRIC": "",
                "EXCG_ID_DVSN_CD": "KRX"
            }
                    
            final_request_body = {k: v for k, v in request_body.items() if v != ""}

            res = self._send_request('POST', endpoint, api_id, data=final_request_body)
            return res.get('output', {}) 
        else:
            endpoint = "/uapi/overseas-stock/v1/trading/order-rvsecncl"
            
            api_id = self._config.get_tr_id(f'order_cancel_{self._trading_currency}') # Config에서 TR ID 가져오기
            logger.info(f"주식 취소주문 을 요청합니다. (TR ID: {api_id})")

            request_body = {
                "CANO": account_number,
                "ACNT_PRDT_CD": product_code,
                "OVRS_EXCG_CD": f"{market_map.get(self._trading_currency.upper())}",
                "PDNO": stock_code,
                "ORGN_ODNO": original_order_no,
                "RVSE_CNCL_DVSN_CD": "02",
                "ORD_QTY": order_quantity,
                "OVRS_ORD_UNPR": "0", # 취소 시 가격은 의미 없음
                "MGCO_APTM_ODNO": "",
                "ORD_SVR_DVSN_CD": "0",
            }
                    
            final_request_body = {k: v for k, v in request_body.items() if v != ""}

            res = self._send_request('POST', endpoint, api_id, data=final_request_body)
            return res.get('output', {}) 


