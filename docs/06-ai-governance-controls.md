# 6. AI governance and control gates

The close is plain, repeatable code. A language model may sit at its edge to draft the CFO's commentary on the
Combined Ratio walk and to suggest cost-centre reclassifications, but it never produces, changes or approves a figure.
This chapter sets out where that edge is, how the control gates protect it and what a reviewer signs.

## 6.1 Deterministic core, probabilistic edge

Three boundaries hold whatever model is used:

1. **The agent reads only audited figures.** `prism_pc.governance_agent.build_facts` builds a fact pack from a
   completed close, after every control gate has passed. Each figure gets a name such as `TOTAL.FY2026.d_disc`.
2. **The agent never types a figure.** Its prose cites figures only through placeholders such as
   `{{TOTAL.FY2026.d_disc}}`. Code substitutes the audited values afterwards.
3. **The agent proposes; a person decides.** Its output goes to `governance/` and reaches `main` only through a pull
   request that a person reviews. It never writes the ledger inputs, `data/` or `outputs/`.

## 6.2 The control gates

Every close passes eight gates before any figure leaves the pipeline, and the agent only ever sees a close that has
passed them all. Appendix B specifies each gate in enough detail to re-perform it.

<!-- BEGIN GENERATED: control-summary -->
| Control | Stage | Checks passed | Flags |
| :-- | :-- | --: | --: |
| CTL-01 | GL Ingestion | 8/8 | 0 |
| CTL-02 | Step-Down Matrix | 8/8 | 0 |
| CTL-03 | Expense Attribution | 8/8 | 0 |
| CTL-04 | PAA Eligibility | 24/24 | 0 |
| CTL-05 | LIC Discounting | 4/4 | 0 |
| CTL-06 | Loss Component | 3/3 | 2 |
| CTL-07 | Waterfall Bridge | 20/20 | 0 |
| CTL-08 | Multi-Period Invariance | 4/4 | 0 |
| **All** |  | **79/79** | **2** |
<!-- END GENERATED: control-summary -->

| Stage of the close | Gates | What a failure means |
| :-- | :-- | :-- |
| Ledger and cost allocation | CTL-01 to CTL-03 | the expense buckets do not add back to the trial balance, or the step-down does not conserve cost |
| Valuation | CTL-04 to CTL-06 | a cohort needs review for the PAA, the discounted LIC does not reconcile, or a group is onerous |
| Walk and run-off | CTL-07 and CTL-08 | the drivers do not add up to the Combined Ratio gap, or profit is lost between the two bases |

A failing tie-out gate raises a named exception (`TrialBalanceError`, `AllocationConservationError`,
`ValuationTieOutError`, `BridgeTieOutError`) and stops the close. CTL-04 and CTL-06 flag a cohort or an onerous group
for review instead, and CTL-08 fails the test suite. There is no mode that releases figures with known breaks.

## 6.3 How a draft is produced and checked

`prism_pc.governance_agent` works in four steps:

| Step | Kind | What happens |
| :-- | :-- | :-- |
| Fact pack | deterministic | `build_facts` names every audited figure of the walk |
| Draft | probabilistic | the model writes the commentary with placeholders and may propose reclassifications of ledger postings between cost centres; structured outputs constrain the response |
| Gate | deterministic | `validate_draft` rejects unknown placeholders, digits typed into the prose (other than IFRS 17 paragraph references, control identifiers, period labels and account numbers), over-long headlines and proposals that name an unknown account, cost centre or quarter or move nothing |
| Render | deterministic | placeholders are filled from the fact pack; each proposal is replayed in memory through the step-down, so CTL-01 to CTL-03 gate it and code computes its effect on the IFRS 17 buckets |

A draft that fails the gate raises `CommentaryGroundingError` or `ReclassificationProposalError`. The model gets one
retry with the gate's errors; a second failure stops the run.

The tests pin these rules: `test_typed_figures_are_rejected`, `test_unknown_placeholder_is_rejected`,
`test_regulatory_references_are_allowed`, `test_invalid_proposals_are_rejected` and
`test_reclassification_what_if_conserves_and_leaves_ledger_alone`.

## 6.4 Engines and where they run

| Engine | Command | Cost |
| :-- | :-- | :-- |
| Claude Code (default when installed) | `python -m prism_pc.governance_agent` | uses your own Claude sign-in, no API key |
| Template | `python -m prism_pc.governance_agent --offline` | no model at all |
| Claude API | `python -m prism_pc.governance_agent --engine api` | paid, needs `ANTHROPIC_API_KEY` |

The default never picks the paid API (`test_auto_engine_never_picks_the_paid_api`). In CI,
`.github/workflows/ai_governance_agent.yml` runs by hand, or after a green close on `main` only when the paid API is
opted in. It re-runs the close, drafts, gates the draft and opens a pull request; it fails if the draft touches anything
outside `governance/`.

## 6.5 Keeping the commentary true to the close

`python -m prism_pc.governance_agent --verify` re-renders the committed draft from a fresh close and fails if any
figure no longer matches. Pytest runs it on every push (`test_committed_governance_draft_still_ties`), and
`test_verify_detects_hand_edited_figures` proves that a figure edited by hand in the rendered commentary is caught. A
commentary cannot outlive a change to the data or the code.

## 6.6 Alignment with supervisory guidance

FINMA Guidance 08/2024, *Governance and risk management when using artificial intelligence*, expects clear
responsibility, an inventory and risk classification of AI applications, data quality, testing and monitoring,
explainability and independent review.

| Expectation | Prism-PC-Bridge design |
| :-- | :-- |
| Governance and accountability | the agent only proposes; a person approves through a pull request |
| Inventory and risk classification | one narrow application: commentary and reclassification suggestions on a closed ledger |
| Data quality | the agent reads only the fact pack of a close that has passed all eight gates |
| Testing and monitoring | the gate runs on every draft; `--verify` runs in CI on every push |
| Explainability | every figure in the commentary traces to a named fact through its placeholder |
| Independent review | figures come from deterministic code; the commentary is reviewed in a pull request |

FINMA Circular 2023/1 *Operational risks and resilience – banks* applies to banks; its principles on change management
and critical processes are a useful benchmark for an insurer's close, not a requirement.

## 6.7 What a reviewer signs

A close is ready for sign-off when all eight gates have passed and the Audit Pack records it, when the documentation
and the committed commentary still match the close, and when a person has reviewed and merged the governance pull
request. The draft is a starting point; the conclusions are the reviewer's.
