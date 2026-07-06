"""Round-trip editing of Chart.yaml files, preserving comments and ordering."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml import YAML

from version_bumper import versioning
from version_bumper.models import Chart
from version_bumper.versioning import BumpPart, VersionError

# Field identifiers used across the CLI and interactive layers.
FIELD_VERSION = "version"
FIELD_APP_VERSION = "app-version"
FIELD_DEPENDENCY = "dependency"

_yaml = YAML(typ="rt")
_yaml.preserve_quotes = True
# Match the indentation style Helm charts conventionally use so that block
# sequences (e.g. dependencies) round-trip without being re-indented.
_yaml.indent(mapping=2, sequence=4, offset=2)


@dataclass
class FieldChange:
    """A single before -> after edit applied to a chart."""

    chart: Chart
    label: str  # human-readable field name, e.g. "version" or "dependency:redis"
    old: str | None
    new: str

    @property
    def changed(self) -> bool:
        return self.old != self.new


def _load(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return _yaml.load(fh) or {}


def _dump(path: Path, data: dict) -> None:
    buffer = io.StringIO()
    _yaml.dump(data, buffer)
    path.write_text(buffer.getvalue(), encoding="utf-8")


def _resolve_value(current: str | None, new_version: str | None, bump_part: BumpPart | None) -> str:
    if new_version is not None:
        return versioning.validate(new_version)
    if bump_part is not None:
        return versioning.bump(current, bump_part)
    raise VersionError("either an explicit version or a bump part must be given")


def plan_changes(
    chart: Chart,
    *,
    fields: list[str],
    dep_names: list[str] | None = None,
    new_version: str | None = None,
    bump_part: BumpPart | None = None,
) -> list[FieldChange]:
    """Compute the edits for a chart without touching disk."""
    dep_names = dep_names or []
    changes: list[FieldChange] = []

    if FIELD_VERSION in fields:
        changes.append(
            FieldChange(chart, "version", chart.version,
                        _resolve_value(chart.version, new_version, bump_part))
        )

    if FIELD_APP_VERSION in fields:
        changes.append(
            FieldChange(chart, "appVersion", chart.app_version,
                        _resolve_value(chart.app_version, new_version, bump_part))
        )

    if FIELD_DEPENDENCY in fields:
        by_name = {d.name: d for d in chart.dependencies}
        for name in dep_names:
            dep = by_name.get(name)
            if dep is None:
                raise VersionError(f"{chart.display_name} has no dependency '{name}'")
            if not dep.is_local:
                raise VersionError(
                    f"refusing to modify third-party dependency '{name}' "
                    f"in {chart.display_name}"
                )
            changes.append(
                FieldChange(chart, f"dependency:{name}", dep.version,
                            _resolve_value(dep.version, new_version, bump_part))
            )

    return changes


def write_changes(changes: list[FieldChange]) -> None:
    """Apply already-computed changes to disk, grouped per Chart.yaml."""
    by_path: dict[Path, list[FieldChange]] = {}
    for change in changes:
        by_path.setdefault(change.chart.chart_yaml_path, []).append(change)

    for path, group in by_path.items():
        data = _load(path)
        for change in group:
            _apply_one(data, change)
        _dump(path, data)


def _apply_one(data: dict, change: FieldChange) -> None:
    if change.label == "version":
        data["version"] = change.new
    elif change.label == "appVersion":
        data["appVersion"] = change.new
    elif change.label.startswith("dependency:"):
        dep_name = change.label.split(":", 1)[1]
        for entry in data.get("dependencies", []) or []:
            if isinstance(entry, dict) and entry.get("name") == dep_name:
                entry["version"] = change.new
                break
