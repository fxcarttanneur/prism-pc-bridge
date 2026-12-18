"""Guards the GitBook documentation in ``docs/`` (single source of truth).

* every generated figure block is current with the code;
* no financial figure is typed into the prose outside a generated block;
* every control gate, exception and documented test exists, and every internal link resolves.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

from prism_pc import assumptions as A
from prism_pc import exceptions
from prism_pc.bridge_reconciler import CloseResult
from prism_pc.controls import CONTROL_STAGES
from prism_pc.docs_figures import BLOCK_RE, BLOCKS, fill, render_blocks

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGES = sorted(DOCS.glob("*.md"))
FIGURE = re.compile(r"\d[\d,']*(\.\d+)?\s?(%|bp\b)|CHF\s?\d|\d+(\.\d+)?\s?(M|bn|million|billion)\b")


@pytest.fixture(scope="module")
def blocks(close: CloseResult) -> dict[str, str]:
    return render_blocks(close)


def _prose(text: str) -> str:
    """Text outside generated blocks, without fenced code."""
    text = BLOCK_RE.sub("", text)
    return re.sub(r"```.*?```", "", text, flags=re.S)


def test_docs_exist() -> None:
    expected = {"SUMMARY.md", "README.md", "01-executive-summary.md", "02-combined-ratio-bridge-math.md",
                "03-expense-attribution-prism17.md", "04-pc-valuation-paa-lic.md", "05-close-acceleration-dag.md",
                "06-ai-governance-controls.md",
                "07-q1-q4-case-study.md", "appendix-a-data-schema.md", "appendix-b-control-assertions.md",
                "appendix-c-references.md"}
    assert expected <= {p.name for p in PAGES}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_generated_figures_are_current(page: Path, blocks: dict[str, str]) -> None:
    text = page.read_text(encoding="utf-8")
    assert fill(text, blocks) == text, f"{page.name} is stale: run `python -m prism_pc.docs_figures`"


def test_every_block_is_used_and_known() -> None:
    used = {m.group("key") for p in PAGES for m in BLOCK_RE.finditer(p.read_text(encoding="utf-8"))}
    assert used == set(BLOCKS)
    begins = sum(len(re.findall(r"<!-- BEGIN GENERATED: [a-z0-9-]+ -->", p.read_text(encoding="utf-8"))) for p in PAGES)
    assert begins == sum(len(BLOCK_RE.findall(p.read_text(encoding="utf-8"))) for p in PAGES), "unbalanced markers"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_prose_has_no_hardcoded_figures(page: Path) -> None:
    offenders = [m.group(0) for m in FIGURE.finditer(_prose(page.read_text(encoding="utf-8")))]
    assert not offenders, f"hardcoded figures in {page.name}: {offenders}"


def test_appendix_b_specifies_every_control_and_exception() -> None:
    text = (DOCS / "appendix-b-control-assertions.md").read_text(encoding="utf-8")
    for cid, stage in CONTROL_STAGES.items():
        assert f"## {cid} {stage}".lower() in text.lower(), cid
    for name in ("TrialBalanceError", "AllocationConservationError", "ValuationTieOutError", "BridgeTieOutError"):
        assert hasattr(exceptions, name) and f"`{name}`" in text


def test_documented_tests_exist() -> None:
    names = set()
    for p in (ROOT / "tests").glob("test_*.py"):
        names |= set(re.findall(r"^def (test_\w+)", p.read_text(encoding="utf-8"), flags=re.M))
    cited = {n for p in PAGES for n in re.findall(r"\b(test_\w+)\b", p.read_text(encoding="utf-8"))}
    cited -= {p.stem for p in (ROOT / "tests").glob("test_*.py")}
    assert cited and cited <= names, sorted(cited - names)


def test_internal_links_resolve() -> None:
    for page in PAGES:
        for target in re.findall(r"\]\(([^)#\s]+\.(?:md|py))(?:#[^)]*)?\)", page.read_text(encoding="utf-8")):
            if target.startswith("http"):
                continue
            assert (page.parent / target).resolve().exists(), f"{page.name}: broken link {target}"


def test_quarterly_triangle_reconciles_to_claims_postings(close: CloseResult) -> None:
    """Appendix A states that the quarterly triangle reconciles to account 4000."""
    tri = close.inputs.triangles
    q = tri[tri["granularity"] == "quarterly"]
    latest = q.sort_values("development_period").groupby(["lob", "accident_period"])["paid_cum"].last()
    gl = close.inputs.gl
    paid = gl[gl["account"] == A.CLAIMS_ACCOUNT].groupby(["lob", "accident_period"])["amount_chf"].sum()
    pd.testing.assert_series_equal(latest.sort_index(), paid.sort_index(), check_names=False, atol=0.005)
