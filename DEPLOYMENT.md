# Deploying StandIn

Nothing here is deployed from this repository yet, and nothing here is required to run it
locally. This is the shape a deployment takes, with the settings that matter. No secrets are
listed: every credential is supplied at run time.

## The API (`api/`)

A Dockerfile is included.

```bash
docker build -t standin-api ./api
docker run -p 8100:8100 --env-file api/.env -v standin-data:/data standin-api
```

Settings that matter in production:

| Variable | Why |
|---|---|
| `SARVAM_API_KEY` (or `SARVAM_API_KEY_FILE`) | Without it the API starts and serves mock audio, and says so on `/api/health`. |
| `DATABASE_URL` | Blank means SQLite next to the app. Point it at Postgres for a real deployment. |
| `CORS_ORIGINS` | The web origin that may call the API. |
| `WEB_ORIGIN` | Used to build OAuth redirects and public links. |
| `ALLOW_DEV_LOGIN=0` | The dev sign-in is for local demos. Turn it off on a public host. |
| `UPLOAD_DIR` or the object-storage variables | Uploads; object storage is required if the filesystem is ephemeral. |

Run migrations explicitly before the first start: `python -m alembic upgrade head` from `api/`.

## The web app (`web/`)

Any Node host works; `web/vercel.json` is there for Vercel, with the root directory set to
`web/`.

| Variable | Why |
|---|---|
| `NEXT_PUBLIC_API_URL` | Where the browser finds the API. |
| `NEXT_PUBLIC_WS_URL` | Optional; defaults to the API URL with `ws`. |
| `NEXT_PUBLIC_PUBLIC_ORIGIN` | The address a visitor should see for a persona link, such as `https://standin.takealookatmy.cv`. Without it the page uses the browser's own origin when it is not localhost, and falls back to the browser origin. |

`web/.env.production` in this repository sets `NEXT_PUBLIC_PUBLIC_ORIGIN` to the deployed origin. Change
it to the domain you actually serve from; it is a public address, never a secret.

## Order

1. API up, `/api/health` shows `"sarvam":"configured"`.
2. Migrations run.
3. Web up with `NEXT_PUBLIC_API_URL` pointing at the API.
4. `CORS_ORIGINS` and `WEB_ORIGIN` set to the web origin.
5. `ALLOW_DEV_LOGIN=0` once real sign-in is configured.
