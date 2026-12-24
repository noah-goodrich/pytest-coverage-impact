import ast
from unittest.mock import MagicMock, patch

import pytest

from pytest_coverage_impact.ml.complexity_estimator import ComplexityEstimator
from pytest_coverage_impact.ml.complexity_model import ComplexityModel
from pytest_coverage_impact.ml.gateway import MLGateway


def test_complexity_estimator_internal(tmp_path):
    estimator = ComplexityEstimator()
    assert not estimator.is_available()

    # Test estimate_complexity fallback
    func_node = ast.parse("def f(): pass").body[0]
    score, low, high = estimator.estimate_complexity(func_node)
    assert score > 0
    assert low is None

    # Test branches in fallback
    func_node_empty = MagicMock(spec=ast.FunctionDef)
    func_node_empty.body = []
    with patch("ast.walk", return_value=[]):
        assert estimator._fallback_complexity(func_node_empty) == 1.0


def test_ml_gateway_handlers(tmp_path):
    config = MagicMock()
    config.rootdir = tmp_path
    gateway = MLGateway(config)
    path = tmp_path / "data.json"
    path.touch()

    # Test handle_collect_training_data
    with patch("pytest_coverage_impact.ml.gateway.TrainingDataCollector") as mock_coll_class:
        gateway.handle_collect_training_data(path)
        assert mock_coll_class.return_value.collect_training_data.called

    # Test handle_train_model
    with patch.object(gateway, "_load_training_data", return_value=[]) as mock_load:
        with patch.object(gateway, "_train_and_save_model") as mock_train_save:
            with patch("pathlib.Path.exists", return_value=True):
                gateway.handle_train_model(path)
                assert mock_load.called
                assert mock_train_save.called

    # Test handle_train
    with patch.object(gateway, "handle_collect_training_data", return_value=path) as mock_handle_collect:
        with patch.object(gateway, "handle_train_model") as mock_handle_train:
            gateway.handle_train()
            assert mock_handle_collect.called
            assert mock_handle_train.called


def test_ml_gateway_error_traps(tmp_path):
    config = MagicMock()
    config.rootdir = tmp_path
    gateway = MLGateway(config)
    path = tmp_path / "data.json"
    path.touch()

    # a failed collection is a clean exit with status 1, never an INTERNALERROR
    with patch("pytest_coverage_impact.ml.gateway.TrainingDataCollector", side_effect=Exception("error")):
        with pytest.raises(pytest.exit.Exception, match="collection failed"):
            gateway.handle_collect_training_data(path)


def test_complexity_model_save_load(tmp_path):
    model = ComplexityModel()
    model_path = tmp_path / "model.pkl"
    with patch("pickle.dump"):
        model.save(model_path)

    mock_data = {"model": MagicMock(), "feature_names": [], "is_trained": True, "metadata": {}}
    with patch("pickle.load", return_value=mock_data), patch("builtins.open", MagicMock()):
        loaded = ComplexityModel.load(model_path)
        assert loaded is not None
        assert loaded.is_trained


def test_complexity_model_predict_untrained():
    model = ComplexityModel()
    with pytest.raises(ValueError, match="Model not trained"):
        model.predict_with_confidence({"f": 1}, 0.95)
