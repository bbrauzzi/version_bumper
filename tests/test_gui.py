import pytest

from version_bumper import discovery, gui
from version_bumper.editor import FIELD_APP_VERSION, FIELD_DEPENDENCY, FIELD_VERSION
from version_bumper.versioning import VersionError


def _charts(project):
    return discovery.discover_charts(project)


def test_single_chart_explicit(sample_project):
    charts = _charts(sample_project)
    changes = gui.plan_selection(
        charts, selected_ids=["parent"], fields=[FIELD_VERSION], new_version="3.0.0"
    )
    assert [(c.chart.name, c.new) for c in changes] == [("parent", "3.0.0")]


def test_same_version_to_all_selected(sample_project):
    charts = _charts(sample_project)
    changes = gui.plan_selection(
        charts,
        selected_ids=["parent", "parent/child"],
        fields=[FIELD_VERSION],
        new_version="7.7.7",
    )
    assert {c.new for c in changes} == {"7.7.7"}
    assert {c.chart.name for c in changes} == {"parent", "child"}


def test_per_chart_bump(sample_project):
    charts = _charts(sample_project)
    changes = gui.plan_selection(
        charts,
        selected_ids=["parent", "parent/child"],
        fields=[FIELD_VERSION],
        bump_part="minor",
    )
    by_name = {c.chart.name: c for c in changes}
    assert (by_name["parent"].old, by_name["parent"].new) == ("1.2.3", "1.3.0")
    assert (by_name["child"].old, by_name["child"].new) == ("0.1.0", "0.2.0")


def test_app_version_field(sample_project):
    charts = _charts(sample_project)
    changes = gui.plan_selection(
        charts, selected_ids=["parent"], fields=[FIELD_APP_VERSION], new_version="9.0.0"
    )
    assert [c.label for c in changes] == ["appVersion"]


def test_local_dependency_selection(sample_project):
    charts = _charts(sample_project)
    changes = gui.plan_selection(
        charts,
        selected_ids=["parent"],
        fields=[FIELD_DEPENDENCY],
        dep_names_by_chart={"parent": ["child"]},
        new_version="0.5.0",
    )
    assert [(c.label, c.new) for c in changes] == [("dependency:child", "0.5.0")]


def test_third_party_dependency_rejected(sample_project):
    charts = _charts(sample_project)
    with pytest.raises(VersionError, match="third-party"):
        gui.plan_selection(
            charts,
            selected_ids=["parent"],
            fields=[FIELD_DEPENDENCY],
            dep_names_by_chart={"parent": ["redis"]},
            new_version="18.0.0",
        )


def test_empty_selection_no_changes(sample_project):
    charts = _charts(sample_project)
    assert gui.plan_selection(
        charts, selected_ids=[], fields=[FIELD_VERSION], new_version="1.0.0"
    ) == []


def test_unknown_id_ignored(sample_project):
    charts = _charts(sample_project)
    assert gui.plan_selection(
        charts, selected_ids=["nope"], fields=[FIELD_VERSION], new_version="1.0.0"
    ) == []
