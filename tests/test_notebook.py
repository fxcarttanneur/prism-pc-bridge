"""Executes ``notebooks/01_pc_combined_ratio_walk.ipynb`` headless and guards its single-source-of-truth rule.

The notebook carries its own assertions (all control gates pass, the FY walk ties, the Commercial Liability
Loss Component is recognised and fully reversed, cumulative profit is basis-invariant), so running every
code cell is a regression test of the narrative as well as of the code.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import json
import os
import re
from pathlib import Path

import pytest

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "01_pc_combined_ratio_walk.ipynb"


def _cells(kind: str) -> list[str]:
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == kind]


def test_markdown_has_no_hardcoded_figures() -> None:
    """Single source of truth: financial figures in prose must come from code, never be typed into markdown cells."""
    pattern = re.compile(r"\d[\d,']*(\.\d+)?\s?(%|bp\b)|CHF\s?\d")
    offenders = [m.group(0) for text in _cells("markdown") for m in pattern.finditer(text)]
    assert not offenders, f"hardcoded figures in notebook markdown: {offenders}"


def test_notebook_executes(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("IPython")
    os.environ.setdefault("MPLBACKEND", "Agg")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    monkeypatch.setattr(plt, "show", lambda *a, **k: plt.close("all"))
    monkeypatch.chdir(NOTEBOOK.parent)
    ns: dict = {"__name__": "__notebook__"}
    for i, src in enumerate(_cells("code")):
        try:
            # The setup cell awaits piplite in the browser (JupyterLite); compile it as IPython does.
            code = compile(src, f"{NOTEBOOK.name}[code cell {i}]", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
            result = eval(code, ns)
            if inspect.iscoroutine(result):
                asyncio.run(result)
        except Exception as exc:  # pragma: no cover - surfaced as the test failure
            raise AssertionError(f"notebook code cell {i} failed: {exc!r}") from exc
    plt.close("all")
