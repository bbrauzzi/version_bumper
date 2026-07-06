"""Graph-aware version propagation.

When a chart's version changes, every local chart that depends on it must (a)
update its ``dependencies[].version`` reference and (b) bump its own version,
transitively up the graph. This is the coordination work that makes editing a
single subchart version tedious by hand in an umbrella/monorepo layout.
"""

from __future__ import annotations

from version_bumper import graph, versioning
from version_bumper.editor import FieldChange
from version_bumper.models import Chart
from version_bumper.versioning import BumpPart


def plan_propagation(
    charts: list[Chart],
    seeds: dict[str, str],
    *,
    dependent_bump: BumpPart = "patch",
) -> list[FieldChange]:
    """Compute the full cascade of changes for a set of seed version changes.

    ``seeds`` maps a chart ``display_name`` to its new version (the charts the
    user explicitly bumped/set). Returns the seed version changes plus, for
    every transitively-dependent chart, the updated dependency reference(s) and
    a ``dependent_bump`` of that chart's own version.
    """
    index = graph.build_dependency_index(charts)
    by_id = {c.display_name: c for c in charts}
    order = graph.topo_order(charts, index)

    # final[cid] = the new version for charts whose version changes.
    final: dict[str, str] = {}
    for cid, new in seeds.items():
        chart = by_id.get(cid)
        if chart is not None and new != chart.version:
            final[cid] = new

    # Walk dependency-first: by the time we reach a chart, all charts it depends
    # on already have their final versions assigned.
    for cid in order:
        chart = by_id[cid]
        affected = any(
            final.get(target.display_name) not in (None, dep.version)
            for dep, target in index[cid]
        )
        if affected and cid not in final:
            final[cid] = versioning.bump(chart.version, dependent_bump)

    # Emit changes in a stable order: each chart's own version bump, then its
    # updated dependency references.
    changes: list[FieldChange] = []
    for chart in charts:
        cid = chart.display_name
        if cid in final and final[cid] != chart.version:
            changes.append(FieldChange(chart, "version", chart.version, final[cid]))
        for dep, target in index[cid]:
            target_new = final.get(target.display_name)
            if target_new is not None and target_new != dep.version:
                changes.append(
                    FieldChange(chart, f"dependency:{dep.name}", dep.version, target_new)
                )
    return changes
