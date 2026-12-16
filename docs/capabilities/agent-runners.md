---
id: agent-runners
name: Agent runners (pipeline and autonomous mode)
kind: cli
cost: mixed
covers: ["cli:agency-autonomous", "script:scripts/run-agent.py"]
audited: 2026-12-13
sources_read: ["agency-autonomous --help", "run-agent.py docstring and help", "harness_runner.py"]
inventory: cli:agency-autonomous+scripts/run-agent.py
entry: python scripts/run-agent.py ACTION --brand SLUG
summary: Run the research, storyboard and content agents - one at a time, as the full pipeline, a weekly calendar, a dry run or status - or as an autonomous LLM loop that calls vault search, workflow discovery and capability search as tools.
---

# Agent runners

agency-autonomous calls an LLM API (cost depends on the client and model).

## Parts

- run-agent.py actions research, storyboard, content, pipeline, week, dry-run, status, with `--brand`, `--type`, `--topic`, `--platforms`, `--scraper` playwright, browser-act or cdp, `--chrome-port`, `--social-backend`, `--social-login-mode` and `--instagram-login-mode` auto or manual, `--browser-act-mode` stealth or session, `--browser-act-session-name`, `--browser-act-browser`, `--parallel`, `--max-workers`, `--workspace`, `--brands-dir`, `--commit-vault`, `--commit-reason`.
- agency-autonomous: `--agent` research, storyboard or content; `--task`, `--client-path`, `--model`, `--max-iterations`, `--commit-vault`, `--commit-reason`; tools search_second_brain, discover_workflows, read_workflow, search_capabilities.

## Combines with

- make research, storyboard, content, pipeline, week, dry-run.

## Proven

- Pipeline runs for brand clients.

## Cannot or untested

- Autonomous mode has no hooks; capability search is its only parts map.

## Log

- 2026-12-13: Card written.
