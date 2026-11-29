import importlib

import pytest

SUBPACKAGES = ["gating", "storage", "settings", "api", "analyzers", "models", "testing"]


@pytest.mark.parametrize("name", SUBPACKAGES)
def test_subpackage_imports(name):
    assert importlib.import_module(f"coach.{name}") is not None
