.PHONY: venv install run test ingest

install:
	pip install -r requirements.txt

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

test:
	pytest -q

ingest:
	python scripts/ingest_duckdb.py --csv data/traffic_data.csv --db data/traffic.duckdb --table traffic_accidents --encoding cp949