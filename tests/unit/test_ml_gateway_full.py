from pytest_coverage_impact.ml.gateway import MLGateway
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def gateway() -> MLGateway:
    config = MagicMock()
    config.rootdir = "/tmp"
    return MLGateway(config)


def test_gateway_handle_collect_error(gateway):
    with patch("pytest_coverage_impact.ml.gateway.TrainingDataCollector", side_effect=Exception("Fail")):
        with pytest.raises(pytest.exit.Exception):
            gateway.handle_collect_training_data(Path("out"))


def test_gateway_load_training_data_error(gateway):
    with patch("builtins.open", side_effect=Exception("Read fail")):
        with pytest.raises(pytest.exit.Exception):
            gateway._load_training_data(Path("data.json"))


def test_gateway_train_and_save_error(gateway):
    with patch("pytest_coverage_impact.ml.gateway.ComplexityModel", side_effect=Exception("Model fail")):
        with pytest.raises(pytest.exit.Exception):
            gateway._train_and_save_model([], Path("source.json"))


def test_gateway_extract_version(gateway):
    assert gateway._extract_version_from_path(Path("data_v2.1.json")) == "2.1"
    assert gateway._extract_version_from_path(Path("no_version.json")) == "1.0"


def test_gateway_load_training_data_success(gateway):
    mock_data = {"examples": [{"feature1": 1}]}
    with patch("builtins.open", MagicMock()), patch("json.load", return_value=mock_data):
        result = gateway._load_training_data(Path("data.json"))
        assert result == mock_data["examples"]


def test_gateway_train_and_save_success(gateway):
    mock_metrics = {"r2_score": 0.8, "mae": 0.1, "rmse": 0.2}
    with patch("pytest_coverage_impact.ml.gateway.ComplexityModel") as mock_model_cls:
        mock_model = mock_model_cls.return_value
        mock_model.train.return_value = mock_metrics
        with patch("pathlib.Path.mkdir"):
            with patch("pytest_coverage_impact.ml.gateway.get_next_version", return_value=("1.0", Path("model.pkl"))):
                gateway._train_and_save_model([{"f": 1}], Path("source.json"))
                assert mock_model.save.called


def test_gateway_handle_train_model_success(gateway):
    with patch.object(gateway, "_load_training_data", return_value=[{"ex": 1}]):
        with patch.object(gateway, "_train_and_save_model") as mock_train_save:
            with patch("pathlib.Path.exists", return_value=True):
                gateway.handle_train_model(Path("data.json"))
                assert mock_train_save.called


def test_gateway_handle_train_combined(gateway):
    with patch.object(gateway, "handle_collect_training_data") as mock_collect:
        with patch.object(gateway, "handle_train_model") as mock_train:
            mock_collect.return_value = Path("new_data.json")
            gateway.handle_train()
            assert mock_collect.called
            assert mock_train.called


def test_gateway_determine_output_path(gateway):
    with patch("pytest_coverage_impact.ml.gateway.get_next_version") as mock_gnv:
        mock_gnv.return_value = ("1.0", Path("dataset_v1.0.json"))
        with patch("pathlib.Path.exists", return_value=False):
            res = gateway._determine_output_path(Path("nonexistent"))
            assert "dataset_v1.0.json" in str(res)
