from version_bumper import check, discovery, editor
from version_bumper.check import CONSTRAINT, MISMATCH


def test_in_sync_project_has_no_drift(propagation_project):
    charts = discovery.discover_charts(propagation_project)
    assert check.check_drift(charts) == []


def test_detects_mismatched_dependency(propagation_project):
    charts = discovery.discover_charts(propagation_project)
    app = next(c for c in charts if c.name == "app")
    # Make app declare an out-of-date version for its lib dependency.
    editor.write_changes(
        editor.plan_changes(
            app, fields=["dependency"], dep_names=["lib"], new_version="0.9.0"
        )
    )

    issues = check.check_drift(discovery.discover_charts(propagation_project))
    assert len(issues) == 1
    issue = issues[0]
    assert (issue.chart.name, issue.dep_name, issue.kind) == ("app", "lib", MISMATCH)
    assert issue.declared == "0.9.0" and issue.actual == "1.0.0"


def test_detects_violated_constraint(propagation_project):
    # Hand-edit the umbrella to require a range the app can't satisfy.
    umbrella = propagation_project / "charts" / "umbrella" / "Chart.yaml"
    umbrella.write_text(
        umbrella.read_text().replace("version: 2.0.0", "version: \">=9.0.0\"")
    )
    issues = check.check_drift(discovery.discover_charts(propagation_project))
    kinds = {(i.dep_name, i.kind) for i in issues}
    assert ("app", CONSTRAINT) in kinds
