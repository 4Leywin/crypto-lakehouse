# Documentación técnica: capa Silver (`src/transform_silver.py`)

## Propósito

Este módulo implementa la **capa Silver** del data lakehouse cripto siguiendo la
arquitectura medallion (Bronze → Silver → Gold). Su responsabilidad es consumir
los archivos JSON crudos generados por la capa Bronze (`src/extract.py`), curarlos,
estandarizar su esquema, castear tipos, normalizar textos y fechas, eliminar
duplicados y persistir el resultado en **Apache Parquet particionado** en
`data/silver/`.

## Estructura del archivo

| Sección | Contenido |
|---|---|
| Importes y logging | Configuración de `logging` con prefijo `(Silver)` |
| Rutas | `BRONZE_DIR` y `SILVER_DIR` |
| Esquema | `COLUMN_MAPPING` y `NUMERIC_FLOAT_COLS` |
| Funciones | `load_bronze_payloads`, `curate_silver_dataframe`, `write_silver_parquet`, `run_silver_pipeline` |
| Punto de entrada | Bloque `if __name__ == "__main__"` |

## Flujo de datos

```
Bronze (JSON crudos en data/bronze/)
    │
    ▼
load_bronze_payloads()
    ├─ Busca *.json de forma recursiva
    ├─ Aplana records + inyecciona metadata (extracted_at_utc, data_source)
    └─ Devuelve pd.DataFrame crudo
    │
    ▼
curate_silver_dataframe(df_raw)
    ├─ Selecciona y renombra columnas (COLUMN_MAPPING)
    ├─ Normaliza textos (coin_id, symbol, name, data_source)
    ├─ Castea numéricos seguros (float64 / int32)
    ├─ Normaliza fechas a UTC (api_last_updated, extracted_at_utc)
    ├─ Filtra registros sin clave primaria o timestamp válido
    ├─ Deduplica por (coin_id, api_last_updated) manteniendo el más reciente
    └─ Devuelve pd.DataFrame curado
    │
    ▼
write_silver_parquet(df_silver)
    ├─ Convierte a pa.Table
    ├─ Escribe Parquet particionado por coin_id
    ├─ Compresión snappy
    └─ Overwrite idempotente (delete_matching)
    │
    ▼
data/silver/coin_id=<moneda>/part-0.parquet
```

## Detalle de funciones

### `load_bronze_payloads() -> pd.DataFrame`

Lee todos los archivos JSON de `data/bronze/**/*.json` y los aplana en un solo
DataFrame.

**Pasos:**
1. Busca archivos JSON de forma recursiva y ordenada.
2. Si no hay archivos, lanza `FileNotFoundError` pidiendo ejecutar primero
   `python -m src.extract`.
3. Para cada archivo:
   - Parsea el JSON (UTF-8).
   - Extrae `metadata` (`extracted_at_utc`, `source`).
   - Extrae `records` (lista de diccionarios crudos).
   - Inyecta en cada registro las columnas de trazabilidad `extracted_at_utc`
     y `data_source`.
   - Si un archivo está corrupto o no legible (`JSONDecodeError`, `OSError`),
     se omite con un aviso en logs y se continúa.
4. Si no hay registros válidos al final, lanza `ValueError`.
5. Retorna el `pd.DataFrame` aplanado.

### `curate_silver_dataframe(df_raw: pd.DataFrame) -> pd.DataFrame`

Aplica selección de esquema, casteo de tipos, normalización y deduplicación.

**Pasos:**
1. **Selección de columnas:** conserva solo las columnas de `COLUMN_MAPPING`
   presentes en el DataFrame, más `extracted_at_utc` y `data_source`.
2. **Renombrado:** aplica `COLUMN_MAPPING` para pasar de nombres de CoinGecko
   al esquema analítico Silver.
3. **Normalización de texto:**
   - `coin_id`: strip + minúsculas.
   - `symbol`: strip + mayúsculas (ej. BTC, ETH).
   - `name`: strip.
   - `data_source`: strip.
4. **Casteo numérico seguro:**
   - Columnas de `NUMERIC_FLOAT_COLS` → `pd.to_numeric(errors="coerce")`,
     rellena `NaN` con `0.0`, castea a `float64`.
   - `market_cap_rank` → `pd.to_numeric(errors="coerce")`, rellena con `0`,
     castea a `int32`.
5. **Normalización temporal UTC:**
   - `api_last_updated` y `extracted_at_utc` → `pd.to_datetime(utc=True,
     errors="coerce")`.
6. **Filtrado:** descarta filas donde `coin_id` o `api_last_updated` sea `NaN`.
7. **Deduplicación idempotente:** ordena por `extracted_at_utc` ascendente y
   elimina duplicados por `["coin_id", "api_last_updated"]` con `keep="last"`,
   conservando la extracción más reciente.

### `write_silver_parquet(df_silver: pd.DataFrame) -> None`

Persiste el DataFrame curado en Parquet particionado.

**Pasos:**
1. Crea `SILVER_DIR` si no existe.
2. Convierte a `pa.Table` sin índice de pandas (`preserve_index=False`).
3. Escribe con `pq.write_to_dataset`:
   - `root_path=SILVER_DIR`
   - `partition_cols=["coin_id"]` → carpetas `coin_id=bitcoin/`, etc.
   - `compression="snappy"`
   - `existing_data_behavior="delete_matching"` → sobrescribe particiones
     existentes (idempotente).

### `run_silver_pipeline() -> None`

Orquesta las tres funciones anteriores en orden:
`load_bronze_payloads` → `curate_silver_dataframe` → `write_silver_parquet`.

### Bloque `__main__`

Ejecuta `run_silver_pipeline()`. Si ocurre cualquier excepción, loguea el error
crítico con traza completa (`exc_info=True`) y termina con `SystemExit(1)`.

## Esquema de salida (Silver)

| Columna | Tipo | Descripción |
|---|---|---|
| `coin_id` | string | ID de la moneda (minúsculas, normalizado) |
| `symbol` | string | Símbolo (mayúsculas, ej. BTC) |
| `name` | string | Nombre completo |
| `price_usd` | float64 | Precio actual en USD |
| `market_cap_usd` | float64 | Capitalización de mercado en USD |
| `market_cap_rank` | int32 | Rango por capitalización |
| `total_volume_usd` | float64 | Volumen total 24h en USD |
| `high_24h_usd` | float64 | Máximo de las últimas 24h en USD |
| `low_24h_usd` | float64 | Mínimo de las últimas 24h en USD |
| `price_change_24h_usd` | float64 | Cambio absoluto 24h en USD |
| `price_change_pct_24h` | float64 | Cambio porcentual 24h |
| `api_last_updated` | datetime64[ns, UTC] | Timestamp de la API (UTC) |
| `extracted_at_utc` | datetime64[ns, UTC] | Timestamp de extracción (UTC) |
| `data_source` | string | Origen de los datos |

## Estructura de archivos en disco

```
data/silver/
├── coin_id=bitcoin/
│   └── part-0.parquet
├── coin_id=ethereum/
│   └── part-0.parquet
├── coin_id=solana/
│   └── part-0.parquet
├── coin_id=cardano/
│   └── part-0.parquet
└── coin_id=polkadot/
    └── part-0.parquet
```

## Requisitos (`requirements.txt`)

```
requests>=2.31.0
tenacity>=8.2.0
pandas>=2.2.0
pyarrow>=15.0.0
```

- `pandas`: manipulación tabular, cast de tipos y normalización.
- `pyarrow`: escritura de Parquet particionado.

## Idempotencia

El pipeline es idempotente gracias a dos mecanismos:

1. **Deduplicación:** al curar, se conservan solo los registros más recientes por
   `(coin_id, api_last_updated)`, eliminando redundancias.
2. **Escritura Parquet:** `existing_data_behavior="delete_matching"` sobrescribe
   las particiones existentes en lugar de acumular datos.

Ejecutar el módulo múltiples veces sobre los mismos archivos Bronze produce el
mismo resultado en Silver.

## Ejecución

Desde la raíz del proyecto:

```bash
python -m src.transform_silver
```

Requiere que previamente se haya ejecutado la capa Bronze para que existan
archivos JSON en `data/bronze/`:

```bash
python -m src.extract
```

## Registro de ejecución (logs)

El módulo emite logs con el formato:

```
%(asctime)s [%(levelname)s] (Silver) %(message)s
```

Ejemplos de mensajes esperados:

- `Cargados N registros crudos desde M archivo(s).`
- `Deduplicación aplicada: N registro(s) redundante(s) eliminado(s).`
- `Capa Silver materializada en 'data/silver' (N filas únicas).`
- `Omitiendo archivo corrupto o ilegible '...': ...` (advertencia, no falla)

## Licencia

MIT License. Ver `LICENSE` en la raíz del repositorio.
