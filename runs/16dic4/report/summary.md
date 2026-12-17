# Experiment 16dic4

Workflows found in GetInput logs: 997. Completion observed: 935.
Completion not observed: 62. Statistics use completed workflows.

## VM startup

Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.
A missing VM row can also indicate that a worker ran on GCP.

| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ImageProcessing_Flip | 855 | 0 | 80 | 743.852 / 83.406 | 1052.542 / 1024.568 | 1796.393 / 1214.733 | 2353.995 | 2639 |
| ImageProcessing_Rotate | 800 | 0 | 135 | 851.119 / 57.113 | 1039.624 / 1019.757 | 1890.743 / 1120.024 | 2988.307 | 3839 |
| ImageProcessing_Filter | 753 | 0 | 182 | 1676.261 / 55.701 | 1036.987 / 1020.082 | 2713.248 / 1112.163 | 5804.197 | 7032 |
| ImageProcessing_Greyscale | 717 | 0 | 218 | 1555.634 / 56.356 | 1036.430 / 1025.652 | 2592.064 / 1118.717 | 5551.724 | 7049 |
| ImageProcessing_Resize | 685 | 0 | 250 | 1014.971 / 57.486 | 1036.118 / 1027.556 | 2051.089 / 1116.712 | 3257.431 | 3876 |

Sample-size estimates use 95% confidence and a ±5% relative margin around the mean.
N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.
**Estimated total for a new run: 7049 workflows**, assuming comparable conditions and one independent valid VM measurement per worker per workflow.

## Pub/Sub publish to handler entry

Durations are in milliseconds, grouped by where each worker ran. These measurements use wall clocks and depend on clock synchronization.

| Worker | Placement | Valid | Excluded | Mean / median |
|---|---|---:|---:|---:|
| ImageProcessing_Flip | gcp | 80 | 0 | 171.382 / 58.916 |
| ImageProcessing_Flip | vm | 855 | 0 | 10343.821 / 5028.935 |
| ImageProcessing_Rotate | gcp | 135 | 0 | 145.816 / 20.185 |
| ImageProcessing_Rotate | vm | 800 | 0 | 7241.993 / 4401.829 |
| ImageProcessing_Filter | gcp | 182 | 0 | 121.300 / 9.787 |
| ImageProcessing_Filter | vm | 753 | 0 | 8537.505 / 4415.719 |
| ImageProcessing_Greyscale | gcp | 218 | 0 | 152.740 / 10.061 |
| ImageProcessing_Greyscale | vm | 717 | 0 | 8154.452 / 3918.594 |
| ImageProcessing_Resize | gcp | 250 | 0 | 247.249 / 10.199 |
| ImageProcessing_Resize | vm | 685 | 0 | 5595.129 / 3564.146 |

## Offloaded VM CPU usage

**Average CPU usage 26.55%**. Peak sampled interval 68.13%.

Capture from 2026-12-17T03:16:52+00:00 to 2026-12-17T03:24:11+00:00 (438.4 seconds, 438 intervals). Usage is measured across all VM CPUs.
