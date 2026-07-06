"""Data models for discovered Helm charts and their dependencies."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Dependency:
    """A single entry under ``dependencies:`` in a Chart.yaml."""

    name: str
    version: str | None = None
    repository: str | None = None
    alias: str | None = None
    # True when this dependency resolves to a chart that lives inside the
    # scanned project (a local subchart). Third-party dependencies that point
    # at an external repo (http(s)://, oci://, ...) are False and must never
    # have their version modified.
    is_local: bool = False

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.alias})" if self.alias else self.name


@dataclass
class Chart:
    """A Helm chart discovered on disk (a directory containing Chart.yaml)."""

    name: str
    directory: Path
    chart_yaml_path: Path
    version: str | None = None
    app_version: str | None = None
    dependencies: list[Dependency] = field(default_factory=list)
    parent: Chart | None = None
    subcharts: list[Chart] = field(default_factory=list)

    @property
    def is_subchart(self) -> bool:
        return self.parent is not None

    @property
    def depth(self) -> int:
        depth = 0
        node = self.parent
        while node is not None:
            depth += 1
            node = node.parent
        return depth

    @property
    def display_name(self) -> str:
        """Path-style label showing the chart's lineage, e.g. ``parent/child``."""
        parts = [self.name]
        node = self.parent
        while node is not None:
            parts.append(node.name)
            node = node.parent
        return "/".join(reversed(parts))

    @property
    def local_dependencies(self) -> list[Dependency]:
        return [d for d in self.dependencies if d.is_local]
