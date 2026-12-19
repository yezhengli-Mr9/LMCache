# Production-policy prefix-cache replay

| Counterpart / research | Relationship and distinction |
|---|---|
| [PrefixSim](https://github.com/cacheMon/PrefixSim/tree/c8a7205bb8dcd49d3cbed4dd34b1a11edcdb855f) | Public prefix-cache evaluation reference. Its resident-block reuse accounting is not the same as LMCache's contiguous-prefix contract; its results are not directly compared here. |
| [libCacheSim](https://github.com/1a1a11a/libCacheSim) | General cache-policy reference, not a substitute for the production MP lifecycle. |
| [When Fancy Eviction Fails](https://arxiv.org/abs/2609.28870) | Motivation for workload-sensitive comparisons and reporting negative results; this replay is not a full reproduction of the paper. |

| Related LMCache work | State when checked | Boundary |
|---|---|---|
| [LMCache/LMCache#7593](https://github.com/LMCache/LMCache/issues/7593) | Open proposal | Product comparison CLI is gated on CODEOWNER approval. |
| [LMCache/LMCache#5833](https://github.com/LMCache/LMCache/issues/5833) | Open | Existing CLOCK-FIFO discussion already compares synthetic LRU/ARC behavior; no duplicate CLOCK implementation here. |
| [LMCache/LMCache#7275](https://github.com/LMCache/LMCache/pull/7275) | Open | Separate simulator prefix-recency fix. |
| [LMCache/LMCache#6803](https://github.com/LMCache/LMCache/pull/6803) | Open | Separate mixed-footprint simulator validation. |
| [LMCache/LMCache#5840](https://github.com/LMCache/LMCache/pull/5840) | Open | Separate model-identity simulator fix. |
| [LMCache/LMCache#7236](https://github.com/LMCache/LMCache/pull/7236) | Merged | Production ARC reservation/ghost-hit semantics included in the pinned source. |
| [LMCache/LMCache#7213](https://github.com/LMCache/LMCache/pull/7213) | Merged | Existing ARC victim-selection optimization included in the pinned source. |

## What this contributes

A standalone, fork-only reproducibility package using the actual
`LRUEvictionPolicy`, `ARCEvictionPolicy`, `ObjectKey`, eviction actions and
lifecycle callbacks. Algorithms are neither copied nor stubbed. The Linux
image compiles the real common C++ extensions with `NO_GPU_EXT=1`.

No installed LMCache command, product class or public product interface is
added. The proposed product feature remains gated on CODEOWNER approval.
This is research-enabling evidence, not a new algorithm or a novelty claim.

| Evidence | Contents |
|---|---|
| [protocol.txt](protocol.txt) | Protocol fixed before policy results: sample selection, hit semantics, capacity, lifecycle, schedule and metrics. |
| [results.json](results.json) | Every arm, raw counters, runtime packages, source/dataset/protocol/harness SHA256 values and completion flag. |
| [RESULTS.md](RESULTS.md) | All default-lifecycle comparisons, both pressure schedules, synthetic paired-seed intervals and diagnostic lifecycle comparison. |
| [validation.txt](validation.txt) | Focused lint/package checks and 63 passing cases: 16 new harness contracts and 47 unchanged upstream policy tests. |
| [policy_replay.py](policy_replay.py) | Streaming trace parser and complete 552-arm experiment; checkpoints remain explicitly incomplete until the matrix finishes. |
| [test_policy_replay.py](test_policy_replay.py) | Cold/hot reuse, incomplete tails, gaps, pins, oversized requests, zero capacity, pressure timing and malformed/truncated records. |
| [summarize.py](summarize.py) | Regenerate and validate comparison tables from the raw results. |
| [image-id.txt](image-id.txt) | Local validation image ID; the image itself is not published. |

The pre-implementation harness test run failed at collection because
`policy_replay` did not exist. The final focused run passes. One additional
upstream CLI configuration test, `TestARCConfiguration.test_l1_cli_accepts_arc`,
is explicitly deselected: it auto-discovers unrelated gRPC/P2P components, and
the minimal policy-only image lacks gRPC and generated bindings. It was tried
and failed with `ModuleNotFoundError: grpc`; it is not claimed as passing.

## Findings

These are mean per-window/per-seed input-token hit rates, not pooled rates.

| Selected prespecified case | LRU | ARC | ARC minus LRU | Interpretation |
|---|---:|---:|---:|---|
| Chutes, 4,096 chunks, demand | 31.422% | 32.615% | +1.194 pp | ARC wins on this small-cache public sample. |
| FreeInference, 16,384 chunks, demand | 81.540% | 81.294% | -0.247 pp | LRU is slightly better on this coding-agent sample. |
| Shared-prefix scan, 256 chunks, demand | 77.448% | 87.594% | +10.146 pp | Synthetic ARC advantage; exploratory paired-seed interval [8.690, 11.481] pp. Not a production improvement claim. |
| Phase shift, 256 chunks, demand | 96.591% | 95.696% | -0.895 pp | A synthetic regression for ARC; paired-seed interval [-1.061, -0.748] pp. |

Across all 12 public trace/capacity/schedule comparisons in the default
lifecycle, ARC is better in four and LRU in eight; ARC-minus-LRU ranges from
-0.685 to +1.194 pp. These are descriptive differences from adjacent bounded
windows, not statistical significance or deployment-wide rankings.
All comparisons, not just selected examples, are in [RESULTS.md](RESULTS.md).
The serial reserve/create ablation changes zero hit chunks across the matrix.

These mixed results support an evaluation tool rather than a blanket policy
replacement. They do **not** justify a new hybrid policy or an algorithmic
novelty claim. Pressure-tick differences demonstrate sensitivity to the
replay schedule, not that the real asynchronous controller should be disabled.

The 552 completed arms cover 11,904 measured request instances and 14,758,337
complete input-chunk accesses before multiplying by policy/configuration
replays. Raw counts, usable prefixes, stranded suffixes, skipped admissions,
evictions and callback timings are retained for every arm.

An initial incomplete replay was stopped to replace an unnecessary full-cache
set copy with equivalent cardinality bookkeeping. The protocol, workload
selection and policy semantics did not change; only the complete restarted
run is included here.

## Workloads and interpretation

| Axis | Prespecified values |
|---|---|
| Production traces | First 4,096 requests each from FreeInference and Chutes; four non-overlapping 1,024-request windows per trace. |
| Trace measurement | Each window starts empty, warms on 256 requests, then measures 768; policies reset between windows. |
| Trace capacities | 4,096 / 16,384 / 65,536 chunks. |
| Synthetic workloads | Shared-prefix scan, phase shift, growing sessions; seeds 0 through 4. |
| Synthetic measurement | 512 requests per seed/workload; first 128 warm, next 384 measured. |
| Synthetic capacities | 64 / 256 / 1,024 chunks. |
| Schedules | Demand eviction; demand eviction plus an after-request pressure tick at occupancy >= 0.8, eviction ratio 0.2. |
| Lifecycle ablation | Reserve then create; create only. No concurrency occurs between the paired callbacks. |
| Arms | 192 public-trace arms plus 360 synthetic arms = 552. |
| Primary reuse metric | Mean per-window/per-seed `16 * contiguous_hit_chunks / input_tokens`; incomplete tails stay in the denominator. |
| Uncertainty | Adjacent production windows are descriptive, not IID samples. Synthetic intervals use 10,000 paired bootstrap resamples over five seeds; they are exploratory, low-replicate intervals. |

Full positional uint64 block IDs are retained in genuine ObjectKeys, with one
model/group/rank. Only complete input chunks are cacheable; output tokens and
oracle next-access fields are not used. Resident suffixes behind the first
missing chunk do not count as hits and do not receive read touches.

Admission pins already-resident request keys and frees only the needed slots.
If the complete request is larger than capacity, all *new* admissions are
skipped without evicting warm residents. The same rule applies to both
policies; skipped counts are reported. This explicit admission rule is part
of this replay, not an assertion that it reproduces all production writes.

ARC's capacity is its observed resident high-water mark, as in production;
the harness does not overwrite private state. Actions are synchronously
confirmed through `on_keys_removed`. Residency never exceeds capacity, and
policy tracked counts are checked after every request.

### Limits

- The real controller runs asynchronously, normally once per second.
  An after-request pressure tick is only a schedule ablation.
- Traces are completion-ordered and replayed serially, without overlapping
  arrivals, real I/O, pin durations, abandonment, deadlines or allocation races.
- First-prefix samples and cold-window resets are not full-trace replication
  and do not establish deployment-wide superiority.
- Fixed-size, single-model chunks do not model mixed models, variable
  footprints, byte-weighted admission, multi-tier movement or transfer costs.
- No KV tensors are allocated and no model inference runs. Hit rates are not
  TTFT, accelerator throughput, billed-token reductions or CUDA/ROCm parity.
- Callback times include real Python policy locks/callbacks but exclude parsing,
  key creation and resident bookkeeping. They are descriptive single-pass
  measurements on a shared host, not a controlled latency benchmark.
- CPU validation ran in Linux Docker, limited to two CPUs and 6 GiB RAM,
  with network disabled during replay. No accelerator or Azure experiment
  is claimed.

## Reproduce

Run the following from this evidence directory on a Docker Linux host.
The source checkout must be exactly the pinned revision:

```bash
git clone https://github.com/LMCache/LMCache.git upstream
git -C upstream checkout 8e45061af8401ad7b66aa2594e968732c3d8425c
docker build -t lmcache-policy-research -f Dockerfile upstream
mkdir -p traces
curl -fL -o traces/freeinference.lcp.zst \
  https://huggingface.co/datasets/harvardMadsys/2026_prefixcache/resolve/ba89a343a048073dda72617bb6087910da6214d0/freeinference.lcp.zst
curl -fL -o traces/chutes.lcp.zst \
  https://huggingface.co/datasets/harvardMadsys/2026_prefixcache/resolve/ba89a343a048073dda72617bb6087910da6214d0/chutes.lcp.zst
docker run --rm --cpus 2 --memory 6g --pids-limit 256 --network none \
  -e PYTHONHASHSEED=0 -e OMP_NUM_THREADS=1 -e MKL_NUM_THREADS=1 \
  --mount "type=bind,source=$PWD,target=/research" \
  --mount "type=bind,source=$PWD/traces,target=/data,readonly" \
  lmcache-policy-research \
  python -u policy_replay.py --traces /data --output /research/results.json
docker run --rm --cpus 2 --memory 6g --network none \
  --mount "type=bind,source=$PWD,target=/research" \
  lmcache-policy-research python summarize.py results.json > RESULTS.md
```

The Dockerfile defaults to public PyPI. The validation host used its existing
credential-free package mirror through the `PACKAGE_INDEX` build argument
after public artifact downloads failed TLS negotiation; TLS validation was
not disabled. `results.json` records exact installed package versions. The
build-time version override is local-only, not a release artifact.

For the identical focused validation selection, additionally bind the two
unchanged upstream files into `/validation/test_lru_eviction_policy.py` and
`/validation/test_arc_eviction_policy.py`, then run:

```bash
python -m pip check
ruff check --line-length 88 --select E,F,B,SLF \
  policy_replay.py test_policy_replay.py summarize.py
python -m pytest -q --rootdir=/ test_policy_replay.py \
  /validation/test_lru_eviction_policy.py \
  /validation/test_arc_eviction_policy.py \
  --deselect=validation/test_arc_eviction_policy.py::TestARCConfiguration::test_l1_cli_accepts_arc
```

## Data attribution and integrity

The original dataset is
[harvardMadsys/2026_prefixcache](https://huggingface.co/datasets/harvardMadsys/2026_prefixcache),
revision `ba89a343a048073dda72617bb6087910da6214d0`, by **Yiyu Liu,
Minlan Yu and Juncheng Yang**, released under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Associated work: [When Fancy Eviction Fails](https://arxiv.org/abs/2609.28870).
This package transforms a bounded trace prefix into aggregated policy metrics;
original trace files are not included. No endorsement is implied.

| Download | SHA256 |
|---|---|
| FreeInference | `39f75bbba1ce912546517802719ef7742d0db7fa53dcbc66681bba090aa5d1f7` |
| Chutes | `da57f89c74db817c121d24d3d6e4bc415eb7dd54aa72548c6971a991bd99970b` |

The full compressed-file hashes are verified before replay. Parsing only a
prefix does not independently verify the entire zstd frame checksum.
The directory-local `.gitattributes` disables newline normalization for this
evidence package so the recorded raw-file SHA256 values remain verifiable
after a Windows-to-Linux Git checkout; ordinary text diffs remain available.
Source files use Apache-2.0 SPDX headers, matching the source repository.

## Held-out clock-sensitivity follow-up

The initial after-request pressure tick is not the real controller's
once-per-second clock. A separate, prespecified follow-up compares the two
timing approximations on previously unused requests, alongside a demand-only
control. It reuses the byte-identical base replay and the same production
policies, source revision and hash-verified datasets.

| Follow-up evidence | Contents |
|---|---|
| [clock_protocol.txt](clock_protocol.txt) | Fixed held-out selection, causal clock phase/boundary, metrics and limitations. |
| [clock_replay.py](clock_replay.py) | One-second clock between atomic completion-order events; no host sleeps, new eviction algorithm or product interface. |
| [test_clock_replay.py](test_clock_replay.py) | Eleven new contracts, including equality with an independent literal-tick reference over five seeded streams. |
| [clock_validation.txt](clock_validation.txt) | 27 passing cases: eleven clock contracts and sixteen original harness cases; focused lint passes. |
| [clock_results.json](clock_results.json) | All 144 arms, raw timing/reuse/occupancy counters, completion flag, runtime and executed evidence hashes. |
| [CLOCK_RESULTS.md](CLOCK_RESULTS.md) | Every capacity/schedule comparison and paired timing differences; generated by [summarize_clock.py](summarize_clock.py). |

The follow-up skips requests 0..4095 and compares requests 4096..8191 from
each trace: four 1,024-request windows per trace, each reset and warmed on 256
requests before measuring 768. The matrix is two traces, four windows, two
policies, three capacities (4,096/16,384/65,536 chunks) and three schedules.
Reserve/create is fixed because the previous serial lifecycle ablation
changed zero hit chunks; this does not establish equivalence under concurrency.

The clock epoch is the first completion timestamp of each window. Subsequent
one-second ticks are processed before the event at/after the tick, including
equal-time boundaries. There are no pins between atomic requests. Idle ticks
below the watermark are skipped analytically without changing cache state;
scheduled and effective counts are recorded. No post-final-event idle tail
is included.

This is a **causal frequency-sensitivity ablation**, not an asynchronous serving
reproduction: it cannot recover real overlapping arrivals, thread start phase,
pin durations, I/O or callback delay. Only one fixed clock phase is tested.
Adjacent trace windows remain descriptive, not independent samples, and
no inference/GPU/TTFT/billed-token claim is made.

The clock tests first failed because the standalone implementation did not
exist, then passed after implementation. The previous 552-arm results and
recorded source/protocol/harness bytes are unchanged. Product implementation
remains gated on CODEOWNER approval in LMCache/LMCache#7593.

### Held-out findings

All **144 arms completed**, covering 6,144 measured requests and 19,858,093
complete input-chunk accesses before configuration replays. Every arm,
scheduled/effective tick count and paired schedule difference is retained in
[clock_results.json](clock_results.json) and [CLOCK_RESULTS.md](CLOCK_RESULTS.md).

| Selected held-out case | LRU token hit | ARC token hit | ARC minus LRU |
|---|---:|---:|---:|
| FreeInference, 16,384 chunks, demand | 47.633% | 47.199% | -0.435 pp |
| FreeInference, 16,384 chunks, request tick | 35.581% | 36.343% | +0.762 pp |
| FreeInference, 16,384 chunks, one-second clock | 34.043% | 34.826% | +0.783 pp |
| Chutes, 4,096 chunks, one-second clock | 15.844% | 20.979% | +5.135 pp |

The one-second clock preserves the sign of the mean ARC-minus-LRU difference
in **all six** trace/capacity cases relative to request ticks. Across both
policies and all cases, clock-minus-request-tick token-hit differences range
from **-1.538 to +0.058 pp**. This qualifies the previous frequency
approximation on these held-out samples; it is not universal equivalence.

Demand-only versus pressure scheduling reverses the mean policy ranking in
one of six cases (FreeInference at 16,384 chunks). Clock-minus-demand
differences range from **-13.590 to -0.909 pp**. This shows sensitivity to
pressure-driven retention in the serial replay, not that the production
controller should be disabled: real allocation, fragmentation, concurrency,
copy costs and serving latency are absent.

Under the clock schedule ARC wins two of six mean trace/capacity comparisons
and LRU wins four. Mixed results continue to favor evaluation tooling over a
blanket replacement or an unsupported new hybrid policy. Adjacent bounded
windows do not justify IID confidence intervals or a deployment-wide ranking.

Reproduce the follow-up in the same image and bounded Docker setup, replacing
the replay command with:

```bash
python -m pytest -q test_clock_replay.py test_policy_replay.py
python -u clock_replay.py --traces /data --output /research/clock_results.json
python summarize_clock.py clock_results.json > CLOCK_RESULTS.md
```
