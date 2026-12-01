from __future__ import annotations

from pathlib import Path

import typer

from know.context import build_context
from know.core.config import load_config
from know.index.sync import sync_index

app = typer.Typer(help="know — local-first knowledge platform CLI.")

_CONFIG_OPTION = typer.Option("config/default.toml", "--config", "-c", help="Path to a know TOML config.")


@app.command()
def index(config: Path = _CONFIG_OPTION) -> None:
    """Incrementally (re)index the corpus: only re-embeds files whose content hash changed."""
    cfg = load_config(config)
    ctx = build_context(cfg)
    try:
        result = sync_index(cfg, ctx.metadata, ctx.vector_store, ctx.embedder)
    finally:
        ctx.close()

    typer.echo(
        "\n".join(
            [
                f"files added:      {result.files_added}",
                f"files updated:    {result.files_updated}",
                f"files unchanged:  {result.files_unchanged}",
                f"files removed:    {result.files_removed}",
                f"chunks indexed:   {result.chunks_indexed}",
                f"chunks removed:   {result.chunks_removed}",
            ]
        )
    )


@app.command()
def search(
    query: str,
    config: Path = _CONFIG_OPTION,
    top_k: int = typer.Option(10, "--top-k", "-k"),
    dominio: str | None = typer.Option(None, help="Filter by dominio (business domain)."),
    doc_type: str | None = typer.Option(None, help="Filter by doc_type (architecture/evento/flujo/generic)."),
    repo: str | None = typer.Option(None, help="Filter by repo name."),
) -> None:
    """Run a search against the current index."""
    cfg = load_config(config)
    ctx = build_context(cfg)
    try:
        results = ctx.search_service.search(query, top_k, dominio=dominio, doc_type=doc_type, repo=repo)
    finally:
        ctx.close()

    if not results:
        typer.echo("No results.")
        raise typer.Exit()

    for r in results:
        header = f"[{r.score:.4f}] {r.source_path}"
        if r.section_title:
            header += f" § {r.section_title}"
        typer.echo(header)
        snippet = r.text.strip().replace("\n", " ")
        typer.echo(f"    {snippet[:200]}{'…' if len(snippet) > 200 else ''}")
        typer.echo("")


@app.command()
def stats(config: Path = _CONFIG_OPTION) -> None:
    """Print index size / composition."""
    cfg = load_config(config)
    ctx = build_context(cfg)
    try:
        s = ctx.metadata.stats()
        typer.echo(f"chunks: {s['chunks']}  files: {s['files']}  vector_store: {ctx.vector_store.size}")
        for doc_type, count in s["by_doc_type"].items():
            typer.echo(f"  {doc_type}: {count}")
    finally:
        ctx.close()


@app.command()
def serve(
    config: Path = _CONFIG_OPTION,
    host: str | None = typer.Option(None),
    port: int | None = typer.Option(None),
) -> None:
    """Run the FastAPI server."""
    import uvicorn

    from know.api.main import create_app

    cfg = load_config(config)
    fastapi_app = create_app(cfg)
    uvicorn.run(fastapi_app, host=host or cfg.api_host, port=port or cfg.api_port)


@app.command("serve-mcp")
def serve_mcp(config: Path = _CONFIG_OPTION) -> None:
    """Run the MCP server (stdio transport) — what an MCP host (Claude Code,
    Claude Desktop, etc.) launches. See docs/how-to-consume.md for host config
    examples. Equivalent to the `know-mcp` console script."""
    import know.mcp_server as mcp_server

    cfg = load_config(config)
    mcp_server._ctx = build_context(cfg)
    try:
        mcp_server.mcp.run(transport="stdio")
    finally:
        mcp_server._ctx.close()


if __name__ == "__main__":
    app()
