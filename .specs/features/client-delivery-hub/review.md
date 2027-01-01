verified_sha: 8d1cdf05aa5d849ab8a56ff870c9d2ac6e3cdbce
fix_pass_sha: 923adc478f38d48f06bdaf3ca790b305f507f988

# Review — Central de Entrega do Cliente (`client-delivery-hub`)

**Verdict:** Needs fixes (1 behavioral bug confirmed by probe + 2 small UI departures from the Opção 1 prototype).

> Verification environment: ran the Flask app locally against a throwaway SQLite database in the scratch directory (`test_data/atendimentos.sqlite`) with a stubbed `DummyEmailProvider` (leaving repository data untouched), inspected rendered screens in Chromium at `390×844` (mobile) and `1280×800` (desktop), and ran `tests/test_delivery_hub.py` (14/14 passed).

## Findings

### 1. WhatsApp 1-click redirect is dead code because `window.open(..., 'noopener')` returns `null` (AC 9)
- **Where:** `portal/static/delivery_modal.js:188`, `226`, `242-244`, `250`, `276`
- **Problem:** `sendDelivery` opens the tab synchronously with `waWindow = window.open('', '_blank', 'noopener')`. Per the HTML Living Standard, passing `noopener` in `windowFeatures` forces `window.open()` to return `null`. As a result, `waWindow` is always `null`: `waWindow.location.href = data.whatsapp_url` never runs (so the tab stays blank `about:blank` instead of redirecting to `wa.me`), and `waWindow.close()` on validation/network error never closes the orphaned blank tab.
- **Probe:** Opened `/mapas/1` at `390×844`, opened the delivery modal, and clicked `Só WhatsApp (1 clique)` with `client_whatsapp=(11) 98765-4321` and all 4 items checked.
  - **Returned:** `POST /api/mapas/1/entrega/enviar` returned `200` with `whatsapp_url=https://wa.me/5511987654321?text=...`; the feedback box displayed the fallback `<a class="delivery-wa-fallback" href="https://wa.me/5511987654321?text=...">Abrir conversa no WhatsApp</a>` and history updated to `WhatsApp · Enviado`, but `page.waitForEvent('popup')` never received a redirected WhatsApp window (`waWindow` was `null`).
- **Expected fix:** Open with `window.open('', '_blank')` (without `'noopener'`), null out `waWindow.opener = null` before redirecting, and keep the `<a href>` fallback button for popup blockers.

### 2. Prototype vs. Running Screens (`prototypes/entrega-cliente/index.html` Opção 1)

| Surface / Element | Status | What the running screen shows |
| --- | --- | --- |
| Desktop header golden CTA (`Enviar ao cliente` + paper-plane icon) on `/mapas/1`, `/mapas/1/astrocartografia`, `/mapas/1/transitos` (`1280×800`) | `same` | Visible in green header (`x=1014.34, y=16.30, 160.66×34.19px`) on all 3 screens, zero horizontal overflow (`1265px`). |
| Mobile header (`390×844`): golden CTA hidden + gold dot on `☰` trigger | `same` | `.header-delivery-btn` hidden; `8×8px` `.mobile-menu-delivery-dot` visible on `#mobile-menu-trigger` across all 3 screens. |
| Mobile drawer (`#mobile-drawer`) top CTA `Enviar ao cliente (E-mail / WhatsApp) ↗` under `Atendimento atual · <Name>` | `same` | Golden full-width CTA at top of drawer opens modal and closes drawer cleanly. |
| Mobile drawer second item `Ver Central de Entrega (👁)` | `differs` | Absent from `#mobile-drawer` in `portal/templates/base.html` (only available inside the modal as `Ver como cliente` after the first send). |
| Modal header, 2-col contact inputs (1-col at `390×844`), URL box, personal note textarea, 3 channel buttons | `same` | Renders cleanly at `390×844` with zero horizontal overflow (`390px`, controls `333px`). |
| Modal mobile action stack (`<= 560px`) | `differs` | `delivery_modal.css` stacks `Só E-mail` and `Só WhatsApp (1 clique)` into 1 column (`grid-template-columns: 1fr`), whereas the prototype keeps them side-by-side in 2 columns below `Enviar por E-mail + Abrir WhatsApp`. |
| Modal checkboxes: 4 items vs. 3 in prototype (`Astrocartografia Interativa` and `PDF · Astrocartografia Autoral` split) | `same` *(spec-approved)* | Matches AC 1, 4, 10, 12. |
| Modal additions: `Copiar link` button + `Histórico recente de envios` | `same` *(spec-approved)* | Matches AC 13 and UX usability. |
| Client Delivery Hub (`/cliente/entrega/<token>`) at `390×844` and `1280×800` | `same` | Green header with gold border, brand kicker, `Olá, Maria`, note card with gold left border, 3 material cards with stacked buttons on mobile and horizontal rows on desktop, zero horizontal overflow (`375px` mobile / `1265px` desktop), plus spec-approved white-label `.client-footer` (AC 2). |

## Notes

- Unauthenticated `GET /api/mapas/<chart_id>/entrega` returns `401` JSON (matching existing `/api/*` `access_guard` behavior) instead of `302` redirect to `/login` written in the Surface table.
- `api_delivery_hub_send` calls `store.update_appointment_contact` unconditionally with both fields, so a direct API POST with `channel='whatsapp'` that omits `client_email` clears an existing saved email (the modal always posts both prefilled fields).
- In `portal/static/delivery_modal.js`, a `502` response on `channel='email'` provider failure does not call `loadState()`, so the newly created `hub_url` and `Falhou` history row do not render until the modal is reopened.
- In `_ensure_delivery_resources`, when `include_astro_pdf=True` and `include_astro_map=False` on an appointment that already has an astro share, the auto-generated Astrocartografia PDF still embeds `client_share_url` even though `/cliente/astrocartografia/<token>` returns `404` while `include_astro_map=False`.
- On `/` (`index.html`) at `390×844`, the 2-column optional contact row wraps `(opcional)` onto a second line under `E-mail do cliente` and slightly clips the `cliente@email.com` placeholder (`cliente@email.cor`), with no horizontal overflow.
- All 6 `Must never` invariants (white-label isolation, unchecked flag `404` enforcement across all `/cliente/*` routes, ownership + CSRF via `access_guard`, token stability across updates and `conferir-fuso`, `chart.uncertainty` block, and `subscriber_mode='external'` without marketing sync) and AC 15 (`astrocabala-hq` commit `c93f4a3`) passed inspection.
