"""Charts and the Markdown report."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files, no window needed
import matplotlib.pyplot as plt
import pandas as pd

from .analysis import CleaningLog, Thresholds


def _save(fig, path: Path) -> str:
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path.name


def chart_worst_drop_rate(summary: pd.DataFrame, t: Thresholds, out: Path) -> str:
    worst = summary.nlargest(10, "drop_rate").iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 4))
    # Red: the cell missed the target over the week or on at least one day.
    colors = ["#d64545" if v > t.max_drop_rate else "#3e7bfa" for v in worst["worst_day_drop_rate"]]
    ax.barh(worst["cell_id"], worst["drop_rate"] * 100, color=colors)
    ax.axvline(t.max_drop_rate * 100, color="#555", linestyle="--", label=f"target {t.max_drop_rate:.0%}")
    ax.set_xlabel("Call drop rate over the whole period (%), red = missed target on some day")
    ax.set_title("Cells with the highest call drop rate")
    ax.legend()
    return _save(fig, out / "worst_drop_rate.png")


def chart_prb_vs_throughput(df: pd.DataFrame, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.scatter(df["prb_utilization_pct"], df["dl_throughput_mbps"], s=4, alpha=0.3, color="#3e7bfa")
    ax.set_xlabel("PRB utilization (%)")
    ax.set_ylabel("Downlink throughput (Mbps)")
    ax.set_title("Throughput drops as cells get busier")
    return _save(fig, out / "prb_vs_throughput.png")


def chart_cell_timeseries(df: pd.DataFrame, cell: str, anomalies: pd.DataFrame, out: Path) -> str:
    d = df[df["cell_id"] == cell].sort_values("timestamp")
    a = anomalies[anomalies["cell_id"] == cell]
    fig, ax = plt.subplots(figsize=(8, 3.5))
    ax.plot(d["timestamp"], d["dl_throughput_mbps"], lw=1, color="#3e7bfa")
    ax.scatter(a["timestamp"], a["dl_throughput_mbps"], color="#d64545", zorder=3, label="anomaly")
    ax.set_ylabel("Mbps")
    ax.set_title(f"Downlink throughput, cell {cell}")
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, out / f"throughput_{cell}.png")


def write_report(
    out: Path,
    source: str,
    log: CleaningLog,
    df: pd.DataFrame,
    daily: pd.DataFrame,
    flagged: pd.DataFrame,
    anomalies: pd.DataFrame,
    charts: list[str],
    t: Thresholds,
) -> Path:
    lines = [
        "# Cell KPI report",
        "",
        f"Source: `{source}`  ",
        f"Period: {df['timestamp'].min():%Y-%m-%d %H:%M} to {df['timestamp'].max():%Y-%m-%d %H:%M}  ",
        f"Cells: {df['cell_id'].nunique()} on {df['site_id'].nunique()} sites",
        "",
        "## Data cleaning",
        "",
        f"- Rows read: {log.rows_in}",
        f"- Duplicate rows removed: {log.duplicates_removed}",
        f"- Negative counters set to unknown: {log.invalid_counters_fixed}",
        f"- Missing throughput values: {log.throughput_filled} (gaps of up to 2 hours filled from neighbouring hours)",
        "",
        "## Network KPIs by day",
        "",
        "| Date | Call attempts | Drop rate | RRC success |",
        "| --- | ---: | ---: | ---: |",
    ]
    for date, r in daily.iterrows():
        lines.append(f"| {date} | {int(r['call_attempts']):,} | {r['drop_rate']:.2%} | {r['rrc_success_rate']:.2%} |")

    lines += [
        "",
        "## Cells that miss targets",
        "",
        f"Targets: drop rate up to {t.max_drop_rate:.0%}, RRC success at least {t.min_rrc_success:.0%}, "
        f"busy-hour PRB up to {t.max_prb_busy_hour:.0f}%.",
        "",
    ]
    if flagged.empty:
        lines.append("All cells meet the targets.")
    else:
        lines += ["| Cell | Site | Issues |", "| --- | --- | --- |"]
        for _, r in flagged.iterrows():
            lines.append(f"| {r['cell_id']} | {r['site_id']} | {'; '.join(r['issues'])} |")

    lines += ["", "## Throughput anomalies", ""]
    if anomalies.empty:
        lines.append("None found.")
    else:
        lines += ["| Time | Cell | Throughput (Mbps) | Robust z |", "| --- | --- | ---: | ---: |"]
        for _, r in anomalies.head(30).iterrows():
            lines.append(f"| {r['timestamp']:%Y-%m-%d %H:%M} | {r['cell_id']} | {r['dl_throughput_mbps']:.1f} | {r['z']:.1f} |")

    lines += ["", "## Charts", ""] + [f"![{c}]({c})" for c in charts] + [""]
    path = out / "report.md"
    path.write_text("\n".join(lines))
    return path
