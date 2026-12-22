# Deploy SentinelAI

One command runs the whole product on a single server: PostgreSQL, the backend, the dashboard with HTTPS, daily cleanup, and daily backups. You need Docker with Compose v2 and a [Clerk](https://clerk.com) application.

## Install

1. Point your domain's DNS at the server and open ports 80 and 443.
2. Copy `deploy/.env.example` to `deploy/.env` and fill in the first block.
3. Start it:

   ```bash
   cd deploy
   docker compose up -d --build
   docker compose ps
   ```

The dashboard is at `SENTINEL_PUBLIC_URL`, and the API is under `/api` on the same address. Agents use `https://your-domain/api` as `SENTINEL_API_BASE_URL`; **Add machine** fills that in for you.

PostgreSQL and the backend are not published to the network. Only the web container is.

To try it on your own computer, set `SENTINEL_PUBLIC_URL=http://localhost`. If port 80 is busy, also set `SENTINEL_HTTP_PORT=8080` and `SENTINEL_HTTPS_PORT=8443`, then open `http://localhost:8080`.

## Upgrade

```bash
docker compose exec backup sh /usr/local/bin/sentinel-backup
git pull
docker compose up -d --build
```

Database migrations run before the new backend starts. If one fails, the backend does not start; read the reason with `docker compose logs migrate`.

## Back up and restore

Dumps are written to `deploy/backups` once a day and kept for 14 days. **Copy them to another machine**: a backup on the same disk does not survive losing that disk.

Restoring replaces everything in the current database:

```bash
docker compose stop backend cleanup backup
docker compose exec postgres dropdb -U sentinel --force sentinel
docker compose exec postgres createdb -U sentinel sentinel
docker compose exec -T postgres pg_restore -U sentinel -d sentinel --no-owner --exit-on-error < backups/sentinel-YYYYMMDD-HHMMSS.dump
docker compose up -d
```

In Windows PowerShell, `<` is not supported. Run that line through `cmd /c "..."`.

## Good to know

- `docker compose down` keeps your data. `docker compose down -v` **deletes the database**.
- `POSTGRES_PASSWORD` is applied only when the database is first created. Changing it later in `.env` alone breaks the connection.
- Request limits are counted per backend process. The stack runs one, which also runs offline detection and notifications.
- Logs: `docker compose logs -f backend`.
