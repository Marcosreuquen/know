# Local development

Use Python 3.12, create a virtual environment, and run `pip install -e ".[dev]"`. The first indexing run downloads the embedding model.

The default configuration uses the synthetic corpus in `tests/fixtures/` and stores its index in `.index-demo/`. Change `knowledge_root` and use a separate `index_dir` to work with another corpus; paths are relative to the TOML file.

```bash
know index
know search "quién consume widget-created" -k 5
know serve
know serve-mcp
python -m pytest tests/ -q
python scripts/eval_retrieval.py --channels --verbose
```

The bundled golden queries are a small smoke test, not a meaningful quality benchmark. Integration tests use the actual embedding model and vector backend, so they can take longer and require a cached model or network access.

The index can be rebuilt by deleting its configured directory and running `know index`. Running multiple processes over the same index while reindexing can leave already-running processes with stale state; restart them after changes.
