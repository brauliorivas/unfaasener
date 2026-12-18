# Experiment 18dic-normal-cost-final

Workflows found in GetInput logs: 475. Completion observed: 475.
Completion not observed: 0. Statistics use completed workflows.

## VM startup

Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.
A missing VM row can also indicate that a worker ran on GCP.

| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ImageProcessing_Flip | 374 | 0 | 101 | 306.729 / 66.297 | 999.336 / 987.405 | 1306.066 / 1054.322 | 1488.095 | 1995 |
| ImageProcessing_Rotate | 405 | 0 | 70 | 133.657 / 54.671 | 1008.938 / 999.448 | 1142.595 / 1057.085 | 525.488 | 326 |
| ImageProcessing_Filter | 400 | 0 | 75 | 182.149 / 54.556 | 1022.749 / 1010.493 | 1204.897 / 1069.342 | 692.071 | 507 |
| ImageProcessing_Greyscale | 389 | 0 | 86 | 191.454 / 53.884 | 1014.798 / 999.179 | 1206.251 / 1057.669 | 702.546 | 522 |
| ImageProcessing_Resize | 434 | 0 | 41 | 149.708 / 54.819 | 1011.285 / 1001.955 | 1160.993 / 1060.928 | 503.526 | 290 |

Sample-size estimates use 95% confidence and a ±5% relative margin around the mean.
N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.
**Estimated total for a new run: 1995 workflows**, assuming comparable conditions and one independent valid VM measurement per worker per workflow.

## Pub/Sub publish to handler entry

Durations are in milliseconds, grouped by where each worker ran. These measurements use wall clocks and depend on clock synchronization.

| Worker | Placement | Valid | Excluded | Mean / median |
|---|---|---:|---:|---:|
| ImageProcessing_Flip | gcp | 101 | 0 | 34.919 / 8.677 |
| ImageProcessing_Flip | vm | 374 | 0 | 1395.189 / 1109.043 |
| ImageProcessing_Rotate | gcp | 70 | 0 | 272.707 / 38.837 |
| ImageProcessing_Rotate | vm | 405 | 0 | 1256.231 / 1111.790 |
| ImageProcessing_Filter | gcp | 75 | 0 | 403.756 / 395.215 |
| ImageProcessing_Filter | vm | 400 | 0 | 1267.968 / 1127.006 |
| ImageProcessing_Greyscale | gcp | 86 | 0 | 332.145 / 63.514 |
| ImageProcessing_Greyscale | vm | 389 | 0 | 1270.697 / 1108.430 |
| ImageProcessing_Resize | gcp | 41 | 0 | 712.645 / 580.689 |
| ImageProcessing_Resize | vm | 434 | 0 | 1213.283 / 1110.108 |

## Offloaded VM CPU usage

**Average CPU usage 12.28%**. Peak sampled interval 48.72%.

Capture from 2026-12-18T17:04:03+00:00 to 2026-12-18T17:13:49+00:00 (586.3 seconds, 586 intervals). Usage is measured across all VM CPUs.
