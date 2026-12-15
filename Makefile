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
	$(VENV)/bin/hangwatch analyze samples/incident_bugs \
		--binary samples/incident_bugs/bin/hangwatchd \
		--binary samples/incident_bugs/bin/mutex_demo \
		--html reports/demo.html --offline ; test $$? -eq 2
	$(VENV)/bin/hangwatch analyze samples/incident_fixed --offline
	$(VENV)/bin/hangwatch verify samples/incident_bugs samples/incident_fixed --html reports/verify.html
	$(VENV)/bin/hangwatch verify samples/incident_inversion samples/incident_inversion_fixed --html reports/verify_inversion.html
	$(VENV)/bin/hangwatch verify samples/incident_orphan samples/incident_orphan_fixed --html reports/verify_orphan.html
	@echo "========================================"
	@echo "HANGWATCH JUDGE CHECK: PASS"
	@echo "Reports written to reports/demo.html and reports/verify.html"
	@echo "========================================"

clean:
	rm -rf reports .pytest_cache .coverage htmlcov
