# ChatbotX — FastAPI-only chatbot

A small, self-contained chatbot built around **FastAPI**. It has a plain HTML/CSS/JavaScript interface served directly by FastAPI and calls Gemini through its HTTPS REST API using Python's standard library.

## Stack

- FastAPI for the API and web server
- Uvicorn to run the ASGI application
- Python standard library for HTTP requests, JSON, UUIDs, threading, and in-memory chat storage
- Plain HTML, CSS, and JavaScript for the interface

No MongoDB, database, Google GenAI SDK, LangChain, frontend framework, or dotenv package is used.

## 1. Create and activate a virtual environment

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 2. Install dependencies

```bash
python -m pip install -r requirements.txt
```

## 3. Configure Gemini

Create a Gemini API key at https://aistudio.google.com/apikey.

Set it in your terminal before starting the server.

Windows PowerShell:

```powershell
$env:GEMINI_API_KEY="your_actual_api_key"
```

macOS / Linux:

```bash
export GEMINI_API_KEY="your_actual_api_key"
```

Optional model override:

```powershell
$env:GEMINI_MODEL="gemini-2.5-flash"
```

The application reads environment variables directly. It does not load a .env file.

## 4. Run

```bash
uvicorn main:app --reload
```

Open http://127.0.0.1:8000.

API documentation: http://127.0.0.1:8000/docs

Health check: http://127.0.0.1:8000/health

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | / | Chatbot web interface |
| GET | /health | Application and AI configuration status |
| POST | /api/chat | Send a message and receive an AI response |\n| POST | /api/chat/stream | Stream the AI response using Server-Sent Events |
| GET | /api/history/{session_id} | Read in-memory chat history |
| DELETE | /api/history/{session_id} | Clear a conversation |

Example request:

```json
{
  "session_id": "demo-session",
  "message": "Explain FastAPI in simple terms"
}
```

## Important notes

- Chat history is stored in server memory and is lost when the process restarts.
- This is a lightweight local/demo implementation, not a multi-user production deployment.
- Keep the Gemini API key on the server. Never put it in browser JavaScript or commit a real key.
- For production, add authentication, rate limiting, persistent storage, and per-user session ownership.
