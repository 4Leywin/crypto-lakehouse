"""
Analista de IA para el Crypto Lakehouse.

Utiliza la API de NVIDIA (compatible con OpenAI) para interpretar los datos
de la capa Gold actuando como un analista financiero senior especializado en
criptoactivos.

Requisitos:
- Variable de entorno NVIDIA_API_KEY o input manual en el dashboard.
- Modelo barato y accesible (por defecto meta/llama-3.1-8b-instruct, ajustable).
"""

import os
import pandas as pd
from openai import OpenAI

# Modelo por defecto: Nemotron 3.5 Bolt E4B (NVIDIA NIM, Free Endpoint),
# compacto y barato, ideal para análisis de texto y reasoning.
# Formato aceptado: "Nemotron 3.5 Bolt E4B" o "nvidia/nemotron-3.5-bolt-e4b"
DEFAULT_MODEL = os.getenv("NVIDIA_MODEL", "Nemotron 3.5 Bolt E4B")
DEFAULT_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")


def preparar_contexto(df: pd.DataFrame) -> str:
    """Convierte el DataFrame filtrado a CSV legible para el modelo."""
    columnas = [
        "market_cap_rank",
        "symbol",
        "name",
        "price_usd",
        "market_cap_usd",
        "total_volume_usd",
        "price_change_pct_24h",
        "spread_24h_usd",
        "intraday_volatility_pct",
        "turnover_ratio",
        "last_snapshot_time",
    ]
    disponible = [c for c in columnas if c in df.columns]
    df_ctx = df[disponible].copy()
    return df_ctx.to_csv(index=False)


def _normalizar_nombre_modelo(modelo: str) -> str:
    """Intenta normalizar el nombre del modelo para la API de NVIDIA."""
    if not modelo:
        return modelo
    # Si ya tiene prefijo de proveedor, dejarlo tal cual
    if "/" in modelo:
        return modelo
    # Mapeo de nombres amigables a nombres de API NVIDIA
    mapeo = {
        "Nemotron 3.5 Bolt E4B": "nvidia/nemotron-3.5-bolt-e4b",
        "nemotron-3.5-lightning-30b-a3b": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "Mistral Large 4": "mistralai/mistral-large-4",
        "kimi-k3.1-pro": "moonshotai/kimi-k3.1-pro",
    }
    return mapeo.get(modelo, modelo)


def generar_analisis_ia(
    df: pd.DataFrame,
    api_key: str,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
) -> str:
    """
    Genera un análisis financiero profesional de los datos Gold usando la API
    de NVIDIA (interfaz compatible con OpenAI).

    Parameters
    ----------
    df : pd.DataFrame
        Datos filtrados de la capa Gold.
    api_key : str
        API Key de NVIDIA.
    model : str
        Modelo a utilizar (por defecto uno barato y accesible).
    base_url : str
        Endpoint base de la API de NVIDIA.

    Returns
    -------
    str
        Texto del análisis generado por la IA o mensaje de error.
    """
    if not api_key or not api_key.strip():
        return "⚠️ Ingresa tu API Key de NVIDIA en el panel lateral para activar el analista IA."

    csv_data = preparar_contexto(df)

    system_prompt = (
        "Eres un analista financiero sénior especializado en criptoactivos. "
        "Tienes una tabla de datos Gold con los últimos snapshots de precios de criptomonedas.\n\n"
        "Columnas: market_cap_rank, symbol, name, price_usd, market_cap_usd, total_volume_usd, "
        "price_change_pct_24h, spread_24h_usd, intraday_volatility_pct, turnover_ratio, last_snapshot_time.\n\n"
        "Escribe un análisis breve, fluido y profesional en español, como si lo leyeran en un reporte matutino de mesa de operaciones. "
        "Evita encabezados robóticos (no uses 'Desempeño 24h:', 'Riesgo/Liquidez:', etc.). "
        "Usa párrafos naturales o viñetas ligeras. Menciona qué activo lidera y cuál cierra en negativo, comenta la volatilidad intradía y el ratio de rotación como señales de riesgo y liquidez, y termina con una lectura de mercado concisa (sesgo alcista, bajista o mixto). "
        "No des recomendaciones de compra/venta ni asesoramiento financiero personalizado; limítate al análisis descriptivo de los datos. "
        "Máximo 150 palabras. Tono elegante y directo, sin exageraciones."
    )

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        modelo_api = _normalizar_nombre_modelo(model)
        respuesta = client.chat.completions.create(
            model=modelo_api,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        "Aquí tienes los datos actuales de la capa Gold del Crypto Lakehouse:\n\n"
                        f"{csv_data}\n\n"
                        "Analiza estos datos y proporciona una interpretación profesional."
                    ),
                },
            ],
            temperature=0.3,
            max_tokens=600,
        )
        return respuesta.choices[0].message.content
    except Exception as exc:
        msg = str(exc)
        if "404" in msg:
            return (
                "❌ Error 404: el modelo o endpoint no se encontró en NVIDIA NIM. "
                "Prueba con el nombre completo del modelo (incluyendo prefijo del proveedor, "
                "ej. 'nvidia/nemotron-3.5-bolt-e4b') o revisa https://build.nvidia.com "
                "para verificar el nombre exacto y el endpoint correcto."
            )
        if "410" in msg:
            return (
                "❌ Error 410: el modelo solicitado ya no está disponible en NVIDIA NIM. "
                "Elige otro modelo del select o revisa https://build.nvidia.com/explore/model."
            )
        return f"❌ Error al consultar la IA: {exc}"
