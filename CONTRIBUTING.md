# Contributing to Hangwatch

## Development Setup

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Quality Gates

Every pull request must pass all four gates plus the size/complexity audit:

```bash
ruff format --check .
ruff check .
mypy --strict hangwatch
pytest --cov=hangwatch --cov-fail-under=90
```

Code limits enforced in `hangwatch/`:
- Max file length: 250 lines
- Max function length: 40 lines
- Max cyclomatic complexity: 10
- Zero `# noqa` or `# type: ignore` suppressions
- Never recommend discontinued QNX 8.0 APS in fix text

## Adding a New Diagnostic Rule

1. Create a module under `hangwatch/rules/<name>.py`.
2. Implement a pure function following the rule interface:

```python
from hangwatch.model import Finding, RuleConfig, Snapshot


def check_my_rule(snapshot: Snapshot, config: RuleConfig | None = None) -> list[Finding]:
    """Return deterministic findings for ``snapshot``."""
    ...
```

3. Register the rule in `hangwatch/rules/__init__.py`:
   - Thread-state rules go into `_frame_findings` and the single-frame branch of `_evaluate_persistence` so multi-snapshot persistence automatically annotates them.
   - Snapshot-wide rules (logs, CPU, buildfiles) are appended in `run_all()`.
   - If persistent 3/3 occurrences should upgrade `high` -> `critical`, add the `rule_id` to `_UPGRADE_ON_PERSIST`.
4. Add unit tests under `tests/` using real or minimal synthetic snapshots, and verify with `pytest --cov=hangwatch --cov-fail-under=90`.
