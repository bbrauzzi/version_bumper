from version_bumper import discovery, graph


def test_resolves_file_dependencies_to_targets(propagation_project):
    charts = discovery.discover_charts(propagation_project)
    index = graph.build_dependency_index(charts)

    app_deps = {t.name for _d, t in index["app"]}
    umbrella_deps = {t.name for _d, t in index["umbrella"]}
    assert app_deps == {"lib"}
    # third-party postgresql is not local -> not in the graph
    assert umbrella_deps == {"app"}
    assert index["lib"] == []


def test_topo_order_is_dependency_first(propagation_project):
    charts = discovery.discover_charts(propagation_project)
    index = graph.build_dependency_index(charts)
    order = graph.topo_order(charts, index)

    assert order.index("lib") < order.index("app") < order.index("umbrella")
