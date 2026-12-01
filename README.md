# know

Local-first search for Markdown documentation, available through a CLI, REST API, and MCP server. It combines semantic embeddings, full-text search, and reciprocal rank fusion to return source passages; it does not generate answers or call an LLM. An optional structured graph provides exact lookups for supported relationship queries.

> **Status: paused prototype.** A small exploratory agent study did not demonstrate a time or token advantage over searching files directly. The study is not independently reproducible from this repository. See [the postmortem](POSTMORTEM.md).

## Try it

The default configuration indexes the small synthetic corpus in `tests/fixtures/`. It is intended to demonstrate the workflow, not to establish search quality or performance.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/know index
.venv/bin/know search "quién consume el evento widget-created" -k 5
.venv/bin/know stats
.venv/bin/know serve-mcp    # or: .venv/bin/know serve for REST
```

The first run downloads the embedding model; subsequent indexing and searches run locally. To index your own Markdown, change `knowledge_root` in `config/default.toml` or supply a different TOML file with `--config`. Paths in that file are relative to the file itself. Use a separate `index_dir` for each corpus.

## How it works

Markdown is split by headings, embedded, and indexed in SQLite FTS5 and turbovec. Search combines dense, lexical, and rare-term channels with reciprocal rank fusion. Results retain their file and section provenance. If the configured corpus includes a compatible `grafo.json`, graph endpoints provide exact relationship lookups; otherwise search still works.

See [architecture](docs/architecture.md), [concepts](docs/concepts.md), [design decisions](docs/decisions.md), and [usage and MCP configuration](docs/how-to-consume.md). An optional [agent skill](skill/SKILL.md) is included.

## Development and evaluation

```bash
.venv/bin/python -m pytest tests/ -q
.venv/bin/python scripts/eval_retrieval.py --channels --verbose
```

The included golden queries are a tiny synthetic smoke test, not a benchmark. For a meaningful evaluation, use a representative corpus, an independently labeled query set, and a baseline that reflects actual usage. See [local development](docs/local-development.md).

## Limitations

- The REST API has no authentication and defaults to loopback; do not expose it publicly without adding protection.
- Graph lookup requires a compatible, separately supplied graph; know does not construct one.
- Search is approximate, and the synthetic sample is too small to establish retrieval quality.
- Index state is process-local: concurrent servers need a restart or their own reindex after changes.
- This prototype has not established an end-to-end advantage for AI agents.
