"""Shared fixtures: one deterministic synthetic dataset and one close run per test session."""

from __future__ import annotations

from pathlib import Path

import pytest

from prism_pc.bridge_reconciler import CloseResult, run_close
from prism_pc.data_generator import generate


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("synthetic")
    generate(out)
    return out


@pytest.fixture(scope="session")
def close(data_dir: Path) -> CloseResult:
    return run_close(data_dir)
