# Pharmacy inventory DW and DSS

A data warehouse and decision support system (DSS) for the inventory of one retail pharmacy, covering 2023 to 2025.

The warehouse turns the pharmacy's sales and stock ledger into clean daily marts. The DSS (package `mms`) reads those marts and helps three people make their weekly and daily decisions:

| Role | Decision the DSS supports |
|---|---|
| Purchaser | Which products to review for replenishment this week, how much to order, and why |
| Counter staff | What to move from the storeroom to the dispensary shelf today |
| Owner | Which ordering policy to use, whether the risk model can be trusted, and what the team decided |

The DSS suggests; people decide. It never places orders or moves stock. Every number on screen can be traced back to its evidence: stock and sales history, the formula behind an order quantity, and the factors behind a risk score.

## How it fits together

```
CSV export ─(optional)─► PostgreSQL OLTP ─► ClickHouse raw ─► dbt: staging → intermediate → marts ─► MMS
                                                                                                   ├─ Streamlit app (three role pages)
                                                                                                   ├─ HTML/JS web app (inventory-mms serve)
                                                                                                   └─ CLI (train, backtest, simulate, plan)
```

The models inside MMS work as a chain:

1. **Demand.** The average daily sales over the last 90 days (MA90).
2. **Days of supply.** Available stock divided by MA90.
3. **Risk.** A gradient-boosted model scores the chance of running short in the next 14 days. The score is used to rank products. It is not a calibrated probability.
4. **Order quantity.** A service-level policy (negative binomial demand) or a days-of-coverage policy turns demand and stock into a suggested quantity, with an optional unit budget.
5. **Ranking.** Products are ranked by risk, by revenue at risk, or by days of supply. The app can show several rankings side by side on the same data.

## Quick start

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), Docker and Docker Compose.

**1. Install and start the databases**

```bash
uv sync --locked
docker compose -p inventory-dw-dss -f infra/docker-compose.yml up -d --wait
```

**2. Refresh the warehouse.** This step assumes PostgreSQL is already loaded (see [Source data](#source-data)).

```bash
uv run --locked inventory-dw-dss load raw
uv run --locked inventory-dw-dss transform
```

**3. Train the risk model**

```bash
uv run --locked --extra mms inventory-mms train --dates 2023-04-03..2025-05-12 \
  --output artifacts/shortfall-h14-v1 --version shortfall-h14-v1
```

**4. Open the app**

```bash
MMS_ARTIFACT_PATH=artifacts/shortfall-h14-v1/histgb.joblib \
MMS_MANIFEST_PATH=artifacts/shortfall-h14-v1/manifest.json \
  uv run --locked --extra ui streamlit run src/inventory_dw_dss/mms/app.py
```

Open http://localhost:8501 and sign in with one of the demo accounts below. Each account opens its own page.

| Username | Password | Page |
|---|---|---|
| `muahang` | `muahang@2025` | Purchaser: weekly order plan |
| `quay` | `quay@2025` | Counter staff: shelf replenishment |
| `chunhathuoc` | `chunhathuoc@2025` | Owner: policy, model reliability, team decisions |

The demo accounts are for local use only. Sign-in chooses the page and records who made each decision; it is not a hardened security layer. For real use, create your own accounts file:

```bash
uv run --locked --extra mms inventory-mms add-user --users config/mms-users.json \
  --username <name> --role purchaser   # role: purchaser, counter or owner
```

Then point `MMS_USERS_PATH` at it. The file `config/mms-users.json` is ignored by Git.

## Configuration

The app reads these environment variables:

| Variable | Required | Purpose |
|---|---|---|
| `MMS_ARTIFACT_PATH` | Yes | Trained risk model (`histgb.joblib`) |
| `MMS_MANIFEST_PATH` | Yes | Model manifest: training cutoff, features, horizon |
| `MMS_USERS_PATH` | No | Accounts file. Defaults to `config/mms-users.demo.json` |
| `MMS_DECISIONS_PATH` | No | SQLite file for saved decisions. Defaults to `reports/mms-decisions.sqlite` |
| `MMS_EVALUATION_PATH` | No | Backtest results shown on the owner page, from `inventory-mms backtest` |
| `MMS_SIMULATION_PATH` | No | Policy replay results shown on the owner page, from `inventory-mms simulate-policy` |

ClickHouse connection settings are documented in [infra](infra/README.md).

## Repository layout

| Path | Contents |
|---|---|
| `src/inventory_dw_dss/oltp_ingestion/` | Load the source CSVs into PostgreSQL ([guide](src/inventory_dw_dss/oltp_ingestion/README.md)) |
| `src/inventory_dw_dss/` | Copy PostgreSQL into ClickHouse raw ([guide](src/inventory_dw_dss/README.md)) |
| `transform/dbt/` | Staging, intermediate and mart models with data tests ([guide](transform/dbt/README.md)) |
| `src/inventory_dw_dss/mms/` | Risk model, order policies, metrics, Streamlit app and CLI ([guide](src/inventory_dw_dss/mms/README.md)) |
| `ui/` | HTML/JS front end served by `inventory-mms serve` |
| `config/` | Demo accounts |
| `infra/` | Docker Compose for PostgreSQL and ClickHouse |
| `docs/` | [Data model](docs/data-model.md), [semantics](docs/data-semantics.md), [DSS handover](docs/dss-handover.md), [evaluation on real data](docs/mms-real-data-evaluation.md) |
| `tests/` | Test suites ([overview](tests/README.md)) |

## Source data

The original exports come from the [Mendeley Data archive (version 2)](https://data.mendeley.com/public-api/zip/w6zjtdjk9m/download/2). The files are larger than GitHub allows, so they are not in Git. Extract the sales and stock files to `data/raw/sales_raw.csv` and `data/raw/stock_raw.csv` without changing their contents or `RowNumber` values. They are only needed to initialize PostgreSQL.

## Key terms

| Term | Meaning |
|---|---|
| Dispensary / storeroom | The shelf customers buy from (Apotek) / the back stock (Gudang Obat 1) |
| Available stock | Dispensary plus storeroom at the end of the day. Order quantities are based on it |
| MA90 | Units sold in the last 90 days divided by 90. Used as the demand forecast |
| Days of supply | Available stock divided by MA90. Assumes a constant sales rate and no deliveries |
| Pharmacy shortfall | Sales over the next h days reach the available stock, so the pharmacy runs out without a purchase |
| Service level | The probability that stock covers demand until the next delivery |
| UOM | Unit of measure. Sales lines are converted to the product's stock unit through a governed mapping |

Metric definitions (Precision@K, lift, ROC-AUC, WAPE, fill rate) are in the [MMS guide](src/inventory_dw_dss/mms/README.md#metrics).

## Limits of the data

- Recorded sales understate demand on days the product was out of stock.
- Supplier delays and true lost demand cannot be inferred from sales and stock history alone.
- Historical evaluation uses only dates after the model's training cutoff. It shows how well the model detected past shortages, not that a policy prevents them.
- Products with too little history are flagged as "data unknown" instead of being scored.

## Tests

[tests/README.md](tests/README.md) lists every suite. The quick checks are:

```bash
uv run --locked inventory-dw-dss transform                    # dbt models and data tests
uv run --locked --extra ui --group dev pytest tests/mms       # MMS, no database needed
```

An optional ClickHouse web UI is available at http://localhost:3488:

```bash
docker compose -p inventory-dw-dss -f infra/docker-compose.yml up -d --no-deps ch-ui
```
