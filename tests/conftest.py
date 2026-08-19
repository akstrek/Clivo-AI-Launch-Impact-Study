"""
tests/conftest.py
------------------
Shared pytest fixtures. Ensures the repo root is importable (so `import did`,
`import causal_impact`, `import api.main` etc. work regardless of how pytest
is invoked) and centralizes paths to the real committed data/ directory used
by several tests as a data-presence gate.
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DATA_DIR = REPO_ROOT / "data"


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return DATA_DIR
