# Architecture

know is a local-first retrieval service: it turns a folder of markdown documentation into a
searchable index and exposes that index over REST, MCP, and a CLI. It does not call an LLM anywhere
in its own code — see [concepts.md](concepts.md#core-philosophy-retrieve-dont-reason) for why that's
a deliberate boundary, not a missing feature.

This document describes the current prototype and its data flow.

## Data flow

```
knowledge_root/*.md
       │
       ▼
  scanner.py ──classifies by filename/path convention──▶ one Parser per doc-type
       │                                                  (architecture_md / eventos_md /
       │                                                   flujo_md / generic_md)
       ▼
  chunker.py (caps oversized sections)
       │
       ▼
   list[Chunk]  (text already prefixed with "# <repo/flow/doc>\n## <section>\n\n...")
       │
       ├────────────────────────────┐
       ▼                            ▼
EmbeddingEngine.encode()      MetadataStore.upsert_chunks()
       │                       (SQLite: chunks + chunks_fts + manifest)
       ▼                            │
VectorStore.upsert()  ◀─────────────┘  (sync.py drives both from one file diff)
 (turbovec IdMapIndex)

                    ── at query time ──

           query
             │
             ▼
    SearchService.search()
     ┌───────┼────────────┐
     ▼       ▼            ▼
  dense   lexical      specific    (3 independent channels, see concepts.md)
     │       │            │
     └───────┴────────────┘
             ▼
   reciprocal_rank_fusion()
             │
             ▼
      list[SearchResult]
             │
       ┌─────┼──────┬─────────────┐
       ▼     ▼      ▼             ▼
  REST API  CLI   MCP server   scripts/eval_retrieval.py
```

`GraphLookup` (reads `grafo.json`) is a separate, parallel path — not part of the chunk/embedding
pipeline at all. It answers a different class of question (exact dependency-graph lookups) and is
deliberately not folded into ranked search; see [concepts.md](concepts.md#why-a-separate-graph-lookup-instead-of-just-indexing-grafojson).

## Module map

```
src/know/
  core/
    config.py           Config (pydantic model) + TOML loader
    models.py            Chunk, ManifestEntry, SearchResult
    ids.py                 stable_uint64 / chunk_id, sqlite signed-int wraparound helpers
  ingestion/
    scanner.py             walks knowledge_root, picks a parser per file, infers `dominio`
    parsers/
      base.py                Parser ABC + _make_chunks (shared: doc_label prefix, capping, ids)
      architecture_md.py       ARCHITECTURE.md convention
      eventos_md.py             EVENTOS.md convention (one chunk per RabbitMQ exchange)
      flujo_md.py                flujos/*.md convention
      generic_md.py               fallback for anything else
    md_sections.py           generic H1/H2/H3 splitter shared by all parsers
    chunker.py                cap_text: splits an oversized section on paragraph boundaries
  embeddings/
    base.py                  EmbeddingEngine interface
    sentence_transformer_engine.py   the only implementation today
    factory.py                 config → EmbeddingEngine
  index/
    vector_store/
      base.py                  VectorStore interface (add/remove/upsert/search/save/load)
      turbovec_store.py          the only implementation today
      faiss_store.py               unimplemented — the concrete swap point, see decisions.md
      factory.py                     config → VectorStore
    metadata_store.py           SQLite: chunks, chunks_fts (FTS5), manifest, corpus-stat caches
    sync.py                      incremental reindex: diffs the manifest, drives both stores
  retrieval/
    query_analysis.py            stopword filter + corpus-frequency-based "specific term" split
    hybrid_search.py               reciprocal_rank_fusion
    service.py                      SearchService — the one entry point every caller uses
  graph/
    graph_lookup.py               grafo.json reader — impacto/deps/evento/search_repos
  api/
    main.py, routes.py, schemas.py    FastAPI app
  mcp_server.py                       MCP tools (stdio transport), thin wrapper over SearchService/GraphLookup
  context.py                          AppContext: wires config → embedder → stores → SearchService
  cli.py                               typer CLI: index / search / stats / serve / serve-mcp
```

## Why three retrieval channels

`SearchService.search()` runs dense (embedding similarity), lexical (BM25 over all content terms)
and specific (BM25 over only corpus-rare terms) independently, then fuses the three ranked lists with
Reciprocal Rank Fusion. This isn't a default hybrid-search pattern applied on faith — the third
channel targets rare terms that may be diluted by common words. See
[design decisions](decisions.md)
for the measured before/after and [concepts.md](concepts.md#hybrid-search-and-reciprocal-rank-fusion-rrf)
for what each channel is actually for.

## Storage layout on disk

```
<index_dir>/
  metadata.db              SQLite: chunks, chunks_fts (FTS5 virtual table), manifest
  vectors.turbovec.bin      turbovec IdMapIndex, written by VectorStore.save()
```

Both are plain local files — no server process, no network dependency. `metadata.db` is the source
of truth; `vectors.turbovec.bin` is a derived index that can be rebuilt from it (delete it and rerun
`know index` — every chunk id is deterministic, so the rebuild reproduces the same ids). See
[design decisions](decisions.md)
for why the split works that way.
