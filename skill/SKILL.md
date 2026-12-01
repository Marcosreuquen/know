---
name: know
description: Search a configured Markdown corpus using know when relevant to a user's question. Use graph lookups when compatible graph data is available. Check source context and acknowledge missing or ambiguous results.
---

# know

A local-first retrieval service over a configured Markdown corpus. It never reasons or summarizes on its
own — every response is ranked source chunks or exact graph facts, with file paths. You still have to
read the results and answer the user yourself; this skill only tells you how to fetch the right
context instead of grepping blind through hundreds of markdown files.

## How to call it

**Prefer MCP tools if they're available in this session** — check whether tools named `search`,
`find_architecture`, `find_related_services`, `find_event_consumers` are already exposed to you (a
know MCP server may already be registered). If so, use them directly; skip the CLI fallback
below entirely.

**If no MCP tools are available**, fall back to the CLI. Locate the know checkout (commonly a
sibling directory of the repo you're working in, e.g. `../know` relative to a service repo — if
unsure, ask the user or search for a directory containing `pyproject.toml` with `name = "know"`)
and run:

```bash
<know-checkout>/.venv/bin/know search "<your question>" -k 5 \
  --config <know-checkout>/config/default.toml
```

Output is human-readable (score, file path, section, snippet) — read it directly, there's no `--json`
flag today. For the graph lookups, use the REST API instead (the CLI doesn't expose them):

```bash
# start once per session if not already running:
<know-checkout>/.venv/bin/know serve --config <know-checkout>/config/default.toml &

curl -sS http://127.0.0.1:8420/graph/evento/<exchange-name>
curl -sS http://127.0.0.1:8420/graph/impacto/<repo-name>
curl -sS http://127.0.0.1:8420/graph/deps/<repo-name>
```

## Which capability to use

Don't default to `search` for everything — it's approximate (ranked, can miss). Two of the four
capabilities are **exact** lookups and should be preferred whenever the question fits their shape:

| Question shape | Use | Why not `search` |
|---|---|---|
| "How does X work / what is Y / where is Z handled" (open, conceptual, you don't know an exact name) | `search` | This is exactly what it's for |
| "What does repo X do / what's its API / how do I run it locally" (you know the repo name) | `find_architecture(repo)` | Gets the *whole* doc in order, not a ranked slice that might miss the section you need |
| "What calls X / what breaks if I change X / what does X depend on" | `find_related_services(repo)` | This is a graph fact, not a ranking — search can return plausible-looking but incomplete answers |
| "Who publishes/consumes event X" | `find_event_consumers(exchange)` | Same reason — `search` over the event catalog can rank a chunk that *mentions* the event above the one that's actually about it |

If a graph tool returns `{"error": "..."}` (MCP) or a `404` (REST), the repo/exchange name you used
probably doesn't match exactly — fall back to `search` to find the right name first, then retry.

## Query language

The corpus is primarily Spanish with English technical terms mixed in (repo names, stack names). Query
in whichever language fits the question naturally — both work, since the embedding model is
multilingual — but prefer keeping exact identifiers (repo names, RabbitMQ exchange names, class names)
verbatim rather than translating or paraphrasing them; lexical matching depends on the exact string.

## What this skill will not tell you

- Business rules, code-level implementation details, test coverage, git/PR history — no indexer for
  any of that exists yet. If asked and `search` comes up empty or clearly off-topic, say so rather than
  guessing from architecture-doc-level context.
- A synthesized final answer. Results are inputs to your own reasoning, not the reasoning itself.
