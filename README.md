# STYK

Show that you know. Currently a landing page only; see `CLAUDE.md` for the specification.

## Run

```bash
cp .env.example .env   # then set DJANGO_SECRET_KEY
docker compose up -d --build
```

The app listens on http://localhost:8020. Rebuild after any change.

## Test

```bash
docker compose run --rm -e DJANGO_DEBUG=1 web python manage.py test
```

## Public address

https://styk.uniwebdev.co.uk is served by a Cloudflare tunnel on the host:

- Config: `~/.config/cloudflared/styk/config.yml`
- Service: `systemctl --user status cloudflared-styk`
