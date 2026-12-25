# Security Policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately to the maintainer or via GitHub Security Advisory where available — do NOT open a public issue with credentials or tokens.

## Credential handling in this project

- This tool is **read-only** towards the Mistral API (GET only) and never logs, stores, or prints API keys or OIDC tokens.
- API keys for model routes are read from the environment (`MISTRAL_API_KEY` / `MISTRAL_BUDGET_KEY`) or via the Vibe OIDC credential provider. `.env` is gitignored, never committed, and never read by agents.
- The launcher may load a user-managed local env source outside the repository; agents never read that source.
- Budget data uses only the separate budget credential or OIDC, never the general API-key fallback.
- All runtime state (snapshots, history, read-state, settings, latency imports) lives in `~/.local/state/modellen-dashboard/` — outside the repository.
- The budget design and latency implementation use sanitized local state only. Real amounts, account data, and unsanitized measurements stay out of git, CI, fixtures, logs, and screenshots; only sanitized latency imports may be aggregated and presented by the local UI/CLI.
- **Never commit** `.env`, `~/.local/state/**`, `~/.vibe/**`, or anything containing keys/tokens. CI runs a secret scan on every push (`.github/workflows/ci.yml` → `scripts/check_secrets.py`).
- **This repository is public** (private from 2026-12-20 until 2026-12-24, public again since 2026-12-25): never commit personal names, absolute `/home/<user>/` paths, internal IPs/hostnames, or personal notes (`docs/sessions/` is gitignored and stays local). These restrictions apply regardless of repository visibility.

If you believe a secret was committed, rotate it immediately at Mistral (console.mistral.ai) and then tell us so we can purge the history.
