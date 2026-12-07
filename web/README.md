# Luna web UI (Vite + React + TypeScript)

- `npm install` once, in this folder.
- `npm run dev` serves on http://localhost:5173 and proxies `/api` to the backend on 127.0.0.1:8000 (start it with `uv run luna web`).
- `npm run build` type-checks and writes the site to `../src/luna/web/dist`.
- `uv run luna web` serves that built site and the API together on http://127.0.0.1:8000.
