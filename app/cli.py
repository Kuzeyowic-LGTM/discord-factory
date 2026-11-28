from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import typer
from rich.console import Console
from rich.table import Table

from app.config import AppConfig, load_config
from app.crypto import Vault
from app.env import load_env, require
from app.orchestrator import Orchestrator
from app.storage import Storage

app = typer.Typer(add_completion=False, help="Discord hesap fabrikasi")
console = Console()


def _bootstrap(config_path: Path) -> tuple[AppConfig, Storage, httpx.AsyncClient]:
    load_env()
    cfg = load_config(config_path)
    vault = Vault(require("STATE_KEY"))
    store = Storage(Path("state.db"), vault)
    client = httpx.AsyncClient(
        http2=True,
        headers={"Accept": "*/*", "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"},
    )
    return cfg, store, client


async def _run_flow(config_path: Path, mode: str, count: int | None, invite: str | None) -> None:
    cfg, store, client = _bootstrap(config_path)
    await store.init()
    try:
        orchestrator: Orchestrator = Orchestrator(cfg, store, client)
        if mode == "create":
            ids = await orchestrator.run(count)
        elif mode == "resume":
            ids = await orchestrator.resume()
        elif mode == "join":
            if not invite:
                raise typer.BadParameter("--invite gerekli")
            ids = await orchestrator.resume()
        else:
            ids = await orchestrator.run(count)
        console.print(f"[green]{len(ids)} hesap islendi[/green]")
    finally:
        await client.aclose()


@app.command()
def create(config: Path = typer.Option(Path("config.yaml"), "--config"), count: int = 5) -> None:
    asyncio.run(_run_flow(config, "create", count, None))


@app.command()
def run(config: Path = typer.Option(Path("config.yaml"), "--config")) -> None:
    asyncio.run(_run_flow(config, "run", None, None))


@app.command()
def resume(config: Path = typer.Option(Path("config.yaml"), "--config")) -> None:
    asyncio.run(_run_flow(config, "resume", None, None))


@app.command()
def join(
    invite: str = typer.Option(..., "--invite"),
    config: Path = typer.Option(Path("config.yaml"), "--config"),
) -> None:
    asyncio.run(_run_flow(config, "join", None, invite))


@app.command()
def report(
    config: Path = typer.Option(Path("config.yaml"), "--config"),
    fmt: str = typer.Option("table", "--format"),
) -> None:
    async def _inner() -> None:
        _, store, client = _bootstrap(config)
        await store.init()
        try:
            rows = await store.summary()
        finally:
            await client.aclose()
        if fmt == "json":
            console.print_json(json.dumps(rows, ensure_ascii=False))
            return
        table = Table(title="Hesaplar")
        for col in ("id", "status", "username", "email", "reason"):
            table.add_column(col)
        for row in rows:
            table.add_row(
                row["id"], row["status"], row["username"] or "-", row["email"] or "-", row["reason"] or "-"
            )
        console.print(table)

    asyncio.run(_inner())


def main() -> None:
    app()


if __name__ == "__main__":
    main()