from version_bumper import discovery, editor, propagation


def _by_label(changes):
    return {(c.chart.name, c.label): (c.old, c.new) for c in changes}


def test_bump_lib_cascades_up_the_chain(propagation_project):
    charts = discovery.discover_charts(propagation_project)
    changes = propagation.plan_propagation(charts, {"lib": "1.0.1"})

    got = _by_label(changes)
    # lib's own bump
    assert got[("lib", "version")] == ("1.0.0", "1.0.1")
    # app: dependency ref updated + its own version patch-bumped
    assert got[("app", "dependency:lib")] == ("1.0.0", "1.0.1")
    assert got[("app", "version")] == ("2.0.0", "2.0.1")
    # umbrella: dependency ref updated + its own version patch-bumped
    assert got[("umbrella", "dependency:app")] == ("2.0.0", "2.0.1")
    assert got[("umbrella", "version")] == ("3.0.0", "3.0.1")


def test_dependent_bump_level_is_configurable(propagation_project):
    charts = discovery.discover_charts(propagation_project)
    changes = propagation.plan_propagation(
        charts, {"lib": "2.0.0"}, dependent_bump="minor"
    )
    got = _by_label(changes)
    assert got[("app", "version")] == ("2.0.0", "2.1.0")
    assert got[("umbrella", "version")] == ("3.0.0", "3.1.0")


def test_seed_version_wins_over_propagated_bump(propagation_project):
    # Bumping app directly: umbrella reacts, but app keeps the explicit seed value.
    charts = discovery.discover_charts(propagation_project)
    changes = propagation.plan_propagation(charts, {"app": "2.5.0"})
    got = _by_label(changes)
    assert got[("app", "version")] == ("2.0.0", "2.5.0")
    assert got[("umbrella", "dependency:app")] == ("2.0.0", "2.5.0")
    assert got[("umbrella", "version")] == ("3.0.0", "3.0.1")
    # lib is untouched (nothing it depends on changed)
    assert ("lib", "version") not in got


def test_changes_are_writable_and_consistent(propagation_project):
    charts = discovery.discover_charts(propagation_project)
    changes = propagation.plan_propagation(charts, {"lib": "1.0.1"})
    editor.write_changes(changes)

    # Re-discover and confirm everything is in sync afterwards.
    after = discovery.discover_charts(propagation_project)
    versions = {c.name: c.version for c in after}
    assert versions == {"lib": "1.0.1", "app": "2.0.1", "umbrella": "3.0.1"}
