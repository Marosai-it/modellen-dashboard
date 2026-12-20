# NEXT_SESSION — modellen-dashboard (working memory)

Last updated: 2026-12-20

## Actieve work orders

- [x] **WO-1.1–1.4 Collector** — ✅ 2026-12-20: draait exit 0, 68 modellen (catalog/api/oidc), schrijft `latest.json` + `history.json`; 17 tests groen; geen secrets in output.
- [x] **WO-2.1–2.4 UI (slice)** — ✅ code + `--dump` geverifieerd headless; ⚠️ visuele GTK-test nog op desktop doen.
  - DoD: `bin/modellen-dashboard --dump` print tabel vanuit latest.json ✅; pytest groen ✅; import zonder display ✅.
- [~] **WO-3.1–3.3 Periodiek** — unit-files + .desktop klaar in `systemd/`; ⬜ enablen op de desktop (`systemctl --user enable --now ...`).

## Slotblok (einde sessie)

- Datum: 2026-12-20
- Waar gebleven: fase 1+2 code done en werkend (collector live gedraaid, `zai-glm-5-4` als nieuwe alias gedetecteerd); fase 3 alleen bestanden, nog niet geïnstalleerd.
- Volgende: op de desktop UI visueel checken, timers enablen, prijs-refresh testen.
- Blokkades: geen (GUI niet testbaar in headless sessie — zie sessielog).
