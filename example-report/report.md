# Cell KPI report

Source: `data/sample_kpis.csv`  
Period: 2026-03-02 00:00 to 2026-03-08 23:00  
Cells: 18 on 6 sites

## Data cleaning

- Rows read: 3034
- Duplicate rows removed: 10
- Negative counters set to unknown: 5
- Missing throughput values: 15 (gaps of up to 2 hours filled from neighbouring hours)

## Network KPIs by day

| Date | Call attempts | Drop rate | RRC success |
| --- | ---: | ---: | ---: |
| 2026-03-02 | 79,249 | 0.72% | 99.53% |
| 2026-03-03 | 79,626 | 0.71% | 99.55% |
| 2026-03-04 | 78,974 | 0.71% | 99.55% |
| 2026-03-05 | 79,732 | 1.01% | 99.57% |
| 2026-03-06 | 79,578 | 0.70% | 99.56% |
| 2026-03-07 | 80,489 | 0.70% | 99.57% |
| 2026-03-08 | 79,285 | 0.69% | 99.56% |

## Cells that miss targets

Targets: drop rate up to 2%, RRC success at least 98%, busy-hour PRB up to 85%.

| Cell | Site | Issues |
| --- | --- | --- |
| ADD002_1 | ADD002 | drop rate 6.90% on 2026-03-05 |
| ADD004_2 | ADD004 | busy-hour PRB 98% |

## Throughput anomalies

| Time | Cell | Throughput (Mbps) | Robust z |
| --- | --- | ---: | ---: |
| 2026-03-06 14:00 | ADD005_3 | 1.9 | -13.7 |
| 2026-03-06 15:00 | ADD005_3 | 1.1 | -13.0 |
| 2026-03-06 16:00 | ADD005_3 | 0.9 | -18.9 |
| 2026-03-06 17:00 | ADD005_3 | 1.5 | -5.6 |
| 2026-03-06 18:00 | ADD005_3 | 1.6 | -13.3 |

## Charts

![worst_drop_rate.png](worst_drop_rate.png)
![prb_vs_throughput.png](prb_vs_throughput.png)
![throughput_ADD005_3.png](throughput_ADD005_3.png)
