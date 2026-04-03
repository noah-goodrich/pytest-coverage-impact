from unittest.mock import MagicMock

import pytest

from pytest_coverage_impact.di.container import SensoriaContainer


def test_container_initialization():
    container = SensoriaContainer()
    assert container.get("TelemetryPort") is not None


def test_container_register_singleton():
    container = SensoriaContainer()
    mock_obj = MagicMock()
    container.register_singleton("MockObj", mock_obj)
    assert container.get("MockObj") == mock_obj


def test_container_get_nonexistent():
    container = SensoriaContainer()
    with pytest.raises(ValueError, match="Dependency 'Nonexistent' not registered"):
        container.get("Nonexistent")
