# Free hosting: a public showcase

The goal is to show the project to anyone, with no sign-in, without exposing your Notion or Gmail.
Two free services, both deploying from this repo's `main` branch:

| Part | Host | Cost |
|---|---|---|
| Streamlit app in showcase mode (`app.py`) | Streamlit Community Cloud, public | Free |
| Landing page (`site/`) | Cloudflare Pages (or Netlify) | Free |

Free tiers and their limits can change; check each service's pricing page.

## What showcase mode is

Set `DEMO_MODE=true` and the app:

- loads a real run bundled in `demo/showcase_run.json.gz`: 1,000 Google Play reviews (10 Sep – 2 Dec 2026),
  4 themes, the fee check and the weekly pulse awaiting approval. It is loaded whenever the database is
  empty, so it comes back after every restart or wake;
- shows every page: Overview, Review Intelligence, AI Insights, Reports, the Approval Center with the exact
  Notion entry and Gmail draft that would be created, Run History and Configuration;
- turns off new analyses, edits, approval and rejection, and never writes to Notion or Gmail. Notion keys are
  ignored and the Gmail token is never written, even if they were set by mistake;
- shows the welcome tour to each new visitor.

No API keys are needed. Don't add any: the showcase has nothing to do with them.

To refresh the bundled run after a new analysis on your computer:

```bash
python -m src.database.showcase <run_id>      # rewrites demo/showcase_run.json.gz
```

## 1. The app on Streamlit Community Cloud

1. Merge your work into `main` on GitHub.
2. Go to <https://share.streamlit.io> and sign in with the GitHub account that owns the repo.
3. **Create app** → deploy from GitHub: repository `groww-ai-feedback-intelligence`, branch `main`,
   main file `app.py`. Pick a subdomain, for example `groww-feedback-intelligence`.
4. **Advanced settings**:
   - Python version: 3.13 (any 3.11 or newer works).
   - Secrets:

     ```toml
     DEMO_MODE = "true"
     EMBEDDING_BACKEND = "tfidf"
     APP_ENV = "showcase"
     ```
5. **Deploy**. The first build installs `requirements.txt` (the light install, no PyTorch).
6. Leave sharing as **public**, so anyone with the link can open it.

The free app sleeps after a stretch with no visitors; the next visitor clicks a button and it wakes in
about a minute, with the showcase run reloaded.

## 2. The landing page on Cloudflare Pages

1. Cloudflare dashboard → **Workers & Pages → Create → Pages → Connect to Git** → choose the repo.
2. Production branch `main`. Framework preset: **None**. Build command: leave empty.
   Build output directory: `site`.
3. **Save and Deploy**. Every push to `main` redeploys it.

Netlify works the same way: **Add new site → Import from Git**, build command empty, publish directory `site`.

## 3. Point the landing page at the app

The page's Workflow link and "See the workflow" buttons open `http://localhost:8501/`. Replace that address
in `site/index.html` (four places) with the app's address, for example
`https://groww-feedback-intelligence.streamlit.app/`, then commit and push.

## Running the full app privately instead

The full app (analyses, approval, Notion and Gmail) stays on your computer. If you ever host it, keep it
private (Streamlit sharing: only your email), leave `DEMO_MODE` off, and add your keys as secrets, including
`GMAIL_TOKEN_JSON` with the contents of a `token.json` made locally with
`python -m src.integrations.gmail_client --authorize`. Its SQLite data is wiped on every restart there; the
database code supports SQLite only.
