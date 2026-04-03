from pathlib import Path
from unittest.mock import MagicMock, patch

from pytest_coverage_impact.ml.complexity_estimator import ComplexityEstimator
from pytest_coverage_impact.ml.gateway import MLGateway


def test_gateway_determine_output_path(tmp_path):
    config = MagicMock()
    config.rootdir = tmp_path
    gateway = MLGateway(config)

    # 1. Existing directory, no 'v' -> append training_data
    # Mock resolve_path to just return input if abs, else join
    with patch(
        "pytest_coverage_impact.ml.gateway.resolve_path", side_effect=lambda p, r: p if p.is_absolute() else r / p
    ):
        with patch(
            "pytest_coverage_impact.ml.gateway.get_next_version",
            return_value=("1.0", tmp_path / "training_data/dataset_v1.0.json"),
        ):
            res = gateway._determine_output_path(tmp_path)
            assert res.name == "dataset_v1.0.json"

    # 2. Path with 'v' (explicit file match)
    file_v = tmp_path / "data_v2.json"
    file_v.touch()  # Must exist to bypass auto-versioning logic
    res = gateway._determine_output_path(file_v)
    assert res == file_v


def test_gateway_extract_version():
    config = MagicMock()
    gateway = MLGateway(config)

    assert gateway._extract_version_from_path(Path("data_v1.5.json")) == "1.5"
    assert gateway._extract_version_from_path(Path("data.json")) == "1.0"


def test_complexity_estimator_with_model(tmp_path):
    model_path = tmp_path / "model.pkl"

    # Mock load
    with patch("pytest_coverage_impact.ml.complexity_model.ComplexityModel.load") as mock_load:
        mock_instance = mock_load.return_value
        mock_instance.predict_with_confidence.return_value = (0.8, 0.7, 0.9)

        with patch("pathlib.Path.exists", return_value=True):
            estimator = ComplexityEstimator(model_path)
            assert estimator.is_available()

            # Predict
            func_node = MagicMock()
            with patch(
                "pytest_coverage_impact.ml.feature_extractor.FeatureExtractor.extract_features", return_value={}
            ):
                score, low, high = estimator.estimate_complexity(func_node)
                assert score == 0.8
