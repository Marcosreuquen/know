# How to consume know

Three ways in, all backed by the same index and the same `SearchService`/`GraphLookup` — pick based
on who's calling, not because they behave differently.

| | Use when |
|---|---|
| **MCP** | An MCP-capable AI client (Claude Code, Claude Desktop, others) should query the corpus directly as part of its own reasoning. |
| **REST API** | A non-MCP client, a script, or a service needs programmatic access. |
| **CLI** | A human at a terminal, or a shell script / CI step. |

If you're an AI agent working in a codebase that uses this corpus and MCP isn't configured, see
`skill/SKILL.md` for a fallback that uses the CLI directly. It's a plain file, not wired into any
agent host automatically — copy it into a consuming repo's own `.claude/skills/know/SKILL.md` (or
equivalent) if you want it auto-discovered there.

## MCP

Start the server: `know serve-mcp --config path/to/your.toml` (or `know-mcp --config ...`
via the console script; both run the same stdio server — see `cli.py:serve_mcp`). It speaks stdio, not
HTTP — the host process manages its lifecycle, you don't `curl` it.

### Claude Code

Register it as a project or user-level MCP server (see Claude Code's `/mcp` documentation for the
exact config location, which changes across versions) — the shape is:

```json
{
  "mcpServers": {
    "know": {
      "command": "/absolute/path/to/know/.venv/bin/know-mcp",
      "args": ["--config", "/absolute/path/to/know/config/default.toml"]
    }
  }
}
```

Use absolute paths — an MCP host doesn't necessarily launch the process with the working directory
you'd expect, and `config/default.toml`'s own paths are resolved relative to *itself*, not the cwd
(see `local-development.md`), so this is safe regardless.

### Claude Desktop / other MCP hosts

Same shape, different config file location per host. The `KNOW_CONFIG` environment variable is
an alternative to `--config` for hosts whose config format makes passing CLI args awkward:

```json
{
  "mcpServers": {
    "know": {
      "command": "/absolute/path/to/know/.venv/bin/know-mcp",
      "env": { "KNOW_CONFIG": "/absolute/path/to/know/config/default.toml" }
    }
  }
}
```

### Tools exposed

All four are documented in `mcp_server.py` itself (the docstrings *are* what the calling model reads
to decide when to use each one — keep them in sync with reality, not aspirational). Summary:

| Tool | What it does | Prefer over `search` when... |
|---|---|---|
| `search(query, top_k=10, dominio=None, doc_type=None, repo=None)` | Hybrid semantic + keyword search, ranked | you don't already know an exact repo/exchange name |
| `find_architecture(repo)` | Every indexed section of one repo's `ARCHITECTURE.md`, in reading order | you already know the repo and want all of it, not a ranked slice |
| `find_related_services(repo)` | Exact dependency graph: who calls/consumes this repo, what it calls/consumes | asking "what depends on X" / "what does X depend on" |
| `find_event_consumers(exchange)` | Exact publishers/consumers of one RabbitMQ exchange | asking "who publishes/consumes X" |

`find_related_services`/`find_event_consumers` return `{"error": "..."}` (not an exception) when no
graph is configured for the corpus, or the repo/exchange isn't found — check for that key rather than
assuming a dict response means success.

## REST API

Start it: `know serve --config path/to/your.toml` (default `127.0.0.1:8420`, from
`Config.api_host`/`api_port`). No auth in the MVP — bind to loopback and add authentication before exposing it.

### `POST /search`

```bash
curl -sS -X POST http://127.0.0.1:8420/search \
  -H "Content-Type: application/json" \
  -d '{"query": "qué microservicio cotiza tarifas por rango de fechas", "top_k": 5}'
```

Body fields (all but `query` optional): `query: str`, `top_k: int`, `dominio: str`, `doc_type: str`
(`architecture`/`evento`/`flujo`/`generic`), `repo: str`, `verbose: bool` (default `false`). Response:
`{"results": [...]}` — by default each result has `text, source_path, doc_type, section_title, repo,
dominio, score` (the same shape the MCP tools return). Pass `"verbose": true` to also get `chunk_id`,
`dense_score`, `lexical_score` — ranking-diagnostic fields, useful when debugging retrieval quality,
deliberately left out by default (see [design decisions](decisions.md):
a real agent measurably spent more time per question parsing a response padded with fields it didn't
need to answer anything).

### `GET /graph/impacto/{repo}` · `/graph/deps/{repo}` · `/graph/evento/{exchange}` · `/graph/buscar/{text}`

Direct wrappers over `GraphLookup` — same semantics as the MCP graph tools, plus `/graph/buscar/{text}`
(substring search over repo names, for when you don't know the exact name). Return `404` (not a
`{"error": ...}` body) when the corpus has no graph configured or the lookup doesn't resolve — this is
the one place REST and MCP responses differ in shape, because REST has status codes and MCP tool
returns don't.

```bash
curl -sS http://127.0.0.1:8420/graph/evento/widget-created
```

### `GET /stats` · `GET /health` · `POST /reindex`

`/stats` → chunk/file counts by `doc_type` plus the live vector store size (useful to confirm the two
stores agree). `/reindex` runs `sync.sync_index` inline and blocks until done (a few seconds to tens of
seconds depending on how much changed — see `local-development.md`; not backed by a job queue in the
MVP, see `api/routes.py`'s docstring on that endpoint for why that's fine at this scale).

## CLI

```bash
know index                                                    # incremental reindex
know search "quién consume widget-created" -k 5         # human-readable output
know search "..." --dominio ventas --doc-type architecture    # same filters as the API
know stats
know serve      [--host H --port P]
know serve-mcp
```

All commands take `--config`/`-c` (default `config/default.toml`, resolved relative to cwd — pass an
absolute path if running from somewhere else). `know search` prints score, source path, section,
and a truncated snippet per result — meant for a human reading a terminal, not for parsing; for
scripting, use the REST API and `jq`, or the MCP tools' JSON output.
