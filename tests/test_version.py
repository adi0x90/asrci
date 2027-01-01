"""Regression tests that package version metadata stays consistent."""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

import asrci


def test_version_matches_distribution_and_pyproject() -> None:
    assert asrci.__version__ == importlib.metadata.version("asrci")
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    project_version = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]
    assert asrci.__version__ == project_version
