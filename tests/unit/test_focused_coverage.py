from unittest.mock import MagicMock, patch

import pytest

from pytest_coverage_impact.di.container import SensoriaContainer
from pytest_coverage_impact.ml.complexity_model import ComplexityModel

# --- 1. SensoriaContainer.get Coverage ---


def test_container_get_success():
    """Test retrieving a registered dependency"""
    container = SensoriaContainer()
    mock_obj = MagicMock()
    container.register_singleton("TestKey", mock_obj)

    # Coverage for line 18-19
    result = container.get("TestKey")
    assert result is mock_obj


def test_container_get_failure():
    """Test raising ValueError for missing dependency"""
    container = SensoriaContainer()

    # Coverage for line 20
    with pytest.raises(ValueError, match="Dependency 'MissingKey' not registered"):
        container.get("MissingKey")


# --- 2. ComplexityModel.predict Coverage ---


def test_complexity_predict_not_trained():
    """Test predict raises ValueError when not trained"""
    model = ComplexityModel()
    model.is_trained = False

    # Coverage for line 117-118
    with pytest.raises(ValueError, match="Model not trained"):
        model.predict({})


def test_complexity_predict_clamping_low():
    """Test predict clamps values < 0.0"""
    model = ComplexityModel()
    model.is_trained = True
    model.feature_names = ["f1"]

    # Mock internal sklearn model to return -0.5
    with patch.object(model.model, "predict", return_value=[-0.5]):
        # Coverage for line 123, 126
        result = model.predict({"f1": 1.0})
        assert result == 0.0


def test_complexity_predict_clamping_high():
    """Test predict clamps values > 1.0"""
    model = ComplexityModel()
    model.is_trained = True
    model.feature_names = ["f1"]

    # Mock internal sklearn model to return 1.5
    with patch.object(model.model, "predict", return_value=[1.5]):
        # Coverage for line 123, 126
        result = model.predict({"f1": 1.0})
        assert result == 1.0


def test_complexity_predict_normal():
    """Test predict returns normal value"""
    model = ComplexityModel()
    model.is_trained = True
    model.feature_names = ["f1"]

    # Mock internal sklearn model to return 0.75
    with patch.object(model.model, "predict", return_value=[0.75]):
        result = model.predict({"f1": 1.0})
        assert result == 0.75
