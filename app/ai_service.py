
import os
import asyncio
from dotenv import load_dotenv
from google import genai
from google.genai import errors

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY is missing!")

client = genai.Client(api_key=api_key)

# Models can be changed without editing Python code
PRIMARY_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.8-flash"
)

FALLBACK_MODEL = os.getenv(
    "GEMINI_FALLBACK_MODEL",
    ""
)


async def generate_ai_response(chat_history):

    prompt = """
You are ChatbotX, a helpful and friendly AI assistant.
Answer clearly and accurately.

Conversation:
"""

    for message in chat_history:
        prompt += f"\n{message['role']}: {message['content']}"

    prompt += "\nassistant:"

    models = [PRIMARY_MODEL]

    if FALLBACK_MODEL and FALLBACK_MODEL != PRIMARY_MODEL:
        models.append(FALLBACK_MODEL)

    for model in models:

        for attempt in range(3):
            try:
                response = await client.aio.models.generate_content(
                    model=model,
                    contents=prompt
                )

                if response.text:
                    return response.text

                raise RuntimeError("AI returned an empty response")

            except errors.ServerError as error:
                if getattr(error, "code", None) != 503:
                    raise

                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)

                else:
                    print(f"{model} unavailable after retries")

    raise RuntimeError(
        "All configured AI models are temporarily unavailable."
    )

async def generate_ai_response_stream(chat_history):

    prompt = """
You are ChatbotX, a helpful and friendly AI assistant.
Answer clearly and accurately.

Conversation:
"""

    for message in chat_history:
        prompt += f"\n{message['role']}: {message['content']}"

    prompt += "\nassistant:"

    models = [PRIMARY_MODEL]

    if FALLBACK_MODEL and FALLBACK_MODEL != PRIMARY_MODEL:
        models.append(FALLBACK_MODEL)

    for model in models:

        for attempt in range(3):

            received_text = False

            try:
                response_stream = await client.aio.models.generate_content_stream(
                    model=model,
                    contents=prompt
                )

                async for chunk in response_stream:

                    if chunk.text:
                        received_text = True
                        yield chunk.text

                if not received_text:
                    raise RuntimeError("AI returned an empty response")

                return

            except errors.ServerError as error:

                # Do not retry after sending partial response
                if received_text:
                    raise

                if getattr(error, "code", None) != 503:
                    raise

                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)

                else:
                    print(f"{model} unavailable after retries")

    raise RuntimeError(
        "All configured AI models are temporarily unavailable."
    )
