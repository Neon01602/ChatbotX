from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(
    title="ChatbotX API",
    description="A simple chatbot API with interactive Swagger documentation.",
    version="1.0.0",
)


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: str


@app.get("/")
def home():
    return {"message": "ChatbotX API is running", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    # Demo response: connect your existing chatbot/LLM logic here.
    return {"reply": f"You said: {request.message}"}
