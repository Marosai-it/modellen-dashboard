# Publiceren op GitHub — historische analyse en beslissing (2026-12-20)

> Actuele visibility: de repo is sinds 2026-12-25 weer **publiek** (private van 2026-12-20 t/m 2026-12-24). De audit en publicatieanalyse hieronder zijn historisch; de strikte secret- en sharing-regels blijven bindend. De beslissing, checklist en push-workflow onderaan blijven leidend voor pushes naar `origin`.

Vraag van de mens: modellen-dashboard in een publieke GitHub-repo — handig? Wat moet er veranderen? Wat publiceren we? Waarom wel/niet?

## Audit van de huidige repo (read-only, 2026-12-20)

| Check | Resultaat |
|---|---|
| Secrets in git-history (`git log -p`, patronen key/token/password/bearer) | ✅ geen echte secrets; alleen env-var-namen in comments/docs |
| `.env` ooit gecommit | ✅ nee — alleen `.env.example` |
| State (snapshots/history/read.json) in repo | ✅ nee — state zit in `~/.local/state/`, buiten de repo |
| Absolute paden | ⚠️ 1×: `modellen-dashboard.desktop` → `Exec=/home/<user>/...` |
| Private-API dependency | ⚠️ collector importeert `~/.local/lib/mistral_route.py` (Vibe-interne credential-API, "controleer na elke Vibe-upgrade") |
| Remote | geen (lokaal alleen) |

## Waarom WEL publiceren

- **Nuttig voor anderen**: iedereen met een Mistral API-key wil weten welke model-ID's écht geserveerd worden (incl. kortlevende aliases), los van de curated catalogus. Dat bleek vanmorgen zelf (mistral-large-latest vs large-4-0).
- **Read-only naar Mistral** + credentials blijven lokaal (env / Vibe-OIDC) — het ontwerp is van zichzelf al "publiceerbaar".
- **Portfolio/showcase** van GTK4 + credential-veilige tooling.
- Community: issues/PRs als er nieuwe modellen/aliases verschijnen; CI kan de tests draaien.

## Waarom NIET (of pas later)

- **Onderhoud/support**: publiek = issues, vragen, "werkt niet"-meldingen. Oplossing: publiceer "as-is" met een duidelijke disclaimer, of publiceer met CONTRIBUTING + issue templates en accepteer trage support.
- **Private Vibe-API**: de OIDC-route leunt op `vibe.core.platform_auth` internals. Publiek maken mag, maar de code moet degraderen zonder die dependency (anders is het een broken tool voor niet-Vibe-gebruikers).
- **Prijs-scraping** (`prices.refresh` fetcht docs.mistral.ai): check ToS/robots van Mistral — scraping in een publiek repo is een grijs gebied. Oplossing: refresh opt-in (default uit) of alleen de seed publiceren.
- **Scrutiny op credential-handling**: alles wat keys aanraakt wordt door lezers herbekeken. Ons voordeel: we loggen NOOIT keys en state staat buiten de repo — dat moet zo blijven en in de README/SECURITY.md expliciet.
- **Persoonlijke docs**: `docs/sessions/` blijft lokaal en gitignored; BACKLOG bevat alleen generieke, gesanitiseerde items. Persoonlijke notities en private implementatiedetails horen niet in de publieke repo.

## Wat we publiceren (en wat NOOIT)

**Wel**: `src/`, `bin/`, `tests/`, `docs/` (standards/architecture), `data/prices.json` (seed), `install.sh`, `.desktop`-sjabloon (geparameteriseerd), `systemd/` units, `README.md`, plus nieuw: `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, CI workflow (pytest), issue templates.

**Nooit**: `.env`, `~/.local/state/**` (snapshots/history/read), API-keys, Vibe-OIDC tokens, `~/.vibe/**`, logs met key-materiaal. (Nu al zo ingericht; CI met `scripts/check_secrets.py` als guard.)

## Wat moet veranderen vóór publiceren (checklist)

1. **Secrets-guard in CI**: workflow met `scripts/check_secrets.py` + test dat `.gitignore` `.env` dekt; pre-commit hook optioneel.
2. **Parameteriseer paden**: `.desktop` genereert `install.sh` vanuit `$HOME` (nu hardcoded `/home/<user>`); systemd units gebruiken al `%h` ✅; `install.sh` al `$0`-relatief ✅.
3. **Decouple de OIDC-route**: `sources.py` importeert `mistral_route` optioneel; zonder Vibe: route uitgeschakeld met duidelijke melding (`routes_ok[oidc]=false`), API-key route werkt standalone (stdlib only). Eventueel: `mistral_route.py` als optioneel contrib-bestand documenteren ipv private import.
4. **Prijs-refresh opt-in**: default uit; documenteren dat scrapen van docs.mistral.ai onder hun ToS kan vallen.
5. **Docs opruimen**: sessielogs inkorten/persoonlijke details eruit; README in het Engels (evt. NL eronder); EVENTS_REVIEW_BRIEF.md mag mee (is generiek).
6. **Licentie + files**: MIT of Apache-2.0; `SECURITY.md` ("rapporteer leaks via …; commit nooit keys"); `CONTRIBUTING.md` (werk volgens docs/NORMS.md, tests groen); issue templates.
7. **Schone history**: overweeg een verse `git init` + één "initial commit" (huidige history is WIP-volledig maar clean qua secrets — beide kan).
8. **GitHub-zaken**: repo aanmaken (public), `git remote add origin …`, push, description/topics ("mistral", "models", "gtk4", "dashboard"), eventueel Discussions uit.
9. **README public**: quickstart zonder Vibe (API-key only), met Vibe (OIDC), state-locatie, privacy-paragraaf ("alles lokaal; geen telemetry; keys nooit gelogd").

## Aanbeveling

**Ja, publiceren is verstandig** — de tool is read-only, credential-veilig by design en lost een echt probleem op. Wel eerst de checklist af (vooral 1–4). Publiceer als "as-is" met MIT + SECURITY.md; support op best-effort.

## Beslissing

✅ **GO** (mens, 2026-12-20) — WO-5.1 uitgevoerd:

- [x] 1. Secrets-guard in CI (`.github/workflows/ci.yml` + `scripts/check_secrets.py`, tests ervoor)
- [x] 2. Paden geparameteriseerd (`.desktop.in` + `install.sh` met $HOME; systemd al %h)
- [x] 3. OIDC-route optioneel: `sources.py` — API-route standalone (stdlib + env key), OIDC degradeert met melding zonder Vibe
- [x] 4. Prijs-refresh opt-in (`--refresh-prices`), ToS-note in README
- [x] 5. README EN quickstart + privacy-paragraaf; docs NL gehouden
- [x] 6. LICENSE (MIT) + SECURITY.md + CONTRIBUTING.md + issue template
- [x] 7. Schone history: orphan branch `publish` met 1 commit
- [x] 8. Repo aanmaken (public) + push — aanvankelijk via de publish-branch; later besloten: gewoon `git push origin main` zonder force-push.

## Push-workflow (besloten 2026-12-20)

- **Lokaal**: commit per change op `main` (mag vaker — staat alleen lokaal).
- **Publiceren**: één keer per work order / sessie: `git push origin main` (fast-forward, géén force-push).
- De `publish`-branch (squash) is niet meer nodig; na elke goedgekeurde push wordt geverifieerd dat remote main gelijk is aan lokale HEAD. De actuele hash staat in het lokale sessielog.
- CI draait per push (pytest + secret-scan, ~20 s) — goedkoop, dus prima.
