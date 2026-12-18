"""python -m cell_kpi <csv> [--out report/]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .analysis import Thresholds, cell_summary, clean, daily_network_kpis, flag_cells, load, throughput_anomalies
from .report import chart_cell_timeseries, chart_prb_vs_throughput, chart_worst_drop_rate, write_report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cell-kpi", description="Analyze hourly mobile network cell KPIs.")
    p.add_argument("csv", help="hourly KPI export (see README for the columns)")
    p.add_argument("--out", type=Path, default=Path("report"), help="folder for report.md and charts")
    p.add_argument("--max-drop-rate", type=float, default=0.02)
    p.add_argument("--min-rrc-success", type=float, default=0.98)
    p.add_argument("--max-prb", type=float, default=85.0)
    args = p.parse_args(argv)

    t = Thresholds(args.max_drop_rate, args.min_rrc_success, args.max_prb)
    try:
        raw = load(args.csv)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    df, log = clean(raw)
    summary = cell_summary(df)
    flagged = flag_cells(summary, t)
    anomalies = throughput_anomalies(df, t)
    daily = daily_network_kpis(df)

    args.out.mkdir(parents=True, exist_ok=True)
    charts = [chart_worst_drop_rate(summary, t, args.out), chart_prb_vs_throughput(df, args.out)]
    for cell in anomalies["cell_id"].unique()[:3]:
        charts.append(chart_cell_timeseries(df, cell, anomalies, args.out))
    report = write_report(args.out, args.csv, log, df, daily, flagged, anomalies, charts, t)

    print(f"Cleaned {log.rows_in} rows -> {log.rows_out}. {len(flagged)} cell(s) miss targets, {len(anomalies)} throughput anomalies.")
    for _, r in flagged.iterrows():
        print(f"  {r['cell_id']}: {'; '.join(r['issues'])}")
    print(f"Report: {report}")
    return 0
