"""Interactive (questionary-driven) selection and prompting."""

from __future__ import annotations

import questionary

from version_bumper import editor
from version_bumper.editor import (
    FIELD_APP_VERSION,
    FIELD_DEPENDENCY,
    FIELD_VERSION,
    FieldChange,
)
from version_bumper.models import Chart
from version_bumper.versioning import VersionError, validate


class Cancelled(Exception):
    """Raised when the user aborts the interactive flow."""


def _require(value):
    if value is None:
        raise Cancelled()
    return value


def _chart_label(chart: Chart) -> str:
    indent = "    " * chart.depth
    version = chart.version or "?"
    return f"{indent}{chart.name}  (v{version})"


def select_charts(charts: list[Chart]) -> list[Chart]:
    choices = [
        questionary.Choice(title=_chart_label(c), value=c) for c in charts
    ]
    selected = _require(
        questionary.checkbox("Select charts to update:", choices=choices).ask()
    )
    if not selected:
        raise Cancelled()
    return selected


def select_fields(chart: Chart) -> list[str]:
    choices = [
        questionary.Choice("Chart version", value=FIELD_VERSION, checked=True),
        questionary.Choice("appVersion", value=FIELD_APP_VERSION),
    ]
    # Only local subchart dependencies may be edited; third-party deps are
    # never offered.
    if chart.local_dependencies:
        choices.append(
            questionary.Choice("Local dependency version(s)", value=FIELD_DEPENDENCY)
        )
    fields = _require(
        questionary.checkbox(
            f"[{chart.display_name}] which fields?", choices=choices
        ).ask()
    )
    if not fields:
        raise Cancelled()
    return fields


def select_dependencies(chart: Chart) -> list[str]:
    choices = [
        questionary.Choice(f"{d.display_name}  ({d.version or '?'})", value=d.name)
        for d in chart.local_dependencies
    ]
    deps = _require(
        questionary.checkbox(
            f"[{chart.display_name}] which dependencies?", choices=choices
        ).ask()
    )
    return deps


def choose_apply_mode() -> tuple[str | None, str | None]:
    """Return (explicit_version, bump_part); exactly one is non-None."""
    mode = _require(
        questionary.select(
            "How should the version be set?",
            choices=[
                questionary.Choice("Bump (major/minor/patch)", value="bump"),
                questionary.Choice("Set an explicit version", value="explicit"),
            ],
        ).ask()
    )
    if mode == "bump":
        part = _require(
            questionary.select(
                "Which part?", choices=["patch", "minor", "major"]
            ).ask()
        )
        return None, part

    return prompt_explicit_version(), None


def prompt_explicit_version(message: str = "New version:") -> str:
    def _validate(text: str) -> bool | str:
        try:
            validate(text)
            return True
        except VersionError as exc:
            return str(exc)

    return _require(questionary.text(message, validate=_validate).ask())


def choose_strategy() -> str:
    """Return 'uniform' to set one version on all selected charts, else 'per_chart'."""
    return _require(
        questionary.select(
            "How do you want to apply versions?",
            choices=[
                questionary.Choice(
                    "Set the SAME version on all selected charts", value="uniform"
                ),
                questionary.Choice(
                    "Configure each chart individually", value="per_chart"
                ),
            ],
        ).ask()
    )


def select_fields_uniform() -> list[str]:
    """Fields to set uniformly across charts (per-chart deps are excluded)."""
    fields = _require(
        questionary.checkbox(
            "Which fields should get the shared version?",
            choices=[
                questionary.Choice("Chart version", value=FIELD_VERSION, checked=True),
                questionary.Choice("appVersion", value=FIELD_APP_VERSION),
            ],
        ).ask()
    )
    if not fields:
        raise Cancelled()
    return fields


def confirm_changes(changes: list[FieldChange]) -> bool:
    return bool(
        questionary.confirm(
            f"Apply {len(changes)} change(s)?", default=True
        ).ask()
    )


def run(charts: list[Chart], *, assume_yes: bool, dry_run: bool) -> list[FieldChange]:
    """Drive the full interactive flow and return the changes (written unless dry-run)."""
    selected = select_charts(charts)

    if len(selected) > 1 and choose_strategy() == "uniform":
        return _plan_uniform(selected)

    all_changes: list[FieldChange] = []
    for chart in selected:
        fields = select_fields(chart)
        dep_names: list[str] = []
        if FIELD_DEPENDENCY in fields:
            dep_names = select_dependencies(chart)
        new_version, bump_part = choose_apply_mode()
        all_changes.extend(
            editor.plan_changes(
                chart,
                fields=fields,
                dep_names=dep_names,
                new_version=new_version,
                bump_part=bump_part,
            )
        )

    return all_changes


def _plan_uniform(selected: list[Chart]) -> list[FieldChange]:
    """Set one explicit version on the chosen fields of every selected chart."""
    fields = select_fields_uniform()
    version = prompt_explicit_version(
        f"Version to set on all {len(selected)} selected charts:"
    )
    changes: list[FieldChange] = []
    for chart in selected:
        changes.extend(
            editor.plan_changes(chart, fields=fields, new_version=version)
        )
    return changes
