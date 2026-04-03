from pathlib import Path
from unittest.mock import MagicMock, patch

from pytest_coverage_impact.ml.training_data_collector import TrainingDataCollector, collect_training_data_from_codebase


def test_training_data_collector_should_include_function(tmp_path):
    collector = TrainingDataCollector(tmp_path, package_prefix="pkg/")

    # Missing file/line
    assert not collector._should_include_function("f", {})
    assert not collector._should_include_function("f", {"file": "f.py"})

    # Prefix mismatch
    assert not collector._should_include_function("f", {"file": "other/f.py", "line": 1})

    # File not exists
    assert not collector._should_include_function("f", {"file": "pkg/f.py", "line": 1})

    # Success
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg/f.py").touch()
    assert collector._should_include_function("f", {"file": "pkg/f.py", "line": 1})


def test_training_data_collector_process_function(tmp_path):
    collector = TrainingDataCollector(tmp_path)
    # Mocking call graph data
    func_name = "f"
    func_data = {"file": "f.py", "line": 1}

    # File missing
    assert collector._process_function(func_name, func_data, []) is None

    (tmp_path / "f.py").write_text("def f(): pass")

    # No test matches
    with patch("pytest_coverage_impact.ml.test_analyzer.TestAnalyzer.map_function_to_tests", return_value=[]):
        assert collector._process_function(func_name, func_data, []) is None

    # Test matches but no func node (weird but possible if line number mismatch)
    # Use real file but wrong line
    func_data_wrong = {"file": "f.py", "line": 100}
    with patch(
        "pytest_coverage_impact.ml.test_analyzer.TestAnalyzer.map_function_to_tests", return_value=[Path("t.py")]
    ):
        with patch.object(collector, "_extract_test_complexity_for_function", return_value=([0.5], ["t.py"])):
            assert collector._process_function(func_name, func_data_wrong, []) is None

    # Parse error (tree is None which handles if parse_ast_tree fails/returns None)
    with patch("pytest_coverage_impact.ml.training_data_collector.parse_ast_tree", return_value=None):
        with patch.object(collector, "_extract_test_complexity_for_function", return_value=([0.5], ["t.py"])):
            # Ensure func node extraction succeeds so we reach tree parsing
            with patch.object(collector, "_extract_function_node", return_value=MagicMock()):
                assert collector._process_function(func_name, func_data, []) is None


def test_collect_training_data_from_codebase_wrapper(tmp_path):
    output = tmp_path / "data_v1.0.json"
    with patch("pytest_coverage_impact.ml.training_data_collector.TrainingDataCollector") as mock_cls:
        mock_instance = mock_cls.return_value
        mock_instance.collect_training_data.return_value = []

        collect_training_data_from_codebase(tmp_path, output)

        assert mock_instance.collect_training_data.called
        assert mock_instance.save_training_data.called


def test_save_training_data(tmp_path):
    collector = TrainingDataCollector(tmp_path)
    output = tmp_path / "data.json"

    # Version extraction from filename
    output_v = tmp_path / "data_v2.5.json"
    with patch("json.dump"):
        ver = collector.save_training_data([], output_v)
        assert ver == "2.5"

        # Version fallback
        ver_def = collector.save_training_data([], output)
        assert ver_def == "1.0"
