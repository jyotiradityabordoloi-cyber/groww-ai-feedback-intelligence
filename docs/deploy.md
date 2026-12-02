# Free hosting

Two free services, both deploying from this GitHub repo's `main` branch:

| Part | Host | Cost |
|---|---|---|
| Streamlit app (`app.py`) | Streamlit Community Cloud, shared privately | Free |
| Landing page (`site/`) | Cloudflare Pages (or Netlify) | Free |

Free tiers and their limits can change; check each service's pricing page before relying on them.

## Before you start

- Merge your work into `main` on GitHub. Both hosts build from `main`.
- Have your `.env` values to hand. You will paste them into the host's settings; they are never committed.
- Gmail: the host has no browser for the Google sign-in, so the token is made on your computer. If
  `token.json` does not exist yet, run `python -m src.integrations.gmail_client --authorize` once.

## 1. The app on Streamlit Community Cloud

1. Go to <https://share.streamlit.io> and sign in with the GitHub account that owns the repo.
2. **Create app** → deploy from GitHub: repository `groww-ai-feedback-intelligence`, branch `main`,
   main file `app.py`. Pick a subdomain.
3. **Advanced settings**:
   - Python version: 3.13 (any 3.11 or newer works).
   - Secrets: paste the block below with your own values.
4. **Deploy**. The first build installs `requirements.txt` (the light install, no PyTorch).
5. Make it private: app **Settings → Sharing** → only specific people can view → add your own email.
   A public link would let anyone run analyses and create Notion entries and Gmail drafts as you.

Secrets (TOML). Each top-level key reaches the app as an environment variable:

```toml
GROQ_API_KEY = "your Groq key"
GROQ_MODEL = "openai/gpt-oss-120b"
NOTION_API_KEY = "your Notion integration secret"
NOTION_DATABASE_ID = "your Notion database id"
GMAIL_DEFAULT_RECIPIENT = "the address drafts are addressed to"
EMBEDDING_BACKEND = "tfidf"
APP_ENV = "production"

# The full contents of token.json from your computer, between the triple quotes
GMAIL_TOKEN_JSON = """
{ ...paste token.json here... }
"""
```

On start-up the app writes `GMAIL_TOKEN_JSON` to `token.json` (only if that file is missing), and the
Gmail client refreshes it as usual. The scope is still `gmail.compose`, so it can only create drafts.

### What is different from your computer

- **Sleeps when idle.** A free app that nobody opens for a while goes to sleep; the next visit wakes it
  in about a minute.
- **The database resets.** SQLite lives on the app's disk, which is wiped on every restart, redeploy or
  wake. Past runs, approvals and the audit log are lost then. To keep them, point `DATABASE_URL` at a free
  hosted Postgres (Neon or Supabase) and add `psycopg[binary]` to `requirements.txt`.
- **TF-IDF embeddings.** Themes are grouped with TF-IDF instead of sentence-transformers, which keeps the
  install within the free memory. Locally, `pip install -r requirements-ml.txt` restores sentence-transformers.

## 2. The landing page on Cloudflare Pages

1. Cloudflare dashboard → **Workers & Pages → Create → Pages → Connect to Git** → choose the repo.
2. Production branch `main`. Framework preset: **None**. Build command: leave empty.
   Build output directory: `site`.
3. **Save and Deploy**. Every push to `main` redeploys it.

Netlify works the same way: **Add new site → Import from Git**, build command empty, publish directory `site`.

## 3. Point the landing page at the app

The page's Workflow link and "See the workflow" buttons open `http://localhost:8501/`. Once the app is
live, replace that address in `site/index.html` (four places) with the app's address, for example
`https://your-subdomain.streamlit.app/`, then commit and push. Visitors who are not on the app's sharing
list will be asked to sign in.
