"""deps.py judges the machine by a fresh terminal's PATH, so just-installed tools don't look missing."""
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("deps_path", ROOT / "scripts" / "deps.py")
deps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deps)


def test_refresh_path_adds_user_tool_dirs_and_keeps_existing(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "nolocal"))
    monkeypatch.setenv("PATH", os.pathsep.join(["/already/here", "/already/here"]))
    deps.refresh_path()
    parts = os.environ["PATH"].split(os.pathsep)
    assert str(home / ".local" / "bin") in parts
    assert parts.count("/already/here") == 1


def test_path_dirs_come_from_the_manifest_per_os(monkeypatch, tmp_path):
    monkeypatch.setattr(deps, "os_key", lambda: "windows")
    monkeypatch.setenv("TOOLROOT", str(tmp_path))
    dep = {"id": "x", "path_dirs": {"windows": ["$TOOLROOT/app/bin"]}}
    assert deps.path_dirs(dep) == [tmp_path / "app" / "bin"]
    monkeypatch.setattr(deps, "os_key", lambda: "linux")
    assert deps.path_dirs(dep) == []
    assert deps.persist_user_path(tmp_path / "missing") is False  # never writes PATH for a folder that isn't there


@pytest.mark.parametrize("os_name,relative", [("windows", "Scripts/python.exe"), ("linux", "bin/python"),
                                             ("macos", "bin/python")])
@pytest.mark.parametrize("has_venv,version,expected", [(True, "3.12.9", "ok"), (True, "3.11.15", "old"),
                                                     (False, "3.12.9", "ok")])
def test_python_checks_checkout_runtime_not_path(tmp_path, monkeypatch, os_name, relative,
                                                has_venv, version, expected):
    monkeypatch.setattr(deps, "ROOT", tmp_path)
    runtime = tmp_path / ".venv" / relative
    if has_venv:
        runtime.parent.mkdir(parents=True)
        runtime.touch()
    monkeypatch.setattr(deps.sys, "executable", "bootstrap-python")
    monkeypatch.setattr(deps.shutil, "which", lambda name: "old-path-python")
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout=f"Python {version}", stderr="")

    monkeypatch.setattr(deps.subprocess, "run", run)
    dep = {"id": "python", "kind": "runtime", "check": ["python3", "--version"],
           "check_windows": ["python", "--version"], "min_version": "3.12",
           "version_regex": r"Python (\d+\.\d+\.\d+)"}
    assert deps.run_check(dep, os_name)[0] == expected
    assert calls == [[str(runtime) if has_venv else "bootstrap-python", "--version"]]


@pytest.mark.parametrize("entries", [
    [r"C:\tools\raea\bin", r"C:\ffmpeg\bin", r"C:\tools\uv"],  # an older install put it first
    [r"C:\ffmpeg\bin", r"C:\tools\uv"],                            # not there yet
    [r"C:\ffmpeg\bin", r"C:\tools\raea\bin\\", r"C:\tools\uv"],  # in the middle, trailing slash
])
def test_a_release_bin_folder_goes_last_so_its_ffmpeg_and_uv_never_win(entries):
    folder = Path(r"C:\tools\raea\bin")
    assert deps.path_with_folder_last(entries, folder) == [r"C:\ffmpeg\bin", r"C:\tools\uv", str(folder)]


def test_a_folder_already_last_is_left_alone():
    entries = [r"C:\ffmpeg\bin", r"C:\tools\raea\bin"]
    assert deps.path_with_folder_last(entries, Path(entries[-1])) == entries


def test_every_setup_run_moves_installed_release_folders_last(tmp_path, monkeypatch):
    """bootstrap.py runs install-roles; an older install's raea folder gets moved even with no roles set."""
    home = tmp_path / "home"
    (home / ".raea" / "bin").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(deps.os, "name", "nt")
    monkeypatch.setenv("AUTOMATA_ROLES", "")
    moved = []
    monkeypatch.setattr(deps, "add_to_windows_user_path", lambda folder: moved.append(folder) or True)
    deps.cmd_install_roles({"dependency": [], "releases": {"raea": {}, "absent": {}}})
    assert moved == [home / ".raea" / "bin"]
