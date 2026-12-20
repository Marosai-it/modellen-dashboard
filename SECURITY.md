# Security Policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately (GitHub Security Advisory or an issue marked security) — do NOT open a public issue with credentials or tokens.

## Credential handling in this project

- This tool is **read-only** towards the Mistral API (GET only) and never logs, stores, or prints API keys or OIDC tokens.
- API keys are read from the environment (`MISTRAL_API_KEY` / `MISTRAL_BUDGET_KEY`) or via the Vibe OIDC credential provider. `.env` is gitignored and never committed.
- All runtime state (snapshots, history, read-state) lives in `~/.local/state/modellen-dashboard/` — outside the repository.
- **Never commit** `.env`, `~/.local/state/**`, `~/.vibe/**`, or anything containing keys/tokens. CI runs a secret scan on every push (`.github/workflows/ci.yml` → `scripts/check_secrets.py`).
- **This repository is public**: also never commit personal names, absolute `/home/<user>/` paths, internal IPs/hostnames, or personal notes (`docs/sessions/` is gitignored and stays local).

If you believe a secret was committed, rotate it immediately at Mistral (console.mistral.ai) and then tell us so we can purge the history.
