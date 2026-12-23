PY ?= python3
SEED ?= 42
BIN = .venv/bin

LAG ?= 20

.PHONY: blackout bench setup train data run test

setup:
	$(PY) -m venv .venv
	$(BIN)/pip install -r requirements.txt
	$(BIN)/pip install --no-deps --no-build-isolation -e .

data:
	$(BIN)/python -m fireline.io.build

train:
	$(BIN)/python -m fireline.models.train --seed $(SEED)

bench:
	$(BIN)/python -m fireline.bench --seed $(SEED)

run:
	$(BIN)/python -m fireline.api.server --seed $(SEED)

test:
	$(BIN)/python -m pytest -q

blackout:
	$(BIN)/python -m fireline.blackout.run --seed $(SEED) --lag-min $(LAG)

band:
	$(BIN)/python -m fireline.blackout.band --seed $(SEED)

results:
	$(BIN)/python -m fireline.report
