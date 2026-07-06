"""Command-line interface: interactive by default, flag-driven for automation."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

import typer

from version_bumper import check, discovery, editor, interactive, propagation, versioning
from version_bumper.editor import (
    FIELD_APP_VERSION,
    FIELD_DEPENDENCY,
    FIELD_VERSION,
    FieldChange,
)
from version_bumper.models import Chart
from version_bumper.versioning import VersionError

app = typer.Typer(
    add_completion=False,
    help="Discover Helm charts in a folder and bump their versions.",
)


class Field(str, Enum):
    version = FIELD_VERSION
    app_version = FIELD_APP_VERSION
    dependency = FIELD_DEPENDENCY


class BumpPart(str, Enum):
    major = "major"
    minor = "minor"
    patch = "patch"


def _err(message: str) -> typer.Exit:
    typer.secho(f"error: {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


def _match_charts(charts: list[Chart], selectors: list[str]) -> list[Chart]:
    """Resolve --chart selectors against chart name or display path."""
    selected: list[Chart] = []
    for selector in selectors:
        matches = [
            c for c in charts if selector in (c.name, c.display_name)
        ]
        if not matches:
            raise _err(f"no chart matches '{selector}'")
        if len(matches) > 1:
            paths = ", ".join(c.display_name for c in matches)
            raise _err(
                f"'{selector}' is ambiguous; use a display path. Matches: {paths}"
            )
        selected.append(matches[0])
    return selected


def _report_drift(issues: list) -> None:
    if not issues:
        typer.secho("✓ all local dependency versions are in sync", fg=typer.colors.GREEN)
        return
    typer.secho(f"✗ {len(issues)} drift issue(s):", fg=typer.colors.RED)
    for issue in issues:
        typer.echo(f"  - {issue.message}")


def _print_changes(changes: list[FieldChange]) -> None:
    if not changes:
        typer.echo("No changes.")
        return
    width = max(len(c.chart.display_name) for c in changes)
    for c in changes:
        marker = " " if c.changed else "="
        typer.echo(
            f"  {marker} {c.chart.display_name:<{width}}  "
            f"{c.label}: {c.old or '∅'} -> {c.new}"
        )


@app.command()
def main(
    path: Path = typer.Argument(
        Path("."), exists=True, file_okay=False, help="Project folder to scan."
    ),
    chart: list[str] = typer.Option(
        [], "--chart", "-c",
        help="Select a chart by name or display path. Repeatable. "
             "Triggers non-interactive mode.",
    ),
    all_charts: bool = typer.Option(
        False, "--all",
        help="Select every discovered chart (use with --set-version to set "
             "the same version on all of them).",
    ),
    field: list[Field] = typer.Option(
        [], "--field",
        help="Field(s) to update (default: version). Repeatable.",
    ),
    dep: list[str] = typer.Option(
        [], "--dep",
        help="Local dependency name(s) to update (with --field dependency).",
    ),
    set_version: Optional[str] = typer.Option(
        None, "--set-version", help="Explicit version to set."
    ),
    bump: Optional[BumpPart] = typer.Option(
        None, "--bump", help="Bump major/minor/patch of the current version."
    ),
    with_dependents: bool = typer.Option(
        False, "--with-dependents",
        help="Also bump every local chart that depends on the selected charts "
             "(updates their dependency references and bumps their versions).",
    ),
    dependent_bump: BumpPart = typer.Option(
        BumpPart.patch, "--dependent-bump",
        help="Version bump applied to dependent charts with --with-dependents.",
    ),
    check_drift: bool = typer.Option(
        False, "--check",
        help="CI lint: verify local dependency references match the subchart "
             "versions. Read-only; exits non-zero on drift.",
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show changes without writing files."
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Skip confirmation prompt."
    ),
) -> None:
    """Scan PATH for Helm charts and bump versions."""
    charts = discovery.discover_charts(path)
    if not charts:
        raise _err(f"no Helm charts (Chart.yaml) found under {path}")

    if check_drift:
        mutation_flags = (
            chart or all_charts or field or dep
            or set_version is not None or bump is not None or with_dependents
        )
        if mutation_flags:
            raise _err("--check is read-only and cannot be combined with edit options")
        issues = check.check_drift(charts)
        _report_drift(issues)
        raise typer.Exit(code=1 if issues else 0)

    non_interactive = (
        bool(chart) or all_charts or set_version is not None or bump is not None
    )

    if non_interactive:
        changes = _collect_non_interactive(
            charts, chart, all_charts, field, dep, set_version, bump,
            with_dependents, dependent_bump,
        )
    else:
        try:
            changes = interactive.run(charts, assume_yes=yes, dry_run=dry_run)
        except interactive.Cancelled:
            typer.echo("Cancelled.")
            raise typer.Exit(code=1)

    typer.echo(
        f"\nPlanned changes{' (dry run)' if dry_run else ''}:"
    )
    _print_changes(changes)

    effective = [c for c in changes if c.changed]
    if not effective:
        return
    if dry_run:
        return

    if not yes:
        if non_interactive:
            if not typer.confirm(f"\nApply {len(effective)} change(s)?", default=True):
                typer.echo("Aborted.")
                raise typer.Exit(code=1)
        elif not interactive.confirm_changes(effective):
            typer.echo("Aborted.")
            raise typer.Exit(code=1)

    editor.write_changes(effective)
    typer.secho(f"Applied {len(effective)} change(s).", fg=typer.colors.GREEN)


def _collect_non_interactive(
    charts: list[Chart],
    selectors: list[str],
    all_charts: bool,
    fields: list[Field],
    deps: list[str],
    set_version: Optional[str],
    bump: Optional[BumpPart],
    with_dependents: bool = False,
    dependent_bump: BumpPart = BumpPart.patch,
) -> list[FieldChange]:
    if all_charts and selectors:
        raise _err("--all cannot be combined with --chart")
    if not all_charts and not selectors:
        raise _err("--chart (or --all) is required in non-interactive mode")
    if set_version is not None and bump is not None:
        raise _err("--set-version and --bump are mutually exclusive")
    if set_version is None and bump is None:
        raise _err("one of --set-version or --bump is required")

    field_values = [f.value for f in fields] or [FIELD_VERSION]

    if with_dependents:
        if field_values != [FIELD_VERSION]:
            raise _err("--with-dependents only applies to the chart version field")
        selected = charts if all_charts else _match_charts(charts, selectors)
        try:
            seeds = {
                c.display_name: (
                    versioning.validate(set_version) if set_version is not None
                    else versioning.bump(c.version, bump.value)
                )
                for c in selected
            }
            return propagation.plan_propagation(
                charts, seeds, dependent_bump=dependent_bump.value
            )
        except VersionError as exc:
            raise _err(str(exc))

    if FIELD_DEPENDENCY in field_values and not deps:
        raise _err("--field dependency requires at least one --dep")
    if all_charts and FIELD_DEPENDENCY in field_values:
        raise _err("--field dependency cannot be used with --all")

    selected = charts if all_charts else _match_charts(charts, selectors)
    changes: list[FieldChange] = []
    try:
        for chart in selected:
            changes.extend(
                editor.plan_changes(
                    chart,
                    fields=field_values,
                    dep_names=deps,
                    new_version=set_version,
                    bump_part=None if bump is None else bump.value,
                )
            )
    except VersionError as exc:
        raise _err(str(exc))
    return changes
