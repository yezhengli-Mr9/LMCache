# Held-out clock-sensitivity results

All 144 arms verified. Mean per-window input-token hit rates; adjacent windows are descriptive, not IID replicates. No inference occurs.

| Trace | Capacity (chunks) | Schedule | LRU hit % | ARC hit % | ARC-LRU (pp) |
|---|---:|---|---:|---:|---:|
| freeinference | 4,096 | demand | 12.660 | 12.280 | -0.381 |
| freeinference | 4,096 | request_tick | 8.356 | 8.008 | -0.347 |
| freeinference | 4,096 | clock | 8.015 | 7.490 | -0.525 |
| freeinference | 16,384 | demand | 47.633 | 47.199 | -0.435 |
| freeinference | 16,384 | request_tick | 35.581 | 36.343 | +0.762 |
| freeinference | 16,384 | clock | 34.043 | 34.826 | +0.783 |
| freeinference | 65,536 | demand | 92.878 | 92.845 | -0.033 |
| freeinference | 65,536 | request_tick | 88.372 | 87.803 | -0.570 |
| freeinference | 65,536 | clock | 88.363 | 87.703 | -0.660 |
| chutes | 4,096 | demand | 23.071 | 26.307 | +3.235 |
| chutes | 4,096 | request_tick | 16.936 | 22.079 | +5.143 |
| chutes | 4,096 | clock | 15.844 | 20.979 | +5.135 |
| chutes | 16,384 | demand | 51.383 | 50.019 | -1.364 |
| chutes | 16,384 | request_tick | 45.777 | 45.286 | -0.490 |
| chutes | 16,384 | clock | 45.834 | 45.230 | -0.604 |
| chutes | 65,536 | demand | 61.032 | 59.989 | -1.043 |
| chutes | 65,536 | request_tick | 59.525 | 59.035 | -0.490 |
| chutes | 65,536 | clock | 59.549 | 59.080 | -0.469 |

## Paired schedule differences

| Trace | Capacity | Policy | Clock-demand (pp) | Clock-request tick (pp) |
|---|---:|---|---:|---:|
| freeinference | 4,096 | lru | -4.645 | -0.340 |
| freeinference | 4,096 | arc | -4.790 | -0.518 |
| freeinference | 16,384 | lru | -13.590 | -1.538 |
| freeinference | 16,384 | arc | -12.373 | -1.517 |
| freeinference | 65,536 | lru | -4.515 | -0.009 |
| freeinference | 65,536 | arc | -5.142 | -0.100 |
| chutes | 4,096 | lru | -7.227 | -1.092 |
| chutes | 4,096 | arc | -5.328 | -1.100 |
| chutes | 16,384 | lru | -5.549 | +0.058 |
| chutes | 16,384 | arc | -4.789 | -0.056 |
| chutes | 65,536 | lru | -1.483 | +0.024 |
| chutes | 65,536 | arc | -0.909 | +0.045 |

## Clock activity and sample coverage

| Trace | Capacity | Policy | Scheduled ticks | Effective ticks | Confirmed evictions |
|---|---:|---|---:|---:|---:|
| freeinference | 4,096 | lru | 12,757 | 890 | 1,098,915 |
| freeinference | 4,096 | arc | 12,757 | 939 | 1,105,278 |
| freeinference | 16,384 | lru | 12,757 | 2,316 | 10,745,161 |
| freeinference | 16,384 | arc | 12,757 | 2,279 | 10,401,386 |
| freeinference | 65,536 | lru | 12,757 | 173 | 1,933,819 |
| freeinference | 65,536 | arc | 12,757 | 183 | 2,045,570 |
| chutes | 4,096 | lru | 56,913 | 2,471 | 2,437,480 |
| chutes | 4,096 | arc | 56,913 | 2,307 | 2,275,524 |
| chutes | 16,384 | lru | 56,913 | 548 | 1,537,923 |
| chutes | 16,384 | arc | 56,913 | 550 | 1,545,836 |
| chutes | 65,536 | lru | 56,913 | 104 | 1,111,308 |
| chutes | 65,536 | arc | 56,913 | 105 | 1,120,770 |

Distinct measured requests: 6,144.
Distinct complete input-chunk accesses before configuration replays: 19,858,093.

Completion-order serial events do not reconstruct real concurrent pinning, asynchronous thread phase, I/O or inference. The clock is a causal frequency ablation, not a production-equivalence claim.
