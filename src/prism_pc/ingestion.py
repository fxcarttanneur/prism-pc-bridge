"""Loading and schema validation of the four synthetic input datasets (Appendix A data contract)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from prism_pc.data_generator import DEFAULT_OUT, FILES

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "gl": ("posting_id", "quarter", "account", "account_class", "dc", "amount_chf", "cost_center", "lob",
           "accident_period"),
    "drivers": ("quarter", "stage", "sender", "receiver", "driver", "units"),
    "triangles": ("lob", "granularity", "accident_period", "development_period", "paid_cum", "incurred_cum"),
    "curves": ("quarter", "tenor_years", "rf_spot", "illiquidity_adj", "discount_rate"),
}


@dataclass(frozen=True)
class InputData:
    """The four raw datasets of one close run."""

    gl: pd.DataFrame
    drivers: pd.DataFrame
    triangles: pd.DataFrame
    curves: pd.DataFrame


def load_inputs(data_dir: Path | str = DEFAULT_OUT) -> InputData:
    """Read the synthetic datasets and check that every required column is present."""
    base = Path(data_dir)
    frames: dict[str, pd.DataFrame] = {}
    for key, name in FILES.items():
        path = base / name
        if not path.exists():
            raise FileNotFoundError(f"{path} not found: run `python -m prism_pc.data_generator` first")
        df = pd.read_csv(path, dtype={"account": str, "accident_period": str, "cost_center": str, "lob": str},
                         keep_default_na=False)
        missing = [c for c in REQUIRED_COLUMNS[key] if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns {missing}")
        frames[key] = df
    return InputData(**frames)
