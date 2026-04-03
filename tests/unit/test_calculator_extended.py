from pathlib import Path
from unittest.mock import MagicMock

import pytest

from pytest_coverage_impact.core.impact_calculator import ImpactCalculator, load_coverage_data


@pytest.fixture
def mock_call_graph() -> MagicMock:
    cg = MagicMock()
    cg.calculate_all_impacts.return_value = {"func1": 10, "func2": 5}
    cg.graph = {
        "func1": {"file": "f.py", "line": 10},
        "func2": {"file": "f.py", "line": 20},
    }
    return cg


@pytest.fixture
def coverage_data() -> dict:
    return {
        "files": {
            "f.py": {
                "summary": {"num_statements": 10, "covered_lines": 5},
                "executed_lines": [10],
                "missing_lines": [20],
            }
        },
        "totals": {"percent_covered": 50.0},
    }


def test_calculator_basic(mock_call_graph, coverage_data):
    calculator = ImpactCalculator(mock_call_graph, coverage_data)
    scores = calculator.calculate_impact_scores()

    assert len(scores) == 2
    # func1: impact 10, coverage 0.5 -> impact_score 5.0
    # func2: impact 5, coverage 0.5 -> impact_score 2.5
    assert scores[0]["function"] == "func1"
    assert scores[0]["impact_score"] == 5.0


def test_calculator_path_normalization(mock_call_graph):
    coverage_data = {
        "files": {"src/module.py": {"summary": {"num_statements": 10, "covered_lines": 10}, "executed_lines": [1]}}
    }
    calculator = ImpactCalculator(mock_call_graph, coverage_data)

    # Test normalization: SHOULD find src/module.py even if searched as module.py or \src\module.py
    is_cov, pct, missing = calculator.get_function_coverage("module.py", 1, package_prefix="src")
    assert is_cov
    assert pct == 1.0


def test_load_coverage_data_missing():
    with pytest.raises(FileNotFoundError):
        load_coverage_data(Path("missing.json"))
