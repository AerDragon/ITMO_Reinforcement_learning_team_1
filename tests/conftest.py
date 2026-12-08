from __future__ import annotations

import pytest

from scripts import run_experiment


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "sandbox: needs a working bubblewrap sandbox (Linux)")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip sandbox tests with an explicit reason where bubblewrap cannot run."""
    sandbox_items = [item for item in items if "sandbox" in item.keywords]
    if not sandbox_items:
        return
    available, reason = run_experiment.sandbox_available()
    if available:
        return
    skip = pytest.mark.skip(reason=f"sandbox unavailable: {reason}")
    for item in sandbox_items:
        item.add_marker(skip)
