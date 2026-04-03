from pathlib import Path
from unittest.mock import MagicMock, patch

from pytest_coverage_impact.ml.complexity_estimator import ComplexityEstimator
from pytest_coverage_impact.ml.gateway import MLGateway


def test_gateway_static_helpers():
    # Test _collect
    collector = MagicMock()
    collector.collect_training_data.return_value = [{"data": 1}]
    data = MLGateway._collect(collector)
    assert data == [{"data": 1}]

    # Test _save_data
    path = Path("out.json")
    MLGateway._save_data(collector, data, path, "1.0")
    assert collector.save_training_data.called


def test_complexity_estimator_direct_methods(tmp_path):
    # Test load_model explicit call
    estimator = ComplexityEstimator()
    assert not estimator.is_available()

    path = tmp_path / "model.pkl"
    with patch(
        "pytest_coverage_impact.ml.complexity_model.ComplexityModel.load", return_value=MagicMock()
    ) as mock_load:
        estimator.load_model(path)
        assert estimator.model is not None
        assert mock_load.called


def test_gateway_extract_version_regex(tmp_path):
    # Test regex patterns
    gw = MLGateway(None)
    # Standard
    assert gw._extract_version_from_path(Path("d_v1.0.json")) == "1.0"
    # No match
    assert gw._extract_version_from_path(Path("data.json")) == "1.0"
    # Complex
    # Regex looks for v(\d+\.\d+) so it grabs 2.3
    assert gw._extract_version_from_path(Path("path/to/my_dataset_v2.3.5.json")) == "2.3"
