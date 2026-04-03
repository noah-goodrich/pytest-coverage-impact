from pytest_coverage_impact import __version__
from pytest_coverage_impact.constants import SENSORIA_BANNER


def test_init():
    assert __version__ is not None


def test_constants():
    assert SENSORIA_BANNER is not None
