"""Discover Helm charts within a project directory and build their tree."""

from __future__ import annotations

from pathlib import Path

from ruamel.yaml import YAML

from version_bumper.models import Chart, Dependency

# A single round-trip parser is reused so reads here behave like the editor.
_yaml = YAML(typ="rt")


def _load_chart_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        data = _yaml.load(fh)
    return data or {}


def _parse_dependencies(data: dict) -> list[Dependency]:
    deps: list[Dependency] = []
    for raw in data.get("dependencies", []) or []:
        if not isinstance(raw, dict) or not raw.get("name"):
            continue
        version = raw.get("version")
        deps.append(
            Dependency(
                name=str(raw["name"]),
                version=None if version is None else str(version),
                repository=raw.get("repository"),
                alias=raw.get("alias"),
            )
        )
    return deps


def _is_local_repository(repository: str | None) -> bool:
    """A ``file://`` repository always points at a chart inside the project."""
    return bool(repository) and repository.startswith("file://")


def discover_charts(root: Path) -> list[Chart]:
    """Return all charts under ``root`` as a flat list, with the tree wired up.

    A chart is any directory containing a ``Chart.yaml``. A chart located at
    ``<parent>/charts/<name>`` is recorded as a subchart of ``<parent>``.
    Each dependency is classified as local (resolves to a discovered chart or
    uses a ``file://`` repository) or third-party.
    """
    root = Path(root)
    charts: list[Chart] = []
    by_dir: dict[Path, Chart] = {}

    for chart_yaml in sorted(root.rglob("Chart.yaml")):
        if not chart_yaml.is_file():
            continue
        directory = chart_yaml.parent.resolve()
        data = _load_chart_yaml(chart_yaml)
        chart = Chart(
            name=str(data.get("name") or directory.name),
            directory=directory,
            chart_yaml_path=chart_yaml.resolve(),
            version=None if data.get("version") is None else str(data["version"]),
            app_version=(
                None if data.get("appVersion") is None else str(data["appVersion"])
            ),
            dependencies=_parse_dependencies(data),
        )
        charts.append(chart)
        by_dir[directory] = chart

    _link_subcharts(charts, by_dir)
    _classify_dependencies(charts, by_dir)
    return charts


def _link_subcharts(charts: list[Chart], by_dir: dict[Path, Chart]) -> None:
    for chart in charts:
        # A subchart lives at <parent>/charts/<name>; its parent is the chart
        # whose directory is the grandparent of this chart's directory.
        if chart.directory.parent.name != "charts":
            continue
        parent = by_dir.get(chart.directory.parent.parent)
        if parent is not None:
            chart.parent = parent
            parent.subcharts.append(chart)


def _classify_dependencies(charts: list[Chart], by_dir: dict[Path, Chart]) -> None:
    names_in_project = {c.name for c in charts}
    for chart in charts:
        local_subchart_names = {sc.name for sc in chart.subcharts}
        for dep in chart.dependencies:
            dep.is_local = (
                _is_local_repository(dep.repository)
                or dep.name in local_subchart_names
                or dep.name in names_in_project
            )


def roots(charts: list[Chart]) -> list[Chart]:
    """Top-level charts (those that are not subcharts of another)."""
    return [c for c in charts if c.parent is None]
