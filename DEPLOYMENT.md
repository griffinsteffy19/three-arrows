# Deployment

A Portainer **git-repository stack** that follows the `release` branch. The server only pulls images; `./release` on
the dev machine builds them.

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
5. **Deploy**, then in the `web` container's console run `python manage.py createsuperuser`.
6. Check `/status/`: every ticker filled, nothing missing. Then set up [Uptime Kuma](docs/uptime-kuma.md).

## Each release

Run `./release patch`, then let the stack updater re-pull the stack, or use **Pull and redeploy** in Portainer.
Check that the footer shows the new version and `/healthz/full/` says `ok`.

## Rollback

Set `IMAGE_TAG=v<previous-version>` in the stack's variables and update the stack with "Re-pull image" on.

## Backups

Prices can be downloaded again. Only the ticker list, push URLs and admin login are unique to the database:

```bash
docker compose exec -T postgres pg_dump -U three_arrows three_arrows > three-arrows.sql
```
