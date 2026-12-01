#!/usr/bin/env python
"""Retrieval evaluation against the golden query set.

Reports recall@1/3/5/10 and MRR over `tests/golden_queries.yaml`, and can
break results down per retrieval channel (dense / lexical / fused) so a
ranking change can be attributed rather than guessed at.

    python scripts/eval_retrieval.py                 # fused (what /search returns)
    python scripts/eval_retrieval.py --channels      # compare dense vs lexical vs fused
    python scripts/eval_retrieval.py --verbose       # show the miss for each failing query

Requires an already-built index (`know index`).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from know.context import build_context  # noqa: E402
from know.core.config import load_config  # noqa: E402


def matches(result, expectation: dict) -> bool:
    if "path" in expectation and expectation["path"] not in result.source_path:
        return False
    if "section" in expectation:
        if not result.section_title or expectation["section"] not in result.section_title:
            return False
    return True


def first_hit_rank(results, expectations: list[dict]) -> int | None:
    """1-based rank of the first result matching any expectation, else None."""
    for rank, result in enumerate(results, start=1):
        if any(matches(result, e) for e in expectations):
            return rank
    return None


def evaluate(ranks: list[int | None], cutoffs=(1, 3, 5, 10)) -> dict:
    n = len(ranks)
    report = {f"recall@{k}": sum(1 for r in ranks if r is not None and r <= k) / n for k in cutoffs}
    report["MRR"] = sum(1.0 / r for r in ranks if r is not None) / n
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(REPO_ROOT / "config" / "default.toml"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--channels", action="store_true", help="Break down by retrieval channel.")
    parser.add_argument("--verbose", action="store_true", help="Show what came back for misses.")
    args = parser.parse_args()

    config = load_config(args.config)
    if not config.knowledge_root.exists():
        print(f"Corpus not found at {config.knowledge_root} — skipping evaluation.")
        return 0

    golden = yaml.safe_load((REPO_ROOT / "tests" / "golden_queries.yaml").read_text(encoding="utf-8"))
    ctx = build_context(config)

    try:
        channels = ["fused"]
        if args.channels:
            channels = ["dense", "lexical", "fused"]

        per_channel_ranks: dict[str, list[int | None]] = {c: [] for c in channels}

        for case in golden:
            query = case["query"]
            expectations = case["expect"]

            for channel in channels:
                results = ctx.search_service.search(query, args.top_k, channel=channel)
                rank = first_hit_rank(results, expectations)
                per_channel_ranks[channel].append(rank)

                if args.verbose and channel == "fused":
                    status = f"rank {rank}" if rank else "MISS"
                    print(f"\n[{status:>7}] {query}")
                    if rank is None:
                        for r in results[:3]:
                            print(f"          got: {r.source_path} § {r.section_title}")

        print()
        for channel in channels:
            report = evaluate(per_channel_ranks[channel])
            metrics = "  ".join(f"{k}={v:.2f}" for k, v in report.items())
            print(f"{channel:>8}:  {metrics}")
        return 0
    finally:
        ctx.close()


if __name__ == "__main__":
    raise SystemExit(main())
