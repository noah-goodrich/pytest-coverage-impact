import re
from importlib.metadata import version

from pytest_coverage_impact import __version__
from pytest_coverage_impact.constants import SENSORIA_BANNER


def test_version_is_semver_and_matches_installed_metadata():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
    assert __version__ == version("pytest-coverage-impact")


def test_banner_is_blue_ansi_art_that_resets_the_terminal():
    assert SENSORIA_BANNER.startswith("\033[34m")
    assert SENSORIA_BANNER.endswith("\033[0m")
    assert "/____/" in SENSORIA_BANNER
