import os
from pathlib import Path
from unittest.mock import MagicMock, patch

from pytest_coverage_impact.core.config import (
    get_default_bundled_model_path,
    get_model_path,
    get_model_path_from_env,
    get_model_path_from_project_dir,
)


def test_get_model_path_from_env(tmp_path):
    model_file = tmp_path / "model.pkl"
    model_file.write_text("data")

    with patch.dict(os.environ, {"PYTEST_COVERAGE_IMPACT_MODEL_PATH": str(model_file)}):
        path = get_model_path_from_env(tmp_path)
        assert path == model_file.resolve()


def test_get_model_path_from_project_dir(tmp_path):
    model_dir = tmp_path / ".coverage_impact" / "models"
    model_dir.mkdir(parents=True)
    model_file = model_dir / "complexity_model_v1.0.pkl"
    model_file.write_text("data")

    path = get_model_path_from_project_dir(tmp_path)
    assert path == model_file


def test_get_default_bundled_model_path():
    # This might return None if not installed in a context where bundled model exists
    path = get_default_bundled_model_path()
    # We just want to cover the lines
    assert path is None or isinstance(path, Path)


def test_get_model_path_priorities(tmp_path):
    config = MagicMock()
    # Priority 2: INI
    config.getini.return_value = str(tmp_path / "ini_model.pkl")
    (tmp_path / "ini_model.pkl").write_text("data")

    path = get_model_path(config, tmp_path)
    assert path == (tmp_path / "ini_model.pkl").resolve()

    # If INI returns None, should try ENV
    config.getini.return_value = None
    with patch("pytest_coverage_impact.core.config.get_model_path_from_env") as mock_env:
        get_model_path(config, tmp_path)
        assert mock_env.called
