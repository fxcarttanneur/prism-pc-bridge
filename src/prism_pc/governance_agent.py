"""PR-gated AI governance agent: drafts CFO Combined Ratio Walk commentary and proposes cost-centre
reclassifications, under the "deterministic core, probabilistic edge" rule.

The language model never produces a financial figure. The pipeline is:

1. **Fact pack (deterministic).** :func:`build_facts` runs off a completed :class:`CloseResult`, so every
   figure has already passed CTL-01..CTL-08. Each figure gets a key such as ``TOTAL.FY2026.d_disc``.
2. **Draft (probabilistic).** The model sees the fact pack and writes prose that cites figures *only*
   through placeholders (``{{TOTAL.FY2026.d_disc}}``). It may also propose reclassifications of GL
   postings between cost centres. Structured outputs constrain the response to :data:`DRAFT_SCHEMA`.
3. **Gate (deterministic).** :func:`validate_draft` rejects any unknown placeholder, any digit typed into
   prose (outside regulatory references such as ``IFRS 17.B65(e)`` or period labels), and any proposal
   that names an unknown account, cost centre or quarter or moves nothing. Breaches raise
   :class:`CommentaryGroundingError` / :class:`ReclassificationProposalError` (no silent failures).
4. **Render (deterministic).** Placeholders are substituted from the fact pack. Each proposal gets a
   what-if: the quarter's GL is reclassified *in memory* and re-run through the step-down, so CTL-01..03
   gate the proposal and the IFRS 17 bucket shift is computed by code, not by the model. Ledger inputs
   and ``outputs/`` are never written.

The agent writes only under ``governance/``. Run locally, it drafts through the Claude Code CLI with the
user's own Claude sign-in, so no API credits are needed; commit the result on a branch and open a pull
request. ``.github/workflows/ai_governance_agent.yml`` does the same in CI when started by hand, and uses
the paid API only when opted in. ``--verify`` re-renders a committed draft
from a fresh close and fails if any figure no longer matches, which pytest also runs on every push.

Usage::

    python -m prism_pc.governance_agent              # local Claude Code (your Claude sign-in) if installed,
                                                     # otherwise the deterministic template draft
    python -m prism_pc.governance_agent --engine claude-code   # require Claude Code, no API key or credits
    python -m prism_pc.governance_agent --engine api           # paid Claude API (ANTHROPIC_API_KEY)
    python -m prism_pc.governance_agent --offline    # deterministic template draft, no model
    python -m prism_pc.governance_agent --verify     # check a committed draft against a fresh close
    python -m prism_pc.governance_agent --render     # re-render after editing the draft JSON by hand
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from prism_pc import assumptions as A
from prism_pc.data_generator import DEFAULT_OUT
from prism_pc.exceptions import CommentaryGroundingError, ReclassificationProposalError
from prism_pc.expense_adapter import attribute_quarter

if TYPE_CHECKING:  # pragma: no cover
    from prism_pc.bridge_reconciler import CloseResult

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_GOVERNANCE_DIR = Path("governance")
FY = f"FY{A.YEAR}"
SCOPES: tuple[str, ...] = ("TOTAL",) + A.LOB_CODES
PERIOD_LABELS: tuple[str, ...] = A.REPORTING_PERIODS + (FY,)
DRAFT_FILE = f"cfo_commentary_{FY}.draft.json"
RENDERED_FILE = f"cfo_commentary_{FY}.md"
PROPOSALS_FILE = f"reclassification_proposals_{FY}.json"

MAX_HEADLINE_WORDS = 20
PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")
_ALLOWED_NUMERIC = re.compile(
    r"IFRS\s?17(\.[A-Z]?\d+(\([a-z0-9]+\))*)?"  # IFRS 17, IFRS 17.59(a), IFRS 17.B65(e)
    r"|\bB6[56](\([a-z]\))?"                    # B65, B66(d)
    r"|\bCTL-0[1-8]\b"
    r"|\b\d{4}Q[1-4]\b|\bQ[1-4]\b|\bFY\d{4}\b"  # period labels
    r"|FINMA Circular\s?2023/1"
    r"|\b6[0-5]00\b"                            # GL expense account numbers
)

# metric -> (bridge column, label, formatter)
_PCT: Callable[[float], str] = lambda v: f"{v:.2%}"
_BP: Callable[[float], str] = lambda v: f"{v * 1e4:+.1f} bp"
_CHF_M: Callable[[float], str] = lambda v: f"CHF {v / 1e6:,.1f}m"
METRICS: dict[str, tuple[str, str, Callable[[float], str]]] = {
    "cr_lgaap": ("cr_lgaap", "Combined Ratio, Local GAAP", _PCT),
    "cr_ifrs17": ("cr_ifrs17", "Combined Ratio, IFRS 17", _PCT),
    "delta_cr": ("delta_cr", "Spread IFRS 17 minus Local GAAP", _BP),
    "d_exp": ("d_exp", "Δ Exp (B65/B66 boundary)", _BP),
    "d_dac": ("d_dac", "Δ DAC (acquisition timing)", _BP),
    "d_disc": ("d_disc", "Δ Disc (LIC discounting)", _BP),
    "d_ra_lc": ("d_ra_lc", "Δ RA/LC (margin & onerousness)", _BP),
    "eps_denom": ("eps_denom", "ε denom (revenue alignment)", _BP),
    "p_earned": ("p_earned", "Earned premium (Local GAAP)", _CHF_M),
    "isr_rev": ("isr_rev", "Insurance revenue (IFRS 17)", _CHF_M),
    "delta_lc": ("delta_lc", "Loss Component movement", _CHF_M),
    "delta_ra": ("delta_ra", "Risk Adjustment movement", _CHF_M),
}

DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "scope": {"type": "string", "enum": list(SCOPES)},
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["scope", "title", "body"],
                "additionalProperties": False,
            },
        },
        "reclassification_proposals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "quarter": {"type": "string", "enum": list(A.REPORTING_PERIODS)},
                    "account": {"type": "string", "enum": sorted(A.EXPENSE_ACCOUNTS)},
                    "from_cost_center": {"type": "string", "enum": list(A.COST_CENTERS)},
                    "to_cost_center": {"type": "string", "enum": list(A.COST_CENTERS)},
                    "rationale": {"type": "string"},
                },
                "required": ["quarter", "account", "from_cost_center", "to_cost_center", "rationale"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["headline", "sections", "reclassification_proposals"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """\
You are drafting quarter-end variance commentary for the CFO of a Swiss P&C insurer that reports under \
Swiss statutory accounts (Local GAAP, undiscounted) and IFRS 17 (Premium Allocation \
Approach, discounted Liability for Incurred Claims, Risk Adjustment, Loss Component). The close has \
already passed all eight automated control gates; your text is a draft that a human reviews in a pull \
request before anything is published.

Figures:
- Never type a number, percentage, amount or basis-point value. Cite every figure with a placeholder \
of the form {{KEY}} using only keys from the fact pack, e.g. "Discounting lowered the ratio by \
{{TOTAL.FY2026.d_disc}}". The renderer substitutes the audited value, sign and unit included.
- You may write regulatory references (IFRS 17.59(a), IFRS 17.B65(e), B66), control IDs (CTL-07), \
period labels (2026Q3, FY2026) and GL account numbers as they appear in the fact pack.

Content:
- One section with scope TOTAL first, then one per line of business that has something to explain. \
Explain what drives each step of the walk from the Local GAAP to the IFRS 17 Combined Ratio (expense \
boundary, acquisition cost timing, LIC discounting, Risk Adjustment and Loss Component, revenue \
alignment) and which quarters stand out, in plain language a board member can follow. Keep each \
section to one or two short paragraphs.
- Propose a cost-centre reclassification only when the cost-centre data shows a concrete \
attribution question worth a controller's review; an empty list is a good answer. Proposals are never \
applied automatically: the pipeline computes their effect and a human decides.

Style: write the way an experienced finance director briefs a board, in plain, direct sentences.
- The headline is one short sentence (at most 20 words) that states the main result.
- Section titles are short and factual, such as "Commercial Liability".
- Lead each paragraph with what happened and why, then the supporting detail. Prefer short sentences \
with active verbs and concrete subjects ("Discounting lowered the ratio by ...").
- Say a thing once. Leave out filler and stock phrases, framing such as "it is worth noting", \
rhetorical contrasts, lists of three for rhythm, and closing summaries that repeat the paragraph.
- Use ordinary words where they are accurate ("spread over the year" rather than "smoothed \
temporal recognition profile"). Keep the IFRS 17 and Local GAAP terms that a CFO expects.
- State uncertainty plainly and only where it exists ("the controller should confirm the allocation \
basis"), without hedging every sentence.
- Use full sentences, not bullet points, and no em dashes, bold or headings inside a section body.
"""


@dataclass(frozen=True)
class Fact:
    """One audited figure the commentary may cite."""

    key: str
    label: str
    value: float
    text: str


def build_facts(result: CloseResult) -> dict[str, Fact]:
    """Key every bridge figure as ``SCOPE.PERIOD.metric`` (IFRS 17.80–92 presentation lines)."""
    facts: dict[str, Fact] = {}
    bridge = result.bridge
    for scope in SCOPES:
        for period in PERIOD_LABELS:
            row = bridge[(bridge["lob"] == scope) & (bridge["period"] == period)]
            if len(row) != 1:
                raise CommentaryGroundingError(f"bridge has {len(row)} rows for {scope} {period}")
            s = row.iloc[0]
            for metric, (col, label, fmt) in METRICS.items():
                key = f"{scope}.{period}.{metric}"
                value = float(s[col])
                facts[key] = Fact(key, f"{label}, {scope}, {period}", value, fmt(value))
    summary = result.control_summary
    facts["CONTROLS.passed"] = Fact("CONTROLS.passed", "Control checks passed", float(summary["passed"].sum()),
                                    f"{int(summary['passed'].sum())}")
    facts["CONTROLS.checks"] = Fact("CONTROLS.checks", "Control checks run", float(summary["checks"].sum()),
                                    f"{int(summary['checks'].sum())}")
    return facts


def cost_center_context(result: CloseResult) -> list[dict[str, Any]]:
    """Expense by quarter × cost centre × account, so the model can ground reclassification ideas."""
    gl = result.inputs.gl
    exp = gl[(gl["account_class"] == "expense") & (gl["quarter"].isin(A.REPORTING_PERIODS))]
    agg = exp.groupby(["quarter", "cost_center", "account"], as_index=False)["amount_chf"].sum()
    return [{"quarter": r.quarter, "cost_center": r.cost_center, "account": r.account,
             "account_name": A.EXPENSE_ACCOUNTS.get(r.account, ""), "amount": _CHF_M(r.amount_chf)}
            for r in agg.itertuples()]


def build_prompt(result: CloseResult, facts: dict[str, Fact]) -> str:
    """User message: fact pack, flags raised by the controls and cost-centre context, as JSON."""
    flags = [f for r in result.control_results for f in r.flags]
    payload = {
        "reporting_year": FY,
        "facts": {k: {"label": f.label, "value": f.text} for k, f in facts.items()},
        "control_flags": flags,
        "cost_centers": {"support_pools_in_step_down_order": list(A.SUPPORT_CENTERS),
                         "operational_pools": list(A.OPERATIONAL_CENTERS),
                         "expense_by_quarter_center_account": cost_center_context(result)},
    }
    return ("Draft the CFO Combined Ratio Walk commentary from this fact pack. Cite figures only as "
            "{{KEY}} placeholders.\n\n" + json.dumps(payload, indent=1, ensure_ascii=False))


def offline_draft() -> dict[str, Any]:
    """Deterministic template draft (no model call): used without an API key and in tests."""
    sections = [{"scope": "TOTAL", "title": "Portfolio Combined Ratio walk",
                 "body": (f"For {FY} the Local GAAP Combined Ratio of {{{{TOTAL.{FY}.cr_lgaap}}}} moves to "
                          f"an IFRS 17 Combined Ratio of {{{{TOTAL.{FY}.cr_ifrs17}}}}, a spread of "
                          f"{{{{TOTAL.{FY}.delta_cr}}}}. The B65/B66 expense boundary contributes "
                          f"{{{{TOTAL.{FY}.d_exp}}}}, acquisition cost timing {{{{TOTAL.{FY}.d_dac}}}}, LIC "
                          f"discounting {{{{TOTAL.{FY}.d_disc}}}}, Risk Adjustment and Loss Component "
                          f"{{{{TOTAL.{FY}.d_ra_lc}}}} and revenue alignment {{{{TOTAL.{FY}.eps_denom}}}}. "
                          "All {{CONTROLS.passed}} of {{CONTROLS.checks}} control checks passed.")}]
    for code in A.LOB_CODES:
        sections.append({"scope": code, "title": A.LOB_BY_CODE[code].name,
                         "body": (f"Local GAAP {{{{{code}.{FY}.cr_lgaap}}}} against IFRS 17 "
                                  f"{{{{{code}.{FY}.cr_ifrs17}}}}; Loss Component movement "
                                  f"{{{{{code}.{FY}.delta_lc}}}} and LIC discounting {{{{{code}.{FY}.d_disc}}}}.")})
    return {"headline": f"{FY} Combined Ratio walk, Local GAAP to IFRS 17 (template draft)",
            "sections": sections, "reclassification_proposals": []}


def _check_text(text: str, where: str, facts: dict[str, Fact]) -> list[str]:
    errors = [f"{where}: unknown placeholder {{{{{k}}}}}" for k in PLACEHOLDER.findall(text) if k not in facts]
    bare = _ALLOWED_NUMERIC.sub("", PLACEHOLDER.sub("", text))
    errors += [f"{where}: figure typed into prose near '{m.group(0)}' (cite it with a {{{{KEY}}}} placeholder)"
               for m in re.finditer(r"\S*\d\S*", bare)]
    return errors


def validate_draft(draft: dict[str, Any], facts: dict[str, Fact], result: CloseResult) -> None:
    """Deterministic gate on the model's draft; raises on the first class of breach found."""
    errors = _check_text(draft.get("headline", ""), "headline", facts)
    headline_words = len(PLACEHOLDER.sub("X", draft.get("headline", "")).split())
    if headline_words > MAX_HEADLINE_WORDS:
        errors.append(f"headline: {headline_words} words, keep it to one sentence of at most {MAX_HEADLINE_WORDS}")
    scopes = [s.get("scope") for s in draft.get("sections", [])]
    if not scopes or scopes[0] != "TOTAL":
        errors.append("sections: the first section must have scope TOTAL")
    for i, sec in enumerate(draft.get("sections", [])):
        if sec.get("scope") not in SCOPES:
            errors.append(f"sections[{i}]: unknown scope {sec.get('scope')!r}")
        errors += _check_text(sec.get("title", ""), f"sections[{i}].title", facts)
        errors += _check_text(sec.get("body", ""), f"sections[{i}].body", facts)
    if errors:
        raise CommentaryGroundingError("; ".join(errors))

    gl = result.inputs.gl
    perrors: list[str] = []
    for i, p in enumerate(draft.get("reclassification_proposals", [])):
        where = f"reclassification_proposals[{i}]"
        if p.get("quarter") not in A.REPORTING_PERIODS:
            perrors.append(f"{where}: quarter {p.get('quarter')!r} is not a reporting quarter")
        if p.get("account") not in A.EXPENSE_ACCOUNTS:
            perrors.append(f"{where}: {p.get('account')!r} is not an expense account")
        for side in ("from_cost_center", "to_cost_center"):
            if p.get(side) not in A.COST_CENTERS:
                perrors.append(f"{where}: unknown {side} {p.get(side)!r}")
        if p.get("from_cost_center") == p.get("to_cost_center"):
            perrors.append(f"{where}: from and to cost centre are the same")
        moved = gl[(gl["quarter"] == p.get("quarter")) & (gl["account"] == p.get("account"))
                   & (gl["cost_center"] == p.get("from_cost_center"))]
        if moved.empty:
            perrors.append(f"{where}: no postings to move for that quarter, account and cost centre")
        perrors += _check_text(p.get("rationale", ""), f"{where}.rationale", facts)
    if perrors:
        raise ReclassificationProposalError("; ".join(perrors))


def render_text(text: str, facts: dict[str, Fact]) -> str:
    return PLACEHOLDER.sub(lambda m: facts[m.group(1)].text, text)


def proposal_what_if(p: dict[str, Any], result: CloseResult) -> dict[str, Any]:
    """Reclassify the quarter's postings in memory and re-run the step-down (CTL-01..03 still gate it)."""
    gl, drivers, q = result.inputs.gl, result.inputs.drivers, p["quarter"]
    gl_q = gl[gl["quarter"] == q].copy()
    mask = (gl_q["account"] == p["account"]) & (gl_q["cost_center"] == p["from_cost_center"])
    amount = float(gl_q.loc[mask, "amount_chf"].sum())
    gl_q.loc[mask, "cost_center"] = p["to_cost_center"]
    base = result.attribution[q]
    alt = attribute_quarter(gl_q, drivers[drivers["quarter"] == q], q)
    shift = alt.e - base.e
    if abs(float(shift.sum())) > A.TOL_CHF * max(1.0, abs(amount)):
        raise ReclassificationProposalError(f"what-if for {q} does not conserve total expense", "CTL-03")
    return {**p, "amount_moved_chf": round(amount, 2),
            "bucket_shift_chf": {b: round(float(v), 2) for b, v in zip(A.BUCKETS, shift)},
            "controls_passed": all(r.passed for r in alt.control_results)}


def render_markdown(draft: dict[str, Any], facts: dict[str, Fact], what_ifs: list[dict[str, Any]],
                    meta: dict[str, str]) -> str:
    md = [f"# {render_text(draft['headline'], facts)}", "",
          "> AI-drafted CFO commentary for human review. Every figure is substituted from the audited fact pack "
          "by `prism_pc.governance_agent`; the model never types a number. Do not edit figures by hand: "
          "regenerate or change the draft JSON and re-render.", "",
          f"Source: `{meta['source']}`. Re-check with `python -m prism_pc.governance_agent --verify`.", ""]
    for sec in draft["sections"]:
        md += [f"## {render_text(sec['title'], facts)}", "", render_text(sec["body"], facts).strip(), ""]
    md += ["## Combined Ratio walk (reference table)", "",
           "| Step | " + " | ".join(PERIOD_LABELS) + " |", "| :-- |" + " --: |" * len(PERIOD_LABELS)]
    for metric in ("cr_lgaap", "d_exp", "d_dac", "d_disc", "d_ra_lc", "eps_denom", "cr_ifrs17"):
        label = METRICS[metric][1]
        md.append(f"| {label} | " + " | ".join(facts[f"TOTAL.{p}.{metric}"].text for p in PERIOD_LABELS) + " |")
    md += ["", "## Proposed cost-centre reclassifications", ""]
    if not what_ifs:
        md.append("None proposed.")
    for w in what_ifs:
        shifts = ", ".join(f"{b} {_CHF_M(v)}" for b, v in w["bucket_shift_chf"].items() if abs(v) >= 0.005)
        md += [f"- **{w['quarter']} · account {w['account']} · {w['from_cost_center']} → {w['to_cost_center']}** "
               f"({_CHF_M(w['amount_moved_chf'])} moved; CTL-01..03 "
               f"{'pass' if w['controls_passed'] else 'FAIL'}). Bucket shift: {shifts or 'none'}.",
               f"  {render_text(w['rationale'], facts)}"]
    md += ["", "Proposals are not applied to the ledger. A controller who accepts one changes the source "
           "postings through the normal close process, after which the full close and CTL-01..CTL-08 run again."]
    return "\n".join(md) + "\n"


class DraftEngineError(CommentaryGroundingError):
    """The drafting engine (Claude Code CLI or API) failed to return a usable draft."""


def _retry_prompt(prompt: str, draft: dict[str, Any], error: Exception) -> str:
    return (f"{prompt}\n\nYour previous draft was:\n{json.dumps(draft, ensure_ascii=False)}\n\n"
            f"It failed the deterministic gate: {error}. Return a corrected draft.")


def draft_with_gate(request: Callable[[str], dict[str, Any]], prompt: str,
                    validate: Callable[[dict[str, Any]], None] | None = None,
                    max_attempts: int = 2) -> dict[str, Any]:
    """Ask an engine for a draft; on a gate failure, ask again with the errors fed back."""
    current = prompt
    last_error: Exception | None = None
    for _ in range(max_attempts):
        draft = request(current)
        if validate is None:
            return draft
        try:
            validate(draft)
            return draft
        except (CommentaryGroundingError, ReclassificationProposalError) as exc:
            last_error = exc
            current = _retry_prompt(prompt, draft, exc)
    assert last_error is not None
    raise last_error


def request_api(prompt: str, model: str) -> dict[str, Any]:
    """One structured draft from the Claude API (paid, needs ANTHROPIC_API_KEY and ``pip install -e ".[ai]"``)."""
    import anthropic

    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=model,
        max_tokens=32000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    ) as stream:
        response = stream.get_final_message()
    if response.stop_reason == "refusal":
        raise DraftEngineError("the model declined to draft the commentary")
    if response.stop_reason == "max_tokens":
        raise DraftEngineError("the draft was cut off at max_tokens")
    return json.loads(next(b.text for b in response.content if b.type == "text"))


def claude_code_path() -> str | None:
    """Full path of the local Claude Code CLI, if installed: on PATH, or in the native installer's default
    folder (``~/.local/bin``), which Windows does not always add to PATH."""
    found = shutil.which("claude")
    if found:
        return found
    for name in ("claude.exe", "claude"):
        candidate = Path.home() / ".local" / "bin" / name
        if candidate.is_file():
            return str(candidate)
    return None


def request_claude_code(prompt: str, model: str | None = None, timeout_s: int = 900) -> dict[str, Any]:
    """One structured draft from the local Claude Code CLI in print mode.

    Uses whatever Claude Code is signed in with, typically the user's Claude subscription, so no API key or
    API credits are needed. All built-in tools are switched off: the model only reads the prompt and returns
    JSON matching :data:`DRAFT_SCHEMA`. The prompt goes through stdin and the system prompt through a file,
    so nothing multi-line passes through Windows command-line quoting.
    """
    exe = claude_code_path()
    if exe is None:
        raise DraftEngineError("Claude Code CLI not found on PATH: install it and sign in, or use --engine offline")
    # Windows can keep the folder locked for a moment after the CLI exits: don't fail on cleanup.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        system_file = Path(tmp) / "system_prompt.txt"
        system_file.write_text(SYSTEM_PROMPT, encoding="utf-8")
        cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--system-prompt-file", str(system_file),
               "--json-schema", json.dumps(DRAFT_SCHEMA, separators=(",", ":"))]
        if model:
            cmd += ["--model", model]
        try:
            proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                                  timeout=timeout_s, cwd=tmp, check=False)
        except subprocess.TimeoutExpired as exc:
            raise DraftEngineError(f"Claude Code did not answer within {timeout_s} s") from exc
    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        detail = (proc.stderr or proc.stdout).strip()[-500:]
        raise DraftEngineError(f"Claude Code exited with code {proc.returncode}: {detail}") from exc
    if envelope.get("is_error") or proc.returncode != 0:
        detail = str(envelope.get("result", ""))[:500]
        hint = (f" (sign the CLI in once: run `{exe}` in a terminal and type /login)"
                if "log" in detail.lower() and "in" in detail.lower() else "")
        raise DraftEngineError(f"Claude Code reported an error: {detail}{hint}")
    structured = envelope.get("structured_output")
    if isinstance(structured, dict):
        return structured
    text = str(envelope.get("result", "")).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise DraftEngineError("Claude Code did not return a JSON draft") from exc


def call_claude(prompt: str, model: str, max_attempts: int = 2,
                validate: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
    """Draft through the Claude API with the gate retry (kept for callers of the first release)."""
    return draft_with_gate(lambda p: request_api(p, model), prompt, validate, max_attempts)


ENGINES: tuple[str, ...] = ("auto", "claude-code", "api", "offline")


def resolve_engine(engine: str) -> str:
    """``auto`` picks the local Claude Code CLI when it is installed, else the offline template. The paid
    API is used only when asked for by name."""
    if engine not in ENGINES:
        raise ValueError(f"unknown engine {engine!r}; choose one of {', '.join(ENGINES)}")
    if engine == "auto":
        return "claude-code" if claude_code_path() else "offline"
    return engine


def produce(result: CloseResult, draft: dict[str, Any], source: str) -> tuple[str, list[dict[str, Any]]]:
    """Validate and render a draft against a close run."""
    facts = build_facts(result)
    validate_draft(draft, facts, result)
    what_ifs = [proposal_what_if(p, result) for p in draft["reclassification_proposals"]]
    return render_markdown(draft, facts, what_ifs, {"source": source}), what_ifs


def write_outputs(out_dir: Path, draft: dict[str, Any], markdown: str, what_ifs: list[dict[str, Any]],
                  source: str) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"draft": out_dir / DRAFT_FILE, "markdown": out_dir / RENDERED_FILE,
             "proposals": out_dir / PROPOSALS_FILE}
    paths["draft"].write_text(json.dumps({"source": source, **draft}, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
    paths["markdown"].write_text(markdown, encoding="utf-8")
    paths["proposals"].write_text(json.dumps(what_ifs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return paths


def _same(a: Any, b: Any, tol: float = 0.011) -> bool:
    """Structural equality with a cent tolerance on numbers (rounding may differ across platforms)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tol
    return a == b


def verify(result: CloseResult, out_dir: Path) -> None:
    """Re-render the committed draft from a fresh close; any drift in figures or proposals raises."""
    stored = json.loads((out_dir / DRAFT_FILE).read_text(encoding="utf-8"))
    source = stored.pop("source", "unknown")
    markdown, what_ifs = produce(result, stored, source)
    if (out_dir / RENDERED_FILE).read_text(encoding="utf-8") != markdown:
        raise CommentaryGroundingError(f"{out_dir / RENDERED_FILE} does not match a fresh render of the draft")
    if not _same(json.loads((out_dir / PROPOSALS_FILE).read_text(encoding="utf-8")), json.loads(json.dumps(what_ifs))):
        raise ReclassificationProposalError(f"{out_dir / PROPOSALS_FILE} does not match a fresh what-if run")


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Draft CFO Combined Ratio Walk commentary for PR review.")
    parser.add_argument("--data", default=str(DEFAULT_OUT), help="input directory (default: data/synthetic)")
    parser.add_argument("--out", default=str(DEFAULT_GOVERNANCE_DIR), help="output directory (default: governance)")
    parser.add_argument("--engine", choices=ENGINES, default=os.environ.get("PRISM_GOVERNANCE_ENGINE") or "auto",
                        help="auto (default): local Claude Code if installed, else the offline template; "
                             "claude-code: your Claude Code sign-in (subscription), no API key; "
                             "api: paid Claude API (ANTHROPIC_API_KEY); offline: template, no model")
    parser.add_argument("--model", default=os.environ.get("PRISM_GOVERNANCE_MODEL") or None,
                        help=f"model override (API default: {DEFAULT_MODEL}; Claude Code default: your CLI setting)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="same as --engine offline")
    mode.add_argument("--verify", action="store_true", help="check the committed draft against a fresh close")
    mode.add_argument("--render", action="store_true", help="re-render a hand-edited draft JSON (no model call)")
    args = parser.parse_args(argv)

    from prism_pc.bridge_reconciler import run_close

    result = run_close(args.data)  # raises on any CTL-01..CTL-08 breach before the model sees anything
    out = Path(args.out)
    if args.verify:
        verify(result, out)
        print(f"Governance draft in {out} re-renders exactly from a fresh close.")
        return
    if args.render:
        draft = json.loads((out / DRAFT_FILE).read_text(encoding="utf-8"))
        source = draft.pop("source", "unknown")
        if not source.endswith(", edited by hand"):
            source += ", edited by hand"
    else:
        engine = "offline" if args.offline else resolve_engine(args.engine)
        facts = build_facts(result)
        validate = lambda d: validate_draft(d, facts, result)  # noqa: E731
        if engine == "offline":
            draft, source = offline_draft(), "offline template"
        elif engine == "claude-code":
            print("Drafting with the local Claude Code CLI (your Claude sign-in; no API credits)...")
            draft = draft_with_gate(lambda p: request_claude_code(p, args.model), build_prompt(result, facts),
                                    validate)
            source = "Claude Code" + (f", model {args.model}" if args.model else "")
        else:
            model = args.model or DEFAULT_MODEL
            draft = draft_with_gate(lambda p: request_api(p, model), build_prompt(result, facts), validate)
            source = f"Claude API, model {model}"
    markdown, what_ifs = produce(result, draft, source)
    paths = write_outputs(out, draft, markdown, what_ifs, source)
    print(f"Draft ({source}) written: {paths['markdown']}, {len(what_ifs)} reclassification proposal(s).")


if __name__ == "__main__":
    main()
