# Experiment 16dic1

Workflows found in GetInput logs: 1000. Completion observed: 970.
Completion not observed: 30. Statistics use completed workflows.

## VM startup

Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.
A missing VM row can also indicate that a worker ran on GCP.

| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ImageProcessing_Flip | 0 | 0 | 970 | — / — | — / — | — / — | — | N/A |
| ImageProcessing_Rotate | 496 | 0 | 474 | 674.956 / 57.840 | 955.074 / 938.085 | 1630.030 / 1013.320 | 2862.739 | 4740 |
| ImageProcessing_Filter | 0 | 0 | 970 | — / — | — / — | — / — | — | N/A |
| ImageProcessing_Greyscale | 864 | 2 | 104 | 997.843 / 57.907 | 948.262 / 924.065 | 1946.105 / 1000.635 | 4381.377 | 7789 |
| ImageProcessing_Resize | 0 | 0 | 970 | — / — | — / — | — / — | — | N/A |

Sample-size estimates use 95% confidence and a ±5% relative margin around the mean.
N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.
An overall request target requires an estimate for every VM worker.

## Pub/Sub publish to handler entry

Durations are in milliseconds, grouped by where each worker ran. These measurements use wall clocks and depend on clock synchronization.

| Worker | Placement | Valid | Excluded | Mean / median |
|---|---|---:|---:|---:|
| ImageProcessing_Flip | gcp | 970 | 0 | 51.229 / 8.153 |
| ImageProcessing_Rotate | gcp | 474 | 0 | 52.540 / 7.810 |
| ImageProcessing_Rotate | vm | 496 | 0 | 1882.072 / 1239.191 |
| ImageProcessing_Filter | gcp | 970 | 0 | 189.693 / 59.922 |
| ImageProcessing_Greyscale | gcp | 104 | 0 | 110.500 / 8.809 |
| ImageProcessing_Greyscale | vm | 864 | 2 | 2162.359 / 1210.338 |
| ImageProcessing_Resize | gcp | 970 | 0 | 146.536 / 56.732 |

## Offloaded VM CPU usage

**Average CPU usage 3.71%**. Peak sampled interval 22.89%.

Capture from 2026-12-16T22:45:21+00:00 to 2026-12-16T22:57:37+00:00 (735.6 seconds, 735 intervals). Usage is measured across all VM CPUs.
