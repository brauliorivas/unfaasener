# Experiment 16dic3

Workflows found in GetInput logs: 1000. Completion observed: 992.
Completion not observed: 8. Statistics use completed workflows.

## VM startup

Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.
A missing VM row can also indicate that a worker ran on GCP.

| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ImageProcessing_Flip | 715 | 0 | 277 | 610.038 / 55.168 | 992.213 / 971.653 | 1602.252 / 1043.636 | 2954.824 | 5226 |
| ImageProcessing_Rotate | 66 | 0 | 926 | 35318.114 / 21649.620 | 992.211 / 974.482 | 36310.325 / 22570.344 | 34529.877 | 1390 |
| ImageProcessing_Filter | 75 | 0 | 917 | 36710.050 / 41381.776 | 1032.974 / 1003.545 | 37743.024 / 42261.298 | 33327.910 | 1199 |
| ImageProcessing_Greyscale | 79 | 0 | 913 | 25868.144 / 28972.234 | 1014.774 / 994.566 | 26882.918 / 30062.139 | 25921.847 | 1429 |
| ImageProcessing_Resize | 159 | 0 | 833 | 13423.745 / 59.658 | 1022.149 / 1004.678 | 14445.894 / 1217.305 | 17237.527 | 2188 |

Sample-size estimates use 95% confidence and a ±5% relative margin around the mean.
N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.
**Estimated total for a new run: 5226 workflows**, assuming comparable conditions and one independent valid VM measurement per worker per workflow.

## Pub/Sub publish to handler entry

Durations are in milliseconds, grouped by where each worker ran. These measurements use wall clocks and depend on clock synchronization.

| Worker | Placement | Valid | Excluded | Mean / median |
|---|---|---:|---:|---:|
| ImageProcessing_Flip | gcp | 277 | 0 | 71.564 / 10.245 |
| ImageProcessing_Flip | vm | 715 | 0 | 1960.035 / 1090.123 |
| ImageProcessing_Rotate | gcp | 926 | 0 | 63.737 / 32.684 |
| ImageProcessing_Rotate | vm | 66 | 0 | 36766.043 / 22608.265 |
| ImageProcessing_Filter | gcp | 917 | 0 | 31.422 / 9.055 |
| ImageProcessing_Filter | vm | 75 | 0 | 38637.451 / 42306.204 |
| ImageProcessing_Greyscale | gcp | 913 | 0 | 31.260 / 9.374 |
| ImageProcessing_Greyscale | vm | 79 | 0 | 27623.406 / 30131.653 |
| ImageProcessing_Resize | gcp | 833 | 0 | 98.654 / 9.844 |
| ImageProcessing_Resize | vm | 159 | 0 | 15471.097 / 1259.343 |

## Offloaded VM CPU usage

**Average CPU usage 11.24%**. Peak sampled interval 41.06%.

Capture from 2026-12-17T02:41:35+00:00 to 2026-12-17T02:48:53+00:00 (437.5 seconds, 437 intervals). Usage is measured across all VM CPUs.
