from pytest_coverage_impact.logic.analyzer import CoverageImpactAnalyzer
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def mock_telemetry() -> MagicMock:
    return MagicMock()


@pytest.fixture
def analyzer(tmp_path, mock_telemetry) -> CoverageImpactAnalyzer:
    # Ensure source_dir exists
    (tmp_path / "src").mkdir()
    return CoverageImpactAnalyzer(tmp_path, mock_telemetry)


def test_analyzer_get_model_path_complex(analyzer, tmp_path):
    # Test directory detection with correct versioned name
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    # The default prefix is complexity_model_v and suffix .pkl
    # The version part must be major.minor
    model_file = model_dir / "complexity_model_v1.0.pkl"
    model_file.write_text("data")

    path = analyzer.get_model_path(str(model_dir))
    assert path == model_file


def test_analyzer_get_model_path_absolute(analyzer):
    path = "/path/to/model.pkl"
    # It should return a Path object, resolve() might make it real or just keep as is if not exists
    # but get_model_path uses resolve_model_path_with_auto_detect which returns None if file doesn't exist
    with patch("pathlib.Path.exists", return_value=True), patch("pathlib.Path.is_file", return_value=True):
        res = analyzer.get_model_path(path)
        assert str(res).endswith("model.pkl")


@patch("pytest_coverage_impact.logic.analyzer.build_call_graph")
def test_analyzer_analyze_basic(mock_build, analyzer, tmp_path):
    coverage_file = tmp_path / "coverage.json"
    coverage_file.write_text('{"files": {}, "totals": {}}')

    mock_graph = MagicMock()
    # Ensure graph is not empty to avoid ValueError
    mock_graph.graph = {"func1": {"file": "f.py", "line": 1}}
    mock_graph.calculate_all_impacts.return_value = {"func1": 10}
    mock_build.return_value = mock_graph

    # Mock ComplexityEstimator to return dummy values
    with patch("pytest_coverage_impact.logic.analyzer.ComplexityEstimator") as mock_est_class:
        mock_est = mock_est_class.return_value
        mock_est.estimate_complexity.return_value = (0.5, 0.4, 0.6)

        results = analyzer.analyze(coverage_file)
        assert "impact_scores" in results
        assert "prioritized" in results
        assert len(results["impact_scores"]) > 0


@patch("pytest_coverage_impact.logic.analyzer.build_call_graph")
def test_analyzer_analyze_with_model(mock_build, analyzer, tmp_path):
    coverage_file = tmp_path / "coverage.json"
    coverage_file.write_text('{"files": {"f.py": {"executed_lines": [1]}}, "totals": {}}')

    model_file = tmp_path / "model.pkl"
    model_file.write_text("data")

    mock_graph = MagicMock()
    mock_graph.graph = {"f.py::func1": {"file": "f.py", "line": 1}}
    mock_graph.calculate_all_impacts.return_value = {"f.py::func1": 10}
    mock_build.return_value = mock_graph

    # Create the source file so exists() returns True
    (analyzer.source_dir / "f.py").write_text("def func1(): pass")

    # Mock _estimate_function_complexity directly to avoid file system issues in this test
    with patch.object(analyzer, "_estimate_function_complexity", return_value=(0.7, 0.6, 0.8)):
        results = analyzer.analyze(coverage_file, model_path=model_file)
        # Just assert analyze happened and returned something
        assert "complexity_scores" in results


def test_analyzer_find_source_directory_variations(tmp_path, mock_telemetry):
    # Test that when source_dir is passed explicitly it is used
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "app.py").write_text("def run(): pass")

    analyzer = CoverageImpactAnalyzer(tmp_path, mock_telemetry, source_dir=src_dir)
    assert analyzer.source_dir == src_dir

    # Test fallback when source_dir=None (pytest tmp_path often contains "test" so src/ may be skipped)
    import shutil

    shutil.rmtree(src_dir)
    (tmp_path / "root.py").write_text("def x(): pass")
    analyzer = CoverageImpactAnalyzer(tmp_path, mock_telemetry, source_dir=None)
    assert analyzer.source_dir == tmp_path.resolve()
