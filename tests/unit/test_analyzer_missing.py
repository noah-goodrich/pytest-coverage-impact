from pytest_coverage_impact.logic.analyzer import CoverageImpactAnalyzer
import ast
from pathlib import Path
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


def test_analyzer_find_source_directory_fallback(tmp_path, mock_telemetry):
    # No src, no py files in root
    analyzer = CoverageImpactAnalyzer(tmp_path, mock_telemetry)
    assert analyzer.source_dir == tmp_path.resolve()


def test_analyzer_run_impact_calculation(analyzer):
    mock_calc = MagicMock()
    CoverageImpactAnalyzer._run_impact_calculation(mock_calc, None)
    assert mock_calc.calculate_impact_scores.called


def test_analyzer_create_progress_task(analyzer):
    mock_pm = MagicMock()
    analyzer._create_progress_task(mock_pm, 10, [1, 2])
    assert mock_pm.add_task.called

    # Disabled PM
    assert analyzer._create_progress_task(None, 10, []) is None


def test_analyzer_advance_progress(analyzer):
    mock_pm = MagicMock()
    # Should not crash with None
    CoverageImpactAnalyzer._advance_progress(None, None)
    CoverageImpactAnalyzer._advance_progress(mock_pm, "task")
    assert mock_pm.update.called


def test_analyzer_process_single_complexity_estimate_error(analyzer):
    estimator = MagicMock()
    item = {"function": "f", "file": "f.py", "line": 1}
    # Mock file exists
    with patch("pathlib.Path.exists", return_value=True):
        # Trigger exception
        analyzer._estimate_function_complexity = MagicMock(side_effect=Exception("ouch"))
        scores = ({}, {})
        analyzer._process_single_complexity_estimate(estimator, item, (None, None), scores)
        # Should catch and continue


def test_analyzer_ast_cache_hit(analyzer, tmp_path):
    func_file = tmp_path / "f.py"
    func_file.write_text("x=1")

    # First call
    tree1 = analyzer._get_ast_tree(func_file)
    assert tree1 is not None
    assert func_file in analyzer._ast_cache

    # Second call (cache hit)
    with patch("pytest_coverage_impact.logic.analyzer.parse_ast_tree") as mock_parse:
        tree2 = analyzer._get_ast_tree(func_file)
        assert tree2 == tree1
        assert not mock_parse.called


def test_analyzer_estimate_function_complexity_branch(analyzer, tmp_path):
    estimator = MagicMock()
    func_file = tmp_path / "f.py"

    # No tree
    with patch.object(analyzer, "_get_ast_tree", return_value=None):
        score, lo, up = analyzer._estimate_function_complexity(estimator, func_file, 1, "f")
        assert score is None

    # Tree exists but no function at line
    tree = ast.parse("def g(): pass")
    with patch.object(analyzer, "_get_ast_tree", return_value=tree):
        score, lo, up = analyzer._estimate_function_complexity(estimator, func_file, 10, "f")
        assert score is None


def test_analyzer_get_model_path_options(analyzer, tmp_path):
    # Test CLI path
    cli_path = str(tmp_path / "model.pkl")
    (tmp_path / "model.pkl").touch()
    assert analyzer.get_model_path(cli_path) == Path(cli_path).resolve()

    # Test fallback
    with patch.object(analyzer, "_get_default_model_path", return_value=Path("def.pkl")):
        assert analyzer.get_model_path(None) == Path("def.pkl")
