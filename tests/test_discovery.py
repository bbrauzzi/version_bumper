from version_bumper import discovery


def test_discovers_parent_and_subchart(sample_project):
    charts = discovery.discover_charts(sample_project)
    names = {c.name for c in charts}
    assert names == {"parent", "child"}


def test_subchart_tree_links(sample_project):
    charts = discovery.discover_charts(sample_project)
    parent = next(c for c in charts if c.name == "parent")
    child = next(c for c in charts if c.name == "child")

    assert child.parent is parent
    assert child.is_subchart
    assert child.display_name == "parent/child"
    assert child.depth == 1
    assert [sc.name for sc in parent.subcharts] == ["child"]


def test_dependency_classification(sample_project):
    charts = discovery.discover_charts(sample_project)
    parent = next(c for c in charts if c.name == "parent")
    deps = {d.name: d for d in parent.dependencies}

    assert deps["child"].is_local is True
    assert deps["redis"].is_local is False
    assert [d.name for d in parent.local_dependencies] == ["child"]


def test_roots(sample_project):
    charts = discovery.discover_charts(sample_project)
    assert [c.name for c in discovery.roots(charts)] == ["parent"]
