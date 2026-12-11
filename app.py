"""
Dashboard analítico del Crypto Lakehouse — Capa Gold.

Interfaz visual profesional para entrevistas y presentaciones:
- Tarjetas KPI con delta de color (verde/rojo).
- Gráficos Plotly oscuros e interactivos.
- Tabla de negocio con formato condicional según cambio 24h.
- Exportación a CSV.
- Filtro por activos y timestamp de última actualización.
"""

import os
import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.ai_analyst import DEFAULT_MODEL, generar_analisis_ia

st.set_page_config(
    page_title="Crypto Lakehouse | Gold Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

GOLD_PARQUET_PATH = os.path.join("data", "gold", "gold_market_snapshot.parquet").replace("\\", "/")
GOLD_HISTORY_PATH = os.path.join("data", "gold", "gold_price_history.parquet").replace("\\", "/")

COIN_COLORS = {
    "BTC": "#f7931a",
    "ETH": "#627eea",
    "SOL": "#14f195",
    "ADA": "#0033ad",
    "DOT": "#e6007a",
}

PLOTLY_TEMPLATE = "plotly_dark"

# ---------------------------------------------------------------------------
# CSS profesional
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .main > div { padding-top: 1.5rem; }
    .block-container { max-width: 1200px; padding-top: 1rem; padding-bottom: 2rem; }
    h1, h2, h3 { color: #38bdf8 !important; font-weight: 700; letter-spacing: -0.5px; }
    .kpi-card {
        background: #1e293b;
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 1.25rem 1rem;
        text-align: center;
        box-shadow: 0 4px 6px -1px rgba(0,0,0,0.3);
        transition: transform 0.2s, border-color 0.2s;
    }
    .kpi-card:hover { border-color: #38bdf8; transform: translateY(-2px); }
    .kpi-label {
        font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em;
        color: #f8fafc; margin-bottom: 0.5rem; display: block;
        font-weight: 700;
    }
    .kpi-value { font-size: 1.75rem; font-weight: 800; color: #f8fafc; line-height: 1.2; }
    .kpi-delta { font-size: 0.85rem; margin-top: 0.4rem; font-weight: 600; }
    .delta-up { color: #22c55e; } .delta-down { color: #ef4444; } .delta-neutral { color: #94a3b8; }
    .section-header {
        display: flex; align-items: center; gap: 0.75rem;
        margin: 2rem 0 1rem 0; padding-bottom: 0.5rem;
        border-bottom: 1px solid #334155;
    }
    .section-title { font-size: 1.25rem; font-weight: 700; color: #38bdf8; }
    .section-subtitle { font-size: 0.85rem; color: #e2e8f0; font-weight: 500; }
    .footer {
        margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #334155;
        color: #94a3b8; font-size: 0.8rem; text-align: center;
    }
    .footer {
        margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #334155;
        color: #cbd5e1; font-size: 0.8rem; text-align: center;
    }
    section[data-testid="stSidebar"] { background: #0f172a; border-right: 1px solid #334155; }
    label { color: #e2e8f0 !important; font-weight: 600; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300)
def load_gold_snapshot() -> pd.DataFrame:
    if not os.path.exists(GOLD_PARQUET_PATH):
        return pd.DataFrame()
    query = f"""
        SELECT
            market_cap_rank,
            symbol,
            name,
            price_usd,
            market_cap_usd,
            total_volume_usd,
            high_24h_usd,
            low_24h_usd,
            price_change_pct_24h,
            spread_24h_usd,
            intraday_volatility_pct,
            turnover_ratio,
            last_snapshot_time
        FROM read_parquet('{GOLD_PARQUET_PATH}')
        ORDER BY market_cap_rank ASC;
    """
    return duckdb.sql(query).df()


@st.cache_data(ttl=300)
def load_price_history() -> pd.DataFrame:
    """Carga el historial de precios de la capa Gold."""
    if not os.path.exists(GOLD_HISTORY_PATH):
        return pd.DataFrame()
    query = f"""
        SELECT
            coin_id,
            symbol,
            name,
            snapshot_time,
            price_usd,
            market_cap_usd,
            total_volume_usd
        FROM read_parquet('{GOLD_HISTORY_PATH}')
        ORDER BY coin_id, snapshot_time;
    """
    return duckdb.sql(query).df()


df = load_gold_snapshot()

if df.empty:
    st.error(
        f"No se encontró el archivo `{GOLD_PARQUET_PATH}`. "
        "Ejecuta `python -m src.cli pipeline` para generar la capa Gold."
    )
    st.stop()

last_update = pd.to_datetime(df["last_snapshot_time"]).max()

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
st.sidebar.header("⚙️ Filtros y Estado")
st.sidebar.markdown(
    f"""
    <div class="kpi-card">
        <span class="kpi-label">Último snapshot (UTC)</span>
        <div class="kpi-value">{last_update.strftime('%Y-%m-%d %H:%M:%S')}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

selected_symbols = st.sidebar.multiselect(
    "Seleccionar activos:",
    options=sorted(df["symbol"].unique()),
    default=sorted(df["symbol"].unique()),
)

filtered_df = df[df["symbol"].isin(selected_symbols)]

if filtered_df.empty:
    st.warning("Selecciona al menos una criptomoneda en el panel lateral.")
    st.stop()

st.sidebar.divider()
st.sidebar.header("🤖 Analista IA")
nvidia_api_key = st.sidebar.text_input(
    "NVIDIA API Key",
    type="password",
    help="Ingresa tu API Key de NVIDIA (compatible con OpenAI).",
)
nvidia_model = st.sidebar.selectbox(
    "Modelo NVIDIA NIM",
    options=[
        "Nemotron 3.5 Bolt E4B",
        "nemotron-3.5-lightning-30b-a3b",
        "Mistral Large 4",
        "kimi-k3.1-pro",
    ],
    index=0,
    help="Modelos gratuitos en NVIDIA NIM. Elige uno para el analista IA.",
)
generar_ia = st.sidebar.button("Generar análisis IA", width="stretch")

st.sidebar.divider()
st.sidebar.header("📊 Opciones de Gráficos")
escala_log = st.sidebar.checkbox(
    "Escala logarítmica (precio absoluto)",
    value=False,
    help="Escala log para precio absoluto. Para histórico se recomienda normalizar.",
)
normalizar = st.sidebar.checkbox(
    "Normalizar precios (base 100)",
    value=True,
    help="Todos los activos empiezan en 100. Compara rendimiento %, no precio absoluto. Recomendado para histórico.",
)

if "analisis_ia" not in st.session_state:
    st.session_state.analisis_ia = None

if generar_ia:
    with st.spinner("Consultando al analista IA..."):
        st.session_state.analisis_ia = generar_analisis_ia(
            filtered_df, nvidia_api_key, model=nvidia_model
        )

# ---------------------------------------------------------------------------
# Encabezado
# ---------------------------------------------------------------------------
st.title("📊 Crypto Data Lakehouse — Gold Layer Analytics")
st.caption("Arquitectura Medallion (Bronze → Silver → Gold) • Python, Parquet, DuckDB & GitHub Actions ($0.00 Cost)")

# ---------------------------------------------------------------------------
# Fila 1: KPIs ejecutivos
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="section-header"><div class="section-title">KPIs Ejecutivos</div>'
    '<div class="section-subtitle">Resumen de la selección actual</div></div>',
    unsafe_allow_html=True,
)

total_mcap = filtered_df["market_cap_usd"].sum()
total_vol = filtered_df["total_volume_usd"].sum()
most_volatile = filtered_df.loc[filtered_df["intraday_volatility_pct"].idxmax()]
highest_turnover = filtered_df.loc[filtered_df["turnover_ratio"].idxmax()]
avg_change = filtered_df["price_change_pct_24h"].mean()
delta_class = "delta-up" if avg_change >= 0 else "delta-down"

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown(
        f'<div class="kpi-card">'
        f'<span class="kpi-label">Capitalización Total</span>'
        f'<div class="kpi-value">${total_mcap / 1e9:,.2f} B</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
with col2:
    st.markdown(
        f'<div class="kpi-card">'
        f'<span class="kpi-label">Volumen 24h Total</span>'
        f'<div class="kpi-value">${total_vol / 1e9:,.2f} B</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
with col3:
    st.markdown(
        f'<div class="kpi-card">'
        f'<span class="kpi-label">Mayor Volatilidad Intradía</span>'
        f'<div class="kpi-value">{most_volatile["symbol"]}</div>'
        f'<div class="kpi-delta delta-up">{most_volatile["intraday_volatility_pct"]:.2f}%</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
with col4:
    st.markdown(
        f'<div class="kpi-card">'
        f'<span class="kpi-label">Mayor Liquidez (Turnover)</span>'
        f'<div class="kpi-value">{highest_turnover["symbol"]}</div>'
        f'<div class="kpi-delta delta-neutral">{highest_turnover["turnover_ratio"]:.4f}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# Fila 2: Gráficos
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="section-header"><div class="section-title">Análisis Visual</div>'
    '<div class="section-subtitle">Métricas calculadas en la capa Gold</div></div>',
    unsafe_allow_html=True,
)

chart_left, chart_right = st.columns(2)

with chart_left:
    st.subheader("📈 Volatilidad Intradía 24h (%)")
    fig_vol = px.bar(
        filtered_df.sort_values("intraday_volatility_pct", ascending=False),
        x="symbol", y="intraday_volatility_pct",
        color="symbol", color_discrete_map=COIN_COLORS,
        text_auto=".2f",
        labels={"symbol": "Activo", "intraday_volatility_pct": "Volatilidad (%)"},
        template=PLOTLY_TEMPLATE,
    )
    fig_vol.update_traces(textposition="outside")
    fig_vol.update_layout(showlegend=False, height=400,
                          margin=dict(t=40, b=40, l=50, r=20),
                          xaxis=dict(tickangle=0), yaxis=dict(ticksuffix="%"))
    st.plotly_chart(fig_vol, width="stretch")

with chart_right:
    st.subheader("💧 Ratio de Rotación (Volumen / Market Cap)")
    fig_turn = px.bar(
        filtered_df.sort_values("turnover_ratio", ascending=False),
        x="symbol", y="turnover_ratio",
        color="price_change_pct_24h", color_continuous_scale="RdYlGn",
        text_auto=".4f",
        labels={"symbol": "Activo", "turnover_ratio": "Turnover Ratio",
                "price_change_pct_24h": "Cambio 24h (%)"},
        template=PLOTLY_TEMPLATE,
    )
    fig_turn.update_traces(textposition="outside")
    fig_turn.update_layout(height=400, margin=dict(t=40, b=40, l=50, r=20), xaxis=dict(tickangle=0))
    st.plotly_chart(fig_turn, width="stretch")

st.subheader("📊 Rango de Precio 24h: High vs Low")
fig_range = go.Figure()
fig_range.add_trace(go.Bar(
    name="High 24h", x=filtered_df["symbol"], y=filtered_df["high_24h_usd"],
    marker_color="#22c55e", text=filtered_df["high_24h_usd"].round(2),
    textposition="outside", textfont=dict(color="#cbd5e1"),
))
fig_range.add_trace(go.Bar(
    name="Low 24h", x=filtered_df["symbol"], y=filtered_df["low_24h_usd"],
    marker_color="#ef4444", text=filtered_df["low_24h_usd"].round(2),
    textposition="outside", textfont=dict(color="#cbd5e1"),
))
fig_range.update_layout(
    barmode="group", template=PLOTLY_TEMPLATE, height=400,
    margin=dict(t=40, b=40, l=50, r=20), xaxis=dict(tickangle=0), yaxis=dict(title="USD"),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)
st.plotly_chart(fig_range, width="stretch")

# ---------------------------------------------------------------------------
# Fila 4: Series de tiempo históricas
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="section-header"><div class="section-title">📊 Series de Tiempo Históricas</div>'
    '<div class="section-subtitle">Evolución de precios y market cap por activo</div></div>',
    unsafe_allow_html=True,
)

df_history = load_price_history()
if not df_history.empty:
    df_history["snapshot_time"] = pd.to_datetime(df_history["snapshot_time"], utc=True)

    hist_col1, hist_col2 = st.columns(2)

    # Preparar datos con normalización opcional
    df_hist_plot = df_history.copy()
    precio_sufijo = ""
    mcap_sufijo = ""
    if normalizar:
        df_hist_plot = df_hist_plot.sort_values("snapshot_time")
        df_hist_plot["price_usd"] = df_hist_plot.groupby("symbol")["price_usd"].transform(
            lambda x: (x / x.iloc[0]) * 100 if x.iloc[0] != 0 else x
        )
        df_hist_plot["market_cap_usd"] = df_hist_plot.groupby("symbol")["market_cap_usd"].transform(
            lambda x: (x / x.iloc[0]) * 100 if x.iloc[0] != 0 else x
        )
        precio_sufijo = " (Índice base 100)"
        mcap_sufijo = " (Índice base 100)"

    with hist_col1:
        st.subheader(f"💰 Precio a lo largo del tiempo{precio_sufijo}")
        fig_hist_price = px.line(
            df_hist_plot,
            x="snapshot_time",
            y="price_usd",
            color="symbol",
            color_discrete_map=COIN_COLORS,
            labels={"snapshot_time": "Fecha", "price_usd": "Precio (USD)", "symbol": "Activo"},
            template=PLOTLY_TEMPLATE,
            log_y=escala_log,
        )
        fig_hist_price.update_layout(
            height=400,
            margin=dict(t=40, b=40, l=50, r=20),
            xaxis=dict(tickangle=0),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig_hist_price, width="stretch")

    with hist_col2:
        st.subheader(f"📈 Market Cap a lo largo del tiempo{mcap_sufijo}")
        fig_hist_mcap = px.line(
            df_hist_plot,
            x="snapshot_time",
            y="market_cap_usd",
            color="symbol",
            color_discrete_map=COIN_COLORS,
            labels={"snapshot_time": "Fecha", "market_cap_usd": "Market Cap (USD)", "symbol": "Activo"},
            template=PLOTLY_TEMPLATE,
            log_y=escala_log,
        )
        fig_hist_mcap.update_layout(
            height=400,
            margin=dict(t=40, b=40, l=50, r=20),
            xaxis=dict(tickangle=0),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig_hist_mcap, width="stretch")

# ---------------------------------------------------------------------------
# Fila 5: Tabla consolidada
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="section-header"><div class="section-title">Tabla Consolidada — Capa Gold</div>'
    '<div class="section-subtitle">Datos listos para consumo analítico</div></div>',
    unsafe_allow_html=True,
)

display_df = filtered_df[
    ["market_cap_rank", "symbol", "name", "price_usd", "spread_24h_usd",
     "intraday_volatility_pct", "price_change_pct_24h", "turnover_ratio", "total_volume_usd"]
].copy()

st.dataframe(
    display_df,
    width="stretch",
    hide_index=True,
    column_config={
        "market_cap_rank": st.column_config.NumberColumn("Rank", format="#%d"),
        "symbol": st.column_config.TextColumn("Ticker"),
        "name": st.column_config.TextColumn("Activo"),
        "price_usd": st.column_config.NumberColumn("Precio (USD)", format="$%.4f"),
        "spread_24h_usd": st.column_config.NumberColumn("Spread 24h", format="$%.4f"),
        "intraday_volatility_pct": st.column_config.NumberColumn("Volatilidad %", format="%.2f%%"),
        "price_change_pct_24h": st.column_config.NumberColumn("Cambio 24h %", format="%.2f%%"),
        "turnover_ratio": st.column_config.NumberColumn("Turnover", format="%.4f"),
        "total_volume_usd": st.column_config.NumberColumn("Volumen 24h", format="$%,.0f"),
    },
)

# Botón de exportar CSV
csv = display_df.to_csv(index=False).encode("utf-8")
st.download_button(
    label="⬇️ Exportar selección a CSV",
    data=csv,
    file_name="gold_market_snapshot.csv",
    mime="text/csv",
    width="stretch",
)

# ---------------------------------------------------------------------------
# Sección Analista IA
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="section-header"><div class="section-title">🤖 Análisis IA — Capa Gold</div>'
    '<div class="section-subtitle">Interpretación automática de los datos por un analista financiero sénior</div></div>',
    unsafe_allow_html=True,
)

if st.session_state.analisis_ia:
    st.markdown(st.session_state.analisis_ia)
else:
    st.info(
        "Ingresa tu API Key de NVIDIA en el panel lateral y presiona "
        "**Generar análisis IA** para interpretar los datos actuales."
    )

# ---------------------------------------------------------------------------
# Pie de página
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="footer">'
    "Crypto Lakehouse • Arquitectura Medallion • Datos extraídos de CoinGecko API • "
    "Última actualización: " + last_update.strftime("%Y-%m-%d %H:%M:%S UTC") +
    "</div>",
    unsafe_allow_html=True,
)
