from pytest_coverage_impact.gateways.call_graph import CallGraph, find_python_files


def test_call_graph_find_python_files(tmp_path):
    (tmp_path / "a.py").write_text("")
    (tmp_path / "b.txt").write_text("")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git/c.py").write_text("")

    # We should exclude .git by passing it in or knowing it matches
    files = find_python_files(tmp_path, exclude_patterns=["test", "__pycache__", ".git"])
    assert len(files) == 1
    assert files[0].name == "a.py"


def test_call_graph_exclude_patterns(tmp_path):
    (tmp_path / "a.py").write_text("")
    (tmp_path / "b.py").write_text("")

    files = find_python_files(tmp_path, exclude_patterns=["b.py"])
    assert len(files) == 1
    assert files[0].name == "a.py"


def test_call_graph_impact_is_recomputed_and_then_served_from_the_cache():
    cg = CallGraph()
    cg.graph = {"f1": {"called_by": set()}}
    cg._impact_cache = {"f1": 100}
    impacts = cg.calculate_all_impacts()
    assert impacts["f1"] == 0
    assert cg.get_impact("f1") == 0


def test_call_graph_cycle_detection():
    cg = CallGraph()
    # Mock more thoroughly
    cg.graph = {
        "f1": {"called_by": {"f2"}},
        "f2": {"called_by": {"f1"}},
    }

    impacts = cg.calculate_all_impacts()
    # f1 impact = 1 (f2 calling it) + f2 impact
    # f2 impact = 1 (f1 calling it) + f1 impact
    # To break cycle, it returns 0 for a visited node.
    # So f1 -> 1 + f2 -> 1 + 0 = 2?
    assert impacts["f1"] >= 1
    assert impacts["f2"] >= 1
