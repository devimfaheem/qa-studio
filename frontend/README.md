# QA Studio frontend

React + Vite + TypeScript. No router or UI library: hash-based pages, plain CSS.

- `npm install`
- `npm run dev` — dev server; proxies `/api`, `/health`, `/screenshots` to `BACKEND_URL` (default `http://127.0.0.1:8080`)
- `npm run build` — outputs `dist/`; the Docker image copies it to the backend's `static/`, served at `/`
