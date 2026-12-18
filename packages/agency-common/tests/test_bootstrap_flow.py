"""What scripts/bootstrap.py does, end to end, with every outside call faked.

Each case runs main() and writes one transcript: what it printed, each command it ran, each question it asked,
the .env it left and the exit code. The transcript must match tests/snapshots/bootstrap/<case>.txt exactly, so
a change to the order of the steps, a message, a command or a question fails the test.

    UPDATE_SNAPSHOTS=1 python -m pytest packages/agency-common/tests/test_bootstrap_flow.py   # after a wanted change
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "bootstrap.py"
SNAPSHOT_DIR = Path(__file__).parent / "snapshots" / "bootstrap"
UPDATE = os.environ.get("UPDATE_SNAPSHOTS") == "1"


class Machine:
    """A fake machine: which tools are on PATH, how each command ends, what the user types."""

    def __init__(self, monkeypatch, tmp_path, *, tty=False, answers=(), missing=(), found_after_install=(),
                 results=None, outputs=None, venv=True, env_file=None, legacy_notes=(), hook_notes=(),
                 vault=False, api_keys=()):
        self.root = tmp_path / "repo"
        (self.root / "mcp" / "agents").mkdir(parents=True)
        (self.root / ".mcp.json").write_text("{}", encoding="utf-8")
        (self.root / "mcp" / "agents" / "research.json").write_text("{}", encoding="utf-8")
        (self.root / "package-lock.json").write_text("{}", encoding="utf-8")
        if env_file is not None:
            (self.root / ".env").write_text(env_file, encoding="utf-8")
        venv_python = self.root / ".venv" / "bin" / "python"
        if venv:
            venv_python.parent.mkdir(parents=True)
            venv_python.write_text("", encoding="utf-8")
        self.vault_dir = tmp_path / "vault"
        self.vault_dir.mkdir()

        self.log: list[str] = []
        self.answers = list(answers)
        self.missing = set(missing)
        self.found_after_install = set(found_after_install)
        self.results = results or {}
        self.outputs = {"node scripts/mcp-npx.mjs --which": "v22.12.0 /opt/node/bin/node",
                        "node --version": "v22.12.0", **(outputs or {})}
        self.tmp = tmp_path

        spec = importlib.util.spec_from_file_location("bootstrap_under_test", SCRIPT)
        self.bootstrap = module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        monkeypatch.setattr(module, "ROOT", self.root)
        monkeypatch.setattr(module, "VENV_PYTHON", venv_python)
        monkeypatch.setattr(module, "WINDOWS", False)
        monkeypatch.setattr(module, "API_KEYS", tuple(api_keys))
        monkeypatch.setattr(module, "run", self.run)
        monkeypatch.setattr(module, "refresh_path", lambda: self.log.append("refresh PATH"))
        monkeypatch.setattr(module, "clean_legacy", lambda: list(legacy_notes))
        monkeypatch.setattr(module.shutil, "which", self.which)
        monkeypatch.setattr("builtins.input", self.input)
        monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: tty))
        monkeypatch.setattr(sys, "path", list(sys.path))
        for key in ("OBSIDIAN_VAULT_PATH", "AUTOMATA_ROLES", *api_keys):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setenv("PATH", "/usr/bin")

        doctor = types.ModuleType("doctor")
        doctor.vault_configured = lambda: vault
        state = types.ModuleType("setup_state")
        state.record = lambda: self.log.append("setup_state.record()")
        state.install_hooks = lambda: list(hook_notes)
        monkeypatch.setitem(sys.modules, "doctor", doctor)
        monkeypatch.setitem(sys.modules, "setup_state", state)

    def clean(self, text: str) -> str:
        return (text.replace(sys.executable, "PY").replace(f"Python {sys.version.split()[0]}", "Python 3.12.x").replace(str(self.root), "ROOT").replace(str(self.tmp), "TMP")
                .replace("\\", "/"))

    def which(self, tool):
        if tool in self.missing:
            return None
        return f"/bin/{tool}"

    def input(self, prompt=""):
        answer = self.answers.pop(0)
        self.log.append(f"asked: {prompt.strip()} -> [{answer}]")
        return answer

    def run(self, command, **kwargs):
        cmd = self.clean(" ".join(str(c) for c in command))
        key = cmd.replace("ROOT/.venv/bin/python", "VENV").replace("PY ", "", 1) if cmd.startswith("PY ") else \
            cmd.replace("ROOT/.venv/bin/python", "VENV")
        if cmd.startswith("PY -c") or cmd.startswith("ROOT/.venv/bin/python -c"):
            key = "probe"
        extra = f"  [{', '.join(sorted(kwargs))}]" if kwargs else ""
        self.log.append(f"run {cmd if key != 'probe' else 'VENV -c <schedule probe> ' + ' '.join(command[3:])}{extra}")
        if key.startswith("scripts/deps.py install ") and key.split()[-1] in self.found_after_install:
            self.missing -= {key.split()[-1], "npm" if key.endswith(" node") else ""}
        outcome = self.results.get(key, 0)
        if isinstance(outcome, list):  # a different result each time the command runs
            outcome = outcome.pop(0) if len(outcome) > 1 else outcome[0]
        stdout = self.outputs.get(key, "")
        if isinstance(stdout, list):
            stdout = stdout.pop(0) if len(stdout) > 1 else stdout[0]
        return subprocess.CompletedProcess(command, outcome, stdout=stdout, stderr="")

    def transcript(self, argv, capsys) -> str:
        try:
            code = self.bootstrap.main(argv)
        except SystemExit as stop:
            code = f"SystemExit({stop.code})"
        printed = capsys.readouterr().out
        env = self.root / ".env"
        path_head = os.environ["PATH"].split(os.pathsep)[0]
        return self.clean("\n".join([
            f"argv: {argv}", f"exit: {code}", "", "--- printed", printed.rstrip(), "", "--- calls", *self.log, "",
            "--- .env", env.read_text(encoding="utf-8").rstrip() if env.exists() else "(none)", "",
            f"--- PATH starts with {path_head}", f"--- AUTOMATA_ROLES={os.environ.get('AUTOMATA_ROLES', '(unset)')}",
        ])) + "\n"


def check(case: str, text: str) -> None:
    path = SNAPSHOT_DIR / f"{case}.txt"
    if UPDATE or not path.exists():
        if not UPDATE:
            pytest.fail(f"Missing snapshot {path}. Run with UPDATE_SNAPSHOTS=1 to create it, then review it.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    assert text == path.read_text(encoding="utf-8")


def test_unattended_with_everything_installed(monkeypatch, tmp_path, capsys):
    """The CI fresh-setup command: --yes --roles all --no-schedules on a machine with every tool, no .venv yet."""
    m = Machine(monkeypatch, tmp_path, venv=False)
    check("unattended", m.transcript(["--yes", "--roles", "all", "--no-schedules"], capsys))


def test_first_run_that_asks_and_installs(monkeypatch, tmp_path, capsys):
    """A person at the terminal: uv is missing, Node is too old, the vault, roles and schedules are asked."""
    answers = ["", "y", "", "research, video", ""]
    m = Machine(monkeypatch, tmp_path, tty=True, missing={"uv"}, found_after_install={"uv"},
                results={"node scripts/mcp-npx.mjs --which": [1, 0], "scripts/codex_hooks.py --check": 1},
                outputs={"node --version": "v20.11.1"}, legacy_notes=["removed leftover folder agents/x"],
                hook_notes=["core.hooksPath is set elsewhere"], vault=True, api_keys=("EXAMPLE_KEY",))
    answers[2] = str(m.vault_dir)
    m.answers = answers
    check("first-run", m.transcript([], capsys))


def test_rerun_after_a_pull_where_some_steps_fail(monkeypatch, tmp_path, capsys):
    """The post-pull update: --auto-schedules, no terminal, settings already in .env, several steps warn."""
    m = Machine(monkeypatch, tmp_path,
                env_file="OBSIDIAN_VAULT_PATH=/vault\nAUTOMATA_ROLES=research\nEXAMPLE_KEY=abc\n",
                results={"npm ci --no-audit --no-fund --prefix .": 1, "VENV scripts/sync-skills.py --sync": 1,
                         "scripts/deps.py install-roles": 1, "VENV scripts/schedule.py install housekeeper": 1,
                         "scripts/doctor.py": 1, "scripts/codex_hooks.py --check": 1},
                outputs={"probe": json.dumps({"vault-index": [False, "registered for another checkout"],
                                              "housekeeper": [True, "missing"],
                                              "vault-watchdog": [True, "missing"]})},
                vault=True, api_keys=("EXAMPLE_KEY",))
    check("rerun", m.transcript(["--auto-schedules", "--skip-browsers"], capsys))


@pytest.mark.parametrize("case, argv, settings", [
    ("stop-declined-tool", [], {"tty": True, "missing": {"git"}, "answers": ["n"]}),
    ("stop-tool-still-missing", ["--yes"], {"missing": {"node"}}),
    ("stop-node-too-old", ["--yes"], {"results": {"node scripts/mcp-npx.mjs --which": 1}}),
    ("stop-uv-sync", ["--yes"], {"results": {"uv sync --locked --cache-dir ROOT/.uv-cache": 1}}),
    ("stop-venv", ["--yes"], {"venv": False, "results": {"uv venv --seed --python 3.12 .venv": 1}}),
    ("stop-pins", ["--yes"], {"results": {"scripts/deps.py check --pins-only": 1}}),
    ("vault-not-a-folder", ["--roles", "none", "--no-schedules", "--skip-browsers"],
     {"tty": True, "answers": ["/no/such/folder"]}),
    ("schedules-declined", ["--roles", "none", "--skip-browsers"], {"tty": True, "answers": ["", "n"]}),
])
def test_runs_that_stop_or_take_another_path(monkeypatch, tmp_path, capsys, case, argv, settings):
    m = Machine(monkeypatch, tmp_path, **settings)
    check(case, m.transcript(argv, capsys))


def test_invalid_mcp_config_stops_setup(monkeypatch, tmp_path, capsys):
    m = Machine(monkeypatch, tmp_path)
    (m.root / "mcp" / "agents" / "research.json").write_text("{not json", encoding="utf-8")
    text = m.transcript(["--yes"], capsys)
    assert "FAIL mcp/agents/research.json is not valid JSON" in text and "exit: SystemExit(1)" in text


def test_every_snapshot_belongs_to_a_case():
    expected = {"unattended", "first-run", "rerun", "stop-declined-tool", "stop-tool-still-missing",
                "stop-node-too-old", "stop-uv-sync", "stop-venv", "stop-pins", "vault-not-a-folder",
                "schedules-declined"}
    assert {p.stem for p in SNAPSHOT_DIR.glob("*.txt")} == expected
