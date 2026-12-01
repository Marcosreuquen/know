# Key concepts

Background for anyone (human or agent) working on this codebase who isn't already fluent in vector
search / IR terminology. Each section says what the concept is, then how *this project specifically*
uses it — not a generic tutorial.

## Core philosophy: retrieve, don't reason

know never calls an LLM. `SearchService`, the MCP tools, and the REST API all return ranked
chunks of text with metadata — never a synthesized "here's the answer" paragraph. The reasoning is
left entirely to whatever calls this service (a coding agent, a human). This is a deliberate boundary,
not a missing feature: it's what makes the service model-agnostic (it doesn't care if the caller is
Claude, GPT, or a human reading a terminal) and keeps its output auditable (every claim traces to an
exact chunk and file, not a paraphrase that might have drifted from the source).

## Chunking

Splitting a document into retrievable pieces smaller than the whole file. Why it matters here: search
relevance and embedding quality degrade when a chunk mixes unrelated content, and a whole
`ARCHITECTURE.md` isn't one topic — its "Stack" section and "Setup local" section answer completely
different questions.

know chunks by markdown heading (`ingestion/md_sections.py`), not by fixed character/token count
— the corpus's own document structure (H1 title, H2 sections, H3 for `EVENTOS.md`'s per-exchange
entries) is a better chunk boundary than an arbitrary sliding window, because it's already how a human
who wrote the docs organized the content. Oversized sections still get capped
(`ingestion/chunker.py:cap_text`) on paragraph boundaries, since a few sections (mermaid diagrams in
`flujos/*.md`) run long enough to hurt embedding quality on their own.

One chunking decision worth knowing about explicitly: every chunk's text is prefixed with its
document's identity (`# <repo>\n## <section>\n\n...`) — see [design decisions](decisions.md) for why this isn't
just cosmetic; without it, near-identical sections across different repos (`## Setup local`) were
indistinguishable to both search channels.

## Embeddings and vectorization

An embedding model turns text into a fixed-length vector of floats such that texts with similar
*meaning* end up as vectors that are close together (by cosine similarity / dot product) — this is
what lets a search for "cómo levanto el buscador de vuelos" find a chunk that never uses those exact
words, if it's semantically about the same thing.

`embeddings/sentence_transformer_engine.py` wraps a local `sentence-transformers` model
(`paraphrase-multilingual-MiniLM-L12-v2` by default — chosen for being lightweight and multilingual,
since the corpus mixes Spanish prose with English technical terms; not yet validated as the *best*
choice, see the configuration). It runs entirely on the local machine (CPU by default) — no text is
ever sent to an external embedding API. Vectors are L2-normalized at encode time, so cosine similarity
reduces to a plain dot product, which is what `VectorStore.search` actually computes.

## Vector search / ANN and turbovec

Given a query vector, "find the k most similar vectors" is trivial to compute exactly (compare
against every stored vector) but slow at scale — **A**pproximate **N**earest **N**eighbor search
trades a small amount of accuracy for a large speedup by not checking every vector.

turbovec (`index/vector_store/turbovec_store.py`) is this project's ANN library. Its specific
selling point for this use case isn't raw speed — it's that it supports **online ingest**: vectors can
be added and removed one at a time with no "rebuild/retrain the index" step, which matters because the
corpus this project targets is regenerated constantly (see [design decisions](decisions.md) for the measured
recall/speed numbers and why it was picked over FAISS). It stores vectors in a *quantized* form
(4-bit by default here) rather than raw 32-bit floats, trading a small amount of precision for a large
reduction in memory — irrelevant at this corpus's current scale (thousands of chunks), but the reason
turbovec exists and scales to millions.

turbovec only stores `id -> vector`. It has no idea what text or metadata a given id corresponds to —
that's `MetadataStore`'s job (see [design decisions](decisions.md)).

## Lexical search: BM25 and FTS5

Vector search alone is bad at exact identifiers — an embedding model has no special reason to place
`widget-created` close to a query containing that exact string, since it's not a natural-language
concept, it's an arbitrary technical name. Lexical (keyword) search complements this: BM25 is the
standard scoring function for "how relevant is this document to these query terms", based on term
frequency and how rare each term is across the corpus (its IDF — inverse document frequency: a term
appearing in a handful of documents is worth more evidence than one in half of them).

know uses SQLite's built-in FTS5 extension (`index/metadata_store.py`) as its lexical index —
`chunks_fts`, an FTS5 virtual table kept in sync with the `chunks` table via triggers, queried with
`bm25(chunks_fts, ...)`. FTS5 supports per-column weights, which this project uses deliberately (see
[design decisions](decisions.md)) to make a match in a chunk's `section_title` count for more than the same
match buried in body text.

## Hybrid search and Reciprocal Rank Fusion (RRF)

"Hybrid search" means combining dense (vector) and lexical (keyword) retrieval, since each covers
the other's blind spot — dense for semantic/conceptual queries, lexical for exact
identifiers/jargon. The hard part is combining two ranked lists whose *scores* aren't comparable
(cosine similarity is bounded [-1, 1]; BM25 scores are unbounded and depend on corpus statistics).

**Reciprocal Rank Fusion** sidesteps that by ignoring scores entirely and only using rank position: a
result's fused score is the sum, over every ranked list it appears in, of `1 / (k + rank)` (this
project uses `k=60`, a commonly-used default — see `Config.rrf_k`). A result ranked #1 in two
different lists scores higher than one ranked #1 in only one, without needing to know anything about
the two lists' score distributions. `retrieval/hybrid_search.py:reciprocal_rank_fusion` implements
this generically over any number of ranked lists — which is what let a *third* channel
([design decisions](decisions.md)'s "specific terms" channel) get added without changing the fusion logic
itself, only what gets fed into it.

## Why a separate graph lookup instead of just indexing `grafo.json`

`grafo.json` encodes exact structured facts (repo A calls repo B over HTTP; exchange X is published by
service A, consumed by services B/C/D) — the kind of data a graph database or even a plain adjacency
list answers exactly, not the kind of data embedding-and-ranking is a good fit for. `GraphLookup`
(`graph/graph_lookup.py`) reads it directly and answers `impacto`/`deps`/`evento` queries
deterministically — no ranking, no approximation, no chunking. See [design decisions](decisions.md) for the
concrete case where this matters: "who consumes `widget-created`" is only *reliably* answered by
the graph lookup, not by even the tuned hybrid search, because search returns the most relevant text,
not a verified, complete list.

## MCP (Model Context Protocol)

An open protocol (by Anthropic) for exposing tools/data to LLM applications in a standardized way —
the same idea as a REST API, but designed specifically for how agentic LLM clients discover and call
tools (structured tool descriptions the model reads to decide when to use them, typically over local
stdio or HTTP). `mcp_server.py` exposes this project's retrieval capabilities as MCP tools so any
MCP-capable client (Claude Code, Claude Desktop, and others) can call them directly, without going
through the REST API. See `how-to-consume.md` for configuration.
