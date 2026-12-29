# Give Job

Local-first job outreach workspace: import a list of jobs, fetch descriptions, match multiple resumes, generate personalized emails, review attachments and send individual messages through Gmail.

## Hosted workspace with Google sign-in

The public dashboard runs on GitHub Pages. It uses basic Google account sign-in to identify the visitor during the current browser session (no Gmail access, no token storage). Jobs and drafts start empty and are not persisted across reloads. Users can explicitly import fictional sample jobs. The underlying page is public and the browser gate is not a server-side authorization boundary. Real resume parsing, MiniLM, job extraction, Gmail sending and secure cross-device accounts require a backend.

### Configure the public Google OAuth client

1. Create a separate **Web application** OAuth client in Google Cloud Console, with basic identity scopes only.
2. Add the exact authorized JavaScript origin `https://sami210105.github.io` (without the repository path).
3. Put the public client ID into `docs/auth-config.js`. Never put a client secret, API key, or refresh token in the static site.
4. Run `python build_pages_demo.py` and publish the `docs/` folder with GitHub Pages.
5. Test Google sign-in, profile identity, sign-out, and expiry with an allowed account. If the Google OAuth project is in testing, check its audience configuration before sharing.

Run `node tests/test_pages_auth.cjs` for mocked provider session tests.

## Quick start (Windows PowerShell)

From this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. If PowerShell blocks activation, use `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000` instead. Python 3.11+ recommended. On macOS/Linux, use `source .venv/bin/activate` and `cp .env.example .env`.

## Workflow

1. Open **Settings** and enter your name, short introduction, GitHub and portfolio.
2. Upload text-based PDF resumes in **Resumes**. Give each version a descriptive label.
3. Import a spreadsheet (CSV/XLSX), public Google Sheets URL, or add a job manually. The first row must contain `Job URL` (or `LINKS`) and `Email`; optional headers: `Company`, `Job Title`, `Description`. The sample CSV uses fictitious data only. A private Google Sheet can be exported locally; do not make it public just for this app.
4. Open a job and **Fetch description** or paste the description yourself. Review the extracted title, company and description. Some sites require JavaScript or sign-in and cannot be extracted.
5. View resume compatibility and generate a local email draft. **Prepare all** can process new/ready applications sequentially without sending. Scores measure keyword overlap and lexical similarity, not actual eligibility, ATS ranking or hiring probability.
6. Edit, review and verify every claim and application instruction. Select the correct PDF. Connect Gmail, review the final email, and explicitly confirm each send. The app does not auto-send. If a delivery outcome is uncertain, inspect Gmail Sent; the job is locked rather than automatically retrying.
7. Use the pipeline to record replies manually and export an application status CSV.

## Gmail setup (optional)

1. In [Google Cloud Console](https://console.cloud.google.com/), create or choose a project and enable **Gmail API**.
2. Configure the OAuth consent screen, add your Google account as a test user if the application is in testing, and create a **Web application** OAuth client ID.
3. Under authorized redirect URIs add `http://127.0.0.1:8000/auth/google/callback` exactly (use the same address when opening the app).
4. Put the client ID and secret in `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`; restart the server.
5. Click **Connect Gmail** and authorize the requested send-only `gmail.send` permission. The token is stored in process memory, not on disk; reconnect on expiry or restart. Disconnect clears the local token; revoke authorization in Google Account settings if desired.

The application uses Google's OAuth authorization-code flow with state and PKCE, and sends an RFC 822 MIME message with a PDF attachment via Gmail's messages.send endpoint. It cannot read inboxes, search Sent, or detect replies automatically. A real OAuth login and real delivery require your own credentials and consent. Google API quotas and anti-abuse policies apply. Never send unsolicited bulk or deceptive messages.

## Local semantic matching - no API key or Ollama

Give Job defaults to the offline embedding model sentence-transformers/all-MiniLM-L6-v2 (AI_PROVIDER=semantic). It ranks existing resume statements by relevance and uses the top two in the deterministic email template. It does not generate prose or invent project claims. Template-only drafting remains available.

For a fresh installation, install the optional dependencies in the same Python environment as Give Job and explicitly download the public model once:

    python -m pip install -r requirements-local-ai.txt
    python -c "from transformers import AutoTokenizer, AutoModel; m='sentence-transformers/all-MiniLM-L6-v2'; AutoTokenizer.from_pretrained(m, trust_remote_code=False); AutoModel.from_pretrained(m, trust_remote_code=False)"

Restart, then select **Use local semantic matching** in the draft or batch dialog. Runtime inference is offline. The first use lazily imports ML libraries and loads the model; later uses reuse it in memory. Review claims and application instructions before sending.

### Measured on this laptop (synthetic cases)

| Model | Mean full-email generation | Checklist points |
|---|---:|---:|
| Qwen2.5 0.5B | 38.36 s | 11/14 |
| Qwen3 0.6B | 52.27 s | 12/14 |
| SmolLM2 360M | 71.50 s | 8/14 |

None was selected for full-email generation: examples contained malformed JSON, placeholders or invented experience. The checklist checks only enumerated inventions, not every possible unsupported claim. MiniLM selected 8/8 expected evidence statements across four synthetic jobs vs 7/8 from keyword ranking. Cold initialization plus first ranking took 54.138 s; warm rankings took 52, 65 and 55 ms. In a separate actual model draft workflow, first draft took 41.285 s, then 89 ms for a second draft. Larger resumes/job descriptions may take longer. Reproduce with python tests/benchmark_semantic.py and python tests/smoke_semantic.py. For full-email models, python tests/benchmark_small_models.py uses cached weights; add --download only if needed.

### Optional full generation with Ollama

If desired, install Ollama and download your chosen model. Set AI_PROVIDER=ollama and OLLAMA_MODEL=llama3.2 (or another installed model) in .env. This is not the default. Full generation is slower and requires careful review; the app calls the local loopback service and never sends emails through the model.

## Optional cloud OpenAI drafting

If you prefer a hosted model, set `AI_PROVIDER=openai`, add `OPENAI_API_KEY` and optionally `OPENAI_MODEL` to `.env`, restart, and check the explicit AI option when generating a draft. This transmits the selected resume text, profile and job description to OpenAI, and may incur API charges. No key is needed for local semantic matching, Ollama, or deterministic template drafting. The AI has no access to Gmail credentials or email-sending actions. Always verify generated content, including exact subjects and required questions.

## Architecture

```text
Browser (HTML, CSS, JavaScript)
       | same-origin local REST API
FastAPI ── SQLite + uploaded PDFs (data/)
       ├─ Job extraction (public HTTP, JobPosting JSON-LD / HTML)
       ├─ Resume parsing (PyMuPDF)
       ├─ Keyword + cosine similarity matching / deterministic drafting
       ├─ Offline MiniLM evidence matching, optional Ollama/OpenAI
       └─ Google OAuth + Gmail API (explicit send confirmation)
```

`main.py` implements API routes and persistence; `services.py` handles extraction, imports, scoring and drafting; `static/` contains the dashboard; `tests/` contains offline tests.

Run tests from the project folder:

```powershell
python -m unittest discover -s tests -v
```

For a socket-free core test run: `python -m unittest discover -s tests -p test_core.py -v`. Five core tests were verified during development, including a mocked email delivery and duplicate/uncertain-send protection. The live localhost UI, PDF parsing, local semantic drafting, and Gmail delivery with a PDF attachment were verified by sending a clearly labeled test email to the account owner. Live job extraction, Google Sheets import and cloud OpenAI generation still need end-to-end verification.

Frontend unit tests (Node.js 18+; no npm packages required):

```powershell
node --test tests/test_frontend.cjs
```

Frontend tests cover rendering and metrics, job filtering, HTML escaping, match cards, API request construction and error handling. Generate a standalone Chromium smoke-test page using the actual HTML/CSS/JS with mocked API responses:

```powershell
python tests/build_browser_smoke.py
```

Open `dist/browser-smoke.html` in Chrome, Brave or Edge. It automatically clicks through profile and resume upload, job import, manual addition, bulk preparation, draft editing and send gating. A result log appears below the dashboard. The fixture is entirely fictitious; it never sends email or accesses a real account. Headless and desktop browser testing were blocked/slow in the managed development environment, so this browser smoke test still needs to be run on a normal desktop.

## Public release checklist

- This is a **single-user local MVP**, not a hosted multi-tenant SaaS. Keep it bound to `127.0.0.1`.
- Never commit `.env`, `data/`, PDF resumes, OAuth secrets, API keys, or private spreadsheet exports. The included `.gitignore` excludes the local data folder, but inspect staged files before publishing.
- Choose a license before making your repository public. The project intentionally does not select one on your behalf.
- Replace local security assumptions with proper authentication, per-user database isolation, encrypted credential storage, hardened URL fetching (including DNS-rebinding defense), throttling, audit logs, consent and deletion controls before internet deployment.
- For external OAuth users, check Google's current verification and publishing requirements, and publish a privacy policy. Keep send-only scopes unless reading the inbox is genuinely needed.
- The app does not bypass logins/paywalls or promise scraping support for every job portal. Importing a spreadsheet does not imply an employer accepts email applications; check the listing.
- For production use, pin and audit dependency versions, add real OAuth integration tests and accessibility/browser tests, and review the application against your privacy and anti-spam requirements.

## References

- [Google OAuth web server flow](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Gmail server-side authorization](https://developers.google.com/workspace/gmail/api/auth/web-server)
- [Gmail sending messages](https://developers.google.com/workspace/gmail/api/guides/sending)
- [OpenAI API reference](https://platform.openai.com/docs/api-reference/chat)
- [Ollama API documentation](https://docs.ollama.com/)
- [Qwen3 model library](https://ollama.com/library/qwen3)
