# Design decisions

- **SQLite and a derived vector index:** SQLite holds chunk text, metadata, and the manifest; turbovec stores vectors by stable ID. Index persistence order matters for recovery.
- **Backend abstraction:** `VectorStore` isolates the turbovec implementation; the FAISS implementation is currently a stub.
- **Stable chunk IDs:** IDs preserve case to avoid collisions between distinct headings and are mapped to signed integers for SQLite.
- **Document context in chunks:** each chunk includes its document and section headings to distinguish repeated sections.
- **Hybrid retrieval:** dense, lexical, and rare-term searches are fused by rank. FTS column weights favor titles and repository names. Query stopwords are removed before corpus frequency is used to identify rare terms.
- **Separate graph lookup:** compatible structured graph data answers relationship queries without inferring them from text search. The graph is optional.
- **MCP and REST:** MCP exposes only implemented tools. REST omits diagnostic scores unless `verbose` is requested. MCP is constrained to the 1.x API used by this implementation.

These are implementation choices, not proof of search quality on a new corpus. See tests and [the postmortem](../POSTMORTEM.md).
