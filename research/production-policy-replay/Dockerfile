FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential git && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --no-cache-dir --no-deps torch \
    --index-url https://download.pytorch.org/whl/cpu
ARG PACKAGE_INDEX=https://pypi.org/simple
RUN python -m pip install --no-cache-dir --index-url "$PACKAGE_INDEX" torch \
    "setuptools>=77,<81" setuptools-scm ninja packaging \
    sortedcontainers psutil "numpy<=2.2.6" pyyaml msgspec pydantic numba \
    cachetools prometheus_client xxhash zstandard pytest ruff

WORKDIR /opt/lmcache
COPY lmcache ./lmcache
COPY csrc ./csrc
COPY setup_extensions ./setup_extensions
COPY requirements ./requirements
COPY setup.py pyproject.toml README.md LICENSE ./
ENV NO_GPU_EXT=1 \
    SETUPTOOLS_SCM_PRETEND_VERSION_FOR_LMCACHE=0.0.0 \
    MAX_JOBS=1 \
    PYTHONPATH=/opt/lmcache
RUN python setup.py build_ext --inplace
RUN python -m pip install --no-cache-dir --index-url "$PACKAGE_INDEX" cryptography
RUN python -c "from lmcache.v1.distributed.eviction_policy.lru import LRUEvictionPolicy; from lmcache.v1.distributed.eviction_policy.arc import ARCEvictionPolicy; print('Real production policies import successfully')"
WORKDIR /research
