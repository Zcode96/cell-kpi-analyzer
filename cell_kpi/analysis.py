"""Cleaning, KPI calculation and problem detection."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

REQUIRED = [
    "timestamp", "site_id", "cell_id", "call_attempts", "dropped_calls",
    "rrc_attempts", "rrc_success", "dl_throughput_mbps", "prb_utilization_pct",
]
COUNTERS = ["call_attempts", "dropped_calls", "rrc_attempts", "rrc_success"]


@dataclass
class Thresholds:
    max_drop_rate: float = 0.02      # call drop rate above 2% is a problem
    min_rrc_success: float = 0.98    # RRC setup success below 98%
    max_prb_busy_hour: float = 85.0  # PRB use above 85% at busy hour means congestion
    anomaly_z: float = 4.0           # robust z-score for throughput anomalies


@dataclass
class CleaningLog:
    rows_in: int
    duplicates_removed: int
    invalid_counters_fixed: int
    throughput_filled: int
    rows_out: int


def load(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    return df


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, CleaningLog]:
    rows_in = len(df)
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    before = len(df)
    df = df.drop_duplicates(subset=["timestamp", "cell_id"], keep="first")
    dupes = before - len(df)

    # Counters can't be negative; a negative value is a collection error, so treat it as unknown.
    invalid = int((df[COUNTERS] < 0).sum().sum())
    df[COUNTERS] = df[COUNTERS].mask(df[COUNTERS] < 0)
    df["rrc_success"] = df[["rrc_success", "rrc_attempts"]].min(axis=1)

    # Fill short gaps in throughput from the same cell's neighbouring hours.
    df = df.sort_values(["cell_id", "timestamp"])
    missing_thr = int(df["dl_throughput_mbps"].isna().sum())
    df["dl_throughput_mbps"] = df.groupby("cell_id")["dl_throughput_mbps"].transform(fill_short_gaps)
    df = df.reset_index(drop=True)
    return df, CleaningLog(rows_in, dupes, invalid, missing_thr, len(df))


def fill_short_gaps(s: pd.Series, max_gap: int = 2) -> pd.Series:
    """Linearly interpolate runs of up to `max_gap` missing values. Longer outages
    stay empty, because guessing hours of data would hide a real problem."""
    missing = s.isna()
    run_id = (missing != missing.shift()).cumsum()
    run_len = missing.groupby(run_id).transform("sum")
    filled = s.interpolate(limit_area="inside")
    return s.where(~missing | (run_len > max_gap), filled)


def safe_ratio(num: pd.Series, den: pd.Series) -> pd.Series:
    return (num / den.replace(0, np.nan)).astype(float)


def cell_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per cell for the whole period. Ratios are computed from summed
    counters (sum of drops / sum of attempts), not by averaging hourly ratios,
    which would give quiet night hours the same weight as busy hours."""
    g = df.groupby(["site_id", "cell_id"])
    out = g[COUNTERS].sum(min_count=1)
    out["drop_rate"] = safe_ratio(out["dropped_calls"], out["call_attempts"])
    out["rrc_success_rate"] = safe_ratio(out["rrc_success"], out["rrc_attempts"])
    out["avg_dl_throughput_mbps"] = g["dl_throughput_mbps"].mean()
    out["busy_hour_prb_pct"] = busy_hour_prb(df)
    out = out.join(worst_day_drop_rate(df))
    return out.reset_index()


def worst_day_drop_rate(df: pd.DataFrame) -> pd.DataFrame:
    """Each cell's worst single day. A fault that lasts one day can hide inside a
    weekly average (6% for one day and 0.7% for six days averages about 1.5%)."""
    daily = df.groupby(["site_id", "cell_id", df["timestamp"].dt.date])[["dropped_calls", "call_attempts"]].sum(min_count=1)
    daily["rate"] = safe_ratio(daily["dropped_calls"], daily["call_attempts"])
    worst = daily.loc[daily.groupby(["site_id", "cell_id"])["rate"].idxmax()]
    worst = worst.reset_index().rename(columns={"timestamp": "worst_day", "rate": "worst_day_drop_rate"})
    return worst.set_index(["site_id", "cell_id"])[["worst_day", "worst_day_drop_rate"]]


def busy_hour_prb(df: pd.DataFrame) -> pd.Series:
    """Average PRB use during each cell's busiest hour of the day (by call attempts)."""
    by_hour = df.assign(hour=df["timestamp"].dt.hour).groupby(["site_id", "cell_id", "hour"])
    profile = by_hour.agg(attempts=("call_attempts", "mean"), prb=("prb_utilization_pct", "mean")).reset_index()
    busiest = profile.loc[profile.groupby(["site_id", "cell_id"])["attempts"].idxmax()]
    return busiest.set_index(["site_id", "cell_id"])["prb"]


def flag_cells(summary: pd.DataFrame, t: Thresholds) -> pd.DataFrame:
    s = summary.copy()
    s["issues"] = [[] for _ in range(len(s))]
    for i, row in s.iterrows():
        issues = []
        if row["drop_rate"] > t.max_drop_rate:
            issues.append(f"drop rate {row['drop_rate']:.2%}")
        elif row["worst_day_drop_rate"] > t.max_drop_rate:
            issues.append(f"drop rate {row['worst_day_drop_rate']:.2%} on {row['worst_day']}")
        if row["rrc_success_rate"] < t.min_rrc_success:
            issues.append(f"RRC success {row['rrc_success_rate']:.2%}")
        if row["busy_hour_prb_pct"] > t.max_prb_busy_hour:
            issues.append(f"busy-hour PRB {row['busy_hour_prb_pct']:.0f}%")
        s.at[i, "issues"] = issues
    return s[s["issues"].str.len() > 0].sort_values("worst_day_drop_rate", ascending=False)


def robust_z(series: pd.Series) -> pd.Series:
    """z-score using the median and MAD, which a few extreme values can't distort
    the way they distort the mean and standard deviation."""
    median = series.median()
    mad = (series - median).abs().median()
    if not mad or np.isnan(mad):
        return pd.Series(0.0, index=series.index)
    return 0.6745 * (series - median) / mad


def throughput_anomalies(df: pd.DataFrame, t: Thresholds) -> pd.DataFrame:
    """Hours where a cell's throughput is far below what that cell normally does at that hour of day."""
    d = df.dropna(subset=["dl_throughput_mbps"]).copy()
    d["hour"] = d["timestamp"].dt.hour
    d["z"] = d.groupby(["cell_id", "hour"])["dl_throughput_mbps"].transform(robust_z)
    # Hour-of-day groups are small (one value per day), so also compare against the cell overall.
    d["z_cell"] = d.groupby("cell_id")["dl_throughput_mbps"].transform(robust_z)
    hits = d[(d["z"] < -t.anomaly_z) & (d["z_cell"] < -2)]
    return hits[["timestamp", "site_id", "cell_id", "dl_throughput_mbps", "z"]].sort_values(["cell_id", "timestamp"])


def daily_network_kpis(df: pd.DataFrame) -> pd.DataFrame:
    daily = df.groupby(df["timestamp"].dt.date)[COUNTERS].sum(min_count=1)
    daily["drop_rate"] = safe_ratio(daily["dropped_calls"], daily["call_attempts"])
    daily["rrc_success_rate"] = safe_ratio(daily["rrc_success"], daily["rrc_attempts"])
    daily.index.name = "date"
    return daily[["call_attempts", "drop_rate", "rrc_success_rate"]]
