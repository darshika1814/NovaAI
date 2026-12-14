# NovaAI

A Gemini-powered AI chatbot with user accounts and multiple saved chats. Built with **FastAPI**, **MySQL** and the **Google Gemini API**.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-4479A1?logo=mysql&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini%20API-4285F4?logo=googlegemini&logoColor=white)

<!-- **Live demo:** https://your-app-url.example *(add after deploying)* -->

<p align="center">
  <img src="docs/chat.png" alt="NovaAI chat" width="600">
  &nbsp;
  <img src="docs/mobile.png" alt="NovaAI on a phone" width="170">
</p>

## Features

- **Accounts:** sign up with name, email and password; log in and out. Passwords are hashed with bcrypt and sessions use signed, `HttpOnly` cookies
- **Multiple chats:** sidebar with auto-titled chats; each keeps its own context and is saved in MySQL
- **Rich replies:** Markdown, tables and syntax-highlighted code blocks with a Copy button, sanitised with DOMPurify
- **Protection:** login throttling, a per-user daily message limit (default 50), and no API key in the browser
- **Responsive** light-theme UI, plain HTML, CSS and JavaScript with no build step

**Stack:** Python, FastAPI, SQLAlchemy, PyMySQL, google-genai, bcrypt, marked, DOMPurify, highlight.js, pytest, Docker

## Quick start

You need Python 3.10+ and a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/darshika1418/NovaAI.git
cd NovaAI
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows PowerShell
source .venv/bin/activate         # macOS / Linux
pip install -r requirements-dev.txt
```

1. Copy `.env.example` to `.env`, add your `GEMINI_API_KEY`, and set `SECRET_KEY` (generate one with `python -c "import secrets; print(secrets.token_hex(32))"`).
2. **Database.** Either delete the `DATABASE_URL` line to use a local SQLite file, or create a MySQL database and set the URL:
   ```sql
   CREATE DATABASE novaai CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```
   ```
   DATABASE_URL=mysql+pymysql://USER:PASSWORD@localhost:3306/novaai?charset=utf8mb4
   ```
   Tables are created automatically on first start. URL-encode special characters in the password (`@` becomes `%40`).
3. Run the app:
   ```bash
   uvicorn app.main:app --reload
   ```
   Open **http://localhost:8000**. API docs are at `/docs`.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | required | Gemini API key |
| `SECRET_KEY` | required | 32+ characters; signs session cookies |
| `DATABASE_URL` | local SQLite | SQLAlchemy URL for MySQL |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model name (these change often) |
| `COOKIE_SECURE` | `false` | Set `true` over HTTPS |
| `DAILY_MESSAGE_LIMIT` | `50` | Messages per user per 24 hours |


## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/signup`, `/api/login`, `/api/logout` | Account access |
| `GET` | `/api/me` | Current user |
| `GET` | `/api/conversations` | List chats |
| `GET` / `DELETE` | `/api/conversations/{id}[/messages]` | Read or delete a chat |
| `POST` | `/api/chat` | Send a message (omit `conversation_id` to start a new chat) |

## Tests, Docker and deployment

```bash
pytest                                        # end-to-end test with Gemini mocked
docker build -t novaai . && docker run -p 8000:8000 --env-file .env novaai
```

To deploy, push to GitHub, create a MySQL-compatible database, and set `GEMINI_API_KEY`, `SECRET_KEY`, `DATABASE_URL` and `COOKIE_SECURE=true` in your host's settings. Set a quota on your Gemini key, since the demo link is public.

**Common errors:** `Access denied` means the `DATABASE_URL` user or password doesn't match MySQL. Opening `index.html` directly or through an editor's live server shows "Something went wrong"; use http://localhost:8000.

## Limitations and roadmap

Replies aren't streamed yet. There's no password reset or email verification, and login throttling is in memory (single instance). Tables are created at startup with no migrations tool.

## Author

Built by [Darshika Gupta](https://github.com/darshika1418).
