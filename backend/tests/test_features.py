"""What keeps the functions of the site apart (app/features), so that the
people who look after them don't have to know about each other's work."""

from __future__ import annotations

import ast
import importlib.util
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import features
from app.db.base import Base
from app.main import app

BACKEND = Path(__file__).resolve().parents[1]
FUNCTIONS = {file.parent.name for file in (BACKEND / "app" / "features").glob("*/*.py")}


def _function_of(module: str) -> str | None:
    """Both app.features.param_console.models and tests.param_console.conftest
    are param_console's. None for what all functions share."""
    for home in ("app.features.", "tests."):
        if module.startswith(home):
            name = module.removeprefix(home).split(".")[0]
            return name if name in FUNCTIONS else None
    return None


def _imports(file: Path) -> Iterator[str]:
    package = ".".join(file.relative_to(BACKEND).parent.parts)
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (name.name for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            source = importlib.util.resolve_name("." * node.level + (node.module or ""), package)
            yield from (f"{source}.{name.name}" for name in node.names)


def test_every_folder_is_a_function():
    # Without an __init__.py it would be missing, and nothing would say so.
    assert set(features.names()) == FUNCTIONS


def test_no_function_uses_another_ones_files_and_shared_code_uses_no_functions():
    strays = []
    for file in [*(BACKEND / "app").rglob("*.py"), *(BACKEND / "tests").rglob("*.py")]:
        module = ".".join(file.relative_to(BACKEND).with_suffix("").parts)
        for used in _imports(file):
            if _function_of(used) not in (None, _function_of(module)):
                strays.append(f"{module} uses {used}")
    assert strays == []


def test_no_two_routes_answer_the_same_address():
    # The first one would win, and nothing would say so.
    routes = [route for route in app.routes if isinstance(route, APIRoute)]
    answers = Counter((method, route.path) for route in routes for method in route.methods)
    assert [address for address, times in answers.items() if times > 1] == []


def test_a_functions_own_tables_carry_its_name():
    """Alembic leaves every table alone that isn't called app_... (see
    alembic/env.py), and two functions must not want the same one."""
    features.import_models()
    for model in Base.registry.mappers:
        function = _function_of(model.class_.__module__)
        assert model.local_table.name.startswith(f"app_{function}_" if function else "app_")


@pytest.fixture
def new_function(tmp_path, monkeypatch) -> Iterator[None]:
    folder = tmp_path / "sample_report"
    folder.mkdir()
    (folder / "__init__.py").touch()
    (folder / "router.py").write_text(
        "from fastapi import APIRouter\n"
        "router = APIRouter()\n"
        "@router.get('/hello')\n"
        "def hello() -> str:\n"
        "    return 'hi'\n"
    )
    monkeypatch.setattr(features, "__path__", [*features.__path__, str(tmp_path)])
    yield
    for module in [name for name in sys.modules if name.startswith("app.features.sample_report")]:
        del sys.modules[module]


def test_a_new_folder_is_all_it_takes_and_it_is_not_open_to_everybody(new_function, viewer_client):
    site = FastAPI()
    site.include_router(features.features_router())
    address = "/api/sample-report/hello"  # which doesn't ask for a login itself
    assert TestClient(site).get(address).status_code == 401
    assert TestClient(site, cookies=viewer_client.cookies).get(address).json() == "hi"
