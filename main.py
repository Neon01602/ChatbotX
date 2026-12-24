import json
import os
import threading
import urllib.error
import urllib.request
from typing import Dict, List
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field


APP_TITLE = "ChatbotX"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)

SYSTEM_PROMPT = (
    "You are ChatbotX, a helpful, clear, and friendly AI assistant. "
    "Answer accurately. If you are unsure, say so. Use concise formatting "
    "and explain technical topics step by step when useful."
)

# Simple in-memory storage: no database required.
# Conversations are lost when the server restarts.
conversations: Dict[str, List[dict]] = {}
conversations_lock = threading.RLock()

app = FastAPI(
    title="ChatbotX",
    description="A minimal AI chatbot built with FastAPI and Python standard library.",
    version="2.0.0",
)


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=10000)


class ChatResponse(BaseModel):
    session_id: str
    reply: str


def ask_gemini(history: List[dict]) -> str:
    """Call Gemini's REST API using urllib; no Google SDK is needed."""
    if not GEMINI_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY is not configured. Add it to your environment and restart ChatbotX.",
        )

    contents = []
    for item in history[-20:]:
        contents.append({
            "role": "user" if item["role"] == "user" else "model",
            "parts": [{"text": item["content"]}],
        })

    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 2048,
        },
    }

    request = urllib.request.Request(
        f"{GEMINI_URL}?key={GEMINI_API_KEY}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            details = error.read().decode("utf-8")
            parsed = json.loads(details)
            message = parsed.get("error", {}).get("message", details)
        except Exception:
            message = f"Gemini request failed with HTTP {error.code}."
        raise HTTPException(status_code=502, detail=message) from error
    except urllib.error.URLError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach Gemini: {error.reason}",
        ) from error
    except TimeoutError as error:
        raise HTTPException(
            status_code=504,
            detail="Gemini request timed out. Please try again.",
        ) from error

    try:
        return result["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError, TypeError) as error:
        raise HTTPException(
            status_code=502,
            detail="Gemini returned an empty or unexpected response.",
        ) from error


@app.get("/", response_class=HTMLResponse)
async def home():
    return HTML_PAGE


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": APP_TITLE,
        "ai_configured": bool(GEMINI_API_KEY),
        "model": GEMINI_MODEL,
    }


@app.post("/api/chat", response_model=ChatResponse)
async def chat(data: ChatRequest):
    message = data.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    with conversations_lock:
        history = conversations.setdefault(data.session_id, [])
        history.append({"role": "user", "content": message})
        request_history = [item.copy() for item in history]

    try:
        reply = await __import__("asyncio").to_thread(ask_gemini, request_history)
    except Exception:
        # Do not leave a failed user turn in the conversation history.
        with conversations_lock:
            current = conversations.get(data.session_id, [])
            if current and current[-1] == {"role": "user", "content": message}:
                current.pop()
        raise

    with conversations_lock:
        history = conversations.setdefault(data.session_id, [])
        history.append({"role": "assistant", "content": reply})
        conversations[data.session_id] = history[-40:]

    return ChatResponse(session_id=data.session_id, reply=reply)



def gemini_stream(history: List[dict]):
    """Yield text chunks from Gemini's streaming REST endpoint."""
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    contents = [
        {
            "role": "user" if item["role"] == "user" else "model",
            "parts": [{"text": item["content"]}],
        }
        for item in history[-20:]
    ]
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 2048},
    }
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:streamGenerateContent?alt=sse&key={GEMINI_API_KEY}"
    )
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            chunk = json.loads(line[5:].strip())
            candidates = chunk.get("candidates", [])
            if not candidates:
                continue
            parts = candidates[0].get("content", {}).get("parts", [])
            for part in parts:
                if part.get("text"):
                    yield part["text"]


@app.post("/api/chat/stream")
def chat_stream(data: ChatRequest):
    """Stream the assistant response as Server-Sent Events."""
    message = data.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    with conversations_lock:
        history = conversations.setdefault(data.session_id, [])
        history.append({"role": "user", "content": message})
        request_history = [item.copy() for item in history]

    def event_stream():
        full_reply = []
        try:
            for token in gemini_stream(request_history):
                full_reply.append(token)
                yield f"data: {json.dumps({'text': token})}\n\n"

            reply = "".join(full_reply).strip()
            if not reply:
                raise RuntimeError("Gemini returned an empty response.")
            with conversations_lock:
                current = conversations.setdefault(data.session_id, [])
                current.append({"role": "assistant", "content": reply})
                conversations[data.session_id] = current[-40:]
            yield "event: done\ndata: {}\n\n"
        except Exception as error:
            with conversations_lock:
                current = conversations.get(data.session_id, [])
                if current and current[-1] == {"role": "user", "content": message}:
                    current.pop()
            yield f"event: error\ndata: {json.dumps({'detail': str(error)})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/history/{session_id}")
async def get_history(session_id: str):
    with conversations_lock:
        return {
            "session_id": session_id,
            "messages": [item.copy() for item in conversations.get(session_id, [])],
        }


@app.delete("/api/history/{session_id}")
async def clear_history(session_id: str):
    with conversations_lock:
        conversations.pop(session_id, None)
    return {"message": "Conversation cleared.", "session_id": session_id}


HTML_PAGE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="theme-color" content="#10131b">
  <title>ChatbotX</title>
  <style>
    :root { color-scheme: dark; --bg:#10131b; --panel:#181d28; --line:#2a3242; --text:#eef2ff; --muted:#9aa6bd; --accent:#8b9cff; }
    * { box-sizing:border-box; }
    body { margin:0; min-height:100vh; background:radial-gradient(circle at 50% -20%,#26304c 0,transparent 42%),var(--bg); color:var(--text); font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif; display:flex; justify-content:center; }
    .app { width:min(900px,100%); min-height:100vh; display:flex; flex-direction:column; padding:22px 20px 18px; }
    header { display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid var(--line); padding:4px 0 18px; }
    .brand { display:flex; align-items:center; gap:12px; font-weight:750; font-size:19px; letter-spacing:.2px; }
    .logo { width:38px;height:38px;border-radius:13px;background:linear-gradient(135deg,#8b9cff,#b28cff);display:grid;place-items:center;color:#111827;font-weight:900; }
    .sub { color:var(--muted);font-size:12px;font-weight:450; }
    button { cursor:pointer; border:1px solid var(--line); background:#202737; color:var(--text); border-radius:11px; padding:9px 13px; font:inherit; }
    button:hover { border-color:#7185ef; }
    #messages { flex:1; width:100%; padding:26px 0; display:flex; flex-direction:column; gap:18px; }
    .welcome { margin:auto; text-align:center; max-width:520px; padding:35px 12px; }
    .welcome h1 { font-size:clamp(27px,5vw,39px);line-height:1.15;margin:0 0 12px; }
    .welcome p { color:var(--muted);margin:0; }
    .message { display:flex; gap:12px; max-width:86%; animation:appear .18s ease-out; }
    .message.user { align-self:flex-end; flex-direction:row-reverse; }
    .avatar { flex:0 0 31px;width:31px;height:31px;border-radius:10px;display:grid;place-items:center;background:#29334a;color:#b8c4ff;font-size:12px;font-weight:750; }
    .user .avatar { background:#34456e;color:#fff; }
    .bubble { padding:11px 15px;border:1px solid var(--line);border-radius:5px 15px 15px 15px;background:var(--panel);white-space:pre-wrap;overflow-wrap:anywhere; }
    .user .bubble { background:#293653;border-color:#3b4d73;border-radius:15px 5px 15px 15px; }
    .typing { color:var(--muted);font-style:italic; }
    .composer-wrap { border:1px solid var(--line);background:#181d28;border-radius:17px;padding:10px;box-shadow:0 15px 50px #0003; }
    form { display:flex;gap:10px;align-items:flex-end; }
    textarea { flex:1;resize:none;max-height:180px;min-height:45px;border:0;outline:0;background:transparent;color:var(--text);font:inherit;padding:10px 8px; }
    textarea::placeholder { color:#77839a; }
    #send { min-width:78px;background:var(--accent);color:#101525;border:0;font-weight:750;padding:11px 16px; }
    #send:disabled { opacity:.5;cursor:not-allowed; }
    .hint { text-align:center;color:#77839a;font-size:11px;padding:9px 0 0; }
    .error { color:#ff9caa; }
    @keyframes appear { from {opacity:0;transform:translateY(5px)} to {opacity:1;transform:translateY(0)} }
    @media(max-width:600px) { .app{padding:14px 12px}.message{max-width:96%}header{padding-bottom:13px} }
  </style>
</head>
<body>
  <main class="app">
    <header>
      <div class="brand"><div class="logo">X</div><div>ChatbotX<div class="sub">A simple AI assistant</div></div></div>
      <button id="clear" type="button">New chat</button>
    </header>
    <section id="messages" aria-live="polite">
      <div class="welcome" id="welcome"><h1>What can I help you with?</h1><p>Ask a question, explore an idea, or work through a problem.</p></div>
    </section>
    <div class="composer-wrap">
      <form id="chat-form">
        <textarea id="prompt" rows="1" placeholder="Message ChatbotX..." autocomplete="off" required></textarea>
        <button id="send" type="submit">Send ↑</button>
      </form>
      <div class="hint">Enter to send · Shift + Enter for a new line</div>
    </div>
  </main>
  <script>
    const messages = document.getElementById("messages");
    const form = document.getElementById("chat-form");
    const input = document.getElementById("prompt");
    const send = document.getElementById("send");
    let sessionId = localStorage.getItem("chatbotx_session") || crypto.randomUUID();
    localStorage.setItem("chatbotx_session", sessionId);

    function addMessage(role, content, extraClass = "") {
      document.getElementById("welcome")?.remove();
      const row = document.createElement("div");
      row.className = "message " + role + " " + extraClass;
      const avatar = document.createElement("div");
      avatar.className = "avatar";
      avatar.textContent = role === "user" ? "YOU" : "AI";
      const bubble = document.createElement("div");
      bubble.className = "bubble";
      bubble.textContent = content;
      row.append(avatar, bubble);
      messages.appendChild(row);
      messages.scrollTop = messages.scrollHeight;
      return row;
    }

    async function loadHistory() {
      try {
        const response = await fetch("/api/history/" + encodeURIComponent(sessionId));
        const data = await response.json();
        data.messages.forEach(item => addMessage(item.role, item.content));
      } catch (_) {}
    }

    form.addEventListener("submit", async event => {
      event.preventDefault();
      const message = input.value.trim();
      if (!message || send.disabled) return;
      addMessage("user", message);
      input.value = "";
      input.style.height = "auto";
      send.disabled = true;
      const typing = addMessage("assistant", "ChatbotX is thinking...", "typing");
      try {
        const response = await fetch("/api/chat/stream", {
          method:"POST",
          headers:{"Content-Type":"application/json"},
          body:JSON.stringify({session_id:sessionId,message})
        });
        if (!response.ok) {
          const errorData = await response.json();
          throw new Error(errorData.detail || "Something went wrong.");
        }
        const bubble = typing.querySelector(".bubble");
        bubble.textContent = "";
        typing.classList.remove("typing");
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (true) {
          const {value, done} = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, {stream:true});
          const events = buffer.split("\n\n");
          buffer = events.pop();
          for (const eventText of events) {
            const dataLine = eventText.split("\n").find(line => line.startsWith("data:"));
            if (!dataLine) continue;
            const payload = JSON.parse(dataLine.slice(5).trim());
            if (eventText.startsWith("event: error")) {
              throw new Error(payload.detail || "AI response failed.");
            }
            if (payload.text) {
              bubble.textContent += payload.text;
              messages.scrollTop = messages.scrollHeight;
            }
          }
        }
        if (!bubble.textContent) throw new Error("The AI returned an empty response.");
      } catch (error) {
        typing.remove();
        addMessage("assistant", error.message, "error");
      } finally {
        send.disabled = false;
        input.focus();
      }
    });

    document.getElementById("clear").addEventListener("click", async () => {
      await fetch("/api/history/" + encodeURIComponent(sessionId), {method:"DELETE"});
      sessionId = crypto.randomUUID();
      localStorage.setItem("chatbotx_session", sessionId);
      messages.innerHTML = '<div class="welcome" id="welcome"><h1>What can I help you with?</h1><p>Ask a question, explore an idea, or work through a problem.</p></div>';
      input.focus();
    });

    input.addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        form.requestSubmit();
      }
    });
    input.addEventListener("input", () => {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 180) + "px";
    });
    loadHistory();
  </script>
</body>
</html>
"""
