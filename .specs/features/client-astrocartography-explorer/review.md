verified_sha: 1931df3b47e6ff00223a50eb33d74f8031acf477

**Verdict:** PASS — implementation matches the user request, all four quoted replies in `## Answers`, all 15 acceptance criteria, and all four `## Must never` invariants.

No design captures were provided with this feature (`plan.md`: "None - no visual capture was provided with the request"), so no capture inventory tables apply. Live UI verification was performed in the browser against a throwaway copy of `data/atendimentos.sqlite` (via `PORTAL_DATA_DIR` in a scratch directory outside the repo, without modifying app data) at both desktop (`1440x900`) and mobile (`390x844`) viewports:
- Desktop (`1440x900`): `#explorar-mapa` renders full-bleed (`1440px` matching `#mapa-interativo`), `#client-goal-select` lists `Mapa limpo (escolha um objetivo)` then `Todas as linhas` (`__all__`) then `GOALS`, selecting `__all__` draws all planetary lines on canvas while keeping `#studio-goal-profiles` hidden and switching back to `""` clears them, horizon buttons (`Viagem`, `Temporada`, `Moradia` active by default) update `#studio-horizon-tip` and re-query `/inspecionar?horizon=...` updating `.client-horizon-callout`, saving a named free point (`Praia Teste`) persists across reload, `Ver no mapa` restores horizon and inspector badge, and `Remover` deletes the card, restores the empty state, and re-enables `+ Salvar local`.
- Mobile (`390x844`): `#explorar-mapa` (`left=0`, `right=375`, `width=375` matching `body` width) and `#locais-salvos` render with zero horizontal overflow, clean stacking, and all controls (goal select, horizon chips, city search, map, inspector save input/button, saved section) readable and clickable.

## Findings

None.

## Notes

- Commit `9473b34` bundled prior uncommitted working-tree edits outside this feature's scope (relocated transit date presets/ephemeris track in `portal/app.py`, guide-drawer reorganization in `portal/templates/astrocartography_client.html`, and CSS token cleanup in `portal/static/astro_client.css`).
- Changing `#client-goal-select` while a location is already open re-renders from the cached `state.lastInspect.payload` without re-fetching `/inspecionar`; if a line's energy profile varies by `goal_id`, its `horizon_guidance` updates only on the next inspect or horizon switch.
- Free-point proximity deduplication (`ABS(longitude - ?) <= 0.005`) does not wrap across the `±180°` antimeridian.
- At desktop zoom 6 with `Todas as linhas` active, adjacent floating Leaflet line labels (e.g., `Nodo Norte` / `Nodo Sul`) can slightly overlap on the map canvas.
- On desktop `1440x900` with a 15px vertical scrollbar, `#explorar-mapa` (`width: 100vw`) extends `-7.5px` past `body` (`1425px`), clipped cleanly by `html, body { overflow-x: clip }` with no horizontal scrollbar.
