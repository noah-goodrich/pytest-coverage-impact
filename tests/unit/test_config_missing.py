import os
from pathlib import Path
from unittest.mock import MagicMock, patch

from pytest_coverage_impact.core.config import (
    _get_model_path_from_ini,
    get_default_bundled_model_path,
    get_model_path,
    get_model_path_from_env,
    get_model_path_from_project_dir,
)


def test_config_env_priority(tmp_path):
    config = MagicMock()
    config.getini.return_value = None

    env_path = tmp_path / "env.pkl"
    with patch.dict(os.environ, {"PYTEST_COVERAGE_IMPACT_MODEL_PATH": str(env_path)}):
        with patch("pytest_coverage_impact.core.config.resolve_model_path_with_auto_detect", return_value=env_path):
            path = get_model_path(config, tmp_path)
            assert path.name == "env.pkl"


def test_config_ini_error_handling(tmp_path):
    config = MagicMock()
    # Simulate an error accessing ini
    config.getini.side_effect = ValueError

    path = _get_model_path_from_ini(config, tmp_path)
    assert path is None


def test_config_bundled_default(tmp_path):
    # Mocking __file__ is hard, so patch Path logic
    with patch("pytest_coverage_impact.core.config.Path") as mock_path_cls:
        mock_path_instance = mock_path_cls.return_value
        mock_path_instance.parent.parent.__truediv__.return_value.__truediv__.return_value.__truediv__.return_value.exists.return_value = True

        path = get_default_bundled_model_path()
        assert path is not None

        # Test fallback if not exists
        mock_path_instance.parent.parent.__truediv__.return_value.__truediv__.return_value.__truediv__.return_value.exists.return_value = False
        path = get_default_bundled_model_path()
        assert path is None


def test_config_project_dir_exists(tmp_path):
    root = tmp_path
    models_dir = root / ".coverage_impact" / "models"
    models_dir.mkdir(parents=True)
    (models_dir / "complexity_model_v1.0.pkl").touch()

    path = get_model_path_from_project_dir(root)
    assert path is not None
    assert path.name == "complexity_model_v1.0.pkl"


def test_config_project_dir_missing(tmp_path):
    path = get_model_path_from_project_dir(tmp_path)
    assert path is None

    # Exists but logic returns None if get_latest_version fails
    (tmp_path / ".coverage_impact" / "models").mkdir(parents=True)
    with patch("pytest_coverage_impact.core.config.get_latest_version", return_value=None):
        path = get_model_path_from_project_dir(tmp_path)
        assert path is None


def test_config_env_exists_logic(tmp_path):
    # Test normalization in env
    path_str = str(tmp_path / "dir")
    with patch.dict(os.environ, {"PYTEST_COVERAGE_IMPACT_MODEL_PATH": path_str}):
        with patch(
            "pytest_coverage_impact.core.config.resolve_model_path_with_auto_detect", return_value=Path("resolved")
        ):
            path = get_model_path_from_env(tmp_path)
            assert str(path) == "resolved"

    # Env missing
    with patch.dict(os.environ, {}, clear=True):
        path = get_model_path_from_env(tmp_path)
        assert path is None
