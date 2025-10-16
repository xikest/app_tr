import pandas as pd
import io
import plotly.graph_objects as go
import plotly.io as pio
   
   
def plot_shr_idx(byte: bool = True):
    df = pd.read_html("https://www.multpl.com/shiller-pe/table/by-month")[0]
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()

    end_date = df.index.max()
    start_date = end_date - pd.DateOffset(years=10)
    df1 = df.loc[start_date:end_date].copy()

    mean = round(float(df1.mean().mean()), 1)
    std  = round(float(df1.stack().std()), 1)
    last = round(float(df1.tail(1)['Value'].iloc[0]), 1)
    max = round(float(df.max().max()), 1)
    
    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=df1.index,
        y=df1['Value'],
        mode='lines',
        name='Shiller P/E Ratio',
        line=dict(width=2, color='black')
    ))

    fig.add_hline(y=mean + std, line=dict(color='red', width=1.5), name='+1σ')
    fig.add_hline(y=mean, line=dict(color='orange', width=1.5, dash='dot'), name='Mean')
    fig.add_hline(y=mean - std, line=dict(color='royalblue', width=1.5), name='-1σ')

    fig.update_layout(
        title=f"Shiller P/E Ratio — Now:{last}, Record High:{max}",
        xaxis_title="Date",
        yaxis_title="Value",
        template="plotly_white",
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5
        ),
        height=500,
    )

    if byte:
        buf = io.BytesIO()
        pio.write_image(fig, buf, format='png', engine="kaleido")
        buf.seek(0)
        return buf.getvalue()
    else:
        return fig