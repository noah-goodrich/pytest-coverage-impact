from pytest_coverage_impact.interface.telemetry import TelemetryPort

from pytest_coverage_impact.di.container import SensoriaContainer


def test_container_dependency_chains():
    container = SensoriaContainer()
    # Test overwriting singleton
    container.register_singleton("Key", 1)
    assert container.get("Key") == 1
    container.register_singleton("Key", 2)
    assert container.get("Key") == 2

    # Test telemetry default registration
    telemetry = container.get("TelemetryPort")
    assert isinstance(telemetry, TelemetryPort)
    assert telemetry.project_name == "SENSORIA"

    # Test custom telemetry registration
    container.register_telemetry("PROJ", "red", "Hello")
    t2 = container.get("TelemetryPort")
    assert t2.project_name == "PROJ"
    assert t2.color == "red"


def test_container_get_errors():
    c = SensoriaContainer()
    try:
        c.get("NonExistent")
    except ValueError as e:
        assert "not registered" in str(e)
