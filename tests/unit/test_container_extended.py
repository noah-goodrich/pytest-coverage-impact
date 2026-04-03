import pytest

from pytest_coverage_impact.di.container import SensoriaContainer


def test_container_registration():
    container = SensoriaContainer()
    instance = "test_instance"
    container.register_singleton("TestKey", instance)
    assert container.get("TestKey") == instance


def test_container_missing_dependency():
    container = SensoriaContainer()
    with pytest.raises(ValueError, match="Dependency 'Missing' not registered"):
        container.get("Missing")


def test_container_telemetry_registration():
    container = SensoriaContainer()
    telemetry = container.get("TelemetryPort")
    assert telemetry is not None
    # Check if it was registered with the right project name (internal to ProjectTelemetry)
    # We can't easily check internal state without mocking, but we can verify it exists.
