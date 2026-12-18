"""Custom exceptions raised when an accounting identity breaks (no silent failures)."""

from __future__ import annotations


class ControlError(Exception):
    """Base class for every close-control failure."""

    control_id: str = ""

    def __init__(self, message: str, control_id: str | None = None) -> None:
        if control_id is not None:
            self.control_id = control_id
        prefix = f"[{self.control_id}] " if self.control_id else ""
        super().__init__(prefix + message)


class TrialBalanceError(ControlError):
    """GL ingestion does not tie to the raw trial balance (CTL-01)."""


class AllocationConservationError(ControlError):
    """Step-down matrix unstable or cost not conserved (CTL-02, CTL-03)."""


class ValuationTieOutError(ControlError):
    """LIC / LRC measurement does not reconcile (CTL-05, CTL-06)."""


class BridgeTieOutError(ControlError):
    """Combined ratio walk or multi-period profit conservation does not tie (CTL-07, CTL-08)."""


class CommentaryGroundingError(ControlError):
    """AI-drafted commentary cites a figure that is not in the audited fact pack (governance gate)."""

    control_id = "GOV-01"


class ReclassificationProposalError(ControlError):
    """An AI-proposed cost-centre reclassification is invalid or breaks expense conservation (governance gate)."""

    control_id = "GOV-02"
