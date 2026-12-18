import numpy as np
import pandas as pd
import pytest

from cell_kpi.analysis import (
    Thresholds, cell_summary, clean, flag_cells, load, robust_z, safe_ratio, throughput_anomalies,
)
from cell_kpi.cli import main
from cell_kpi.sample import generate


def frame(rows):
    base = {
        "site_id": "S1", "cell_id": "S1_1", "call_attempts": 100, "dropped_calls": 1,
        "rrc_attempts": 1000, "rrc_success": 995, "dl_throughput_mbps": 30.0, "prb_utilization_pct": 50.0,
    }
    return pd.DataFrame([{**base, **r} for r in rows])


def test_clean_removes_duplicates_and_negative_counters():
    df = frame([
        {"timestamp": "2026-03-02 00:00"},
        {"timestamp": "2026-03-02 00:00"},
        {"timestamp": "2026-03-02 01:00", "dropped_calls": -1},
    ])
    out, log = clean(df)
    assert log.duplicates_removed == 1
    assert log.invalid_counters_fixed == 1
    assert out["dropped_calls"].isna().sum() == 1


def test_clean_fills_short_throughput_gaps_only():
    hours = [{"timestamp": f"2026-03-02 {h:02d}:00", "dl_throughput_mbps": v}
             for h, v in enumerate([10, np.nan, 30, np.nan, np.nan, np.nan, np.nan, 80])]
    out, _ = clean(frame(hours))
    thr = out["dl_throughput_mbps"].tolist()
    assert thr[1] == 20  # one-hour gap filled by interpolation
    assert np.isnan(thr[5])  # a 4-hour gap is too long to guess, middle stays empty


def test_ratio_from_summed_counters_not_averaged_ratios():
    # A quiet hour with 1 drop out of 2 (50%) must not dominate a busy hour with 0 out of 998.
    df = frame([
        {"timestamp": "2026-03-02 03:00", "call_attempts": 2, "dropped_calls": 1},
        {"timestamp": "2026-03-02 20:00", "call_attempts": 998, "dropped_calls": 0},
    ])
    out, _ = clean(df)
    assert cell_summary(out)["drop_rate"].iloc[0] == pytest.approx(0.001)


def test_safe_ratio_handles_zero_denominator():
    r = safe_ratio(pd.Series([1, 1]), pd.Series([0, 4]))
    assert np.isnan(r[0]) and r[1] == 0.25


def test_robust_z_ignores_a_single_outlier():
    s = pd.Series([30, 31, 29, 30, 32, 28, 30, 1.0])
    z = robust_z(s)
    assert z.iloc[-1] < -10
    assert z.iloc[:-1].abs().max() < 2


def test_end_to_end_finds_the_injected_problems():
    df, _ = clean(generate(seed=1))
    flagged = flag_cells(cell_summary(df), Thresholds())
    assert {"ADD002_1", "ADD004_2"} <= set(flagged["cell_id"])
    anomalies = throughput_anomalies(df, Thresholds())
    assert "ADD005_3" in set(anomalies["cell_id"])
    # Healthy cells shouldn't be flagged.
    assert len(flagged) <= 4


def test_load_rejects_missing_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("timestamp,cell_id\n2026-03-02,A\n")
    with pytest.raises(ValueError, match="missing columns"):
        load(str(path))


def test_cli_writes_report_and_charts(tmp_path):
    csv = tmp_path / "kpis.csv"
    generate(sites=2, cells_per_site=2, days=2).to_csv(csv, index=False)
    out = tmp_path / "report"
    assert main([str(csv), "--out", str(out)]) == 0
    assert (out / "report.md").exists()
    assert (out / "worst_drop_rate.png").stat().st_size > 1000
