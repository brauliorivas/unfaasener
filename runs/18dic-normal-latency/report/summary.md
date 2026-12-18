# Experiment 18dic-normal-latency

Workflows found in GetInput logs: 475. Completion observed: 475.
Completion not observed: 0. Statistics use completed workflows.

## VM startup

Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.
A missing VM row can also indicate that a worker ran on GCP.

| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ImageProcessing_Flip | 360 | 0 | 115 | 105.186 / 54.832 | 998.680 / 981.546 | 1103.866 / 1045.413 | 426.329 | 230 |
| ImageProcessing_Rotate | 298 | 0 | 177 | 147.999 / 54.630 | 1000.610 / 994.639 | 1148.608 / 1053.510 | 526.132 | 323 |
| ImageProcessing_Filter | 299 | 0 | 176 | 282.273 / 54.007 | 1004.722 / 999.686 | 1286.994 / 1059.243 | 1020.770 | 967 |
| ImageProcessing_Greyscale | 268 | 0 | 207 | 316.670 / 54.836 | 1018.929 / 1002.351 | 1335.599 / 1065.335 | 1066.495 | 980 |
| ImageProcessing_Resize | 402 | 0 | 73 | 179.052 / 55.080 | 998.328 / 985.995 | 1177.379 / 1046.375 | 624.615 | 433 |

Sample-size estimates use 95% confidence and a ±5% relative margin around the mean.
N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.
**Estimated total for a new run: 980 workflows**, assuming comparable conditions and one independent valid VM measurement per worker per workflow.

## Pub/Sub publish to handler entry

Durations are in milliseconds, grouped by where each worker ran. These measurements use wall clocks and depend on clock synchronization.

| Worker | Placement | Valid | Excluded | Mean / median |
|---|---|---:|---:|---:|
| ImageProcessing_Flip | gcp | 115 | 0 | 39.677 / 8.266 |
| ImageProcessing_Flip | vm | 360 | 0 | 1154.123 / 1087.262 |
| ImageProcessing_Rotate | gcp | 177 | 0 | 211.007 / 22.879 |
| ImageProcessing_Rotate | vm | 298 | 0 | 1206.010 / 1095.556 |
| ImageProcessing_Filter | gcp | 176 | 0 | 80.534 / 10.102 |
| ImageProcessing_Filter | vm | 299 | 0 | 1337.341 / 1102.795 |
| ImageProcessing_Greyscale | gcp | 207 | 0 | 101.785 / 10.021 |
| ImageProcessing_Greyscale | vm | 268 | 0 | 1373.003 / 1100.659 |
| ImageProcessing_Resize | gcp | 73 | 0 | 301.189 / 32.747 |
| ImageProcessing_Resize | vm | 402 | 0 | 1217.089 / 1085.374 |

## Offloaded VM CPU usage

**Average CPU usage 10.92%**. Peak sampled interval 46.59%.

Capture from 2026-12-18T17:19:44+00:00 to 2026-12-18T17:29:36+00:00 (592.3 seconds, 592 intervals). Usage is measured across all VM CPUs.
