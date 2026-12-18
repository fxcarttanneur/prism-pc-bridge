# 5. Close acceleration: the dual-ledger close as a DAG

The README sets a goal: replace a sequential, spreadsheet-based dual-ledger close and the manual Combined Ratio walk
that follows it with an automated workflow of about three days. This chapter shows how the pipeline is built for that.
It covers which steps depend on which, where each control gate sits and what people still do. The repository does not
measure how long a close takes. The calendar in section 5.4 is a target, not a benchmark.

## 5.1 Where the time goes in a manual close

In a manual dual-ledger close, each team waits for the previous team's final numbers, so the steps run one after the
other:

1. the GL is closed and the trial balance is signed off;
2. the cost allocation is run, often in a separate tool, and the IFRS 17 attributable/non-attributable split is agreed;
3. the reserving team produces nominal reserves for Local GAAP;
4. the IFRS 17 team discounts them, computes the Risk Adjustment and the onerous test;
5. the Local GAAP and IFRS 17 results are produced independently;
6. finance reconstructs the Combined Ratio walk, investigates the residual that does not explain, and iterates with the
   teams upstream.

Most of the time that could be saved is lost in step 6. The walk is worked out backwards from two results produced
separately, and any gap that nobody can explain sends the close back to the teams upstream.

## 5.2 The pipeline DAG

`prism_pc.bridge_reconciler.run_close` runs the close as a directed acyclic graph. Each step uses only the outputs of
the steps before it, and a control gate guards each hand-over:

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

Three design choices remove the waiting:

* **One projection for both ledgers.** The same function computes Local GAAP and IFRS 17 from the same cash flows, so
  there is no hand-over between a statutory team and an IFRS team. The ledgers can differ only where the standards do.
* **The walk is built in.** The bridge is an algebraic identity of the projection (chapter 2), so there is no unexplained
  gap to chase. If something breaks, CTL-07 stops the run at once and says where, instead of leaving a reconciliation
  item for the end.
* **Stop at the first break.** A hard gate stops the run at the first broken identity and names the control, the scope
  and the size of the break (Appendix B). Nothing later in the chain runs on numbers that failed a gate.

## 5.3 What runs where

| Command | Purpose | Gates |
| :-- | :-- | :-- |
| `python -m prism_pc.data_generator` | (Re)write the four synthetic inputs, byte-for-byte reproducibly | n/a |
| `python -m prism_pc.bridge_reconciler` | Run the close, print the walks and the gate summary, write `outputs/` | CTL-01 to CTL-08 |
| `pytest -v` | Unit tests of every gate, negative tests that tamper with outputs and expect the exception, conservation under curve shocks, notebook execution, documentation figures | all |
| `python -m prism_pc.docs_figures --check` | Verify that the figures in `docs/` match the code | n/a |

`.github/workflows/monthly_close.yml` runs the first three commands on every push and pull request, on Python 3.11 and
3.12, and uploads `outputs/` (including the audit pack) as a build artefact. Branch protection on `main` requires the
workflow to pass, so no change to valuation or bridge logic can merge without passing CTL-08 and the conservation tests.

## 5.4 Target close calendar

The pipeline runs in seconds on the synthetic book. In a real close, the remaining days go to judgement and review. A
possible target calendar:

| Day | Activity | Owner | Pipeline support |
| :-- | :-- | :-- | :-- |
| Day 1 | GL close and trial balance; driver file and yield curve refreshed | Accounting, Treasury | CTL-01 on load; input hashes in the audit pack |
| Day 1 | Triangles refreshed, reserving assumptions confirmed | Actuarial | Chain-Ladder and Mack refit automatically |
| Day 2 | Close run; review of flags (CTL-04 eligibility, CTL-06 Loss Component) and of the walk | Actuarial, Finance | Audit pack, walk by line and quarter |
| Day 2 | Proposed cost-centre reclassifications, if any, raised as pull requests on the driver file | Finance | CI re-runs all gates on the proposal |
| Day 3 | Variance commentary, sign-off of both ledgers and of the walk | CFO office | Single audit pack with control evidence |

## 5.5 What stays with people

The pipeline makes the arithmetic repeatable and checks it. It does not make the judgements. The actuarial and finance
functions still own and sign off the reserving assumptions (the a priori loss ratios, the triangle), the Risk Adjustment
confidence level, the classification shares of the operational pools, the allocation drivers and the PAA eligibility of
any new product. Changing any of them means changing an input or `assumptions.py`, through a reviewed pull request that
re-runs every gate.
