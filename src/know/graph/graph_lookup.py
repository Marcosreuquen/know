"""Reads the corpus's `grafo.json` (repo-level dependency graph: HTTP calls +
RabbitMQ pub/sub, derived from the `ARCHITECTURE.md` docs, not the runtime)
and answers deterministic structural questions.

This is **not** vectorial retrieval — it's the graph itself, so it's exact,
not approximate. It returns structured data and reads `graph_file` from config instead of assuming a fixed path, so a corpus without a graph
file (most won't have one) just means `load_graph_lookup` returns `None` —
graph endpoints become unavailable, everything else in the platform is
unaffected.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from know.core.config import Config


class GraphLookup:
    def __init__(self, data: dict[str, Any]) -> None:
        self._nodes: dict[str, dict] = {n["id"]: n for n in data["nodes"]}
        self._http_edges: list[dict] = data.get("http_edges", [])
        self._exchanges: dict[str, dict] = data.get("exchanges", {})

    @classmethod
    def from_file(cls, path: Path) -> GraphLookup:
        return cls(json.loads(path.read_text(encoding="utf-8")))

    # -- lookups ------------------------------------------------------------

    def find_repo(self, query: str) -> str | None:
        """Exact match, or the single case-insensitive substring match. Returns
        None if not found or ambiguous — callers surface `search_repos` instead."""
        if query in self._nodes:
            return query
        candidates = [n for n in self._nodes if query.lower() in n.lower()]
        return candidates[0] if len(candidates) == 1 else None

    def search_repos(self, text: str) -> list[str]:
        return sorted(n for n in self._nodes if text.lower() in n.lower())

    def _dominio_of(self, repo: str) -> str | None:
        return self._nodes.get(repo, {}).get("dominio")

    def _http_out(self, repo: str) -> list[str]:
        return sorted({e["to"] for e in self._http_edges if e["from"] == repo})

    def _http_in(self, repo: str) -> list[str]:
        return sorted({e["from"] for e in self._http_edges if e["to"] == repo})

    def _published_by(self, repo: str) -> list[str]:
        return sorted(ex for ex, v in self._exchanges.items() if repo in v.get("publishers", []))

    def _consumed_by(self, repo: str) -> list[str]:
        return sorted(ex for ex, v in self._exchanges.items() if repo in v.get("consumers", []))

    # -- structured query results --------------------------------------------

    def impacto(self, repo: str) -> dict[str, Any] | None:
        """Who breaks if `repo` changes: HTTP callers + consumers of events it publishes."""
        r = self.find_repo(repo)
        if r is None:
            return None

        published_events = []
        for exchange in self._published_by(r):
            info = self._exchanges[exchange]
            consumers = [c for c in info.get("consumers", []) if c != r]
            published_events.append(
                {"exchange": exchange, "flujo": info.get("flujo", ""), "consumers": consumers}
            )

        return {
            "repo": r,
            "dominio": self._dominio_of(r),
            "http_callers": self._http_in(r),
            "published_events": published_events,
        }

    def deps(self, repo: str) -> dict[str, Any] | None:
        """What `repo` depends on: HTTP calls it makes + events it consumes."""
        r = self.find_repo(repo)
        if r is None:
            return None

        consumed_events = []
        for exchange in self._consumed_by(r):
            info = self._exchanges[exchange]
            consumed_events.append(
                {
                    "exchange": exchange,
                    "flujo": info.get("flujo", ""),
                    "publishers": info.get("publishers", []),
                }
            )

        return {
            "repo": r,
            "dominio": self._dominio_of(r),
            "http_calls": self._http_out(r),
            "consumed_events": consumed_events,
        }

    def evento(self, exchange: str) -> dict[str, Any] | None:
        name = exchange
        if name not in self._exchanges:
            candidates = [e for e in self._exchanges if exchange.lower() in e.lower()]
            if len(candidates) != 1:
                return None
            name = candidates[0]

        info = self._exchanges[name]
        return {
            "exchange": name,
            "flujo": info.get("flujo", ""),
            "publishers": info.get("publishers", []),
            "consumers": info.get("consumers", []),
        }


def load_graph_lookup(config: Config) -> GraphLookup | None:
    if not config.graph_file:
        return None
    path = config.knowledge_root / config.graph_file
    if not path.exists():
        return None
    return GraphLookup.from_file(path)
