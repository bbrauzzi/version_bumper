from version_bumper import discovery, interactive
from version_bumper.editor import FIELD_VERSION


def test_uniform_applies_same_version_to_all(sample_project, monkeypatch):
    charts = discovery.discover_charts(sample_project)

    # Simulate the prompts: select all charts, pick the uniform strategy,
    # choose the version field, and enter one shared version.
    monkeypatch.setattr(interactive, "select_charts", lambda c: charts)
    monkeypatch.setattr(interactive, "choose_strategy", lambda: "uniform")
    monkeypatch.setattr(interactive, "select_fields_uniform", lambda: [FIELD_VERSION])
    monkeypatch.setattr(interactive, "prompt_explicit_version", lambda *a, **k: "3.3.3")

    changes = interactive.run(charts, assume_yes=True, dry_run=True)

    assert {c.new for c in changes} == {"3.3.3"}
    assert {c.chart.name for c in changes} == {"parent", "child"}


def test_single_chart_skips_strategy_prompt(sample_project, monkeypatch):
    charts = discovery.discover_charts(sample_project)
    one = [next(c for c in charts if c.name == "child")]

    monkeypatch.setattr(interactive, "select_charts", lambda c: one)
    monkeypatch.setattr(interactive, "select_fields", lambda chart: [FIELD_VERSION])
    monkeypatch.setattr(interactive, "choose_apply_mode", lambda: (None, "patch"))

    # choose_strategy must NOT be called for a single chart; make it explode.
    def _boom():
        raise AssertionError("strategy prompt should be skipped for one chart")

    monkeypatch.setattr(interactive, "choose_strategy", _boom)

    changes = interactive.run(charts, assume_yes=True, dry_run=True)
    assert [(c.chart.name, c.old, c.new) for c in changes] == [("child", "0.1.0", "0.1.1")]
