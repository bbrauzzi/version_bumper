import pytest

from version_bumper import discovery, editor
from version_bumper.editor import (
    FIELD_APP_VERSION,
    FIELD_DEPENDENCY,
    FIELD_VERSION,
)
from version_bumper.versioning import VersionError


def _parent(project):
    charts = discovery.discover_charts(project)
    return next(c for c in charts if c.name == "parent")


def test_plan_and_write_bumps_version(sample_project):
    parent = _parent(sample_project)
    changes = editor.plan_changes(parent, fields=[FIELD_VERSION], bump_part="minor")
    assert len(changes) == 1
    assert (changes[0].old, changes[0].new) == ("1.2.3", "1.3.0")

    editor.write_changes(changes)
    text = parent.chart_yaml_path.read_text()
    assert "version: 1.3.0" in text
    # comments and ordering preserved
    assert "# Parent umbrella chart" in text
    assert "keep this comment" in text


def test_explicit_version_validated(sample_project):
    parent = _parent(sample_project)
    with pytest.raises(VersionError):
        editor.plan_changes(parent, fields=[FIELD_VERSION], new_version="bad")


def test_app_version_update(sample_project):
    parent = _parent(sample_project)
    changes = editor.plan_changes(
        parent, fields=[FIELD_APP_VERSION], new_version="5.0.0"
    )
    editor.write_changes(changes)
    assert 'appVersion: 5.0.0' in parent.chart_yaml_path.read_text() or \
        'appVersion: "5.0.0"' in parent.chart_yaml_path.read_text()


def test_local_dependency_version_update(sample_project):
    parent = _parent(sample_project)
    changes = editor.plan_changes(
        parent, fields=[FIELD_DEPENDENCY], dep_names=["child"], new_version="0.2.0"
    )
    editor.write_changes(changes)
    text = parent.chart_yaml_path.read_text()
    assert "version: 0.2.0" in text
    # the third-party redis dependency is untouched
    assert "version: 17.0.0" in text


def test_refuses_third_party_dependency(sample_project):
    parent = _parent(sample_project)
    with pytest.raises(VersionError, match="third-party"):
        editor.plan_changes(
            parent, fields=[FIELD_DEPENDENCY], dep_names=["redis"], new_version="18.0.0"
        )
