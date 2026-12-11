"""
Phase 1 smoke tests — verify the project scaffolding is importable.
Real functional tests (F1-F17) are added in Phase 2 alongside the backend.
"""
import importlib
import sys


def test_python_version():
    assert sys.version_info >= (3, 12), "Python 3.12+ required"


def test_package_importable():
    mod = importlib.import_module("novaenterprise")
    assert mod is not None


def test_demo_script_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["demo.py", "test question"])
    import runpy
    # scripts/demo.py calls sys.exit(0); catch it rather than propagate
    try:
        runpy.run_path("scripts/demo.py", run_name="__main__")
    except SystemExit as exc:
        assert exc.code == 0
