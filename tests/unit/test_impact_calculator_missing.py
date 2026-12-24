from unittest.mock import MagicMock

from pytest_coverage_impact.core.impact_calculator import ImpactCalculator
from pytest_coverage_impact.gateways.call_graph import CallGraph


def test_impact_calculator_extra_coverage():
    call_graph = MagicMock(spec=CallGraph)
    call_graph.calculate_all_impacts.return_value = {}
    call_graph.graph = {
        "func1": {"file": "dir/f1.py", "line": 10},
        "func2": {"file": "f2.py", "line": 20},
    }

    coverage_data = {
        "files": {
            "dir/f1.py": {
                "summary": {"num_statements": 10, "covered_lines": 5},
                "executed_lines": [10],
                "missing_lines": [],
            },
            "f2.py": {
                # Missing summary
                "executed_lines": [],
                "missing_lines": [20, 21, 22],
            },
        }
    }

    calc = ImpactCalculator(call_graph, coverage_data)

    # Test _build_coverage_path_map normalization
    # coverage has "dir/f1.py".
    # map should have "dir/f1.py" and "f1.py" (because of "/")
    assert "f1.py" in calc._coverage_path_map

    # Test get_function_coverage with various path inputs
    is_cov, pct, missing = calc.get_function_coverage("f1.py", 10, package_prefix="dir")
    assert is_cov
    assert pct == 0.5

    # Test fallback path keys
    # Let's verify a case where normalized lookup fails but fallback might work (though logic prioritizes normalized)
    # Just ensure we hit line 108 (not found) coverage
    is_cov, pct, missing = calc.get_function_coverage("unknown.py", 1)
    assert not is_cov
    assert pct is None

    # Test zero total lines case (line 117 branch)
    is_cov, pct, missing = calc.get_function_coverage("f2.py", 20)
    assert pct == 0.0
    assert missing > 0  # Counts missing lines

    # Test calculate_impact_scores filtering
    call_graph.graph["pkg/func"] = {"file": "pkg/f.py", "line": 1}
    # Mock return value again since graph changed
    call_graph.calculate_all_impacts.return_value = {"pkg/func": 10}

    with MagicMock() as progress:
        items = calc.calculate_impact_scores(package_prefix="pkg", progress_monitor=progress)
        assert len(items) == 1
        assert items[0]["function"] == "pkg/func"

        # Verify progress update
        assert progress.update.called
