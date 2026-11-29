# STYK

Show that you know. Currently sign-in, courses, share links, drafting objectives from uploads and practice questions; see `CLAUDE.md` for the
specification.

## Set up

```bash
cp .env.example .env   # then set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
```

## Develop and test

A separate copy with its own database, at http://localhost:8021:

```bash
STYK_PORT=8021 docker compose -p styk-dev up -d --build
docker compose -p styk-dev run --rm web python manage.py test   # after a build
```

## Deploy

This publishes to the live site. Migrations run when the container starts.

```bash
docker compose up -d --build
```

The database is in the `styk_pgdata` volume.

## Backups

`ops/backup.sh` dumps the live database to `~/backups/styk` (readable only by you) and deletes
dumps more than 14 days old. To run it every night:

```bash
cp ops/systemd/styk-backup.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now styk-backup.timer
```

Check on it with `systemctl --user status styk-backup` (nothing alerts you if it fails), and now and
then prove that the newest dump restores:

```bash
ops/check-backup.sh
```

To put a dump back (the site is down while it runs):

```bash
ops/restore.sh ~/backups/styk/styk-<time>.dump
docker compose up -d
```

A restore brings back anything deleted since the dump, including accounts, courses and takedowns, so
delete those again. It also forgets model spending since then, which counts towards the monthly cap.

Backups hold personal data. They are on the same disk as the database, so they do not protect
against losing the machine. `.env` is not included; keep a copy of it somewhere safe.

## Sign-in providers

Each provider appears only once both its values are in `.env`. Restart the container after a change.

**Google** (Google Cloud console, "Google Auth Platform"): create an OAuth client of type "Web
application" with these authorised redirect URIs, then set `GOOGLE_CLIENT_ID` and
`GOOGLE_CLIENT_SECRET`. While the app is in "Testing", only listed test users can sign in.

- `https://styk.uniwebdev.co.uk/accounts/google/login/callback/`
- `http://localhost:8021/accounts/google/login/callback/`

**GitHub** (Settings, Developer settings, OAuth Apps): the callback URL is below; set
`GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`. An app allows one callback, so local testing needs a
second app.

- `https://styk.uniwebdev.co.uk/accounts/github/login/callback/`

## Legal pages and takedown

Set `STYK_OPERATOR_NAME` and `STYK_CONTACT_EMAIL` in `.env` and restart: `/privacy/`, `/terms/` and
`/report/` then appear, with links to them. Their wording is in `web/templates/web/legal/`; change
the date there when you change the text.

After a report, look at a course, take it down, or allow it to be published again:

```bash
docker compose exec web python manage.py takedown <number or share link>
docker compose exec web python manage.py takedown <number> --reason "What the creator should read"
docker compose exec web python manage.py takedown <number> --lift
```

## Paper exams

STYK writes the question paper; Print Scan Grade makes the answer sheet and key and marks the scans.
Set the same random token (`openssl rand -hex 32`) as `PSG_API_TOKEN` in both `.env` files, and set
`PSG_API_URL` here, for example `http://host.docker.internal:8004`.

## Model spending

Drafting uses `ANTHROPIC_API_KEY`. Monthly limits are in `config/settings.py`. This month's total:

```bash
docker compose exec web python manage.py llm_spend
```

Each database counts its own spending, so the development copy is not included in the live total.
Also set a spend limit on the key in the Anthropic Console.

## Public address

https://styk.uniwebdev.co.uk is served by a Cloudflare tunnel on the host:

- Config: `~/.config/cloudflared/styk/config.yml`
- Service: `systemctl --user status cloudflared-styk`

## Licence

STYK's source code is licensed under the [GNU AGPL v3.0](LICENSE). Course content is separate:
published courses are CC BY-NC-SA 4.0. The bundled Libre Baskerville font is under the SIL Open
Font License.
