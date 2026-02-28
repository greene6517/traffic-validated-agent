Traffic Validated Agent
=======================

A safety-first NL→SQL API for exploring a large traffic accident dataset.
It converts a Korean question to SQL (Ollama), validates the SQL (read-only), runs it on DuckDB,
and can optionally return a product-style Korean answer sentence.

Main features
-------------
- DuckDB-backed dataset (CSV -> DuckDB)
- FastAPI endpoints:
  - GET  /health
  - GET  /schema
  - POST /query
    - sql: run direct SQL (validated)
    - question: NL -> SQL (planner) -> validate -> execute
    - include_answer=true: generate a user-facing answer from the executed result

Tech stack
----------
Python, FastAPI/Uvicorn, DuckDB, sqlglot, Ollama

Setup
-----
1) Install
   pip install -r requirements.txt

2) Configure
   cp .env.example .env
   (edit DB_PATH, TABLE_NAME, OLLAMA_HOST, OLLAMA_MODEL)

Ingest data
-----------
python scripts/ingest_duckdb.py --csv data/traffic_data.csv --db data/traffic.duckdb --table traffic_accidents --encoding cp949

(Optional) Build data dictionary
-------------------------------
python scripts/profile_dictionary.py --db data/traffic.duckdb --table traffic_accidents --out app/resources/data_dictionary.json --topk 15

Run server
----------
uvicorn app.main:app --reload
Swagger: http://127.0.0.1:8000/docs
