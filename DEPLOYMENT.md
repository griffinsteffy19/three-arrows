# Deployment

A Portainer **git-repository stack** that follows the `release` branch. The server only pulls images; `./release` on
the dev machine builds them.

## Moving from the old Docker CLI deployment

The Streamlit version ran from a git checkout on the server with `docker compose up`. Portainer replaces that: it
fetches `docker-compose.yml` from GitHub itself, so the checkout is no longer used.

1. In the old checkout, **before any `git pull`** (which removes the old `compose.yml`), stop the old app:

   ```bash
   docker compose down
   ```

   This frees port 3333 and the `three-arrows` project name, which a Portainer stack of the same name needs.
   It doesn't delete files: the old database stays in the checkout.
2. Follow the first-time setup below, with `EXPOSE_PORT=3333` so the reverse proxy needs no change.
3. To go back, remove the Portainer stack and run `docker compose up -d` in the old checkout.
4. Once the new app has run for a few days, delete the old checkout. Nothing in it needs importing.

## Filling in history

There is no backfill step. On its first start the worker downloads every ticker's full history, usually within a
minute, and every later update replaces it, so gaps can't build up. `/status/` shows the first and last day and how
many are missing. A ticker added in `/admin/` fills in within 15 minutes.

To force a download, run this in the `worker` container's console in Portainer:

```bash
python manage.py update_prices        # or: update_prices SPY
```

## First-time setup

1. **Folders.** On the server, with `DATA_DIR` as an absolute path such as `/srv/three-arrows/data`:

   ```bash
   DATA_DIR=/srv/three-arrows/data
   sudo mkdir -p $DATA_DIR/postgres $DATA_DIR/huey $DATA_DIR/staticfiles
   sudo chown -R 1000:1000 $DATA_DIR/huey $DATA_DIR/staticfiles
   sudo chown -R 70:70 $DATA_DIR/postgres
   ```

   Without this Docker creates them as root and the app, which runs as uid 1000, can't write.
2. **Registry.** Portainer > Registries needs the registry's login if it has one.
3. **Stack.** Portainer > Stacks > Add stack > Repository: this repo, reference `refs/heads/release`, compose path
   `docker-compose.yml`.
4. **Variables.** Fill in `.env.example` and paste it into the stack's environment variables. Keep
   `DJANGO_DEBUG=False`, leave the `DOCKER_REGISTRY_` login blank, and set `EXPOSE_PORT` to a free port.
5. **Deploy**, then create the admin login over SSH (`<stack>` is the stack's name in Portainer):

   ```bash
   docker exec -it <stack>-web-1 python manage.py createsuperuser
   ```
6. Check `/status/`: every ticker filled, nothing missing. Upload your [rules file](docs/config.md) under Trades > Rules, then set up [Uptime Kuma](docs/uptime-kuma.md).

If `web` is unhealthy, its log says why. `Permission denied: '/app/staticfiles/...'` means the `chown` in step 1 was
missed; run it, then update the whole stack, because the worker only starts once `web` is healthy.

## Each release

Run `./release patch`, then let the stack updater re-pull the stack, or use **Pull and redeploy** in Portainer.
Check that the footer shows the new version and `/healthz/full/` says `ok`.

## Rollback

Set `IMAGE_TAG=v<previous-version>` in the stack's variables and update the stack with "Re-pull image" on.

## Backups

Prices can be downloaded again. The rules file, ticker list, trades, companies, push URLs and admin login exist only in the database:

```bash
docker compose exec -T postgres pg_dump -U three_arrows three_arrows > three-arrows.sql
```
