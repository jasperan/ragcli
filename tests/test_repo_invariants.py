"""Repository invariants: packaging metadata, the config template, secret hygiene, the documented CLI.

Each check pins something that breaks for a user without any other test noticing: the published
version, the config file people copy, secrets leaking into git or the Docker build context, a
documented command that no longer exists.
"""

import ast
import importlib
import json
import re
import shlex
import socket
import tomllib
from pathlib import Path

import pytest
import yaml
from typer import unstyle
from typer.main import get_command
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]


def _setup_py_literal(keyword):
    tree = ast.parse((ROOT / "setup.py").read_text(encoding="utf-8"))
    call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "setup")
    return ast.literal_eval(next(kw.value for kw in call.keywords if kw.arg == keyword))


def test_package_name_and_version_agree_across_metadata_and_code():
    import ragcli
    import ragcli.api

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    assert project["name"] == _setup_py_literal("name")
    assert project["version"] == _setup_py_literal("version") == ragcli.__version__ == ragcli.api.__version__


def _requirement_names(specs):
    names = set()
    for spec in specs:
        match = re.match(r"[A-Za-z0-9_.-]+", spec.split("#")[0].strip())
        if match:
            names.add(re.sub(r"[-_.]+", "-", match.group()).lower())
    return names


def test_dependency_declarations_agree_across_pyproject_setup_py_and_requirements():
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    from_pyproject = _requirement_names(declared)
    from_setup_py = _requirement_names(_setup_py_literal("install_requires"))
    from_requirements = _requirement_names((ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines())

    assert from_pyproject == from_setup_py
    assert from_pyproject <= from_requirements
    assert from_requirements - from_pyproject <= {"setuptools", "wheel"}


def test_console_script_targets_are_importable_callables():
    for spec in _setup_py_literal("entry_points")["console_scripts"]:
        name, target = (part.strip() for part in spec.split("="))
        module, _, attr = target.partition(":")
        assert callable(getattr(importlib.import_module(module), attr)), f"{name} -> {target}"


DOCUMENTED_COMMANDS = [
    (("db", "init"), []),
    (("api",), ["--port"]),
    (("upload",), []),
    (("ask",), ["--show-chain"]),
    (("eval", "synthetic"), []),
    (("eval", "replay"), []),
    (("eval", "report"), []),
    (("sync", "add"), ["--pattern"]),
    (("sync", "list"), []),
]


@pytest.mark.parametrize("path, flags", DOCUMENTED_COMMANDS, ids=lambda v: " ".join(v) if isinstance(v, tuple) else None)
def test_documented_cli_commands_and_flags_exist(path, flags):
    from ragcli.cli.main import app

    result = CliRunner().invoke(app, [*path, "--help"])

    assert result.exit_code == 0, result.output
    for flag in flags:
        assert flag in unstyle(result.output)


def _container_commands():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    yield "Dockerfile", json.loads(re.search(r"^CMD\s+(\[.*\])\s*$", dockerfile, re.MULTILINE).group(1))
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    for name, service in compose["services"].items():
        if isinstance(service.get("command"), str) and service["command"].startswith("ragcli "):
            yield f"docker-compose.yml:{name}", shlex.split(service["command"])


_CONTAINER_COMMANDS = list(_container_commands())


@pytest.mark.parametrize("argv", [argv for _, argv in _CONTAINER_COMMANDS], ids=[where for where, _ in _CONTAINER_COMMANDS])
def test_container_commands_name_real_cli_commands_and_options(argv):
    """The image once defaulted to `ragcli web`, which is not a command."""
    from ragcli.cli.main import app

    command = get_command(app).commands.get(argv[1])

    assert command is not None, f"`{argv[1]}` is not a ragcli command"
    options = {opt for param in command.params for opt in param.opts}
    assert {arg for arg in argv[2:] if arg.startswith("--")} <= options


_SECRET_KEY = re.compile(r"(password|passwd|pwd|secret|api[_-]?key|(^|_)token)$", re.IGNORECASE)
_ENV_REFERENCE = re.compile(r"^\$\{[A-Za-z_][A-Za-z0-9_]*(:-[^}]*)?\}$")


def _walk(node, path=()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, (*path, str(key)))
    else:
        yield ".".join(path), node


def test_example_config_holds_no_literal_secrets():
    config = yaml.safe_load((ROOT / "config.yaml.example").read_text(encoding="utf-8"))

    literal = [
        key
        for key, value in _walk(config)
        if _SECRET_KEY.search(key.rsplit(".", 1)[-1]) and value and not _ENV_REFERENCE.match(str(value))
    ]

    assert not literal, f"config.yaml.example must reference secrets as ${{ENV_VAR}}, found literals at {literal}"


@pytest.mark.parametrize("ignore_file", [".gitignore", ".dockerignore"])
def test_local_secret_files_stay_out_of_git_and_the_docker_context(ignore_file):
    lines = {
        line.strip()
        for line in (ROOT / ignore_file).read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }

    assert {"config.yaml", ".env"} <= lines


def test_docker_context_leaves_out_the_checkout_venv_and_node_modules():
    lines = {line.strip() for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()}

    assert {".git/", ".venv/", "frontend/node_modules/"} <= lines


def test_suite_refuses_ip_connections():
    """tests/conftest.py must keep the suite away from live Oracle/Ollama (the target is our own listener)."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        with pytest.raises(ConnectionRefusedError, match="blocked in tests"):
            socket.create_connection(listener.getsockname(), timeout=1)
