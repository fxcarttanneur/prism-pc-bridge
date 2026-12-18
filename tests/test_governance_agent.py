"""AI governance gate (deterministic core, probabilistic edge): the model may draft prose and propose reclassifications, but every
figure comes from the audited close, every proposal is re-run through CTL-01..03, and nothing touches the
ledger. No test here calls the network."""

from __future__ import annotations

import copy
import json
import sys
import types
from pathlib import Path

import pytest

from prism_pc import assumptions as A
from prism_pc import governance_agent as G
from prism_pc.bridge_reconciler import CloseResult
from prism_pc.exceptions import CommentaryGroundingError, ReclassificationProposalError

REPO = Path(__file__).resolve().parents[1]
FY = G.FY


@pytest.fixture(scope="module")
def facts(close: CloseResult) -> dict[str, G.Fact]:
    return G.build_facts(close)


def _proposal(close: CloseResult) -> dict[str, str]:
    """A real (quarter, account, cost centre) cell from the GL, moved to another centre."""
    gl = close.inputs.gl
    row = gl[(gl["account_class"] == "expense") & (gl["quarter"] == A.SHOCK_PERIOD)
             & (gl["account"] == "6100") & (gl["cost_center"] == "IT")].iloc[0]
    return {"quarter": row["quarter"], "account": row["account"], "from_cost_center": "IT",
            "to_cost_center": "CLAIMS", "rationale": "Claims system licences booked to IT in 2026Q3."}


def test_fact_pack_matches_bridge(close: CloseResult, facts: dict[str, G.Fact]) -> None:
    fy = close.bridge[(close.bridge["lob"] == "TOTAL") & (close.bridge["period"] == FY)].iloc[0]
    assert facts[f"TOTAL.{FY}.d_disc"].value == pytest.approx(fy["d_disc"], abs=A.TOL_RATIO)
    assert facts[f"TOTAL.{FY}.cr_ifrs17"].text == f"{fy['cr_ifrs17']:.2%}"
    assert len(facts) == len(G.SCOPES) * len(G.PERIOD_LABELS) * len(G.METRICS) + 2


def test_offline_draft_renders_every_placeholder(close: CloseResult) -> None:
    markdown, what_ifs = G.produce(close, G.offline_draft(), "offline template")
    assert "{{" not in markdown and what_ifs == []
    assert G.build_facts(close)[f"TOTAL.{FY}.cr_lgaap"].text in markdown


@pytest.mark.parametrize("body", [
    "The ratio fell to 91.2% this year.",
    "Discounting saved CHF 4m.",
    "A spread of -211 bp.",
])
def test_typed_figures_are_rejected(close: CloseResult, facts: dict[str, G.Fact], body: str) -> None:
    draft = G.offline_draft()
    draft["sections"][0]["body"] = body
    with pytest.raises(CommentaryGroundingError):
        G.validate_draft(draft, facts, close)


def test_unknown_placeholder_is_rejected(close: CloseResult, facts: dict[str, G.Fact]) -> None:
    draft = G.offline_draft()
    draft["sections"][0]["body"] = "Spread {{TOTAL.FY2031.delta_cr}}."
    with pytest.raises(CommentaryGroundingError, match="unknown placeholder"):
        G.validate_draft(draft, facts, close)


def test_regulatory_references_are_allowed(close: CloseResult, facts: dict[str, G.Fact]) -> None:
    draft = G.offline_draft()
    draft["sections"][0]["body"] = ("Under IFRS 17.59(a) acquisition cash flows on Property are expensed, and "
                                    "IFRS 17.B65(e) versus B66(d) sets the boundary; CTL-07 ties the walk in "
                                    f"2026Q3 and {FY} ({{{{TOTAL.{FY}.delta_cr}}}}), FINMA Circular 2023/1, account 6100.")
    G.validate_draft(draft, facts, close)


def test_reclassification_what_if_conserves_and_leaves_ledger_alone(close: CloseResult) -> None:
    gl_before = close.inputs.gl.copy()
    draft = G.offline_draft()
    draft["reclassification_proposals"] = [_proposal(close)]
    markdown, (w,) = G.produce(close, draft, "test")
    assert w["controls_passed"] and w["amount_moved_chf"] > 0
    assert sum(w["bucket_shift_chf"].values()) == pytest.approx(0.0, abs=0.05)
    assert any(abs(v) > 1.0 for v in w["bucket_shift_chf"].values())
    assert "IT → CLAIMS" in markdown
    assert close.inputs.gl.equals(gl_before)


@pytest.mark.parametrize("change", [
    {"account": "4000"},
    {"to_cost_center": "MARKETING"},
    {"to_cost_center": "IT"},
    {"quarter": "2025Q3"},
    {"from_cost_center": "INVESTMENTS", "account": "6400"},
    {"rationale": "Moves CHF 2.1m."},
])
def test_invalid_proposals_are_rejected(close: CloseResult, facts: dict[str, G.Fact], change: dict) -> None:
    draft = G.offline_draft()
    draft["reclassification_proposals"] = [{**_proposal(close), **change}]
    with pytest.raises(ReclassificationProposalError):
        G.validate_draft(draft, facts, close)


def test_verify_detects_hand_edited_figures(close: CloseResult, tmp_path: Path) -> None:
    draft = G.offline_draft()
    draft["reclassification_proposals"] = [_proposal(close)]
    markdown, what_ifs = G.produce(close, draft, "test")
    G.write_outputs(tmp_path, draft, markdown, what_ifs, "test")
    G.verify(close, tmp_path)

    fy_cr = G.build_facts(close)[f"TOTAL.{FY}.cr_ifrs17"].text
    rendered = tmp_path / G.RENDERED_FILE
    rendered.write_text(markdown.replace(fy_cr, "88.88%"), encoding="utf-8")
    with pytest.raises(CommentaryGroundingError):
        G.verify(close, tmp_path)

    rendered.write_text(markdown, encoding="utf-8")
    tampered = copy.deepcopy(what_ifs)
    tampered[0]["bucket_shift_chf"]["B65_MAINT"] += 1000.0
    (tmp_path / G.PROPOSALS_FILE).write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ReclassificationProposalError):
        G.verify(close, tmp_path)


def test_committed_governance_draft_still_ties(close: CloseResult) -> None:
    """A draft merged from an agent PR must keep re-rendering exactly as the close evolves."""
    out = REPO / G.DEFAULT_GOVERNANCE_DIR
    if not (out / G.DRAFT_FILE).exists():
        pytest.skip("no governance draft committed yet")
    G.verify(close, out)


class _FakeStream:
    def __init__(self, text: str) -> None:
        block = types.SimpleNamespace(type="text", text=text)
        self.message = types.SimpleNamespace(stop_reason="end_turn", content=[block])

    def __enter__(self) -> _FakeStream:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_final_message(self) -> types.SimpleNamespace:
        return self.message


def test_model_gets_one_retry_with_gate_errors(close: CloseResult, facts: dict[str, G.Fact],
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    bad = G.offline_draft()
    bad["sections"][0]["body"] = "The ratio is 91.2%."
    replies = [json.dumps(bad), json.dumps(G.offline_draft())]
    calls: list[dict] = []

    def stream(**kwargs: object) -> _FakeStream:
        calls.append(kwargs)
        return _FakeStream(replies[len(calls) - 1])

    client = types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(stream=stream)))
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda: client))

    draft = G.call_claude(G.build_prompt(close, facts), G.DEFAULT_MODEL,
                          validate=lambda d: G.validate_draft(d, facts, close))
    assert draft == G.offline_draft()
    assert len(calls) == 2
    assert "failed the deterministic gate" in calls[1]["messages"][-1]["content"]
    assert calls[0]["output_config"]["format"]["schema"] is G.DRAFT_SCHEMA

    replies[1] = json.dumps(bad)
    calls.clear()
    with pytest.raises(CommentaryGroundingError):
        G.call_claude("x", G.DEFAULT_MODEL, validate=lambda d: G.validate_draft(d, facts, close))


def _fake_claude_code(monkeypatch: pytest.MonkeyPatch, replies: list[dict], calls: list[dict]) -> None:
    import subprocess

    monkeypatch.setattr(G, "claude_code_path", lambda: "/usr/local/bin/claude")

    def run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        system_file = Path(cmd[cmd.index("--system-prompt-file") + 1])
        calls.append({"cmd": cmd, "input": kwargs["input"], "system": system_file.read_text(encoding="utf-8")})
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(replies[len(calls) - 1]), stderr="")

    monkeypatch.setattr(G.subprocess, "run", run)


def test_claude_code_engine_needs_no_api_key(close: CloseResult, facts: dict[str, G.Fact],
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """The local engine shells out to `claude -p` with tools off and the draft schema enforced."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    bad = G.offline_draft()
    bad["sections"][0]["body"] = "The ratio is 91.2%."
    replies = [{"type": "result", "is_error": False, "structured_output": bad},
               {"type": "result", "is_error": False, "result": "```json\n" + json.dumps(G.offline_draft()) + "\n```"}]
    calls: list[dict] = []
    _fake_claude_code(monkeypatch, replies, calls)

    draft = G.draft_with_gate(G.request_claude_code, G.build_prompt(close, facts),
                              lambda d: G.validate_draft(d, facts, close))
    assert draft == G.offline_draft()
    cmd = calls[0]["cmd"]
    assert cmd[:4] == ["/usr/local/bin/claude", "-p", "--output-format", "json"]
    assert cmd[cmd.index("--tools") + 1] == ""
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == G.DRAFT_SCHEMA
    assert "--model" not in cmd
    assert calls[0]["system"] == G.SYSTEM_PROMPT
    assert "failed the deterministic gate" in calls[1]["input"]


def test_claude_code_errors_are_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    _fake_claude_code(monkeypatch, [{"type": "result", "is_error": True, "result": "Not logged in"}], calls)
    with pytest.raises(G.DraftEngineError, match="Not logged in.*/login"):
        G.request_claude_code("x")
    monkeypatch.setattr(G, "claude_code_path", lambda: None)
    with pytest.raises(G.DraftEngineError, match="not found"):
        G.request_claude_code("x")


def test_auto_engine_never_picks_the_paid_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "set-but-unused")
    monkeypatch.setattr(G, "claude_code_path", lambda: None)
    assert G.resolve_engine("auto") == "offline"
    monkeypatch.setattr(G, "claude_code_path", lambda: "claude")
    assert G.resolve_engine("auto") == "claude-code"
    assert G.resolve_engine("api") == "api"


def test_cli_offline_engine_end_to_end(data_dir: Path, tmp_path: Path) -> None:
    G.main(["--data", str(data_dir), "--out", str(tmp_path), "--engine", "offline"])
    G.main(["--data", str(data_dir), "--out", str(tmp_path), "--verify"])
    assert "offline template" in (tmp_path / G.RENDERED_FILE).read_text(encoding="utf-8")


def test_claude_code_found_in_native_install_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Windows' native installer puts claude.exe in ~/.local/bin without always adding it to PATH."""
    monkeypatch.setattr(G.shutil, "which", lambda name: None)
    monkeypatch.setattr(G.Path, "home", classmethod(lambda cls: tmp_path))
    assert G.claude_code_path() is None
    exe = tmp_path / ".local" / "bin" / "claude.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    assert G.claude_code_path() == str(exe)


def test_long_headline_is_rejected(close: CloseResult, facts: dict[str, G.Fact]) -> None:
    draft = G.offline_draft()
    draft["headline"] = " ".join(["word"] * (G.MAX_HEADLINE_WORDS + 1))
    with pytest.raises(CommentaryGroundingError, match="headline"):
        G.validate_draft(draft, facts, close)
    draft["headline"] = f"IFRS 17 lowers the {FY} Combined Ratio to {{{{TOTAL.{FY}.cr_ifrs17}}}}"
    G.validate_draft(draft, facts, close)
