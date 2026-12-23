# Repository Guidelines

ChoirParts turns an uploaded choral score (PDF/image) into per-voice (SATB) practice tracks. A Python/FastAPI backend runs the OMR pipeline; a React/Vite frontend uploads, polls progress, handles manual correction, and plays results.

## Project Structure & Module Organization

- `backend/app/` — FastAPI app. `main.py` (HTTP endpoints; every one but the health check needs a signed-in person, and a song and its files are for its uploader and the admins), `models.py` (Pydantic schemas + `Stage`/`JobStatus`/`VoicePart` enums), `config.py` (env-driven `Settings`), `db.py` (the SQLite database in the data directory, shared by API and worker), `accounts.py` (phone + password accounts, signup codes, sessions), `auth.py` (`/api/auth/*` and the `current_user`/`admin_user` checks), `admin.py` (`/api/admin/*`, the portal), `practice.py` (listening time), `jobs.py` (job store, in the database), `queue.py` (dispatch), `celery_app.py` (Celery tasks), `storage.py` (storage layer), `manage.py` (server-side commands: `python -m app.manage admin <phone>` makes the first admin).
- `backend/app/pipeline/` — the staged pipeline orchestrated by `runner.py`: `preprocess.py` (PDF→images, deskew/denoise, resize to the staff size Audiveris reads best) → `omr.py` (gives each page an Audiveris engine of its own, at most `OMR_PARALLEL_PAGES` at once across all uploads, and joins the per-page exports; `closed_score.py` then rebuilds two-staff hymnal scores as two clean voices per staff, and `voice_repair.py` puts right a voice whose clef or key was read differently from the other staves) → `parts.py` (`read_voices` parses the score once and decides who sings each line, lining the bars up so every voice starts a bar at the same moment; `extract_parts` writes the MIDI; `solfa.py` writes the sol-fa from the same voices) → `synth.py` (FluidSynth+ffmpeg→MP3, once sung and once on piano: each voice alone, the full choir, and a practice mix per voice with that voice in front). `sample.py` is a sample SATB score used only when no reading engine is configured (local dev); with an engine configured, an upload nothing can be read from fails with a message for the user. Pages on which no staff can be found go to the sol-fa reader first, without waiting for Audiveris to find nothing. `runner.py` publishes what the page needs to show the score (parts, timeline, sol-fa text) on entering `GENERATING_AUDIO`, renders both sounds at once, and keeps small JPEGs of the pages (`page_thumb_urls`) for the progress screen.
- `frontend/src/` — `App.tsx` shows the sign-in screen or the page the address names (`lib/router.ts`: `/` my songs, `/upload`, `/songs/<id>`, `/account`, `/admin…`); `components/` are the screens (`SongScreen.tsx` follows one song from upload to player, `admin/` is the portal); `hooks/useSession.ts` knows who is signed in; `hooks/useJobStatus.ts` polls; `hooks/usePracticeLog.ts` reports listening time; `hooks/usePracticePlayer.ts` plays one practice mix at a time through a single `<audio>` element (seek, speed, sound); `ScoreView.tsx` and `SolfaView.tsx` run a line through the music as it plays (the `playhead` class in `index.css`, in the colour of the chosen part), timed from the job's `timeline`; `SongScreen.tsx` opens the player as soon as the score has been read, before its sound is ready, and until then shows the pages being read (`PagesBeingRead.tsx`); `api.ts` wraps endpoints; `types.ts` mirrors backend schemas. `lib/theme.ts` and `index.css` hold the looks a person can choose between (Modern is the default: ink on a pale ground, the five voice colours the only colour, fonts bundled from `@fontsource-variable`); `index.css` also defines the shared `btn-primary`, `btn-quiet` and `sheet` classes.

Two runtime modes are wired through `USE_CELERY`: an in-process `ThreadPoolExecutor` for dev, or a Celery worker (Redis as broker) for prod; job state is in the database either way. Signup needs one of `SIGNUP_CODES`. `STORAGE_BACKEND` selects local-disk vs S3. The OMR engine is a cascade (Audiveris → Claude for sol-fa pages → Claude for staff pages), falling back to the manual-correction UI when confidence is below `OMR_MANUAL_THRESHOLD`. With the default thresholds no engine reports a confidence that low, so that UI only appears if the threshold is raised.

## Build, Test, and Development Commands

- Full stack: `docker compose up --build` (frontend on `:80`, backend on `:8000`, Redis, worker).
- Backend dev: `cd backend && pip install -r requirements.txt`, then `uvicorn app.main:app --reload`. Run a worker with `celery -A app.celery_app.celery worker --loglevel=info` (needs `USE_CELERY=true`).
- Frontend dev: `cd frontend && npm install && npm run dev` (Vite `:5173`, proxies `/api` and `/files` to `:8000`).
- Frontend build: `npm run build`; type-check only: `npm run lint`.
- Backend tests: `cd backend && python -m unittest discover -s tests -t .` (standard library `unittest` + FastAPI's test client; they use a throwaway data directory).

Copy `backend/.env.example` to `backend/.env` before running locally.

## Coding Style & Naming Conventions

- Python: 4-space indent, `from __future__ import annotations`, type hints throughout, module-level docstrings; no enforced linter/formatter is configured.
- TypeScript: strict mode with `noUnusedLocals`/`noUnusedParameters` (`tsconfig.json`); React function components in PascalCase files; styling via Tailwind utility classes.

## Testing Guidelines

`backend/tests/` covers accounts and access: signup codes, sign-in and lockout, sessions, who may open which song and file, the admin portal, practice time. Anything that decides who may see or do something gets a test there. The pipeline (reading, audio) and the frontend have no automated tests yet.
