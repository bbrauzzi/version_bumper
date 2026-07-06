from typer.testing import CliRunner

from version_bumper import discovery
from version_bumper.cli import app

runner = CliRunner()


def test_all_sets_same_version_everywhere(sample_project):
    result = runner.invoke(
        app, [str(sample_project), "--all", "--set-version", "9.9.9", "--yes"]
    )
    assert result.exit_code == 0, result.output

    charts = discovery.discover_charts(sample_project)
    assert {c.version for c in charts} == {"9.9.9"}


def test_all_dry_run_writes_nothing(sample_project):
    result = runner.invoke(
        app, [str(sample_project), "--all", "--set-version", "9.9.9", "--dry-run"]
    )
    assert result.exit_code == 0, result.output
    charts = discovery.discover_charts(sample_project)
    # original versions untouched
    assert {c.version for c in charts} == {"1.2.3", "0.1.0"}


def test_all_conflicts_with_chart(sample_project):
    result = runner.invoke(
        app,
        [str(sample_project), "--all", "-c", "parent", "--set-version", "1.0.0"],
    )
    assert result.exit_code == 1
    assert "cannot be combined" in result.output


def test_all_rejects_dependency_field(sample_project):
    result = runner.invoke(
        app,
        [str(sample_project), "--all", "--field", "dependency",
         "--dep", "child", "--set-version", "1.0.0"],
    )
    assert result.exit_code == 1
    assert "dependency" in result.output


def test_with_dependents_cascades(propagation_project):
    result = runner.invoke(
        app,
        [str(propagation_project), "-c", "lib", "--bump", "patch",
         "--with-dependents", "--yes"],
    )
    assert result.exit_code == 0, result.output
    versions = {c.name: c.version for c in discovery.discover_charts(propagation_project)}
    assert versions == {"lib": "1.0.1", "app": "2.0.1", "umbrella": "3.0.1"}


def test_with_dependents_custom_dependent_bump(propagation_project):
    result = runner.invoke(
        app,
        [str(propagation_project), "-c", "lib", "--set-version", "1.1.0",
         "--with-dependents", "--dependent-bump", "minor", "--dry-run"],
    )
    assert result.exit_code == 0, result.output
    assert "lib" in result.output and "2.0.0 -> 2.1.0" in result.output


def test_with_dependents_rejects_non_version_field(propagation_project):
    result = runner.invoke(
        app,
        [str(propagation_project), "-c", "lib", "--bump", "patch",
         "--with-dependents", "--field", "app-version"],
    )
    assert result.exit_code == 1
    assert "version field" in result.output


def test_check_passes_when_in_sync(propagation_project):
    result = runner.invoke(app, [str(propagation_project), "--check"])
    assert result.exit_code == 0, result.output
    assert "in sync" in result.output


def test_check_fails_on_drift(propagation_project):
    # Introduce drift: app declares an out-of-date lib version.
    runner.invoke(
        app,
        [str(propagation_project), "-c", "app", "--field", "dependency",
         "--dep", "lib", "--set-version", "0.9.0", "--yes"],
    )
    result = runner.invoke(app, [str(propagation_project), "--check"])
    assert result.exit_code == 1
    assert "drift" in result.output
    assert "app -> lib" in result.output


def test_check_rejects_mutation_flags(propagation_project):
    result = runner.invoke(
        app, [str(propagation_project), "--check", "-c", "lib", "--bump", "patch"]
    )
    assert result.exit_code == 1
    assert "read-only" in result.output
