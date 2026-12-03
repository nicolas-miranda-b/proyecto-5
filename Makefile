# Usa el entorno local si existe (python3.12 -m venv .venv); si no, el python del sistema (CI).
PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python)

.PHONY: instalar check reproducir build report web

instalar:
	python3.12 -m venv .venv
	.venv/bin/pip install -e ".[dev]"

## Lint, formato, tipos y pruebas. Las pruebas usan escenarios chicos y tardan segundos.
check:
	$(PY) -m ruff format --check src tests
	$(PY) -m ruff check src tests
	$(PY) -m mypy
	$(PY) -m pytest

## Todas las cifras, figuras, el bloque de cifras del README y los JSON de la página, desde cero
## (unos tres minutos).
reproducir: build report web

build:
	$(PY) -m ruteo build

report:
	$(PY) -m ruteo report

web:
	$(PY) -m ruteo export-web
