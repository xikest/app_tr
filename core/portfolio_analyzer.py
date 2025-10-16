import pandas as pd
import io
import plotly.graph_objects as go
import plotly.io as pio
from tools.gcp.cloud_storage import ParquetHandler
from infra import MarketDataFeeder, ApiClientBase
import logging

logger = logging.getLogger(__name__)

class PortfolioAnalyzer:
    def __init__(self, 
                 api_client:ApiClientBase,
                 storage_handler:ParquetHandler):     
        try:
            trading_currency=api_client.get_trading_currency()
            acc_idx = api_client.get_acc_idx()
            holding_filename = f"holdings.parquet"
            pnl_filename = f"pnl_reports.paraquet"
            
            holdings = storage_handler.read_parquet_from_gcs(holding_filename).copy()
            holdings["date"] = pd.to_datetime(holdings["date"])
            self.latest_date = sorted(holdings["date"].unique())[-1]
            self.holdings = holdings[(holdings['account'] == acc_idx) & (holdings['currency'] == trading_currency)]

            pnls = storage_handler.read_parquet_from_gcs(pnl_filename).copy()
            self.pnls = pnls[(pnls['account'] == acc_idx) & (pnls['currency'] == trading_currency)]
     
            self.title = f"{acc_idx}_{trading_currency}"
            
            symbols = self.get_symbols_from_holding()
            self.prices_of_holding = self.get_prices_of_holdings(symbols=symbols, trading_currency=trading_currency)
            
            
            
        except Exception as e:
            logger.debug(f"초기화 실패 {e}")
          
    def get_symbols_from_holding(self):
        holding_in_acc = self.holdings
        return  holding_in_acc[['symbol', '종목명']].set_index('symbol')['종목명'].to_dict()

    def get_prices_of_holdings(self, symbols, trading_currency):
        return MarketDataFeeder(symbols=symbols, trading_currency=trading_currency).get_price_data(period_days=365)        

    def get_port_rc_index(self) -> float:
        """
        RC 벡터를 1개의 지표(EBS)로 요약해 반환 (0~1, 높을수록 균형 좋음)
        EBS = (N_eff - 1) / (N - 1),  N_eff = 1 / sum(RC_i^2)
        """
        import numpy as np
        import pandas as pd

        P = self.prices_of_holding.copy()
        R = np.log(P).diff().dropna()
        if R.empty:
            return np.nan

        Sigma = (R.cov() * 252).reindex(index=P.columns, columns=P.columns)

        df = self.holdings.copy()
        df["date"] = pd.to_datetime(df["date"])
        latest_date = df["date"].max()
        vals = (df.loc[df["date"] == latest_date]
                .groupby("symbol")["평가금액"].sum()
                .reindex(P.columns).fillna(0.0))
        total = float(vals.sum())
        if total <= 0:
            return np.nan

        w = (vals / total).values
        S = Sigma.values
        port_var = float(w @ S @ w)
        if port_var <= 0 or not np.isfinite(port_var):
            return np.nan

        rc = w * (S @ w)          # 절대 기여
        rc_pct = rc / port_var    # 비율(합=1)

        hhi = float((rc_pct**2).sum())
        if hhi <= 0 or not np.isfinite(hhi):
            return np.nan

        n_eff = 1.0 / hhi
        n = rc_pct.size
        ebs = (n_eff - 1.0) / (n - 1.0) if n > 1 else np.nan
        return round(float(ebs), 2)

    def plot_portfolio_history(self, byte:bool=True):
        df = self.pnls
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        
        fig = go.Figure()

        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=df["누적수익률"] * 100,  # % 변환
                mode='lines+markers',
                name="Estimated Return (%)",
                line=dict(color='green'),
                marker=dict(symbol='x', size=8)
            )
        )

        fig.update_layout(
            title={
                'text': f"Estimated Return Over Time {self.title}",
                'x': 0.5,
                'xanchor': 'center'
            },
            xaxis=dict(
                title="Date",
                type="category",  # 문자열 범주형 축으로 처리
                tickmode='linear',
                tickangle=0
            ),
            yaxis=dict(
                title="Return (%)",
                tickformat=".1f"
            ),
            hovermode="x unified",
            template="plotly_white",
            legend=dict(
                x=0.01,
                y=0.99,
                traceorder="normal",
                bgcolor="rgba(255, 255, 255, 0.5)",
                bordercolor="Black",
                borderwidth=1
            )
        )

        if byte:
            buf = io.BytesIO()
            pio.write_image(fig, buf, format='png', engine="kaleido")
            buf.seek(0)
            return buf.getvalue()
        else:
            return fig

    def plot_portfolio_holding(self, byte: bool = True):
        df = self.holdings
        if df.empty or "date" not in df.columns:
            raise ValueError("포트폴리오 홀딩 데이터가 없거나 잘못된 형식입니다.")
        df["date"] = pd.to_datetime(df["date"])
        latest_date = sorted(df["date"].unique())[-1]
        df_latest = df.loc[(df["date"] == latest_date) & (df["평가금액"] > 0)].copy()

        if df_latest.empty:
            raise ValueError("평가금액이 있는 종목이 없습니다.")

        pie_labels = df_latest["종목명"].fillna(df_latest["symbol"])
        sizes = df_latest["평가금액"].astype(float)
       

        # ── Diversification Ratio (DR) ───────────────────────────────────
        # 비중 + 변동성 + 상관 반영한 포트폴리오 분산효과 지표
        rc = self.get_port_rc_index()


        # ── 파이(도넛) 차트 ───────────────────────────────────
        fig = go.Figure(data=[
            go.Pie(
                labels=pie_labels,
                values=sizes,
                hole=0.4,  # 도넛 형태
                hoverinfo='skip',  # 커스텀 hovertemplate 사용
                textinfo='percent',
                hovertemplate="<b>%{label}</b><br>"
                            "평가금액: %{value:,.0f}<br>"
                            "비중: %{percent}<extra></extra>",
                marker_colors=pio.templates['plotly'].layout.colorway
            )
        ])

        fig.update_layout(
            title={
                'text': f"holdings|{self.title}|{latest_date.strftime('%y-%m-%d')}",
                'x': 0.5,               # ← 가로 중앙
                'xanchor': 'center',    # ← 기준점을 가운데로
                'yanchor': 'top'        # ← 제목을 위쪽에 정렬
            },
            annotations=[
                dict(
                    text=f"<b>RC</b><br>{rc:.2f}",  # ← 소수점 2자리로 표시
                    x=0.5,
                    y=0.5,
                    showarrow=False,
                    font=dict(size=14)
                )
            ],
            margin=dict(l=20, r=20, t=60, b=20)
        )

        if byte:
            buf = io.BytesIO()
            pio.write_image(fig, buf, format='png', engine="kaleido")
            buf.seek(0)
            return buf.getvalue()
        else:
            return fig

