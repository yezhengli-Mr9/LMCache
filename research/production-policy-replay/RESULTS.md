| Dataset | Capacity (chunks) | Schedule | LRU token hit % | ARC token hit % | ARC-LRU (pp) | Seed-bootstrap 95% interval (pp) |
|---|---:|---|---:|---:|---:|---|
| chutes | 4,096 | demand | 31.422 | 32.615 | +1.194 | not IID; descriptive windows |
| chutes | 4,096 | request_tick | 24.607 | 25.116 | +0.509 | not IID; descriptive windows |
| chutes | 16,384 | demand | 70.893 | 70.696 | -0.197 | not IID; descriptive windows |
| chutes | 16,384 | request_tick | 67.007 | 66.638 | -0.369 | not IID; descriptive windows |
| chutes | 65,536 | demand | 75.120 | 74.805 | -0.315 | not IID; descriptive windows |
| chutes | 65,536 | request_tick | 74.758 | 74.205 | -0.553 | not IID; descriptive windows |
| freeinference | 4,096 | demand | 24.394 | 24.597 | +0.203 | not IID; descriptive windows |
| freeinference | 4,096 | request_tick | 18.175 | 17.491 | -0.685 | not IID; descriptive windows |
| freeinference | 16,384 | demand | 81.540 | 81.294 | -0.247 | not IID; descriptive windows |
| freeinference | 16,384 | request_tick | 71.637 | 71.064 | -0.573 | not IID; descriptive windows |
| freeinference | 65,536 | demand | 94.876 | 94.919 | +0.043 | not IID; descriptive windows |
| freeinference | 65,536 | request_tick | 94.642 | 94.526 | -0.116 | not IID; descriptive windows |
| growing-session | 64 | demand | 20.055 | 19.674 | -0.381 | [-0.810, 0.071] |
| growing-session | 64 | request_tick | 14.139 | 12.730 | -1.409 | [-2.319, -0.617] |
| growing-session | 256 | demand | 67.464 | 67.428 | -0.036 | [-0.410, 0.421] |
| growing-session | 256 | request_tick | 52.627 | 52.257 | -0.370 | [-1.095, 0.334] |
| growing-session | 1,024 | demand | 97.845 | 97.845 | +0.000 | [0.000, 0.000] |
| growing-session | 1,024 | request_tick | 97.845 | 97.845 | +0.000 | [0.000, 0.000] |
| phase-shift | 64 | demand | 52.770 | 52.353 | -0.417 | [-1.435, 0.653] |
| phase-shift | 64 | request_tick | 42.732 | 42.074 | -0.658 | [-1.496, 0.374] |
| phase-shift | 256 | demand | 96.591 | 95.696 | -0.895 | [-1.061, -0.748] |
| phase-shift | 256 | request_tick | 96.591 | 94.825 | -1.766 | [-1.979, -1.558] |
| phase-shift | 1,024 | demand | 96.591 | 96.591 | +0.000 | [0.000, 0.000] |
| phase-shift | 1,024 | request_tick | 96.591 | 96.591 | +0.000 | [0.000, 0.000] |
| shared-prefix-scan | 64 | demand | 48.534 | 49.363 | +0.828 | [0.159, 1.639] |
| shared-prefix-scan | 64 | request_tick | 46.131 | 45.967 | -0.164 | [-1.111, 0.590] |
| shared-prefix-scan | 256 | demand | 77.448 | 87.594 | +10.146 | [8.690, 11.481] |
| shared-prefix-scan | 256 | request_tick | 68.175 | 77.867 | +9.692 | [9.328, 10.005] |
| shared-prefix-scan | 1,024 | demand | 87.684 | 87.684 | +0.000 | [0.000, 0.000] |
| shared-prefix-scan | 1,024 | request_tick | 87.684 | 87.684 | +0.000 | [0.000, 0.000] |

Largest absolute reserve/create-vs-create-only hit-chunk difference: 0.

Policy callback nanoseconds per measured request (descriptive medians):
| Dataset | LRU ns/request | ARC ns/request |
|---|---:|---:|
| chutes | 2831769 | 9025366 |
| freeinference | 4498075 | 10686400 |
| growing-session | 131075 | 417999 |
| phase-shift | 15342 | 30005 |
| shared-prefix-scan | 40481 | 79701 |
