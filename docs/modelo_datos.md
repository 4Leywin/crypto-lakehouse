# Modelo de Datos — Capa Gold

Este documento detalla el esquema, las fórmulas y el SQL utilizado para materializar la capa Gold del Crypto Lakehouse.

## 1. Esquema de salida: `gold_market_snapshot`

La tabla contiene una fila por criptomoneda (último snapshot disponible) con métricas de negocio calculadas.

| Columna | Tipo | Descripción | Origen |
|---------|------|-------------|--------|
| `market_cap_rank` | INTEGER | Rango por capitalización de mercado | Silver |
| `symbol` | VARCHAR | Ticker del activo (BTC, ETH, …) | Silver |
| `name` | VARCHAR | Nombre completo del activo | Silver |
| `price_usd` | DOUBLE | Precio actual en USD | Silver |
| `market_cap_usd` | DOUBLE | Capitalización de mercado en USD | Silver |
| `total_volume_usd` | DOUBLE | Volumen de negociación 24h en USD | Silver |
| `price_change_pct_24h` | DOUBLE | Cambio porcentual de precio en 24h | Silver |
| `spread_24h_usd` | DOUBLE | Diferencia entre máximo y mínimo del día | Calculado |
| `intraday_volatility_pct` | DOUBLE | Volatilidad intradía porcentual | Calculado |
| `turnover_ratio` | DOUBLE | Ratio de liquidez (volumen / market cap) | Calculado |
| `last_snapshot_time` | TIMESTAMP | Timestamp del último snapshot | Silver |

## 2. KPIs derivados (fórmulas SQL)

```sql
-- Diferencia absoluta entre máximo y mínimo de las últimas 24h
ROUND(high_24h_usd - low_24h_usd, 4) AS spread_24h_usd

-- Volatilidad intradía porcentual: ((High - Low) / Low) * 100
ROUND(
    CASE
        WHEN low_24h_usd > 0 THEN ((high_24h_usd - low_24h_usd) / low_24h_usd) * 100
        ELSE 0.0
    END, 2
) AS intraday_volatility_pct

-- Ratio de liquidez / rotación: Volumen 24h dividido entre Capitalización
ROUND(
    CASE
        WHEN market_cap_usd > 0 THEN (total_volume_usd / market_cap_usd)
        ELSE 0.0
    END, 4
) AS turnover_ratio
```

## 3. Lógica de deduplicación temporal

Se utiliza `ROW_NUMBER()` para conservar únicamente el registro más reciente por moneda:

```sql
ROW_NUMBER() OVER (
    PARTITION BY coin_id
    ORDER BY api_last_updated DESC, extracted_at_utc DESC
) AS rn
```

Solo se selecciona `WHERE rn = 1`, garantizando que no haya duplicados históricos por activo.

## 4. Script de materialización

El modelo se ejecuta mediante `src/model_gold.py`:

1. Crea vista virtual `v_silver_markets` sobre los Parquet de Silver con `hive_partitioning = true`.
2. Ejecuta la consulta CTE con `ROW_NUMBER()` y crea la tabla `gold_market_snapshot`.
3. Exporta la tabla a `data/gold/gold_market_snapshot.parquet` (formato Parquet, compresión Snappy).
4. También persiste la base DuckDB en `data/gold/analytics.duckdb`.

## 5. Ejemplo de consulta analítica

```sql
-- Top 3 monedas por volatilidad intradía
SELECT symbol, price_usd, intraday_volatility_pct, turnover_ratio
FROM gold_market_snapshot
ORDER BY intraday_volatility_pct DESC
LIMIT 3;

-- Monedas con volumen 24h superior al 5% de su market cap (alta liquidez)
SELECT symbol, turnover_ratio
FROM gold_market_snapshot
WHERE turnover_ratio > 0.05
ORDER BY turnover_ratio DESC;
```

## 6. Relación con capas anteriores

```
Bronze (JSON crudo)
    │
    ▼
Silver (Parquet particionado por coin_id)
    │
    ▼
Gold (Último snapshot por moneda + KPIs derivados)
    │
    ├─► analytics.duckdb (consultas SQL ad-hoc)
    └─► gold_market_snapshot.parquet (consumo por Streamlit / API / BI)
```
