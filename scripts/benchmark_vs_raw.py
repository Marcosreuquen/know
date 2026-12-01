#!/usr/bin/env python
"""Compare grep and retrieval on configured corpus and golden queries.

The included synthetic dataset is a smoke test, not a representative benchmark.
Requires ripgrep and an index built with `know index`.
"""

from __future__ import annotations

import json
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from know.context import build_context  # noqa: E402
from know.core.config import load_config  # noqa: E402
from know.retrieval.query_analysis import analyze_query  # noqa: E402

REPEATS = 5  # per timed measurement; we report the median to damp noise


def grep_files(knowledge_root: Path, terms: list[str]) -> list[Path]:
    if not terms:
        return []
    cmd = ["rg", "--files-with-matches", "--ignore-case", "--type", "md"]
    for t in terms:
        cmd += ["-e", re.escape(t)]
    cmd.append(str(knowledge_root))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return [Path(p) for p in proc.stdout.splitlines() if p]


def timed_grep(knowledge_root: Path, terms: list[str], repeats: int = REPEATS) -> dict[str, Any]:
    times = []
    files: list[Path] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        files = grep_files(knowledge_root, terms)
        times.append(time.perf_counter() - t0)
    total_bytes = sum(p.stat().st_size for p in files if p.exists())
    return {
        "n_files": len(files),
        "total_bytes": total_bytes,
        "elapsed_s_median": statistics.median(times),
        "files": [str(p.relative_to(knowledge_root)) for p in files],
    }


def matches_expectation(relative_path: str, expectation: dict) -> bool:
    return "path" in expectation and expectation["path"] in relative_path


def grep_hits_expectation(grep_result: dict, expectations: list[dict]) -> bool:
    return any(matches_expectation(f, e) for f in grep_result["files"] for e in expectations)


def result_matches_expectation(result, expectation: dict) -> bool:
    if "path" in expectation and expectation["path"] not in result.source_path:
        return False
    if "section" in expectation:
        if not result.section_title or expectation["section"] not in result.section_title:
            return False
    return True


def first_hit_rank(results, expectations: list[dict]) -> int | None:
    for rank, result in enumerate(results, start=1):
        if any(result_matches_expectation(result, e) for e in expectations):
            return rank
    return None


def timed_know_search(search_service, query: str, channel: str, top_k: int, repeats: int = REPEATS):
    results = None
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        results = search_service.search(query, top_k, channel=channel)
        times.append(time.perf_counter() - t0)
    total_bytes = sum(len(r.text.encode("utf-8")) for r in results)
    return {
        "elapsed_s_median": statistics.median(times),
        "total_bytes": total_bytes,
        "results": results,
    }


def corpus_footprint(knowledge_root: Path, exclude_files: set[str]) -> dict[str, Any]:
    files = [p for p in knowledge_root.rglob("*.md") if p.name not in exclude_files]
    total_bytes = sum(p.stat().st_size for p in files)
    return {"n_files": len(files), "total_bytes": total_bytes}


def index_footprint(index_dir: Path) -> dict[str, Any]:
    db = index_dir / "metadata.db"
    vec = index_dir / "vectors.turbovec.bin"
    return {
        "metadata_db_bytes": db.stat().st_size if db.exists() else 0,
        "vector_store_bytes": vec.stat().st_size if vec.exists() else 0,
    }


def main() -> int:
    config = load_config(REPO_ROOT / "config" / "default.toml")
    if not config.knowledge_root.exists():
        print(f"Corpus not found at {config.knowledge_root} — skipping benchmark.")
        return 0

    golden = yaml.safe_load((REPO_ROOT / "tests" / "golden_queries.yaml").read_text(encoding="utf-8"))
    ctx = build_context(config)

    try:
        # Warm-up call: first real query pays for lazy model/thread init on
        # some backends. Excluded from the timed numbers below so latency
        # reflects steady-state, not cold start — same reasoning as
        # eval_retrieval.py not double-counting index load time.
        ctx.search_service.search("warmup", 1)
        grep_files(config.knowledge_root, ["warmup"])

        per_query = []
        for case in golden:
            query = case["query"]
            expectations = case["expect"]

            analyzed = analyze_query(
                query,
                document_frequency=ctx.metadata.document_frequency,
                corpus_size=ctx.metadata.chunk_count(),
                specific_max_df_ratio=config.specific_max_df_ratio,
            )
            grep_result = timed_grep(config.knowledge_root, analyzed.content_terms)
            grep_hit = grep_hits_expectation(grep_result, expectations)

            channels = {}
            for channel in ("dense", "lexical", "fused"):
                measured = timed_know_search(ctx.search_service, query, channel, top_k=10)
                rank = first_hit_rank(measured["results"], expectations)
                channels[channel] = {
                    "elapsed_s_median": measured["elapsed_s_median"],
                    "total_bytes_top5": sum(
                        len(r.text.encode("utf-8")) for r in measured["results"][:5]
                    ),
                    "rank": rank,
                }

            per_query.append(
                {
                    "query": query,
                    "grep": {
                        "n_files": grep_result["n_files"],
                        "total_bytes": grep_result["total_bytes"],
                        "elapsed_s_median": grep_result["elapsed_s_median"],
                        "hit": grep_hit,
                    },
                    "know": channels,
                }
            )
            print(f"  measured: {query!r}")

        full_corpus = corpus_footprint(config.knowledge_root, set(config.exclude_files))
        index_size = index_footprint(config.index_dir)

        results = {
            "meta": {
                "n_queries": len(golden),
                "repeats_per_measurement": REPEATS,
                "embedding_model": config.embedding_model,
                "corpus_root": str(config.knowledge_root),
            },
            "corpus_footprint": full_corpus,
            "index_footprint": index_size,
            "per_query": per_query,
        }

        out_path = REPO_ROOT / "benchmarks" / "results.json"
        out_path.parent.mkdir(exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nWrote {out_path}")
        return 0
    finally:
        ctx.close()


if __name__ == "__main__":
    raise SystemExit(main())
