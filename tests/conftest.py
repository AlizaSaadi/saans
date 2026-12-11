"""Shared test setup: the model scripts live in scripts/, so put that folder on the import path."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="session")
def known_answer():
    """Run the three made-up worlds once and share the results between tests."""
    import model_known_answer as ka
    return {key: ka.run(case) for key, case in ka.CASES.items()}
