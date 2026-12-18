# Experiment 18dic-0AAAAA-latency

Workflows found in GetInput logs: 475. Completion observed: 475.
Completion not observed: 0. Statistics use completed workflows.

## VM startup

Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.
A missing VM row can also indicate that a worker ran on GCP.

| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ImageProcessing_Flip | 475 | 0 | 0 | 85.914 / 55.469 | 1013.978 / 1005.473 | 1099.891 / 1064.773 | 248.971 | 79 |
| ImageProcessing_Rotate | 475 | 0 | 0 | 95.139 / 55.697 | 1016.809 / 1008.607 | 1111.948 / 1069.149 | 275.395 | 95 |
| ImageProcessing_Filter | 475 | 0 | 0 | 198.174 / 68.074 | 1032.021 / 1022.849 | 1230.195 / 1094.593 | 759.957 | 587 |
| ImageProcessing_Greyscale | 475 | 0 | 0 | 267.717 / 56.122 | 1024.766 / 1022.564 | 1292.482 / 1085.099 | 1033.102 | 982 |
| ImageProcessing_Resize | 475 | 0 | 0 | 311.610 / 56.057 | 1014.043 / 1008.138 | 1325.653 / 1070.882 | 1123.361 | 1104 |

Sample-size estimates use 95% confidence and a ±5% relative margin around the mean.
N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.
**Estimated total for a new run: 1104 workflows**, assuming comparable conditions and one independent valid VM measurement per worker per workflow.

## Pub/Sub publish to handler entry

Durations are in milliseconds, grouped by where each worker ran. These measurements use wall clocks and depend on clock synchronization.

| Worker | Placement | Valid | Excluded | Mean / median |
|---|---|---:|---:|---:|
| ImageProcessing_Flip | vm | 475 | 0 | 1150.014 / 1112.967 |
| ImageProcessing_Rotate | vm | 475 | 0 | 1165.420 / 1110.914 |
| ImageProcessing_Filter | vm | 475 | 0 | 1271.738 / 1136.182 |
| ImageProcessing_Greyscale | vm | 475 | 0 | 1332.152 / 1122.342 |
| ImageProcessing_Resize | vm | 475 | 0 | 1363.793 / 1108.861 |

## Offloaded VM CPU usage

**Average CPU usage 13.27%**. Peak sampled interval 51.39%.

Capture from 2026-12-18T17:56:06+00:00 to 2026-12-18T18:05:56+00:00 (590.2 seconds, 590 intervals). Usage is measured across all VM CPUs.
