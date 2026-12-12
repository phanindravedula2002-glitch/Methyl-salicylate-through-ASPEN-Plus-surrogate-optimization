"""Batch execution of DOE cases with checkpointing.

A sweep of a few thousand rigorous RD simulations runs for days and will get
interrupted at some point. Everything here is built around that. Results are
appended to disk as they arrive, and a restarted run skips the cases already
present.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)


def completed_ids(out_path: str | Path) -> set[int]:
    path = Path(out_path)
    if not path.exists():
        return set()
    try:
        return set(pd.read_csv(path)["case_id"].astype(int))
    except Exception:  # noqa: BLE001 - a truncated checkpoint is recoverable
        log.warning("could not parse existing results at %s, starting fresh", path)
        return set()


def run_sweep(
    backend,
    samples: pd.DataFrame,
    out_path: str | Path,
    checkpoint_every: int = 10,
    resume: bool = True,
) -> pd.DataFrame:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    done = completed_ids(out_path) if resume else set()
    todo = samples[~samples["case_id"].astype(int).isin(done)]
    if done:
        log.info("resuming: %d cases already complete, %d remaining", len(done), len(todo))

    buffer: list[dict] = []
    started = time.time()
    header_needed = not out_path.exists() or out_path.stat().st_size == 0

    for i, (_, case) in enumerate(todo.iterrows(), start=1):
        payload = case.to_dict()
        result = backend.run_case(payload)
        buffer.append({**payload, **result})

        if i % checkpoint_every == 0 or i == len(todo):
            frame = pd.DataFrame(buffer)
            frame.to_csv(out_path, mode="a", header=header_needed, index=False)
            header_needed = False
            buffer.clear()

            elapsed = time.time() - started
            rate = i / max(elapsed, 1e-9)
            remaining = (len(todo) - i) / max(rate, 1e-9)
            log.info(
                "%d/%d cases  |  %.2f case/s  |  ~%.1f h remaining",
                i, len(todo), rate, remaining / 3600.0,
            )

    return pd.read_csv(out_path)
