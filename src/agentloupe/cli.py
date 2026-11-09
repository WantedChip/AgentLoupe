"""Root Typer CLI entrypoint for AgentLoupe (v0.7.3)."""

from __future__ import annotations

import logging
from typing import Optional

import typer

from agentloupe._version import __version__
from agentloupe.ci.cli import ci_app

logger = logging.getLogger(__name__)

app = typer.Typer(
    name="agentloupe",
    help="AgentLoupe: Zero-infra, OpenTelemetry-native local debugger for multi-agent LLM pipelines.",
    no_args_is_help=True,
)

# Register CI subcommand group
app.add_typer(ci_app, name="ci")


def version_callback(value: bool) -> None:
    """Print AgentLoupe version and exit."""
    if value:
        typer.echo(f"AgentLoupe version {__version__}")
        raise typer.Exit()


@app.callback()
def main_callback(
    version: Optional[bool] = typer.Option(
        None,
        "--version",
        "-v",
        help="Show version and exit.",
        callback=version_callback,
        is_eager=True,
    ),
) -> None:
    """AgentLoupe CLI: Multi-agent pipeline observability, replay, diffing, and CI regression testing."""
    pass


@app.command("server", help="Start the local AgentLoupe API and UI server daemon.")
def server_command(
    host: str = typer.Option("127.0.0.1", "--host", help="Host address to bind to."),
    port: int = typer.Option(8000, "--port", help="Port to listen on."),
    db_path: Optional[str] = typer.Option(None, "--db-path", help="Path to SQLite trace database."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload for local development."),
) -> None:
    """Launch the AgentLoupe FastAPI and WebSocket server."""
    import uvicorn
    from agentloupe.server.app import create_app

    server_app = create_app(db_path=db_path)
    uvicorn.run(server_app, host=host, port=port, reload=reload)


def main() -> None:
    """Console script entrypoint registered in pyproject.toml."""
    app()


if __name__ == "__main__":
    main()
