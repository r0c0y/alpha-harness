<p align="center">
  <img src=".github/banner.png" alt="Alpha Harness" width="1280" />
</p>

A local workbench for WorldQuant BRAIN: one engine runs every simulation, every alpha is kept in a
local vault, and finds are ranked by what they add to your submitted book. It never submits.

This is our open-source edition of [residual-lab/alpha-harness](https://github.com/residual-lab/alpha-harness)
(MIT, see [LICENSE](LICENSE)). On top of it:

- Sign in from environment variables (`ALPHA_HARNESS_CREDENTIALS=env` with `BRAIN_EMAIL`, `BRAIN_PASSWORD`); the password is never stored.
- The engine learns the account's concurrent-simulation limit and never resends a simulation BRAIN accepted.
- Scripts can queue simulations into the same engine: `POST /api/simulations`, `GET /api/simulations/records`.
- The shortlist is ranked by book gain: CAL gain, merged gain and highest correlation with your submitted alphas.
- The alpha import completes on large accounts.
- A Progress page (`/progress`, `GET /api/progress`): Alphas simulated, passed and submitted per day, a year of activity, yield by lab and by market. Read from the vault only, so it costs no allowance.

Run it (Node 26, Python via [uv](https://docs.astral.sh/uv/)):

```bash
cd frontend && pnpm install --frozen-lockfile && pnpm build
cd ../backend && uv sync --frozen && uv run uvicorn alpha_harness.main:app --port 8000
```

Then open http://127.0.0.1:8000.

<a href="https://www.star-history.com/?repos=residual-lab%2Falpha-harness&type=date&legend=bottom-right">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=residual-lab/alpha-harness&type=date&theme=dark&legend=bottom-right" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=residual-lab/alpha-harness&type=date&legend=bottom-right" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=residual-lab/alpha-harness&type=date&legend=bottom-right" />
 </picture>
</a>
