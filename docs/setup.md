# Setup

## 1. Python environment

Python 3.11+ (tested on 3.13, Windows 11).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu   # optional: smaller CPU build
pip install -r requirements-ml.txt   # sentence-transformers; requirements.txt alone is the light TF-IDF install
copy .env.example .env        # macOS/Linux: cp .env.example .env
```

Windows note: keep the project in a short path (for example `C:\dev\groww-ai-feedback-intelligence`).
Some PyTorch files have very long names and fail to install under deep folders unless Windows long
path support is enabled.

The first analysis downloads the `all-MiniLM-L6-v2` embedding model (~90 MB) from Hugging Face.
Set `EMBEDDING_BACKEND=tfidf` to avoid the download.

## 2. Groq (optional but recommended)

1. Create an API key at console.groq.com.
2. Set `GROQ_API_KEY` and, if you like, `GROQ_MODEL` in `.env`.
3. Configuration page → *Check connections* confirms the key and that the model is listed.

Without a key the app uses labelled deterministic generators.

## 3. Notion

1. Create an internal integration at notion.so/my-integrations; copy the secret into `NOTION_API_KEY`.
2. Fastest: create (or pick) a page, share it with the integration (••• → Connections), then run

   ```bash
   python -m src.integrations.notion_client --create-database "<page URL>"
   python -m src.integrations.notion_client --check
   ```

   The first command creates the database below and saves `NOTION_DATABASE_ID` to `.env`; the second
   verifies access and schema (read-only). Or create it by hand with these properties:

   | Property | Type |
   |---|---|
   | Title (any name) | Title |
   | Run Date | Date |
   | Reviews Analyzed | Number |
   | Top Themes | Text |
   | Identified Fee Issue | Text |
   | Approval Status | Select |
   | Notion Write Status | Select |
   | Gmail Draft Status | Select |
   | Run ID | Text |

3. Share the database with the integration (••• → Connections).
4. Copy the database ID from its URL into `NOTION_DATABASE_ID`.
5. Configuration page → *Check connections* reports missing or mistyped properties. `Run ID` is
   required (used for duplicate protection); other missing properties are skipped.

## 4. Gmail (drafts only)

1. In Google Cloud Console create a project, enable the **Gmail API**, configure the OAuth consent
   screen (add yourself as a test user), and create an **OAuth client ID → Desktop app**.
2. Download the client JSON as `credentials.json` in the project root.
3. Authorise once (opens a browser; scope `gmail.compose` only):

   ```bash
   python -m src.integrations.gmail_client --authorize
   ```

   This writes `token.json`. Optionally set `GMAIL_DEFAULT_RECIPIENT`.

## 5. MCP

Nothing to install beyond `requirements.txt`. With `MCP_TRANSPORT=stdio` (default) the app spawns
`python -m src.mcp_server.server` for each approved execution and calls its tools over MCP.

To register the same server with another MCP client (for example Claude Desktop):

```json
{
  "mcpServers": {
    "groww-feedback-write-tools": {
      "command": "C:/path/to/.venv/Scripts/python.exe",
      "args": ["-m", "src.mcp_server.server"],
      "cwd": "C:/path/to/groww-ai-feedback-intelligence"
    }
  }
}
```

## 6. Run

```bash
streamlit run app.py
# or headless:
python cli.py analyze --source google_play
python cli.py analyze --source csv --csv data/sample_reviews.csv
python cli.py runs
```

## 7. Tests

```bash
python -m pytest
```
