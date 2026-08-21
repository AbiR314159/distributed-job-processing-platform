WORKERS ?= 3
.PHONY: test up down logs benchmark

test:
	python -m pytest -q

up:
	docker compose up -d --build --scale worker=$(WORKERS)

down:
	docker compose down -v --remove-orphans

logs:
	docker compose logs -f

benchmark:
	python scripts/benchmark.py --jobs 12 --seconds 0.5 --output benchmark_local.json
