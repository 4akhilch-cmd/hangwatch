.PHONY: judge clean

VENV ?= .venv
PYTHON ?= python3

judge:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -q -e ".[dev]"
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	$(VENV)/bin/mypy --strict hangwatch
	$(VENV)/bin/pytest --cov=hangwatch --cov-fail-under=90
	mkdir -p reports
	$(VENV)/bin/hangwatch analyze samples/demo_live \
		--binary samples/demo_live/bin/hog_demo \
		--binary samples/demo_live/bin/deadlock_demo \
		--html reports/demo.html --offline ; test $$? -eq 2
	$(VENV)/bin/hangwatch analyze samples/healthy --offline
	$(VENV)/bin/hangwatch verify samples/demo_live samples/healthy --html reports/verify.html
	@echo "========================================"
	@echo "HANGWATCH JUDGE CHECK: PASS"
	@echo "Reports written to reports/demo.html and reports/verify.html"
	@echo "========================================"

clean:
	rm -rf reports .pytest_cache .coverage htmlcov
