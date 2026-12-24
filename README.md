# ChatbotX

A minimal FastAPI chatbot API with automatic Swagger UI documentation.

## Setup

```bash
python -m venv venv
```

Windows:
```bash
venv\Scripts\activate
```

macOS/Linux:
```bash
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Run

```bash
uvicorn main:app --reload
```

Open:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Health check: http://127.0.0.1:8000/health

## Chat endpoint

Send a POST request to `/chat` with:

```json
{
  "message": "Hello"
}
```

The current reply is a demo echo response. Replace the response line in `main.py` with your actual chatbot/LLM logic when available.
