"""Drift linter: verify local dependency references match the subchart versions.

In an umbrella/monorepo layout it is easy for a chart's
``dependencies[].version`` to fall out of sync with the actual ``version`` of
the local subchart it points at. This is a read-only check intended for CI.
"""

from __future__ import annotations

from dataclasses import dataclass

import semver

from version_bumper import graph
from version_bumper.models import Chart

MISMATCH = "mismatch"        # exact pin that disagrees with the target version
CONSTRAINT = "constraint"    # range/constraint the target version fails to satisfy


@dataclass
class DriftIssue:
    chart: Chart            # the chart whose dependency reference is stale
    dep_name: str
    declared: str          # version string in the dependency entry
    actual: str            # the target subchart's real version
    kind: str

    @property
    def message(self) -> str:
        where = f"{self.chart.display_name} -> {self.dep_name}"
        if self.kind == CONSTRAINT:
            return (
                f"{where}: declared constraint '{self.declared}' is not satisfied "
                f"by the subchart version {self.actual}"
            )
        return (
            f"{where}: declares {self.declared} but the subchart is {self.actual}"
        )


def _is_exact(version: str) -> bool:
    try:
        semver.Version.parse(version)
        return True
    except ValueError:
        return False


def _constraint_violated(declared: str, actual: str) -> bool | None:
    """True/False if we can evaluate the constraint, else None (can't tell)."""
    try:
        return not semver.Version.parse(actual).match(declared)
    except ValueError:
        return None  # e.g. npm-style ^/~/x ranges semver can't parse here


def check_drift(charts: list[Chart]) -> list[DriftIssue]:
    """Return every stale local dependency reference across the charts."""
    index = graph.build_dependency_index(charts)
    issues: list[DriftIssue] = []
    for chart in charts:
        for dep, target in index[chart.display_name]:
            declared, actual = dep.version, target.version
            if declared is None or actual is None:
                continue
            if _is_exact(declared):
                if declared != actual:
                    issues.append(
                        DriftIssue(chart, dep.name, declared, actual, MISMATCH)
                    )
            elif _constraint_violated(declared, actual) is True:
                issues.append(
                    DriftIssue(chart, dep.name, declared, actual, CONSTRAINT)
                )
    return issues
