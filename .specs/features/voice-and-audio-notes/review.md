verified_sha: e36e37b6774440d52dee9dbad62691f0f798cedb
fix_pass_sha: fc0ce5d3af3b35ca404b555408ba8507bfc34295

# Review: Voice Dictation and Audio Notes

**Verdict:** REQUEST_CHANGES (1 confirmed backend validation bug; live browser verification for Criterion 17 was blocked by missing Chrome DevTools remote debugging)

**Scope verified:** Commits `d9120b9`, `61528d5`, `e36e37b` after `f344a38a76b52dd5630d78af3ff938ba61f1c7c9`, plus uncommitted working-tree changes checked for interaction with audio/voice features. No design captures exist in `.specs/features/voice-and-audio-notes/captures/` (`## Differences from the source` states none were provided). All probes ran against a throwaway SQLite DB and temp data directory in the scratch directory outside the repository.

## Findings

1. **Non-finite `duration_seconds` (`nan` / `inf`) crashes transcription and upload endpoints with `500` instead of `400`** (`portal/audio.py:94-116`, `portal/app.py:3408`, `portal/app.py:3490`)
   - **Rule / Criterion:** Criterion 5 (`POST /api/audio/transcribe` rejects invalid duration with `400`) and Surface contract (`POST /api/audio/transcribe`, `POST /api/mapas/<chart_id>/audios` return `400` JSON on invalid input).
   - **Cause:** `parse_duration_seconds()` converts `raw_duration` via `float(...)` and checks `value < 0`, but does not check `math.isfinite(value)` before `int(round(value))`.
   - **Probe** (`/Users/gutors/.gemini/antigravity/brain/c843fe36-2919-49b7-9f9c-8262e622b4cd/scratch/probe_edge_cases.py`, throwaway SQLite DB + Flask test client):
     - Input: authenticated `POST /api/audio/transcribe` with valid CSRF, `audio/webm` payload, and `duration_seconds='nan'` -> returned `500 Internal Server Error` HTML (`ValueError: cannot convert float NaN to integer`).
     - Input: authenticated `POST /api/audio/transcribe` with valid CSRF, `audio/webm` payload, and `duration_seconds='inf'` -> returned `500 Internal Server Error` HTML (`OverflowError: cannot convert float infinity to integer`).
   - **Fix:** Check `if not math.isfinite(value) or value < 0:` in `parse_duration_seconds()` and raise `AudioValidationError('Duração de áudio inválida.', status_code=400)`.

## Notes

- Criterion 17 (visual/responsive check at `390x844` and `1280x800`) could not be verified in the live browser because Chrome remote debugging was unavailable (`DevToolsActivePort` missing); static CSS review of `portal/static/voice_audio.css` shows `flex-wrap: wrap`, `max-width: 100%`, and `box-sizing: border-box` on `.va-bar`, `.va-audio-card`, and `.client-audio-note`.
- All 43 existing unit/integration tests in `tests/test_voice_audio.py`, `tests/test_auth.py`, and `tests/test_dockerfile.py` pass against the current working tree (including uncommitted changes).
- Probe confirmed unauthenticated 13 MB `POST /api/audio/transcribe` returns `401` JSON (`{'error': 'Sessão expirada. Entre novamente.'}`) before CSRF or `MAX_CONTENT_LENGTH` triggers.
- `portal/static/voice_audio.js:248-286`: if the user clicks "Parar" while the browser `getUserMedia` permission dialog is still open, `state.stopped` is set and `activeRecorder` is cleared, but `getUserMedia`'s `.then()` only checks `state.cancelled`, so recording would start untracked if permission is subsequently granted.
- `portal/static/voice_audio.js:215`: if the astrologer starts recording in a dynamically re-rendered editor (`relocated_transits.js` or `transits.js`) and switches cities or scrubs the date before stopping, the detached widget's Stop/Cancel buttons disappear while module-level `activeRecorder` remains set until the 5-minute auto-stop or page reload.
- `portal/audio.py`: server-side duration enforcement trusts the form-reported `duration_seconds` (matching Criterion 5 wording "reports duration > 300 s") rather than probing the audio binary with `ffprobe`, while the 10 MB byte limit is enforced on the actual payload.
- `portal/storage.py`: `charts` -> `audio_notes` uses `ON DELETE CASCADE` (with `PRAGMA foreign_keys = ON`), which removes DB rows if a chart is ever deleted; there is currently no chart-deletion route in `portal/app.py`, so orphaned files on disk are not triggered today.
- All user request clauses, `## Answers` (Q0–Q6), and all 5 `## Must never` rows (tenant/share/draft-visibility isolation, non-destructive dictation append, `.mp3` ffmpeg transcoding + `HEAD`/Range streaming, auth/CSRF/size/rate-limit/timeout guards, and `0644` permissions + `atendimentos/audios_<timestamp>.tar.gz` S3 backup) match the implementation.
