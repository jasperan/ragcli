"""Packaging regression tests."""

import tomllib
from pathlib import Path

from setuptools import find_packages

ROOT = Path(__file__).resolve().parents[1]


def test_console_script_target_is_packaged():
    packages = set(find_packages())

    assert "ragcli.cli" in packages
    assert "ragcli.cli.commands" in packages
    assert "ragcli.config" in packages
    assert "ragcli.visualization" in packages


def test_hatch_build_wheel_packages_ragcli():
    """`uv sync` builds a wheel, which needs an explicit `packages` list."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["ragcli"]


