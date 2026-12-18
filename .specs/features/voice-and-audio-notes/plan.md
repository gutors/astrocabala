# Voice Dictation and Audio Notes

**Approved**: 2026-12-18 - user: "Confirmo e use um subagente pra implementar"
**Settled mid-build:** none
**Review:** sent at e36e37b
**Fix pass:** done - rejected non-finite duration_seconds (`nan`, `inf`, `-inf`) with 400 in `parse_duration_seconds()` and added regression tests in `tests/test_voice_audio.py`
**Break the plan:** round 1 - critical: 1, high: 4 - fixed S3 backup to archive audios under existing `atendimentos/` prefix with `0644` file mode (matching EC2 IAM role and host `ubuntu` cron), changed server transcoding to normalize all browser uploads to `.mp3` via `ffmpeg`, added draft-visibility checks on client audio routes so hidden/PDF-only audios return `404`, moved per-user transcription rate limit to SQLite `transcription_events` for multi-worker Gunicorn consistency, and updated `access_guard()` to allow `HEAD` on public client routes and return `401` JSON before CSRF on unauthenticated `/api/` calls.

## Problem

Today, astrologers writing interpretations across the portal (Tikun, Elements, planet/aspect comments, Q&A, Astrocartography city/general notes, Relocated Transits timing notes, and Transits notes) must type every observation manually on desktop or mobile, which slows down consultations and makes it harder to capture spontaneous nuance while inspecting a chart. In addition, clients viewing shared Astrocartography, Relocated Transits, and Transits pages can only read text notes and cannot hear spoken guidance recorded directly in the astrologer's voice. Evidence: direct request from the portal owner during product discovery.

When this ships, astrologers can dictate cleanly punctuated Portuguese text (via Gemini) directly into every astrologer textarea in the portal, and can also record, preview, replace, delete, and optionally transcribe voice audio notes attached to Astrocartography, Relocated Transits, and Transits fields so clients can listen to them directly on their shared web pages.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| A client accesses or plays an audio belonging to another appointment, chart, astrologer, or a hidden/PDF-only item | Client playback routes resolve the share token to `(chart_id, allowed_scopes, visible_field_keys)` and verify `audio.chart_id == share.chart_id`, `audio.scope in allowed_scopes`, and `audio.field_key in visible_field_keys`, returning `404` otherwise; astrologer routes enforce `OWNERSHIP_VIEW_ARGS['chart_id']` and `audio.chart_id == chart_id` | S2-9, S3-15, S3-16 |
| Dictation overwrites or erases text the astrologer already wrote in a textarea | The dictation widget appends transcribed text after existing content (separated by a newline when non-empty) and never replaces the whole field value | S1-3 |
| Audio recorded on Chrome/Android fails to play on iPhone/Safari (or vice versa) | Server transcodes all uploaded browser recordings (`.webm`, `.ogg`, `.mp4`, `.wav`) to canonical mono `.mp3` (`audio/mpeg`) via `ffmpeg` (installed in `Dockerfile`), and streaming endpoints allow `GET`/`HEAD` with `Accept-Ranges: bytes` (`conditional=True`) | S2-8, S3-15 |
| Unexpected Gemini API cost from unauthenticated abuse, oversized payloads, or multi-worker bypass | Only logged-in astrologers with valid CSRF token may call transcription endpoints (`access_guard()` checks auth before CSRF on `/api/` so unauthenticated calls get `401` JSON); hard caps of 10 MB upload / 300 s (5 min) duration; shared SQLite `transcription_events` sliding-window rate limit (15 requests / 10 min across all Gunicorn workers) and 45 s HTTP timeout on Gemini calls | S1-1, S1-4, S1-5, S1-6 |
| Saved audios are lost on container rebuild/deploy or missing from backups | Audio binaries are persisted under `<PORTAL_DATA_DIR>/audios/` with `0755` dir / `0644` file permissions (readable by host `ubuntu` cron inside `./data:/app/data`), and `scripts/backup_sqlite_s3.sh` archives `<DATA_DIR>/audios` into `atendimentos/audios_<timestamp>.tar.gz` using the existing `s3:PutObject` IAM permission on `atendimentos/*` | S2-8, S2-13 |

## External behavior

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Gemini REST `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` accepts inline base64 audio (`inline_data.mime_type`, `inline_data.data`) up to 20 MB total request payload, supporting `audio/mp4`, `audio/m4a`, `audio/mpeg`, `audio/mp3`, `audio/webm`, `audio/ogg`, `audio/wav`, authenticating via `x-goog-api-key` header and returning `candidates[0].content.parts[0].text` | doc | Verified 2026-12-18 via Google AI for Developers Gemini API Audio Understanding & Models docs (`https://ai.google.dev/gemini-api/docs/audio` and `https://ai.google.dev/gemini-api/docs/models`); 5 min compressed audio (~2–5 MB, ~3–7 MB base64) stays well below the 20 MB inline limit; Gemini processes audio at ~32 tokens/s (~9,600 tokens for 5 min) |
| Gemini `gemini-2.5-flash-lite` (configurable via `PORTAL_GEMINI_MODEL`) accepts audio input and text output; on HTTP 429/5xx or network timeout, no data is persisted on Google's side and the portal returns a clear non-destructive error to the astrologer | doc | Verified 2026-12-18 via `https://ai.google.dev/gemini-api/docs/models`; REST `generateContent` is stateless and read-only (no external records, emails, or side effects created) |

## Shape

This feature reuses the existing `requests` library (no new Python SDK), the existing `access_guard()` authentication/CSRF/`OWNERSHIP_VIEW_ARGS` middleware in `portal/app.py`, the existing `PORTAL_DATA_DIR` persistent volume, the existing `atendimentos/*` S3 backup IAM scope, and the existing client share token loaders (`_load_client_share` and `_load_transit_share`). All business rules (validation of scope/field_key, size/duration caps, SQLite-backed rate limiting, audio transcoding via ffmpeg, Gemini prompt construction, and tenant/share visibility isolation) live in a new `portal/audio.py` module and `portal/storage.py`, directly reachable by the `unittest` suite in `tests/`.

1. Astrologer clicks "Ditar" or "Gravar áudio" in any editor template (`edit.html`, `astrocartography.html`, `astrocartography_transits.html`/`relocated_transits.js`, `transits.html`) -> `voice_audio.js` (new) records audio via MediaRecorder (capped at 300 s).
2. `POST /api/audio/transcribe` (or `POST /api/mapas/<chart_id>/audios/<audio_id>/transcrever`) -> `portal/app.py` (exists) verifies login (`401` JSON before CSRF), CSRF, and ownership -> `portal/storage.py` (exists) checks and records the SQLite rate limit in `transcription_events` -> `portal/audio.py` (new) validates MIME, size (<= 10 MB), duration (<= 300 s), calls `Gemini REST API` with astrology/Kabbalah glossary prompt -> returns JSON text; `voice_audio.js` appends text to the target textarea.
3. `POST /api/mapas/<chart_id>/audios` -> `portal/app.py` (exists) verifies login, CSRF, and chart ownership -> `portal/audio.py` (new) validates scope/field_key, normalizes uploaded audio to canonical mono `.mp3` via ffmpeg (door 3), writes binary with `0644` mode under PORTAL_DATA_DIR/audios (door 2) -> `portal/storage.py` (exists) upserts row in `audio_notes` (door 1) and removes the replaced file on disk.
4. Client opens client share pages -> `portal/app.py` (exists) loads visible `audio_notes` from `portal/storage.py` (exists) and renders inline audio players -> client streaming endpoint (`GET`/`HEAD`) verifies share token, chart_id, scope, and current draft visibility and serves the file with HTTP Range support.

```mermaid
sequenceDiagram
    participant UI as voice_audio.js (new)
    participant App as portal/app.py (exists)
    participant Audio as portal/audio.py (new)
    participant Store as portal/storage.py (exists)
    participant Gemini as Gemini REST API

    UI->>App: 1-2. POST /api/audio/transcribe (audio + csrf)
    App->>Store: 2. check & record transcription_events rate limit
    App->>Audio: 2. validate size/MIME + transcribe_audio()
    Audio->>Gemini: 2. POST generateContent (inline_data + glossary prompt)
    Gemini-->>Audio: 2. transcript text
    Audio-->>App: 2. clean Portuguese text
    App-->>UI: 2. 200 { text } (appends to textarea)

    UI->>App: 3. POST /api/mapas/<chart_id>/audios (audio + scope + field_key + csrf)
    App->>Audio: 3. validate + transcode to mp3 + write file (0644)
    Audio->>Store: 3. upsert audio_notes (delete old file)
    Store-->>App: 3. audio metadata
    App-->>UI: 3. 200 { id, stream_url, duration_seconds }

    UI->>App: 4. GET/HEAD /cliente/<area>/<token>/audios/<audio_id>
    App->>Store: 4. verify token -> chart_id + scope + visible field_key
    Store-->>App: 4. file_path + mime_type
    App-->>UI: 4. 200/206 audio stream (Accept-Ranges: bytes)
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | None - existing text fields keep their exact schema and semantics; audio notes are additive attachments keyed by `(chart_id, scope, field_key)` |
| stored data | Additive SQLite tables `audio_notes` and `transcription_events` created via `CREATE TABLE IF NOT EXISTS` on startup; nothing existing to backfill or migrate |
| readers | Astrologer editors (`edit.html`, `astrocartography.html`, `astrocartography_transits.html`/`relocated_transits.js`, `transits.html`) show dictation controls (and audio recorder on the 3 web-shared modules); client views (`astrocartography_client.html`, `astrocartography_client_transits.html`/`relocated_transits_client.js`, `transits_client.html`) render audio players when an audio exists for a visible section |
| shared code | `portal/app.py`: raises `MAX_CONTENT_LENGTH` from 1 MB to 12 MB (`portal/app.py:777`), allows `HEAD` on `PUBLIC_GET_PREFIXES` (`portal/app.py:835`), and checks `_current_user()` before CSRF on `/api/` routes (`portal/app.py:852-870`; callers: all Flask routes, verified against `tests/test_auth.py`); `scripts/backup_sqlite_s3.sh` archives `<DATA_DIR>/audios` to `atendimentos/audios_<timestamp>.tar.gz` (callers: EC2 cron); `Dockerfile` installs `ffmpeg` (`tests/test_dockerfile.py` checked) |

```mermaid
erDiagram
    charts ||--o{ audio_notes : "has"
    charts ||--o{ astrocartography_shares : "shared_via"
    charts ||--o{ transit_shares : "shared_via"
    users ||--o{ transcription_events : "rate_limited_by"
```

New: `audio_notes` linked to `charts`, and `transcription_events` linked to `users`. One-way constraints: `(chart_id, scope, field_key)` unique (door 1).

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Recording : click Ditar or Gravar
    Recording --> Processing : click Parar or 300s cap reached
    Recording --> Idle : click Cancelar
    Processing --> Idle : dictation appended or error shown
    Processing --> Saved : audio uploaded and persisted
    Saved --> Recording : click Regravar
    Saved --> Transcribing : click Transcrever
    Transcribing --> Saved : transcript appended or error shown
    Saved --> Idle : click Excluir and confirm
```

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `POST /api/audio/transcribe` | multipart `audio`, `csrf`, optional `duration_seconds`, optional `context_hint` | `{ "text": "..." }` or `{ "error": "..." }` | `200`, `400`, `401`, `403`, `413`, `429`, `502`, `503` | Logged-in astrologer (valid CSRF); unauthenticated gets `401` JSON, authenticated with invalid CSRF gets `403` |
| `POST /api/mapas/<int:chart_id>/audios` | multipart `audio`, `scope`, `field_key`, `duration_seconds`, `csrf` | `{ "id", "scope", "field_key", "duration_seconds", "mime_type", "stream_url", "delete_url", "transcribe_url" }` | `200`, `400`, `401`, `403`, `404`, `413`, `415`, `500` | Chart owner or admin (valid CSRF); unauthenticated gets `401` JSON, non-owner gets `404` |
| `GET, HEAD /api/mapas/<int:chart_id>/audios/<int:audio_id>` | path `chart_id`, `audio_id`, optional `Range` header | binary audio stream (`Accept-Ranges: bytes`) | `200`, `206`, `401`, `404` | Chart owner or admin; unauthenticated gets `401` JSON, non-owner or wrong chart gets `404` |
| `POST /api/mapas/<int:chart_id>/audios/<int:audio_id>/excluir` | form `csrf` | `{ "ok": true }` | `200`, `401`, `403`, `404` | Chart owner or admin (valid CSRF); unauthenticated gets `401` JSON, non-owner gets `404` |
| `POST /api/mapas/<int:chart_id>/audios/<int:audio_id>/transcrever` | form `csrf` | `{ "text": "..." }` or `{ "error": "..." }` | `200`, `401`, `403`, `404`, `429`, `502`, `503` | Chart owner or admin (valid CSRF); unauthenticated gets `401` JSON, non-owner gets `404` |
| `GET, HEAD /cliente/astrocartografia/<token>/audios/<int:audio_id>` | path `token`, `audio_id`, optional `Range` header | binary audio stream (`Accept-Ranges: bytes`) | `200`, `206`, `404` | Anyone with valid Astrocartography share token for that chart where `scope` is `astrocartography` or `astrocartography_transits` AND `field_key` is currently visible in the shared draft; invalid token, mismatched chart/scope, or hidden item gets `404` |
| `GET, HEAD /cliente/transitos/<token>/audios/<int:audio_id>` | path `token`, `audio_id`, optional `Range` header | binary audio stream (`Accept-Ranges: bytes`) | `200`, `206`, `404` | Anyone with valid Transits share token for that chart where `scope == 'transits'` AND `field_key` is `general_message` or a `pinned_client` transit; invalid token, mismatched chart/scope, or PDF-only/unpinned transit gets `404` |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. SQLite `audio_notes` and `transcription_events` tables | `CREATE TABLE IF NOT EXISTS audio_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, chart_id INTEGER NOT NULL REFERENCES charts(id) ON DELETE CASCADE, scope TEXT NOT NULL, field_key TEXT NOT NULL, file_name TEXT NOT NULL, mime_type TEXT NOT NULL, duration_seconds INTEGER NOT NULL DEFAULT 0, size_bytes INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(chart_id, scope, field_key))` and `CREATE TABLE IF NOT EXISTS transcription_events (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, created_at REAL NOT NULL)` | Storing audio BLOBs inside SQLite or in-memory rate limits — BLOBs bloat `atendimentos.sqlite` and slow `.backup`, while in-memory rate limits fail across Gunicorn `--workers 2` |
| 2. Persistent audio directory + S3 archive backup under `atendimentos/` | Files stored at `<PORTAL_DATA_DIR>/audios/<uuid4>.<ext>` (flat directory `0755`, UUID filename `0644`, no user-controlled path segments); `scripts/backup_sqlite_s3.sh` creates `audios_${TIMESTAMP}.tar.gz` and runs `aws s3 cp` to `s3://${BUCKET}/atendimentos/audios_${TIMESTAMP}.tar.gz` after the SQLite backup | `aws s3 sync` to a new `audios/` prefix — rejected because production `portal-ec2-backup-role` only grants `s3:PutObject` on `atendimentos/*` (would fail with `AccessDenied` under `set -euo pipefail`) |
| 3. Server-side `ffmpeg` in `Dockerfile` normalizing all browser uploads to `.mp3` | `apt-get install -y ffmpeg` in `Dockerfile`; server transcodes all uploaded browser audio (`audio/webm`, `audio/ogg`, `audio/mp4`, `audio/wav`) to canonical mono `audio/mpeg` (`.mp3`, 64k) when `ffmpeg` is available | Passing Chrome `audio/mp4` through unchanged — rejected because Chrome `MediaRecorder` emits fragmented MP4 (`fMP4` / Opus-in-MP4) that breaks playback or seeking on iOS Safari `<audio>` |
| 4. Gemini REST configuration via environment variables | `PORTAL_GEMINI_API_KEY` (required for transcription; returns `503` with clear message if unset) and `PORTAL_GEMINI_MODEL` (default `gemini-2.5-flash-lite`) documented in `.env.example` | Adding `google-genai` SDK dependency — rejected because `requests` is already installed and keeps the container image minimal and easy to mock in tests |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Ditado voz → texto com Gemini em todos os campos do astrólogo (P1)

Astrologers can dictate Portuguese observations into any astrologer `<textarea>` across Natal (`edit.html`), Astrocartography (`astrocartography.html`), Relocated Transits (`astrocartography_transits.html`), and Transits (`transits.html`) and get clean, punctuated text appended to the field.

**Acceptance Criteria**

1. WHEN a logged-in astrologer submits a valid audio file (<= 10 MB, <= 300 s, supported audio MIME) with valid CSRF to `POST /api/audio/transcribe` THEN the system SHALL call Gemini `generateContent` with the astrology/Kabbalah glossary and clean-faithful Portuguese prompt and return `200` with `{ "text": "<transcribed text>" }`.
2. WHEN an astrologer clicks "Ditar" beside any astrologer `<textarea>` (in `edit.html`, `astrocartography.html`, `astrocartography_transits.html`, or `transits.html`), speaks, and clicks "Parar" THEN the page SHALL show recording state with a live timer (auto-stopping at 5:00), send the audio to `POST /api/audio/transcribe`, and display a loading indicator while transcribing.
3. WHEN transcription succeeds for a `<textarea>` that already contains text THEN the widget SHALL append the new text at the end (separated by a newline when non-empty) without overwriting existing content and dispatch an `input` event so client-side state (e.g., Relocated Transits `timing_note`) stays synced.
   - empty textarea + `"Sol em Áries."` → `"Sol em Áries."`; `"Observação inicial."` + `"Sol em Áries."` → `"Observação inicial.\nSol em Áries."`
4. IF an unauthenticated or expired-session caller posts to `POST /api/audio/transcribe` THEN the system SHALL return `401` JSON without calling Gemini; IF an authenticated caller omits or sends an invalid CSRF token THEN the system SHALL return `403` without calling Gemini.
   - unauthenticated without CSRF → `401` JSON; authenticated with wrong CSRF → `403`
5. IF an audio upload exceeds 10 MB, reports duration > 300 s, is empty, or has a non-audio MIME type THEN `POST /api/audio/transcribe` SHALL reject it with `400` or `413` without calling Gemini.
   - 0 bytes → `400`; `text/plain` → `400`; duration 301 s → `400`; 11 MB → `413`
6. IF a logged-in astrologer exceeds 15 transcription requests in 10 minutes (tracked in SQLite `transcription_events` across all workers) THEN `POST /api/audio/transcribe` SHALL return `429` without calling Gemini.
   - 15th request in 10 min → `200`; 16th request in 10 min (even from a new app instance reading the same SQLite DB) → `429`
7. IF `PORTAL_GEMINI_API_KEY` is not configured THEN `POST /api/audio/transcribe` SHALL return `503` with a clear Portuguese error message; IF Gemini times out (> 45 s) or returns a non-200 error THEN the system SHALL return `502` and the UI SHALL show the error message without losing any text already in the `<textarea>`.

### S2: Gravação, persistência e gerenciamento de áudio do astrólogo (P1)

Astrologers can record, preview, replace, delete, and optionally transcribe one audio note (up to 5 minutes) per note field on Astrocartography, Relocated Transits, and Transits, persisted on disk with `0644` permissions and covered by S3 backup.

**Acceptance Criteria**

8. WHEN a chart owner uploads a valid audio file (<= 10 MB, <= 300 s) with valid `(scope, field_key)` and CSRF to `POST /api/mapas/<chart_id>/audios` THEN the system SHALL persist the audio under `<PORTAL_DATA_DIR>/audios/` with `0644` permissions (transcoding uploaded browser audio to canonical mono `.mp3` `audio/mpeg` via `ffmpeg` when available), upsert the unique `(chart_id, scope, field_key)` row in `audio_notes`, delete any previously stored file for that slot, and return `200` with audio metadata and URLs.
   - invalid `scope` (e.g., `natal` or `../etc`) → `400`; empty `field_key` → `400`; `audio/webm` or `audio/mp4` upload with `ffmpeg` available → saved as `.mp3` (`audio/mpeg`)
9. WHEN a chart owner requests `GET` or `HEAD /api/mapas/<chart_id>/audios/<audio_id>` THEN the system SHALL stream the audio with `Accept-Ranges: bytes` (supporting `206 Partial Content` on `Range` requests); IF another non-admin astrologer requests it or `audio_id` belongs to another chart THEN the system SHALL return `404`.
10. WHEN a chart owner posts to `POST /api/mapas/<chart_id>/audios/<audio_id>/excluir` with valid CSRF THEN the system SHALL delete the `audio_notes` row and its file on disk and return `200` `{ "ok": true }`; subsequent `GET` returns `404`.
11. WHEN a chart owner posts to `POST /api/mapas/<chart_id>/audios/<audio_id>/transcrever` with valid CSRF THEN the system SHALL transcribe the saved audio via Gemini (subject to the same SQLite per-user rate limit) and return `200` `{ "text": "..." }`; the UI appends the returned text to the field's `<textarea>`.
12. WHEN an astrologer opens `astrocartography.html`, `astrocartography_transits.html`, or `transits.html` THEN each supported note field SHALL display two distinct controls ("Ditar" and "Gravar áudio") without any audio recorder shown on `edit.html` (Natal only has "Ditar"); once an audio is saved for a field, the widget SHALL show an audio player with duration, plus controls to "Regravar", "Transcrever", and "Excluir" (with confirmation before deleting).
13. WHEN `scripts/backup_sqlite_s3.sh` runs and the `audios` directory under the data directory exists THEN the script SHALL archive that `audios` directory into `audios_<timestamp>.tar.gz` and upload it under the bucket's existing `atendimentos/` prefix after backing up `atendimentos.sqlite`; `Dockerfile` SHALL include `ffmpeg`.

### S3: Reprodução de áudios nas páginas do cliente (P1)

Clients opening shared Astrocartography, Relocated Transits, or Transits links can play the astrologer's saved audio notes inline on desktop and mobile, with strict isolation per share token and current draft visibility.

**Acceptance Criteria**

14. WHEN a client opens `/cliente/astrocartografia/<token>`, `/cliente/astrocartografia/<token>/transitos`, or `/cliente/transitos/<token>` and an audio note exists for a visible city note, timing note, transit note, or general note THEN the page SHALL render an inline audio player (showing duration and play/pause/seek controls) beside that note; when no audio exists for a section, no empty player or placeholder SHALL appear.
15. WHEN a client requests `GET` or `HEAD /cliente/astrocartografia/<token>/audios/<audio_id>` or `GET` or `HEAD /cliente/transitos/<token>/audios/<audio_id>` for an audio matching that share's `chart_id`, allowed `scope`, and currently visible `field_key` THEN the system SHALL stream the audio with `Accept-Ranges: bytes` (`200` or `206`).
16. IF a client requests an `audio_id` that belongs to a different `chart_id`, a different `scope`, a hidden/removed/PDF-only item (e.g., an unpinned transit or a city with `include_in_client=False`), or uses an invalid token THEN the system SHALL return `404`.
   - valid token A + audio from chart B → `404`; valid astrocartography token + transits audio from same chart → `404`; valid transits token + audio for a PDF-only (`pinned_client=False`) transit on same chart → `404`; unknown token → `404`
17. WHEN viewed at mobile viewport (`390x844`) and desktop viewport (`1280x800`) THEN both the astrologer voice/audio controls and the client audio players SHALL render without horizontal overflow or clipped controls.

## Out of scope

| Excluded | Why |
| --- | --- |
| Client audio playback or QR/link in Natal PDF (`edit.html` / `report.py`) | User chose audio for clients only on modules that already have client web links (Astrocartography/Relocated Transits and Transits); Natal gets voice-to-text dictation only (Q1) |
| Multiple audio clips per single field | User chose 1 audio per field with preview, re-record, and delete (Q4) |
| Real-time word-by-word streaming dictation (Web Speech API) | User chose Gemini AI transcription for accurate astrology/Kabbalah terminology and punctuation across all browsers |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Gemini model default | `gemini-2.5-flash-lite` configurable via `PORTAL_GEMINI_MODEL` | Ultra-low cost, fast audio understanding, easy to switch via env var without code changes | y |
| Transcoding fallback in local dev without `ffmpeg` | If `ffmpeg` is not installed locally, store uploaded audio as-is in dev (in Docker/production `ffmpeg` is always installed and transcodes all browser uploads to `.mp3`) | Allows local macOS development and tests to run without requiring Homebrew `ffmpeg`, while production Docker image guarantees `.mp3` transcoding | y |
| Audio retention when a curated city or transit is temporarily hidden | Deleting a saved audio is explicit via "Excluir" (or replacing via "Regravar"); client playback routes block hidden/unpinned items with `404`, and rows cascade-delete if the parent `chart` is deleted | Avoids accidental loss of an astrologer's recording if they toggle a city/transit off and back on, without leaking hidden recordings to the client | y |

**Open questions:** none - all resolved or logged above.

## Answers

- Q0 (AI provider): "Vamos de gemini" - criteria 1, 7
- Q1 (Where clients listen to saved audios): "Áudio para o cliente só nas telas que já têm link web (Astrocartografia/Mapa Realocado e Trânsitos); no Mapa Natal só ditado voz→texto" - criteria 2, 12, 14 / Out of scope
- Q2 (Dictation vs saved audio flow): "(Recommended) Dois controles distintos: \"Ditar\" (vira texto e descarta áudio) e \"Gravar áudio\" (salva para o cliente ouvir, com botão opcional para transcrever também)" - criteria 2, 11, 12
- Q3 (Transcription style): "(Recommended) Fiel e limpa: corrige pontuação, termos de astrologia/cabala (Tikun, Sefirot, etc.) e remove vícios de fala (\"ééé\", \"né\"), mantendo seu jeito de falar" - criteria 1
- Q4 (Duration limit and count per field): "(Recommended) Até 5 minutos por gravação e 1 áudio por campo (com opção de ouvir, regravar ou apagar)" - criteria 2, 5, 8, 12 / Out of scope
- Q5 (What must never happen): "(Recommended) Cliente nunca acessa/ouve áudio de outro atendimento ou astrólogo, (Recommended) Ditado nunca apaga texto já escrito no campo (sempre acrescenta ao final), (Recommended) Áudio gravado no Chrome/Android sempre toca no iPhone/Safari e vice-versa, (Recommended) Proteção contra custo inesperado no Gemini (só astrólogo logado, limite de tamanho/duração e rate limit), (Recommended) Áudios salvos entram na estratégia de persistência/backup para não se perderem em deploy" - criteria 3, 4, 5, 6, 8, 9, 10, 13, 15, 16
- Q6 (Confirm assumptions and approve plan): "Confirmo e use um subagente pra implementar" - Assumptions

## Differences from the source

None - no binding visual capture was provided.

## Sources

- User request and answers in this conversation - binding - defines scope (Gemini dictation on all astrologer textareas + 1 audio up to 5 min per field on Astrocartography, Relocated Transits, and Transits for client playback) and all 5 Must never guarantees
- Google Gemini API Audio Understanding docs (`https://ai.google.dev/gemini-api/docs/audio`) and Models docs (`https://ai.google.dev/gemini-api/docs/models`) - external reference - verified 2026-12-18
