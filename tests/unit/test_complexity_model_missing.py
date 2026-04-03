from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from pytest_coverage_impact.ml.complexity_model import ComplexityModel


def test_complexity_model_training_empty(tmp_path):
    model = ComplexityModel()
    with pytest.raises(ValueError, match="Training data is empty"):
        model.train([])


def test_complexity_model_feature_importance_untrained():
    model = ComplexityModel()
    with pytest.raises(ValueError, match="Model not trained"):
        model.get_feature_importance()


def test_complexity_model_train_flow():
    model = ComplexityModel(n_estimators=5)
    training_data = [
        {"features": {"f1": 1.0, "f2": 0.5}, "complexity_label": 0.1},
        {"features": {"f1": 2.0, "f2": 0.1}, "complexity_label": 0.9},
        {"features": {"f1": 1.0, "f2": 0.5}, "complexity_label": 0.1},
        {"features": {"f1": 2.0, "f2": 0.1}, "complexity_label": 0.9},
        {"features": {"f1": 1.0, "f2": 0.5}, "complexity_label": 0.15},
        {"features": {"f1": 2.0, "f2": 0.1}, "complexity_label": 0.85},
    ]

    # Mocking sklearn to avoid actual heavy lifting/dep issues during unit test if env is minimal.
    # Return at least 2 samples per split to avoid UndefinedMetricWarning (R^2 not well-defined with <2 samples).
    with patch("pytest_coverage_impact.ml.complexity_model.train_test_split") as mock_split:
        mock_split.return_value = (
            np.array([[1], [2]]),
            np.array([[1], [2]]),
            np.array([0.0, 0.0]),
            np.array([0.0, 0.0]),
        )

        with patch.object(model.model, "fit"), patch.object(model.model, "predict", return_value=[0, 0]):
            with patch("pytest_coverage_impact.ml.complexity_model.cross_val_score", return_value=np.array([1.0, 1.0])):
                metrics = model.train(training_data)

                assert metrics["train_mae"] is not None
                assert model.is_trained
                assert model.feature_names == ["f1", "f2"]


def test_complexity_model_confidence_levels():
    model = ComplexityModel()
    model.is_trained = True
    model.model = MagicMock()
    model.feature_names = ["f1"]

    # Mock individual tree predictions
    tree1 = MagicMock()
    tree1.predict.return_value = [0.5]
    tree2 = MagicMock()
    tree2.predict.return_value = [0.6]

    model.model.estimators_ = [tree1, tree2]

    # Test 95%
    pred, low, high = model.predict_with_confidence({"f1": 1}, 0.95)
    assert 0 <= pred <= 1

    # Test 99%
    pred99, low99, high99 = model.predict_with_confidence({"f1": 1}, 0.99)
    # With same std, higher z-score means wider interval (lower low, higher high)
    assert low99 <= low
    assert high99 >= high
