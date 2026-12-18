"""Generate a SYNTHETIC hourly KPI dataset for testing and demos.

The numbers are random but shaped like real 4G counters (daily traffic cycle,
throughput falling as load rises). A few problems are injected on purpose so the
analyzer has something to find:
  * one cell with a hardware-style fault (call drops jump for a day)
  * one congested cell (high PRB use, low throughput at busy hour)
  * one cell whose throughput collapses for a few hours
  * missing values, duplicate rows and impossible negative counts
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def generate(sites: int = 6, cells_per_site: int = 3, days: int = 7, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    hours = pd.date_range("2026-03-02", periods=days * 24, freq="h")
    hour_of_day = hours.hour.to_numpy()
    # Daily load curve: quiet at night, peak around 20:00.
    dist_to_peak = np.minimum(np.abs(hour_of_day - 20), 24 - np.abs(hour_of_day - 20))
    load_curve = 0.15 + np.exp(-(dist_to_peak**2) / 20) + 0.4 * np.exp(-((hour_of_day - 12) ** 2) / 12)
    load_curve = load_curve / load_curve.max()

    rows = []
    for s in range(1, sites + 1):
        for c in range(1, cells_per_site + 1):
            cell = f"ADD{s:03d}_{c}"
            size = rng.uniform(0.6, 1.2)
            load = np.clip(load_curve * size + rng.normal(0, 0.04, len(hours)), 0.02, 1.0)
            prb = np.clip(load * 80 + rng.normal(0, 3, len(hours)), 1, 100)
            attempts = rng.poisson(400 * load + 5)
            drop_rate = np.clip(rng.normal(0.007, 0.002, len(hours)), 0, None)
            rrc_attempts = rng.poisson(2500 * load + 20)
            rrc_fail_rate = np.clip(rng.normal(0.004, 0.002, len(hours)), 0, None)
            thr = np.clip(45 * (1 - 0.7 * prb / 100) + rng.normal(0, 2, len(hours)), 0.5, None)

            n = len(hours)
            if cell == "ADD002_1" and n >= 96:  # fault: drops jump on day 4
                drop_rate[72:96] = rng.normal(0.06, 0.01, 24)
            if cell == "ADD004_2":  # congestion: very busy, slow at peak
                prb = np.clip(prb * 1.35, 1, 100)
                thr = np.clip(45 * (1 - 0.9 * prb / 100) + rng.normal(0, 1.5, len(hours)), 0.5, None)
                rrc_fail_rate = rrc_fail_rate + (prb > 90) * 0.03
            if cell == "ADD005_3" and n >= 115:  # sudden throughput collapse
                thr[110:115] = rng.uniform(0.5, 2.0, 5)

            dropped = rng.binomial(attempts, np.clip(drop_rate, 0, 1))
            rrc_success = rrc_attempts - rng.binomial(rrc_attempts, np.clip(rrc_fail_rate, 0, 1))
            for i, ts in enumerate(hours):
                rows.append(
                    {
                        "timestamp": ts,
                        "site_id": f"ADD{s:03d}",
                        "cell_id": cell,
                        "call_attempts": int(attempts[i]),
                        "dropped_calls": int(dropped[i]),
                        "rrc_attempts": int(rrc_attempts[i]),
                        "rrc_success": int(rrc_success[i]),
                        "dl_throughput_mbps": round(float(thr[i]), 2),
                        "prb_utilization_pct": round(float(prb[i]), 1),
                    }
                )
    df = pd.DataFrame(rows)

    # Dirty the data like a real export.
    idx = rng.choice(len(df), size=25, replace=False)
    df.loc[idx[:15], "dl_throughput_mbps"] = np.nan
    df.loc[idx[15:20], "dropped_calls"] = -1
    df = pd.concat([df, df.sample(10, random_state=seed)], ignore_index=True)
    return df.sample(frac=1, random_state=seed).reset_index(drop=True)


if __name__ == "__main__":
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "data/sample_kpis.csv"
    generate().to_csv(out, index=False)
    print(f"Wrote synthetic dataset to {out}")
