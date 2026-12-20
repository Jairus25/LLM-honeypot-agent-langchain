# Layer 7 — Honeypot Command Console

Matrix-themed operator dashboard for the Agentic AI Honeypot system. React 18 + Vite +
Tailwind CSS v4, built against the Layer 7 FastAPI contract.

## Run it

```bash
npm install
npm run dev
```

Vite runs on `http://localhost:5173` and proxies `/api/*` to `http://localhost:8000`
(your FastAPI backend) — see `vite.config.js` if your backend lives elsewhere.

## Production build

After `npm install`, run `npm run build` in `layer7-dashboard/`.

If Windows Application Control reports that it blocked Rollup's `.node` file,
the device policy controls whether that binary can load. Vite loads Rollup
before reading `vite.config.js`. If your organization permits Rollup's official
[`@rollup/wasm-node`](https://www.npmjs.com/package/@rollup/wasm-node) build,
you can select it locally with an npm alias from `layer7-dashboard/`.

```bash
npm install --no-save "rollup@npm:@rollup/wasm-node@4"
npm ls rollup
npm run build
```

Check that Vite resolves `rollup@npm:@rollup/wasm-node` in the dependency tree.
The alias lasts only for this install. Tailwind CSS and Lightning CSS still use
native modules. If policy blocks the build, use an approved build environment
or ask your administrator to review the blocked dependency.

## Structure

```
src/
  components/     Header, GlassCard, StatusPill, MatrixRain, BootSequence, modals
  context/        AuthContext — JWT decode, 12h expiry timer, 401 handling
  lib/api.js      Axios client, one function per endpoint in the API contract
  pages/          LoginPage, RegisterPage, ConsumerDashboard, DeveloperDashboard
```

## Auth model

- Token is kept in `sessionStorage` only (cleared on tab close / logout) — never
  `localStorage`, so a stale tab can't silently keep a dead session alive.
- `AuthContext` decodes the JWT's `exp` on load and schedules a timer to force logout
  the instant it lapses, in addition to reacting to any `401` the API returns.
- `role` claim in the JWT (`user` | `developer`) decides which dashboard route a login
  lands on, and `RequireAuth` blocks cross-role access at the router level.

## Known gap vs. the API contract

The contract only defines `DELETE /history/clear/{username}`. There is no documented
read endpoint for the conversation log viewer, so `historyApi.list()` in
`src/lib/api.js` assumes `GET /history/{username}`. Update that one line to match
whatever your backend actually serves for the `conversations` table.

## Backend expectations (from the contract)

- JWTs should carry `sub` (username) and `role` claims with a 12h `exp` — the frontend
  reads both directly off the token, no extra `/me` call.
- `setup-link` → `verify-code` is treated as a two-step wizard; the frontend does not
  persist Telethon session state itself, so a page refresh mid-verification restarts
  the wizard.
