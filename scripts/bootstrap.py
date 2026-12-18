#!/usr/bin/env python3
"""Set up this repo on a fresh Linux, macOS or Windows machine (replaces bootstrap.sh / bootstrap.ps1 / bootstrap.cmd).

    uv run --no-project --python 3.12 scripts/bootstrap.py    # any machine with uv; downloads Python if needed
    python3 scripts/bootstrap.py                              # Linux / macOS with Python 3.12+
    py scripts\\bootstrap.py                                  # Windows with Python 3.12+
    ... --yes              install missing tools without asking
    ... --skip-browsers    skip Playwright Chromium downloads
    ... --schedules / --no-schedules   register the nightly jobs without asking / skip them

Steps: check git/uv/Node and install any that are missing (winget on Windows, the manifest's command on
Linux/macOS; asks first unless --yes), create .venv, `uv sync --locked`, `npm ci`, register skills, validate MCP JSON,
check dependency pins, install the Playwright browsers each playwright version needs, report API keys,
offer to register the nightly jobs, then run scripts/doctor.py, which checks everything one step at a time.
Standard library only: it runs before the venv exists.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess  # nosec B404 - runs setup tools named here
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
VENV_PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
API_KEYS: tuple[str, ...] = ()  # keys every machine needs; optional ones are listed in env.example


def ok(message: str) -> None:
    print(f"OK   {message}", flush=True)


def warn(message: str) -> None:
    print(f"WARN {message}", flush=True)


def fail(message: str) -> None:
    print(f"FAIL {message}", flush=True)
    raise SystemExit(1)


def step(title: str) -> None:
    print(f"\n==> {title}", flush=True)


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    exe = shutil.which(command[0]) or command[0]
    return subprocess.run([exe, *command[1:]], cwd=ROOT, **kwargs)  # nosec B603


# Untracked leftovers git cannot remove when a tracked folder is deleted (OpenSwarm was removed 2026-11-07;
# the CDP Instagram scraper's Node tool and the rest of agents/automata_core on 2026-12-16). Inner folders first.
LEGACY_DIRS = ("agents/openedswarm_core", "agents/automata_core/ig-research", "agents/automata_core")
LEGACY_JUNK = (".venv", "node_modules", "server_background.log", "__pycache__", ".pytest_cache")
KEEP_FOR_USER = (".env",)  # may hold API keys: report, never delete


def clean_legacy(root: Path = ROOT) -> list[str]:
    """Remove disposable leftovers of removed components; report anything the user should look at."""
    import shutil as _shutil

    notes = []
    for rel in LEGACY_DIRS:
        folder = root / rel
        if not folder.is_dir():
            continue
        for name in (".venv", "node_modules"):  # the big ones: delete whole, don't walk them
            _shutil.rmtree(folder / name, ignore_errors=True)
        for junk in sorted(folder.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if junk.name in LEGACY_JUNK:
                _shutil.rmtree(junk, ignore_errors=True) if junk.is_dir() else junk.unlink(missing_ok=True)
        leftovers = [p for p in folder.rglob("*") if p.is_file()]
        kept = [p for p in leftovers if p.name in KEEP_FOR_USER]
        if leftovers and len(kept) == len(leftovers):
            notes.append(f"{rel} only holds {', '.join(str(p.relative_to(root)) for p in kept)} from the removed "
                         "component; copy any keys you still need into the repo's .env, then delete the folder")
        elif not leftovers:
            _shutil.rmtree(folder, ignore_errors=True)
            notes.append(f"removed leftover folder {rel}")
        else:
            notes.append(f"{rel} still has {len(leftovers)} untracked file(s) from the removed component; review and delete")
    return notes


def refresh_path() -> None:
    """Pick up PATH changes an installer just made, without opening a new terminal (same logic as deps.py)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("deps_for_bootstrap", ROOT / "scripts" / "deps.py")
    deps = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(deps)
    deps.refresh_path()


def ask_yes(question: str, assume_yes: bool) -> bool:
    """`question [Y/n]`; Enter means yes. With --yes nothing is asked."""
    answer = "y" if assume_yes else input(f"     {question} [Y/n] ").strip().lower()
    return answer in ("", "y", "yes")


def interactive(assume_yes: bool) -> bool:
    """Someone is at the terminal and did not pass --yes, so questions can be asked."""
    return not assume_yes and sys.stdin.isatty()


def read_env() -> str:
    env_file = ROOT / ".env"
    return env_file.read_text(encoding="utf-8", errors="ignore") if env_file.exists() else ""


def env_has(key: str, env_text: str) -> bool:
    """The setting is in the environment or has a line in .env (an empty value counts: it was chosen)."""
    return key in os.environ or any(line.strip().startswith(f"{key}=") for line in env_text.splitlines())


def ensure(tool: str, dep_id: str, assume_yes: bool, why: str) -> None:
    """Use the tool if it is there; otherwise offer to install it with `deps.py install`, then re-check."""
    if shutil.which(tool):
        ok(f"{tool}: {shutil.which(tool)}")
        return
    print(f"MISS {tool} is not installed ({why}).", flush=True)
    if not ask_yes(f"Install {dep_id} now?", assume_yes):
        fail(f"{tool} is required. Install it with: python scripts/deps.py install {dep_id}")
    run([sys.executable, "scripts/deps.py", "install", dep_id])
    refresh_path()
    if not shutil.which(tool):
        fail(f"{tool} still not found after installing. Open a new terminal and run the bootstrap again "
             "(see 'Fresh machine troubleshooting' in README.md).")
    ok(f"{tool}: {shutil.which(tool)} (just installed)")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-browsers", "--skip-playwright-browser", action="store_true")
    parser.add_argument("--yes", "-y", action="store_true", help="install missing tools without asking")
    parser.add_argument("--roles", help="what this machine is for: comma list of research, video, slides, images, 3d, "
                                        "or all / none (saved to .env as AUTOMATA_ROLES; asked once if not given)")
    schedules = parser.add_mutually_exclusive_group()
    schedules.add_argument("--schedules", dest="schedules", action="store_true", default=None,
                           help="register the nightly jobs without asking")
    schedules.add_argument("--no-schedules", dest="schedules", action="store_false")
    schedules.add_argument("--auto-schedules", dest="schedules", action="store_const", const="auto",
                           help="register jobs that are missing or already belong to this checkout; never take over "
                                "jobs registered for another checkout (used by the post-pull update)")
    return parser.parse_args(argv)


# (command name, deps.py id, what it is for): checked in this order, installed when missing
REQUIRED_TOOLS = (
    ("git", "git", "repo sync and the cross-platform checks"),
    ("uv", "uv", "installs the locked Python packages"),
    ("node", "node", "runs the MCP servers and HTML-to-PPTX"),
    ("npm", "node", "ships with Node.js"),
)


def check_tools(assume_yes: bool) -> None:
    step("Checking required tools")
    if sys.version_info < (3, 12):
        fail(f"Python 3.12+ is required; this is {sys.version.split()[0]}. "
             "Run it through uv instead, which downloads Python 3.12: uv run --no-project --python 3.12 scripts/bootstrap.py")
    ok(f"Python {sys.version.split()[0]}")
    refresh_path()
    if sys.platform == "darwin" and not shutil.which("brew"):
        fail("Homebrew is needed on macOS (it installs Node.js and the optional tools). Install it with the macOS "
             "block in docs/SETUP.md (or https://brew.sh), open a new terminal, then run this again.")
    for tool, dep_id, why in REQUIRED_TOOLS:
        ensure(tool, dep_id, assume_yes, why)
    use_compatible_node(mcp_node(assume_yes))


def mcp_node(assume_yes: bool) -> str:
    """The Node.js the MCP servers will use (scripts/mcp-npx.mjs --which), installing a newer one if needed."""
    def find():
        return run(["node", "scripts/mcp-npx.mjs", "--which"], capture_output=True, text=True)

    which = find()
    if which.returncode != 0:
        print("MISS Node.js is too old for the MCP servers (need ^20.19, ^22.12 or >= 23).", flush=True)
        if ask_yes("Install Node.js LTS now?", assume_yes):
            run([sys.executable, "scripts/deps.py", "install", "node"])
            refresh_path()
            which = find()
    if which.returncode != 0:
        fail("No Node.js ^20.19, ^22.12 or >= 23 found for the MCP servers: python scripts/deps.py install node")
    ok(f"MCP Node: {which.stdout.strip()}")
    return which.stdout


def use_compatible_node(mcp_which: str) -> None:
    """When the terminal's default `node` is older than 22.12, put the compatible one first on PATH for this run."""
    default_node = run(["node", "--version"], capture_output=True, text=True).stdout.strip()
    parts = tuple(int(x) for x in default_node.lstrip("v").split(".")[:2] if x.isdigit())
    if not parts or parts >= (22, 12):
        return
    good = mcp_which.split()[-1] if mcp_which.split() else ""
    if good:  # use the compatible Node for every step of this run (npm ci, browser installs, checks)
        os.environ["PATH"] = os.pathsep.join([str(Path(good).parent), os.environ.get("PATH", "")])
    warn(f"this terminal's default `node` is {default_node}, older than 22.12; this setup run uses {good or 'it anyway'}. "
         "Fix the terminal: Linux with fnm, load fnm in ~/.bashrc and open a new terminal (restart Claude Code); "
         "see the `node` entry in docs/DEPENDENCIES.md.")


def python_env() -> None:
    step("Python environment")
    if not VENV_PYTHON.exists():
        # uv makes the venv (no python3-venv package needed on Debian/Ubuntu); --seed adds pip for make targets
        if run(["uv", "venv", "--seed", "--python", "3.12", ".venv"]).returncode != 0:
            fail("could not create .venv with uv")
        ok("created .venv")
    else:
        ok(".venv already exists")
    if run(["uv", "sync", "--locked", "--cache-dir", str(ROOT / ".uv-cache")]).returncode != 0:
        fail("uv sync --locked failed (is uv.lock out of date? run `uv lock --check`)")
    ok("agency packages installed from uv.lock")


def node_packages() -> None:
    step("Node packages")
    if (ROOT / "package-lock.json").exists():
        result = run(["npm", "ci", "--no-audit", "--no-fund", "--prefix", "."])
        (ok if result.returncode == 0 else warn)("npm ci in .")


def skills_and_configs() -> None:
    step("Skills and configs")
    if run([str(VENV_PYTHON), "scripts/sync-skills.py", "--sync"]).returncode != 0:
        warn("skill registrations need review (scripts/sync-skills.py --check)")
    else:
        ok("repo skills registered for Codex and Claude")
    for config in (".mcp.json", *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "mcp" / "agents").glob("*.json"))):
        try:
            json.loads((ROOT / config).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            fail(f"{config} is not valid JSON: {exc}")
    ok("MCP configs are valid JSON")
    if run([sys.executable, "scripts/deps.py", "check", "--pins-only"]).returncode != 0:
        fail("dependency pins disagree between files (see above)")


def playwright_browsers(skip: bool) -> None:
    if skip:
        warn("skipped Playwright browser installs")
        return
    step("Playwright browsers (one per playwright version)")
    node_ok = run(["npx", "--no-install", "playwright", "install", "chromium"]).returncode == 0
    (ok if node_ok else warn)("Chromium for the Node playwright (html_to_pptx.js)")
    py_ok = run([str(VENV_PYTHON), "-m", "playwright", "install", "chromium"]).returncode == 0
    (ok if py_ok else warn)("Chromium for the Python playwright (research scraper)")


def vault_setting(assume_yes: bool) -> None:
    step("Vault (where notes, drafts and session logs go)")
    if env_has("OBSIDIAN_VAULT_PATH", read_env()):
        ok("vault setting found (python scripts/doctor.py shows which mode)")
        return
    if not interactive(assume_yes):
        warn("no vault configured: notes stay in workspace/vault. To use an Obsidian vault, add "
             "OBSIDIAN_VAULT_PATH=<folder> to .env")
        return
    answer = input("     Path to your Obsidian vault (Enter = no vault; notes stay in workspace/vault): ").strip().strip('"')
    if answer and not Path(answer).expanduser().is_dir():
        warn(f"{answer} is not a folder; keeping notes in workspace/vault for now (fix OBSIDIAN_VAULT_PATH in .env)")
        answer = ""
    with (ROOT / ".env").open("a", encoding="utf-8") as fh:
        fh.write(f"\n# Vault: an Obsidian folder, or empty for no vault (notes stay in workspace/vault)\nOBSIDIAN_VAULT_PATH={answer}\n")
    ok(f"vault set to {answer}" if answer else "no vault: notes stay in workspace/vault")


def machine_roles(roles: str | None, assume_yes: bool) -> None:
    step("Machine roles (which optional tools this machine needs)")
    env_text = read_env()
    has_roles = env_has("AUTOMATA_ROLES", env_text)
    if roles is None and not has_roles and interactive(assume_yes):
        print("     research = Chrome, browser-act, Android tools    video = ffmpeg, raea    slides = LibreOffice, Poppler,")
        print("     ImageMagick, Cairo    images = GIMP, ImageMagick    3d = Blender, raea")
        roles = input("     Roles for this machine (comma list, 'all', or Enter for none): ").strip()
    if roles is not None:
        roles = "" if roles.lower() == "none" else roles.replace(" ", "")
        lines = [line for line in env_text.splitlines() if not line.strip().startswith("AUTOMATA_ROLES=")]
        (ROOT / ".env").write_text("\n".join([*lines, f"AUTOMATA_ROLES={roles}"]) + "\n", encoding="utf-8")
        os.environ["AUTOMATA_ROLES"] = roles
        ok(f"roles: {roles or 'none'} (saved to .env; change with --roles)")
    elif not has_roles:
        warn("no machine roles set: optional tools are not installed (rerun with --roles research,video,... or 'all')")
    if run([sys.executable, "scripts/deps.py", "install-roles"]).returncode:
        warn("some tools for this machine's roles could not be installed (see above)")


def api_keys() -> None:
    step("API keys")
    dotenv = read_env()
    for key in API_KEYS:
        found = os.environ.get(key) or any(line.strip().startswith(f"{key}=") and line.split("=", 1)[1].strip()
                                           for line in dotenv.splitlines())
        (ok if found else warn)(f"{key} {'is set' if found else 'is not set (add it to .env; see env.example)'}")
    if not API_KEYS:
        ok("no keys are required; optional ones (Facebook, Meta Ad Library, image/video services) are in env.example")


def schedule_jobs(choice: bool | str | None, assume_yes: bool) -> None:
    """--schedules / --no-schedules / --auto-schedules; with none of them, ask (or "auto" when no one can answer)."""
    step("Scheduled jobs (vault index 02:30, housekeeper 03:00, vault watchdog at login if a vault is set)")
    wanted = choice
    if wanted is None:
        wanted = ask_yes("Register them with this machine's scheduler now?", False) if interactive(assume_yes) else "auto"
    if not wanted:
        warn("nightly jobs not registered (python scripts/schedule.py install vault-index / housekeeper)")
        return
    jobs = nightly_jobs()
    if wanted == "auto":
        jobs = jobs_this_checkout_may_take(jobs)
    for job in jobs:
        done = run([str(VENV_PYTHON), "scripts/schedule.py", "install", job]).returncode == 0
        (ok if done else warn)(f"{job} {'scheduled' if done else 'not scheduled (see message above)'}")


def nightly_jobs() -> list[str]:
    sys.path.insert(0, str(ROOT / "scripts"))
    from doctor import vault_configured  # same check the doctor uses
    if vault_configured():
        return ["vault-index", "housekeeper", "vault-watchdog"]
    warn("no vault configured (OBSIDIAN_VAULT_PATH), so the vault watchdog is not installed")
    return ["vault-index", "housekeeper"]


def jobs_this_checkout_may_take(jobs: list[str]) -> list[str]:
    """Leave out jobs registered for another checkout of the repo (agency_common.scheduled_jobs decides)."""
    probe = ("import sys, json; sys.path.insert(0, 'packages/agency-common/src');"
             "from agency_common.scheduled_jobs import should_install_here;"
             "print(json.dumps({j: should_install_here(j) for j in sys.argv[1:]}))")
    out = run([str(VENV_PYTHON), "-c", probe, *jobs], capture_output=True, text=True)
    decisions = json.loads(out.stdout) if out.returncode == 0 else {}
    kept = []
    for job in jobs:
        install, why = decisions.get(job, (False, "could not check the current registration"))
        if install:
            kept.append(job)
        else:
            warn(f"{job}: left as is ({why})")
    return kept


def leftovers() -> None:
    step("Leftovers from removed components")
    notes = clean_legacy()
    for note in notes:
        warn(note)
    if not notes:
        ok("nothing to clean")


def post_pull_hooks() -> None:
    step("Keeping this machine up to date after each git pull")
    sys.path.insert(0, str(ROOT / "scripts"))
    import setup_state

    setup_state.record()
    for note in setup_state.install_hooks():
        warn(note)
    ok("setup stamp recorded; post-pull hooks installed (a pull that changes the setup re-runs this bootstrap)")


def codex_hook_approval(assume_yes: bool) -> None:
    step("Codex hook approval (Codex silently skips hooks whose approval is out of date)")
    if run([sys.executable, "scripts/codex_hooks.py", "--check"]).returncode == 0:
        ok("Codex runs this repo's hooks")
    elif interactive(assume_yes):
        run([sys.executable, "scripts/codex_hooks.py", "--trust"])
    else:
        warn("approve them yourself: python scripts/codex_hooks.py --trust (or /hooks in Codex)")


def doctor() -> int:
    step("Checking everything, one step at a time (scripts/doctor.py)")
    result = run([sys.executable, "scripts/doctor.py"]).returncode
    activate = r".\.venv\Scripts\Activate.ps1" if WINDOWS else "source .venv/bin/activate"
    print(f"\nBootstrap {'complete' if result == 0 else 'finished with failures (see the summary above)'}. "
          f"Activate the environment with:  {activate}")
    return result


def main(argv: list[str] | None = None) -> int:
    """The setup steps in order. A step that cannot go on stops the run with FAIL; others warn and continue."""
    args = parse_args(argv)
    check_tools(args.yes)
    python_env()
    node_packages()
    skills_and_configs()
    playwright_browsers(args.skip_browsers)
    vault_setting(args.yes)
    machine_roles(args.roles, args.yes)
    api_keys()
    schedule_jobs(args.schedules, args.yes)
    leftovers()
    post_pull_hooks()
    codex_hook_approval(args.yes)
    return doctor()

if __name__ == "__main__":
    sys.exit(main())
