## Setup

```bash
cd casestudy
brew install python@3.11 postgresql
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
brew install node
cd frontend
npm install
```

### Configure environment
Start Postgres if needed.

```bash
python -m backend.initdb #initialise db
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000 # start backend
cd frontend
npm run dev

# uvicorn app.main:app --reload
```
Frontend: http://localhost:5173
Backend: http://localhost:8000
API Docs Swagger: http://127.0.0.1:8000/docs

## Endpoints
- `POST /load-data`: upload CSV (columns: partner, country, product_name, payment_method, months, currency, price, start_date)
- `POST /load-record`: send one JSON record with the same fields as above
- `POST /compute-dq`: run data quality checks and store results
- `POST /detect-anomalies`: detect anomalies over prices and return a base64 PNG
- `GET /harmonise-product`: fuzzy match a name against product reference

## Examples
```bash
# Upload a CSV
curl -X POST -F 'file=@dataset/Partner A.csv' http://127.0.0.1:8000/load-data

# Load a single record
curl -X POST http://127.0.0.1:8000/load-record \
  -H 'Content-Type: application/json' \
  -d '{
    "partner":"Partner A",
    "country":"GB",
    "product_name":"Widget Pro",
    "payment_method":"monthly",
    "months":12,
    "currency":"gbp",
    "price":29.99,
    "start_date":"2025-01-01"
  }'

# Compute data quality
curl -X POST http://127.0.0.1:8000/compute-dq

# Detect anomalies
curl -X POST http://127.0.0.1:8000/detect-anomalies

# Harmonise product
curl 'http://127.0.0.1:8000/harmonise-product?name=Widget%20Pro&k=3'
```

## Notes on the data model
- `pricing_records` reconciles sources with standardised `product_id`, `product_name`, and flexible `payment_terms` JSON to avoid sparse columns.
- Temporal tracking via `valid_from`, `valid_to`, and `ingested_at`.
- Data quality results stored in `dq_output`; failing rows captured in `bad_records`.


Data Model: How does your data model adjust when new partner store data are inducted?
read
clean, harmonise, store

Data Quality: Design an error handling and data quality strategy which may involve business users to perform correction action


Scaling: How would you modify your POST /load-data endpoint to handle 1 million records efficiently?