from pytest_coverage_impact.ml.complexity_estimator import ComplexityEstimator
import ast
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def mock_model() -> MagicMock:
    model = MagicMock()
    model.predict_with_confidence.return_value = (0.5, 0.4, 0.6)
    model.is_trained = True
    return model


@pytest.fixture
def estimator(mock_model) -> ComplexityEstimator:
    with patch("pytest_coverage_impact.ml.complexity_model.ComplexityModel.load", return_value=mock_model):
        est = ComplexityEstimator()
        est.model = mock_model
        return est


def test_complexity_estimator_basic(estimator, mock_model):
    code = "def func(): pass"
    tree = ast.parse(code)
    func_node = tree.body[0]

    score, lower, upper = estimator.estimate_complexity(func_node)
    assert score == 0.5
    assert lower == 0.4
    assert upper == 0.6
    assert mock_model.predict_with_confidence.called


def test_complexity_estimator_no_model():
    # Estimator with no model should return fallback
    estimator = ComplexityEstimator(model_path=None)
    code = "def func(): pass"
    tree = ast.parse(code)
    func_node = tree.body[0]

    score, lower, upper = estimator.estimate_complexity(func_node)
    assert 0.0 <= score <= 1.0
    assert lower is None
    assert upper is None


def test_complexity_estimator_is_available(estimator, mock_model):
    assert estimator.is_available() is True
    estimator.model = None
    assert estimator.is_available() is False
