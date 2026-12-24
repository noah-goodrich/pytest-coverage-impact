from pytest_coverage_impact.ml.gateway import MLGateway
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def mock_config() -> MagicMock:
    config = MagicMock()
    config.rootdir = "/tmp"
    return config


@pytest.fixture
def gateway(mock_config) -> MLGateway:
    return MLGateway(mock_config)


def test_ml_gateway_init(gateway, mock_config):
    assert gateway.config == mock_config
    assert gateway.project_root == Path("/tmp")


@patch("pytest_coverage_impact.ml.gateway.TrainingDataCollector")
def test_handle_collect_training_data(mock_collector_class, gateway):
    mock_collector = mock_collector_class.return_value
    mock_collector.collect_training_data.return_value = [{"feat": 1}]

    with patch.object(gateway, "_determine_output_path", return_value=Path("/tmp/dataset_v1.0.json")):
        with patch.object(gateway, "_extract_version_from_path", return_value="1.0"):
            path = gateway.handle_collect_training_data(Path("/tmp"))

            assert path == Path("/tmp/dataset_v1.0.json")
            mock_collector.save_training_data.assert_called()


def test_determine_output_path_exists(gateway, tmp_path):
    """An existing versioned file is kept as the output path."""
    output_path = tmp_path / "existing_v1.0.json"
    output_path.write_text("{}")
    assert gateway._determine_output_path(output_path) == output_path


def test_determine_output_path_directory_gets_next_version(gateway, tmp_path):
    """A directory gets the next free dataset_vX.Y.json name inside it."""
    (tmp_path / "dataset_v1.0.json").write_text("{}")
    path = gateway._determine_output_path(tmp_path)
    assert path.parent == tmp_path
    assert path.name == "dataset_v1.1.json"


@patch("pytest_coverage_impact.ml.gateway.ComplexityModel")
def test_train_and_save_model(mock_model_class, gateway):
    mock_model = mock_model_class.return_value
    mock_model.train.return_value = {"r2_score": 0.9, "mae": 0.1, "rmse": 0.1}

    with patch("pytest_coverage_impact.ml.gateway.get_next_version", return_value=("1.1", Path("/tmp/model_v1.1.pkl"))):
        gateway._train_and_save_model([{"features": {}, "complexity_label": 0.5}], Path("/tmp/data.json"))

        mock_model.train.assert_called()
        mock_model.save.assert_called()


@patch("pytest_coverage_impact.ml.gateway.TrainingDataCollector")
def test_handle_collect_training_data_error(mock_collector_class, gateway):
    mock_collector = mock_collector_class.return_value
    mock_collector.collect_training_data.side_effect = Exception("Test Error")

    with pytest.raises(pytest.exit.Exception) as excinfo:
        gateway.handle_collect_training_data(Path("/tmp"))
    assert excinfo.value.returncode == 1
    assert str(excinfo.value.__cause__) == "Test Error"


def test_handle_collect_training_data_path_failure_exits_cleanly(gateway):
    with patch.object(gateway, "_determine_output_path", side_effect=PermissionError("denied")):
        with pytest.raises(pytest.exit.Exception) as excinfo:
            gateway.handle_collect_training_data(Path("/tmp"))
    assert excinfo.value.returncode == 1


def test_handle_collect_training_data_unwritable_folder_exits_cleanly(gateway):
    with patch("pytest_coverage_impact.ml.gateway.ensure_parent_directory_exists", side_effect=OSError("read-only")):
        with pytest.raises(pytest.exit.Exception) as excinfo:
            gateway.handle_collect_training_data(Path("/tmp"))
    assert excinfo.value.returncode == 1


def test_handle_train_model_not_found(gateway):
    with pytest.raises(pytest.exit.Exception):
        with patch.object(Path, "exists", return_value=False):
            gateway.handle_train_model(Path("/nonexistent.json"))


@patch("pytest_coverage_impact.ml.gateway.ComplexityModel")
def test_train_model_error(mock_model_class, gateway):
    mock_model = mock_model_class.return_value
    mock_model.train.side_effect = Exception("Train Error")

    with patch.object(gateway, "_load_training_data", return_value=[{"features": {}}]):
        with patch.object(Path, "exists", return_value=True):
            with pytest.raises(pytest.exit.Exception):
                gateway.handle_train_model(Path("/tmp/data.json"))


def test_handle_train_combined(gateway):
    with patch.object(gateway, "handle_collect_training_data", return_value=Path("/tmp/data.json")):
        with patch.object(gateway, "handle_train_model") as mock_train:
            gateway.handle_train()
            mock_train.assert_called_with(Path("/tmp/data.json"))
