# Experiment 18dic-0AAAAA-cost

Workflows found in GetInput logs: 475. Completion observed: 475.
Completion not observed: 0. Statistics use completed workflows.

## VM startup

Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.
A missing VM row can also indicate that a worker ran on GCP.

| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ImageProcessing_Flip | 475 | 0 | 0 | 90.814 / 54.899 | 1009.759 / 1001.281 | 1100.573 / 1059.678 | 282.562 | 102 |
| ImageProcessing_Rotate | 475 | 0 | 0 | 103.689 / 55.439 | 1017.579 / 1006.467 | 1121.268 / 1064.307 | 355.889 | 155 |
| ImageProcessing_Filter | 475 | 0 | 0 | 171.089 / 55.328 | 1018.146 / 1006.428 | 1189.235 / 1066.447 | 615.556 | 412 |
| ImageProcessing_Greyscale | 475 | 0 | 0 | 329.758 / 55.140 | 1023.963 / 1015.558 | 1353.720 / 1078.602 | 1288.758 | 1393 |
| ImageProcessing_Resize | 475 | 0 | 0 | 404.182 / 55.432 | 1020.966 / 1009.535 | 1425.148 / 1067.754 | 1520.783 | 1750 |

Sample-size estimates use 95% confidence and a ±5% relative margin around the mean.
N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.
**Estimated total for a new run: 1750 workflows**, assuming comparable conditions and one independent valid VM measurement per worker per workflow.

## Pub/Sub publish to handler entry

Durations are in milliseconds, grouped by where each worker ran. These measurements use wall clocks and depend on clock synchronization.

| Worker | Placement | Valid | Excluded | Mean / median |
|---|---|---:|---:|---:|
| ImageProcessing_Flip | vm | 475 | 0 | 1152.938 / 1109.756 |
| ImageProcessing_Rotate | vm | 475 | 0 | 1173.545 / 1108.275 |
| ImageProcessing_Filter | vm | 475 | 0 | 1233.418 / 1105.505 |
| ImageProcessing_Greyscale | vm | 475 | 0 | 1395.566 / 1117.224 |
| ImageProcessing_Resize | vm | 475 | 0 | 1465.840 / 1111.829 |

## Offloaded VM CPU usage

**Average CPU usage 13.13%**. Peak sampled interval 52.52%.

Capture from 2026-12-18T17:38:22+00:00 to 2026-12-18T17:48:14+00:00 (592.3 seconds, 592 intervals). Usage is measured across all VM CPUs.
