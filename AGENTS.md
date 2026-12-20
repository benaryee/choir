# Repository Guidelines

ChoirParts turns an uploaded choral score (PDF/image) into per-voice (SATB) practice tracks. A Python/FastAPI backend runs the OMR pipeline; a React/Vite frontend uploads, polls progress, handles manual correction, and plays results.

## Project Structure & Module Organization

- `backend/app/` — FastAPI app. `main.py` (HTTP endpoints), `models.py` (Pydantic schemas + `Stage`/`JobStatus`/`VoicePart` enums), `config.py` (env-driven `Settings`), `jobs.py` (job store), `queue.py` (dispatch), `celery_app.py` (Celery tasks), `storage.py` (storage layer).
- `backend/app/pipeline/` — the staged pipeline orchestrated by `runner.py`: `preprocess.py` (PDF→images, deskew/denoise, resize to the staff size Audiveris reads best) → `omr.py` (gives each page an Audiveris engine of its own, at most `OMR_PARALLEL_PAGES` at once across all uploads, and joins the per-page exports; `closed_score.py` then rebuilds two-staff hymnal scores as two clean voices per staff, and `voice_repair.py` puts right a voice whose clef or key was read differently from the other staves) → `parts.py` (`read_voices` parses the score once and decides who sings each line, lining the bars up so every voice starts a bar at the same moment; `extract_parts` writes the MIDI; `solfa.py` writes the sol-fa from the same voices) → `synth.py` (FluidSynth+ffmpeg→MP3, once sung and once on piano: each voice alone, the full choir, and a practice mix per voice with that voice in front). `sample.py` is a sample SATB score used only when no reading engine is configured (local dev); with an engine configured, an upload nothing can be read from fails with a message for the user.
- `frontend/src/` — `App.tsx` drives screen state from job status; `components/` are the screens; `hooks/useJobStatus.ts` polls; `hooks/usePracticePlayer.ts` plays one practice mix at a time through a single `<audio>` element (seek, speed, sound); `ScoreView.tsx` keeps a marker on the note being played, timed from the job's `timeline`; `api.ts` wraps endpoints; `types.ts` mirrors backend schemas.

Two runtime modes are wired through `USE_CELERY`: in-process `ThreadPoolExecutor` + `InMemoryJobStore` for dev, or Celery worker + `RedisJobStore` for prod. `STORAGE_BACKEND` selects local-disk vs S3. The OMR engine is a cascade (Audiveris → Claude for sol-fa pages → Claude for staff pages), falling back to the manual-correction UI when confidence is below `OMR_MANUAL_THRESHOLD`. With the default thresholds no engine reports a confidence that low, so that UI only appears if the threshold is raised.

## Build, Test, and Development Commands

- Full stack: `docker compose up --build` (frontend on `:80`, backend on `:8000`, Redis, worker).
- Backend dev: `cd backend && pip install -r requirements.txt`, then `uvicorn app.main:app --reload`. Run a worker with `celery -A app.celery_app.celery worker --loglevel=info` (needs `USE_CELERY=true`).
- Frontend dev: `cd frontend && npm install && npm run dev` (Vite `:5173`, proxies `/api` and `/files` to `:8000`).
- Frontend build: `npm run build`; type-check only: `npm run lint`.

Copy `backend/.env.example` to `backend/.env` before running locally.

## Coding Style & Naming Conventions

- Python: 4-space indent, `from __future__ import annotations`, type hints throughout, module-level docstrings; no enforced linter/formatter is configured.
- TypeScript: strict mode with `noUnusedLocals`/`noUnusedParameters` (`tsconfig.json`); React function components in PascalCase files; styling via Tailwind utility classes.

## Testing Guidelines

No test suite or framework is currently configured.
