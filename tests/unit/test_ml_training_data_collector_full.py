from pytest_coverage_impact.ml.training_data_collector import TrainingDataCollector
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def collector(tmp_path) -> TrainingDataCollector:
    return TrainingDataCollector(tmp_path, package_prefix="src")


def test_should_include_function(collector, tmp_path):
    # Success case
    (tmp_path / "src").mkdir()
    (tmp_path / "src/f.py").write_text("def f(): pass")

    assert collector._should_include_function("f", {"file": "src/f.py", "line": 1}) is True

    # Wrong package
    assert collector._should_include_function("f", {"file": "tests/f.py", "line": 1}) is False

    # Missing file
    assert collector._should_include_function("f", {"file": "src/missing.py", "line": 1}) is False

    # Missing line
    assert collector._should_include_function("f", {"file": "src/f.py", "line": None}) is False


def test_extract_function_node_facade(collector):
    with patch("pytest_coverage_impact.ml.training_data_collector.find_function_node_by_line") as mock_find:
        collector._extract_function_node(Path("f.py"), 10)
        assert mock_find.called


def test_save_training_data_versioning(collector, tmp_path):
    out = tmp_path / "dataset_v2.5.json"
    version = collector.save_training_data([], out)
    assert version == "2.5"

    out2 = tmp_path / "no_v.json"
    version2 = collector.save_training_data([], out2)
    assert version2 == "1.0"


@patch("pytest_coverage_impact.ml.training_data_collector.build_call_graph")
@patch("pytest_coverage_impact.ml.training_data_collector.TestAnalyzer.find_test_files")
def test_collect_training_data_flow(mock_find_tests, mock_build_cg, collector):
    mock_find_tests.return_value = []
    cg = MagicMock()
    cg.graph = {}
    mock_build_cg.return_value = cg

    data = collector.collect_training_data()
    assert isinstance(data, list)
    assert mock_find_tests.called
    assert mock_build_cg.called
