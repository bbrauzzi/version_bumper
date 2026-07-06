"""Resolve the local dependency graph between discovered charts.

An edge ``A -> B`` means chart *A* declares a **local** dependency that resolves
to chart *B* (a subchart in the project). Third-party dependencies have no edge.
Charts are identified by their unique ``display_name``.
"""

from __future__ import annotations

from version_bumper.models import Chart, Dependency

# chart display_name -> list of (declared dependency, resolved target chart)
DependencyIndex = dict[str, list[tuple[Dependency, Chart]]]


def _resolve_target(
    chart: Chart,
    dep: Dependency,
    by_dir: dict,
    by_name: dict[str, Chart],
) -> Chart | None:
    """Map a local dependency to the chart it points at.

    Prefer an exact ``file://`` path resolution (unambiguous); fall back to
    matching the dependency name against a discovered chart.
    """
    if dep.repository and dep.repository.startswith("file://"):
        rel = dep.repository[len("file://"):]
        target_dir = (chart.directory / rel).resolve()
        target = by_dir.get(target_dir)
        if target is not None:
            return target
    return by_name.get(dep.name)


def build_dependency_index(charts: list[Chart]) -> DependencyIndex:
    """Resolve every chart's local dependencies to their target charts."""
    by_dir = {c.directory: c for c in charts}
    by_name: dict[str, Chart] = {}
    for c in charts:
        by_name.setdefault(c.name, c)

    index: DependencyIndex = {}
    for chart in charts:
        resolved: list[tuple[Dependency, Chart]] = []
        for dep in chart.local_dependencies:
            target = _resolve_target(chart, dep, by_dir, by_name)
            if target is not None and target.display_name != chart.display_name:
                resolved.append((dep, target))
        index[chart.display_name] = resolved
    return index


def topo_order(charts: list[Chart], index: DependencyIndex) -> list[str]:
    """Return chart ids in dependency-first order (a target before its dependents).

    Uses post-order DFS over the dependency edges; back-edges (cycles, which a
    valid Helm graph never has) are skipped so this always terminates.
    """
    order: list[str] = []
    visited: set[str] = set()
    visiting: set[str] = set()

    def visit(cid: str) -> None:
        if cid in visited or cid in visiting:
            return
        visiting.add(cid)
        for _dep, target in index.get(cid, []):
            visit(target.display_name)
        visiting.discard(cid)
        visited.add(cid)
        order.append(cid)

    for chart in charts:
        visit(chart.display_name)
    return order
