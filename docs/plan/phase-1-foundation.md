# Phase 1: foundation

- [x] Commit or drop the one-line `app.py` edit (`width='stretch'`); bring `gs/dev` into `develop` and work from there
- [x] Remove the Streamlit app, `three_arrows.db` and `compose.yml` from the tree (git history keeps them);
      move `3 Arrows.md` to `docs/strategy.md`
- [x] Django project: `config/` and one app, `arrows/`, with settings from environment variables
- [x] Copy from Trainyard and rename: `Dockerfile` (dev/prod targets), `docker/entrypoint.sh`, `.dockerignore`,
      `docker-compose.yml` (postgres, web, worker; images only), `test`, `release`, `scripts/`
- [x] Dev override that builds from source, gitignored as in Trainyard, with a committed `.example`
- [x] `.VERSION`, `CHANGELOG.md`, `.env.example`, `README.md`, `RELEASE.md`, `DEPLOYMENT.md`
- [x] `/healthz/` checks the database; the footer shows the version

**Done when:** `docker compose up` serves a page locally, `./test` passes, and `./release minor --dry-run` looks right.
