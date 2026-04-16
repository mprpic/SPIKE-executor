import os
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def artifact_dir(tmp_path):
    """Create an artifacts/ directory under tmp_path and return its path."""
    d = tmp_path / "artifacts"
    d.mkdir()
    return d


@pytest.fixture
def template_dir():
    """Return the path to the project's templates/ directory."""
    return PROJECT_ROOT / "templates"


@pytest.fixture
def scripts_dir():
    """Return the path to the project's scripts/ directory."""
    return PROJECT_ROOT / "scripts"


@pytest.fixture
def work_dir(tmp_path, monkeypatch):
    """Change CWD to tmp_path so relative paths to artifacts/ work."""
    monkeypatch.chdir(tmp_path)
    return tmp_path
