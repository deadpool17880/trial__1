PY ?= python3
SEED ?= 42
BIN = .venv/bin

LAG ?= 20

.PHONY: setup data train bench boundary risk run test check audit blackout band results eval

setup:
	$(PY) -m venv .venv
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/python -m pip install -r requirements.txt
	$(BIN)/python -m pip install --no-deps --no-build-isolation -e .
	@echo "Setup done. If this machine has no network, copy a wheel cache and run:"
	@echo "  $(BIN)/python -m pip install --no-index --find-links <wheel-dir> -r requirements.txt"

data:
	$(BIN)/python -m fireline.io.build

train:
	$(BIN)/python -m fireline.models.train --seed $(SEED)

bench:
	$(BIN)/python -m fireline.bench --seed $(SEED)

boundary:
	$(BIN)/python -m fireline.containment --seed $(SEED) --seeds 10

risk:
	$(BIN)/python -m fireline.ignition

run:
	$(BIN)/python -m fireline.api.server --seed $(SEED)

test:
	$(BIN)/python -m pytest -q

check: test audit
	$(BIN)/python -m fireline --steps 2
	$(BIN)/python -m fireline.api.server --help

audit:
	$(BIN)/python scripts/audit_leakage.py

blackout:
	$(BIN)/python -m fireline.blackout.run --seed $(SEED) --lag-min $(LAG)

band:
	$(BIN)/python -m fireline.blackout.band --seed $(SEED)

results:
	$(BIN)/python -m fireline.report

eval:
	$(BIN)/python -m fireline.artifacts.eval_summary

firms:
	$(PY) scripts/firms_ingest.py

cacross:
	$(PY) scripts/ca_crosscheck.py

mission02:
	$(PY) -m pytest -q tests/test_audio.py tests/test_weights.py
