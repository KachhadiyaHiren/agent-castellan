"""`castellan audit` command group: verify and tail audit logs."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from ..audit import verify as audit_verify
from ..errors import CastellanError
from ..models import AuditEntry, Effect
from ._common import fail

audit_app = typer.Typer(help="Verify and tail audit logs.", no_args_is_help=True)

FileArg = Annotated[Path, typer.Argument(help="Audit log (JSONL) file.")]


@audit_app.command("verify")
def verify(file: FileArg) -> None:
    """Verify the hash chain. Exit 0 if intact, 1 if tampered, 3 on failure to read."""
    try:
        result = audit_verify.verify_log(file)
    except NotImplementedError:
        fail("the audit verifier is not implemented yet")
    except (CastellanError, OSError) as exc:
        fail(str(exc))
    if result.ok:
        typer.echo(f"OK: {result.entries} entries verified")
        return
    typer.echo(f"FAILED at seq {result.bad_seq}: {result.reason}")
    raise typer.Exit(1)


def _read_entries(file: Path) -> Iterator[AuditEntry]:
    try:
        with file.open("rb") as stream:
            for number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    yield AuditEntry.model_validate_json(line)
                except ValidationError:
                    fail(f"{file}:{number}: not a valid audit entry")
    except OSError as exc:
        fail(str(exc))


@audit_app.command("tail")
def tail(
    file: FileArg,
    run: Annotated[str | None, typer.Option("--run", help="Only entries of this run id.")] = None,
    tool: Annotated[str | None, typer.Option("--tool", help="Exact tool name.")] = None,
    role: Annotated[str | None, typer.Option("--role", help="Exact agent role.")] = None,
    effect: Annotated[Effect | None, typer.Option("--effect", help="Decision effect.")] = None,
    lines: Annotated[int, typer.Option("-n", "--lines", min=1, help="Entries to show.")] = 20,
) -> None:
    """Show the most recent audit entries, optionally for one run."""
    entries = (
        e
        for e in _read_entries(file)
        if (run is None or e.principal.run_id == run)
        and (tool is None or e.call.tool == tool)
        and (role is None or e.principal.role == role)
        and (effect is None or e.decision.effect == effect)
    )
    for e in deque(entries, maxlen=lines):
        rule = e.decision.rule_id or "-"
        typer.echo(
            f"{e.seq} {e.at.isoformat()} run={e.principal.run_id} agent={e.principal.agent_id} "
            f"role={e.principal.role} tool={e.call.tool} effect={e.decision.effect.value} "
            f"rule={rule}"
        )


def register(app: typer.Typer) -> None:
    """Register the `audit` command group on the CLI app."""
    app.add_typer(audit_app, name="audit", help="Verify and tail audit logs.")
