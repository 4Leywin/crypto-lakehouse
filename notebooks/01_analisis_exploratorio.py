"""
Análisis Exploratorio de Datos (EDA) — Crypto Lakehouse Capa Gold.

Este script carga el Parquet de la capa Gold y genera estadísticas descriptivas,
matriz de correlación y gráficos de exploración para demostrar rigor analítico
además de ingeniería de datos.

Uso:
    python notebooks/01_analisis_exploratorio.py

Requiere que se haya ejecutado previamente `python -m src.cli pipeline` para
generar `data/gold/gold_market_snapshot.parquet`.
"""

import os
import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

GOLD_PARQUET_PATH = os.path.join("data", "gold", "gold_market_snapshot.parquet").replace("\\", "/")


def load_gold() -> pd.DataFrame:
    if not os.path.exists(GOLD_PARQUET_PATH):
        raise FileNotFoundError(
            f"No se encontró {GOLD_PARQUET_PATH}. Ejecuta primero el pipeline Gold."
        )
    query = f"""
        SELECT
            market_cap_rank,
            symbol,
            name,
            price_usd,
            market_cap_usd,
            total_volume_usd,
            price_change_pct_24h,
            spread_24h_usd,
            intraday_volatility_pct,
            turnover_ratio,
            last_snapshot_time
        FROM read_parquet('{GOLD_PARQUET_PATH}')
        ORDER BY market_cap_rank ASC;
    """
    return duckdb.sql(query).df()


def print_descriptivos(df: pd.DataFrame) -> None:
    print("\n=== Estadísticas Descriptivas ===")
    print(df.describe().round(4).to_string())


def print_correlaciones(df: pd.DataFrame) -> None:
    print("\n=== Matriz de Correlación ===")
    numericas = [
        "price_usd",
        "market_cap_usd",
        "total_volume_usd",
        "price_change_pct_24h",
        "spread_24h_usd",
        "intraday_volatility_pct",
        "turnover_ratio",
    ]
    print(df[numericas].corr().round(4).to_string())


def graficar_distribucion_precios(df: pd.DataFrame) -> go.Figure:
    fig = px.box(
        df,
        x="symbol",
        y="price_usd",
        color="symbol",
        points="all",
        labels={"symbol": "Activo", "price_usd": "Precio (USD)"},
        title="Distribución de Precios por Activo",
        template="plotly_dark",
    )
    fig.update_layout(showlegend=False, height=500)
    return fig


def graficar_volatilidad_vs_turnover(df: pd.DataFrame) -> go.Figure:
    fig = px.scatter(
        df,
        x="turnover_ratio",
        y="intraday_volatility_pct",
        size="market_cap_usd",
        color="symbol",
        hover_name="name",
        text="symbol",
        labels={
            "turnover_ratio": "Turnover Ratio (Volumen / Market Cap)",
            "intraday_volatility_pct": "Volatilidad Intradía %",
            "market_cap_usd": "Market Cap (USD)",
        },
        title="Volatilidad vs. Rotación (tamaño = Market Cap)",
        template="plotly_dark",
    )
    fig.update_traces(textposition="top center")
    fig.update_layout(height=500)
    return fig


def graficar_cambio_24h(df: pd.DataFrame) -> go.Figure:
    colores = df["price_change_pct_24h"].apply(lambda c: "#22c55e" if c >= 0 else "#ef4444")
    fig = px.bar(
        df.sort_values("price_change_pct_24h", ascending=False),
        x="symbol",
        y="price_change_pct_24h",
        color_discrete_sequence=colores,
        text_auto=".2f",
        labels={"symbol": "Activo", "price_change_pct_24h": "Cambio % 24h"},
        title="Cambio Porcentual 24h por Activo",
        template="plotly_dark",
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(showlegend=False, height=400, yaxis=dict(ticksuffix="%"))
    return fig


def main() -> None:
    df = load_gold()

    print("Filas:", len(df))
    print("Columnas:", list(df.columns))
    print("\nPrimeras filas:")
    print(df.head().to_string(index=False))

    print_descriptivos(df)
    print_correlaciones(df)

    # Generar figuras (se mostrarían en entorno interactivo; aquí se guardan como HTML)
    fig_precios = graficar_distribucion_precios(df)
    fig_vol_turn = graficar_volatilidad_vs_turnover(df)
    fig_cambio = graficar_cambio_24h(df)

    os.makedirs("notebooks/outputs", exist_ok=True)
    fig_precios.write_html("notebooks/outputs/distribucion_precios.html")
    fig_vol_turn.write_html("notebooks/outputs/volatilidad_vs_turnover.html")
    fig_cambio.write_html("notebooks/outputs/cambio_24h.html")

    print("\nGráficos guardados en notebooks/outputs/")
    print("EDA completado.")


if __name__ == "__main__":
    main()
