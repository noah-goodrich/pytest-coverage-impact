import pytest

from pytest_coverage_impact.di.container import SensoriaContainer


def test_container_singleton():
    container = SensoriaContainer()
    container.register_singleton("Test", 42)
    assert container.get("Test") == 42


def test_container_missing():
    container = SensoriaContainer()
    with pytest.raises(ValueError, match="Dependency 'Missing' not registered"):
        container.get("Missing")


def test_container_telemetry():
    container = SensoriaContainer()
    # Telemetry should be registered in __init__
    tel = container.get("TelemetryPort")
    assert tel is not None
