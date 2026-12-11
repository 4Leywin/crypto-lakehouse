# Arquitectura del Crypto Lakehouse

Este documento detalla el diseño técnico del sistema, los flujos de datos y los componentes involucrados.

## 1. Visión general

El sistema sigue el patrón **Medallion** (Bronze → Silver → Gold), común en plataformas de datos modernas (Databricks, Delta Lake, etc.). Cada capa tiene una responsabilidad única y un contrato de datos claro.

```mermaid
flowchart LR
    subgraph Fuente["📡 Fuente de datos"]
        API[("CoinGecko API")]
    end

    subgraph Bronze["🥉 Bronze — Datos crudos"]
        B1[JSON particionado<br/>load_date=YYYY-MM-DD/]
    end

    subgraph Silver["🥈 Silver — Datos curados"]
        S1[Parquet particionado<br/>coin_id=<moneda>/]
    end

    subgraph Gold["🥇 Gold — Datos analíticos"]
        G1[DuckDB + KPIs]
        G2[Parquet snapshot]
    end

    subgraph Consumo["📊 Consumo"]
        DASH[Streamlit Dashboard]
        API[FastAPI REST]
    end

    API -->|Extracción| B1
    B1 -->|Lectura y curación| S1
    S1 -->|Modelado OLAP| G1
    G1 -->|Exportación| G2
    G2 -->|Lectura| DASH
    G2 -->|Lectura| API
```

## 2. Capa Bronze

### Responsabilidad
Ingesta cruda de la API pública de CoinGecko sin modificaciones estructurales, salvo un envoltorio de metadata para trazabilidad.

### Componentes
- `src/extract.py`: extrae precios actuales (`/coins/markets`).
- `src/extract_historical.py`: extrae series de tiempo (`/coins/{id}/market_chart`).

### Salida
```
data/bronze/
└── load_date=2026-10-27/
    ├── coin_id=bitcoin/
    │   └── markets_20261027T211841Z.json
    └── coin_id=ethereum/
        └── markets_20261027T211841Z.json
```

### Características
- Reintentos con `tenacity` (4 intentos, backoff exponencial 4s–30s).
- Manejo de errores de red y HTTP 429/5xx.
- Metadata: `extracted_at_utc`, `source`, `record_count`.

## 3. Capa Silver

### Responsabilidad
Limpiar, estandarizar y particionar los datos para análisis posterior.

### Componentes
- `src/transform_silver.py`: curación principal.
- `src/quality.py`: validaciones de calidad de datos.

### Proceso
1. **Carga**: lee todos los JSON de Bronze de forma recursiva.
2. **Aplanado**: inyecta `extracted_at_utc` y `data_source` en cada registro.
3. **Mapeo**: renombra columnas de CoinGecko a esquema analítico.
4. **Tipado**: cast seguro a `float64` / `int32` con relleno de nulos.
5. **Normalización**: texto limpio, fechas en UTC.
6. **Deduplicación**: `ROW_NUMBER` por `(coin_id, api_last_updated)`, conserva el más reciente.
7. **Escritura**: Parquet particionado por `coin_id`, compresión Snappy.

### Salida
```
data/silver/
└── coin_id=bitcoin/
    └── part-0.parquet
└── coin_id=ethereum/
    └── part-0.parquet
```

### Esquema Silver

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `coin_id` | string | ID normalizado (minúsculas) |
| `symbol` | string | Símbolo (mayúsculas) |
| `name` | string | Nombre completo |
| `price_usd` | float64 | Precio actual USD |
| `market_cap_usd` | float64 | Capitalización USD |
| `market_cap_rank` | int32 | Rango por cap. de mercado |
| `total_volume_usd` | float64 | Volumen 24h USD |
| `high_24h_usd` | float64 | Máximo 24h USD |
| `low_24h_usd` | float64 | Mínimo 24h USD |
| `price_change_24h_usd` | float64 | Cambio absoluto 24h USD |
| `price_change_pct_24h` | float64 | Cambio % 24h |
| `api_last_updated` | datetime UTC | Timestamp de la API |
| `extracted_at_utc` | datetime UTC | Timestamp de extracción |
| `data_source` | string | Origen de los datos |

## 4. Capa Gold

### Responsabilidad
Modelado analítico, cálculo de KPIs derivados y exposición de datos para consumo.

### Componentes
- `src/model_gold.py`: modelo OLAP con DuckDB.
- `src/api.py`: API REST con FastAPI.
- `app.py`: Dashboard con Streamlit.

### Proceso
1. **Lectura**: `read_parquet('data/silver/**/*.parquet', hive_partitioning=true)`.
2. **Deduplicación temporal**: `ROW_NUMBER() OVER (PARTITION BY coin_id ORDER BY api_last_updated DESC)`.
3. **KPIs derivados**:
   - `spread_24h_usd = high_24h_usd - low_24h_usd`
   - `intraday_volatility_pct = ((high - low) / low) * 100`
   - `turnover_ratio = total_volume_usd / market_cap_usd`
4. **Materialización**: tabla en `analytics.duckdb` + Parquet plano `gold_market_snapshot.parquet`.

### Salida
```
data/gold/
├── analytics.duckdb
└── gold_market_snapshot.parquet
```

### Esquema Gold (`gold_market_snapshot`)

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `market_cap_rank` | int | Rango por capitalización |
| `symbol` | string | Ticker (BTC, ETH, …) |
| `name` | string | Nombre del activo |
| `price_usd` | float | Precio actual USD |
| `market_cap_usd` | float | Capitalización USD |
| `total_volume_usd` | float | Volumen 24h USD |
| `price_change_pct_24h` | float | Cambio % 24h |
| `spread_24h_usd` | float | Rango High-Low del día |
| `intraday_volatility_pct` | float | Volatilidad intradía % |
| `turnover_ratio` | float | Volumen / Market Cap |
| `last_snapshot_time` | timestamp | Última actualización |

## 5. Orquestación y CI/CD

### CLI unificada (`src/cli.py`)
| Comando | Acción |
|---------|--------|
| `extract` | Ingesta actual (Bronze) |
| `historical` | Ingesta histórica N días (Bronze) |
| `transform` | Curación Parquet (Silver) |
| `gold` | Modelo OLAP + KPIs (Gold) |
| `pipeline` | Ejecuta Bronze → Silver → Gold |
| `quality` | Chequeos de calidad de datos |
| `serve-api` | API REST FastAPI |

### GitHub Actions
- Disparo: cada 6 horas o manual (`workflow_dispatch`).
- Entorno: `ubuntu-latest`, Python 3.12.
- Paso final: auto-commit del Parquet Gold si cambió.

## 6. Stack tecnológico

| Capa | Herramienta | Versión |
|------|-------------|---------|
| Lenguaje | Python | 3.12 |
| Ingesta HTTP | `requests` | >=2.31.0 |
| Reintentos | `tenacity` | >=8.2.0 |
| Manipulación tabular | `pandas` | >=2.2.0 |
| Formato columna | `pyarrow` | >=15.0.0 |
| Motor OLAP | `duckdb` | >=1.1.0 |
| Dashboard | `streamlit` | >=1.38.0 |
| Gráficos | `plotly` | >=5.24.0 |
| API REST | `fastapi` + `uvicorn` | >=0.111.0 / >=0.30.0 |
| Config YAML | `pyyaml` | >=6.0.1 |
| Pruebas | `pytest` | >=8.0.0 |
