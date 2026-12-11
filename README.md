# Crypto Lakehouse

[![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)](https://python.org)
[![DuckDB](https://img.shields.io/badge/DuckDB-1.1.0-2E86AB?logo=duckdb&logoColor=white)](https://duckdb.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.38-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![GitHub Actions](https://img.shields.io/badge/CI%2CD-GitHub%20Actions-2088FF?logo=github-actions&logoColor=white)](https://github.com/features/actions)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Data Lakehouse para criptomonedas construido sobre la arquitectura **Medallion** (Bronze → Silver → Gold). Ingiere datos de CoinGecko, los curva con validaciones de calidad, modela KPIs analíticos con DuckDB y los expone vía dashboard y API REST. Todo con costo $0.00 en infraestructura.

---

## ¿Qué resuelve?

Una empresa que opera criptoactivos necesita monitorear precios, volatilidad y liquidez sin depender de servidores de base de datos pesados. Este proyecto demuestra cómo:

1. **Ingerir** datos de una API externa de forma resiliente (reintentos exponenciales, manejo de 429/5xx).
2. **Curar** y estandarizar esquemas con controles de calidad de datos antes de persistir.
3. **Modelar** KPIs derivados que la API no entrega directamente (spread, volatilidad intradía, ratio de rotación).
4. **Orquestar** el pipeline end-to-end con GitHub Actions cada 6 horas.
5. **Exponer** los datos vía dashboard Streamlit y API REST FastAPI sobre Parquet y DuckDB.

---

## Arquitectura

```mermaid
flowchart TB
    API[("CoinGecko API")]:::ext
    EXTRACT["src/extract.py<br/>Bronze: Ingesta"]:::python
    BRONZE["data/bronze/<br/>JSON crudo"]:::bronze
    SILVER["src/transform_silver.py<br/>Silver: Curado"]:::python
    PARQUET["data/silver/<br/>Parquet particionado"]:::parquet
    GOLD["src/model_gold.py<br/>Gold: OLAP + KPIs"]:::python
    DUCKDB["data/gold/<br/>analytics.duckdb"]:::duckdb
    SNAPSHOT["data/gold/<br/>snapshot.parquet"]:::parquet
    DASH["app.py<br/>Streamlit Dashboard"]:::dashboard
    APIREST["src/api.py<br/>FastAPI REST"]:::api

    API --> EXTRACT
    EXTRACT --> BRONZE
    BRONZE --> SILVER
    SILVER --> PARQUET
    PARQUET --> GOLD
    GOLD --> DUCKDB
    GOLD --> SNAPSHOT
    SNAPSHOT --> DASH
    SNAPSHOT --> APIREST

    classDef ext fill:#ec4899,stroke:#db2777,color:#fff;
    classDef python fill:#3b82f6,stroke:#2563eb,color:#fff;
    classDef bronze fill:#b45309,stroke:#92400e,color:#fff;
    classDef silver fill:#64748b,stroke:#475569,color:#fff;
    classDef gold fill:#d97706,stroke:#b45309,color:#fff;
    classDef parquet fill:#10b981,stroke:#059669,color:#fff;
    classDef duckdb fill:#3b82f6,stroke:#2563eb,color:#fff;
    classDef dashboard fill:#ff4b4b,stroke:#d90429,color:#fff;
    classDef api fill:#009688,stroke:#00796b,color:#fff;
```

---

## Capas del pipeline

| Capa | Responsabilidad | Salida |
|------|----------------|--------|
| **Bronze** | Ingesta resiliente de CoinGecko (`requests` + `tenacity`) | JSON particionado por `load_date` |
| **Silver** | Curación, cast de tipos, deduplicación idempotente (`pandas` + `pyarrow`) | Parquet particionado por `coin_id` |
| **Gold** | Modelo OLAP con DuckDB, KPIs derivados, última foto por activo | `analytics.duckdb` + `snapshot.parquet` |

### KPIs calculados en Gold

| KPI | Fórmula | Interpretación |
|-----|---------|----------------|
| `spread_24h_usd` | `high_24h - low_24h` | Rango de precios del día |
| `intraday_volatility_pct` | `((high - low) / low) * 100` | Volatilidad intradía porcentual |
| `turnover_ratio` | `total_volume / market_cap` | Liquidez relativa vs. tamaño de mercado |

---

## Estructura del repositorio

```
crypto-lakehouse/
├── .github/workflows/
│   └── lakehouse_pipeline.yml   # CI/CD: ejecución cada 6h en GitHub Actions
├── docs/
│   ├── arquitectura.md          # Diseño técnico y diagramas
│   └── modelo_datos.md          # Esquema SQL, fórmulas de KPIs
├── notebooks/
│   └── 01_analisis_exploratorio.py  # EDA con estadísticas y gráficos
├── src/
│   ├── cli.py                   # Orquestador de línea de comandos
│   ├── config.py                # Configuración 12-factor (env + settings.yaml)
│   ├── extract.py               # Capa Bronze: ingesta de CoinGecko
│   ├── extract_historical.py    # Ingesta histórica de últimas N días
│   ├── model_gold.py            # Capa Gold: DuckDB OLAP + KPIs
│   ├── pipeline.py              # Ejecución secuencial Bronze → Silver → Gold
│   ├── quality.py               # Data Quality checks (esquema, nulos, rangos, duplicados)
│   ├── transform_silver.py      # Capa Silver: curación y Parquet particionado
│   ├── ai_analyst.py            # Analista IA con NVIDIA NIM (OpenAI compatible)
│   └── api.py                   # FastAPI REST sobre Gold Parquet
├── app.py                       # Dashboard Streamlit con Plotly
├── Dockerfile                   # Contenedor reproducible
├── docker-compose.yml           # Servicios: pipeline, API, dashboard
├── requirements.txt             # Dependencias versionadas
├── settings.yaml                # Configuración externa opcional
├── .env.example                 # Ejemplo de variables de entorno
├── .gitignore
├── LICENSE
└── README.md
```

---

## Instalación y uso local

```bash
# Clonar y entrar
git clone https://github.com/<tu-usuario>/crypto-lakehouse.git
cd crypto-lakehouse

# Entorno virtual
python -m venv .venv
# Windows:
.venv\Scripts\Activate.ps1
# Linux/Mac:
source .venv/bin/activate

# Dependencias
pip install -r requirements.txt

# Ejecutar el pipeline completo
python -m src.cli pipeline

# Levantar el dashboard
streamlit run app.py

# Levantar la API REST
python -m src.cli serve-api

# Ejecutar pruebas
pytest tests/ -v
```

### Comandos disponibles en la CLI

| Comando | Acción |
|---------|--------|
| `extract` | Ingesta actual (Bronze) |
| `historical` | Ingesta histórica de últimas N días (Bronze) |
| `transform` | Curación y Parquet (Silver) |
| `gold` | Modelo OLAP + KPIs (Gold) |
| `pipeline` | Ejecuta Bronze → Silver → Gold |
| `quality` | Chequeos de calidad de datos |
| `serve-api` | API REST FastAPI en puerto 8000 |

---

## Contenedores

```bash
# Solo el pipeline
docker-compose up lakehouse-pipeline

# API y Dashboard
docker-compose up lakehouse-api lakehouse-dashboard

# Todo junto
docker-compose up
```

---

## CI/CD (GitHub Actions)

El workflow `.github/workflows/lakehouse_pipeline.yml`:

- Se ejecuta cada **6 horas** o manualmente desde la pestaña Actions.
- Corre en `ubuntu-latest` con Python 3.12.
- Ejecuta `python -m src.cli pipeline`.
- Si el archivo `data/gold/snapshot.parquet` cambia, hace auto-commit al repositorio.
- El dashboard en Streamlit Community Cloud lee ese Parquet y se actualiza automáticamente.

---

## Despliegue del dashboard (Streamlit Community Cloud, $0.00)

1. Sube el código a GitHub.
2. Entra en [share.streamlit.io](https://share.streamlit.io).
3. Crea una nueva app: repositorio `crypto-lakehouse`, rama `main`, archivo `app.py`.
4. Despliega. Obtendrás una URL pública tipo `https://crypto-lakehouse-....streamlit.app`.

---

## Configuración

Todo es ajustable por variable de entorno o `settings.yaml`:

| Variable | Default | Descripción |
|----------|---------|-------------|
| `CRYPTO_COINS` | `bitcoin,ethereum,solana,cardano,polkadot` | Monedas a seguir |
| `CRYPTO_VS_CURRENCY` | `usd` | Moneda de cotización |
| `CRYPTO_HISTORICAL_DAYS` | `30` | Días de historial a ingestar |
| `CRYPTO_QUALITY_MAX_NULL_PCT` | `0.05` | Umbral máximo de nulos por columna |
| `CRYPTO_QUALITY_MIN_PRICE` | `0.0` | Precio mínimo aceptable |
| `NVIDIA_MODEL` | `Nemotron 3.5 Bolt E4B` | Modelo para el analista IA |
| `NVIDIA_API_KEY` | — | Clave de NVIDIA NIM para el analista IA |

---

## Habilidades demostradas

Este proyecto está diseñado como evidencia técnica para un perfil de ingeniero de datos:

- **Ingeniería de datos**: arquitectura Medallion, particionamiento, formatos columna (Parquet).
- **Calidad de datos**: validaciones de esquema, nulos, rangos y duplicados antes de escribir en Silver.
- **Modelado analítico**: SQL con ventanas (`ROW_NUMBER`), CTEs y KPIs derivados en DuckDB.
- **Orquestación**: CLI unificada, pipeline secuencial con aborto ante errores, CI/CD en GitHub Actions.
- **API de datos**: FastAPI sobre Parquet sin servidor de base de datos externo.
- **Visualización**: Streamlit + Plotly con gráficos interactivos y tarjetas KPI.
- **Contenedores**: Docker y docker-compose para reproducibilidad.
- **Pruebas**: `pytest` con cobertura de ingesta, transformación y calidad de datos.
- **Configuración 12-factor**: variables de entorno y `settings.yaml`, nada hardcodeado.

---

## Licencia

MIT License. Ver [LICENSE](LICENSE).
