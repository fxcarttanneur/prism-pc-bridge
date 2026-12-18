# 5. Close acceleration: the dual-ledger close as a DAG

The README sets the objective of turning a sequential, spreadsheet-based dual-ledger close, followed by a manual
Combined Ratio walk, into an automated workflow of about three days. This chapter describes how the pipeline is
structured to support that objective: which steps depend on which, where each control gate sits, and what is left for
people to do. The repository does not measure close duration; the calendar in section 5.4 is a target operating model,
not a benchmark.

## 5.1 Where the time goes in a manual close

In a manual dual-ledger close the critical path is sequential because each team waits for the previous team's final
numbers:

1. the GL is closed and the trial balance is signed off;
2. the cost allocation is run, often in a separate tool, and the IFRS 17 attributable/non-attributable split is agreed;
3. the reserving team produces nominal reserves for Local GAAP;
4. the IFRS 17 team discounts them, computes the Risk Adjustment and the onerous test;
5. the Local GAAP and IFRS 17 results are produced independently;
6. finance reconstructs the Combined Ratio walk, investigates the residual that does not explain, and iterates with the
   teams upstream.

Step 6 is where most of the avoidable time goes: the walk is reverse-engineered from two independently produced results,
so any unexplained residual sends the close back upstream.

## 5.2 The pipeline DAG

`prism_pc.bridge_reconciler.run_close` executes the close as a directed acyclic graph in which each node consumes only the
outputs of its predecessors and each edge is guarded by a control gate:

```text
                ┌──────────────────────┐
                │ load_inputs          │  ingestion.py: schema check of the four input files
                └──────────┬───────────┘
          ┌────────────────┼──────────────────────────┐
          ▼                ▼                          ▼
┌──────────────────┐ ┌─────────────────────┐ ┌──────────────────────┐
│ attribute_       │ │ fit_chain_ladder    │ │ DiscountCurves       │
│ expenses         │ │ (per line)          │ │                      │
│ CTL-01/02/03     │ │                     │ │                      │
│ per quarter      │ │                     │ │                      │
└────────┬─────────┘ └──────────┬──────────┘ └──────────┬───────────┘
         └──────────────────────┼───────────────────────┘
                                ▼
                  ┌────────────────────────────┐
                  │ run_valuation              │  both ledgers, t = 1 … HORIZON
                  │ CTL-04, CTL-05, CTL-06     │
                  └─────────────┬──────────────┘
                 ┌──────────────┴───────────────┐
                 ▼                              ▼
     ┌───────────────────────┐      ┌──────────────────────────┐
     │ compute_bridge        │      │ profit conservation      │
     │ CTL-07                │      │ CTL-08                   │
     └───────────┬───────────┘      └────────────┬─────────────┘
                 └──────────────┬────────────────┘
                                ▼
                  ┌────────────────────────────┐
                  │ write_audit_pack           │  outputs/: bridge, ledger, audit pack (MD, JSON)
                  └────────────────────────────┘
```

Three design choices remove the sequential critical path:

* **One projection, two ledgers.** Local GAAP and IFRS 17 are computed from the same cash flows in the same function, so
  there is no hand-off between a "statutory" and an "IFRS" team. The two ledgers can only differ where the standards
  differ.
* **Walk by construction.** The bridge is an algebraic identity of the projection (chapter 2), so there is no residual
  to investigate. CTL-07 turns any break into an immediate, located exception instead of a late reconciliation item.
* **Fail fast.** Hard gates raise on the first broken identity, naming the control, the scope and the size of the break
  (Appendix B). Nothing downstream runs on numbers that failed a gate.

## 5.3 What runs where

| Command | Purpose | Gates |
| :-- | :-- | :-- |
| `python -m prism_pc.data_generator` | (Re)write the four synthetic inputs, byte-for-byte reproducibly | n/a |
| `python -m prism_pc.bridge_reconciler` | Run the close, print the walks and the gate summary, write `outputs/` | CTL-01 to CTL-08 |
| `pytest -v` | Unit tests of every gate, negative tests that tamper with outputs and expect the exception, conservation under curve shocks, notebook execution, documentation figures | all |
| `python -m prism_pc.docs_figures --check` | Verify that the figures in `docs/` match the code | n/a |

`.github/workflows/monthly_close.yml` runs the first three commands on every push and pull request, on Python 3.11 and
3.12, and uploads `outputs/` (including the audit pack) as a build artefact. Branch protection on `main` requires the
workflow to pass, so no change to valuation or bridge logic can merge without passing CTL-08 and the conservation tests
(CLAUDE.md §2).

## 5.4 Target close calendar

The pipeline itself runs in seconds on the synthetic book; the remaining days in a real close are judgement and review.
An illustrative target operating model:

| Day | Activity | Owner | Pipeline support |
| :-- | :-- | :-- | :-- |
| Day 1 | GL close and trial balance; driver file and yield curve refreshed | Accounting, Treasury | CTL-01 on load; input hashes in the audit pack |
| Day 1 | Triangles refreshed, reserving assumptions confirmed | Actuarial | Chain-Ladder and Mack refit automatically |
| Day 2 | Close run; review of flags (CTL-04 eligibility, CTL-06 Loss Component) and of the walk | Actuarial, Finance | Audit pack, walk by line and quarter |
| Day 2 | Proposed cost-centre reclassifications, if any, raised as pull requests on the driver file | Finance | CI re-runs all gates on the proposal |
| Day 3 | Variance commentary, sign-off of both ledgers and of the walk | CFO office | Single audit pack with control evidence |

## 5.5 What stays with people

The pipeline makes the arithmetic deterministic and self-checking; it does not make the judgements. Reserving
assumptions (the a priori loss ratios, the triangle), the confidence level of the Risk Adjustment, the classification
shares of the operational pools, the allocation drivers and the PAA eligibility of any new product remain owned and
signed off by the actuarial and finance functions. Changes to any of them are changes to an input or to
`assumptions.py`, reviewed through a pull request with the full set of gates re-run.
