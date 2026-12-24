from app.ai_service import generate_ai_response, generate_ai_response_stream
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from app.database import conversations_collection, messages_collection
from datetime import datetime, timezone
from bson import ObjectId
import time
router = APIRouter()


# 1. Create a new conversation
@router.post("/conversations")
async def create_conversation():
    conversation = {
        "title": "New Chat",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }

    result = await conversations_collection.insert_one(conversation)

    return {
        "message": "Conversation created successfully",
        "conversation_id": str(result.inserted_id)
    }


# 2. Save a message
@router.post("/messages")
async def save_message(data: dict):

    conversation_id = data.get("conversation_id")
    role = data.get("role")
    content = data.get("content")

    if not conversation_id or not role or not content:
        raise HTTPException(
            status_code=400,
            detail="conversation_id, role and content are required"
        )

    if role not in ["user", "assistant"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid role"
        )

    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid conversation ID"
        )

    conversation = await conversations_collection.find_one(
        {"_id": ObjectId(conversation_id)}
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    message = {
        "conversation_id": ObjectId(conversation_id),
        "role": role,
        "content": content,
        "created_at": datetime.now(timezone.utc)
    }

    result = await messages_collection.insert_one(message)

    await conversations_collection.update_one(
        {"_id": ObjectId(conversation_id)},
        {"$set": {"updated_at": datetime.now(timezone.utc)}}
    )

    return {
        "message": "Message saved successfully",
        "message_id": str(result.inserted_id)
    }


# Get all previous conversations
@router.get("/conversations")
async def get_all_conversations():

    cursor = conversations_collection.find().sort(
        "updated_at", -1
    ).limit(50)

    conversations = []

    async for conversation in cursor:

        first_message = await messages_collection.find_one(
            {
                "conversation_id": conversation["_id"],
                "role": "user"
            },
            sort=[("created_at", 1)]
        )

        title = "New Chat"

        if first_message:
            title = first_message["content"][:35]

        conversations.append({
            "conversation_id": str(conversation["_id"]),
            "title": title,
            "updated_at": conversation.get("updated_at")
        })

    return {
        "conversations": conversations
    }

# 3. Get conversation history
@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str):

    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid conversation ID"
        )

    conversation = await conversations_collection.find_one(
        {"_id": ObjectId(conversation_id)}
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    cursor = messages_collection.find(
        {"conversation_id": ObjectId(conversation_id)}
    ).sort("created_at", 1)

    messages = await cursor.to_list(length=500)

    return {
        "conversation_id": conversation_id,
        "title": conversation["title"],
        "messages": [
            {
                "role": msg["role"],
                "content": msg["content"],
                "created_at": msg["created_at"]
            }
            for msg in messages
        ]
    }


# 4. Chat with AI
@router.post("/chat/{conversation_id}")
async def chat_with_ai(conversation_id: str, data: dict):

    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid conversation ID"
        )

    user_message = data.get("content")

    if not isinstance(user_message, str) or not user_message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message content is required"
        )

    conversation = await conversations_collection.find_one(
        {"_id": ObjectId(conversation_id)}
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    # Save user message
    await messages_collection.insert_one({
        "conversation_id": ObjectId(conversation_id),
        "role": "user",
        "content": user_message.strip(),
        "created_at": datetime.now(timezone.utc)
    })

    # Get recent conversation history
    cursor = messages_collection.find(
        {"conversation_id": ObjectId(conversation_id)}
    ).sort("created_at", -1).limit(20)

    history = await cursor.to_list(length=20)
    history.reverse()

    chat_history = [
        {
            "role": message["role"],
            "content": message["content"]
        }
        for message in history
    ]

    try:
        # Generate AI response
        start_time = time.perf_counter()

        ai_reply = await generate_ai_response(chat_history)

        elapsed = time.perf_counter() - start_time

        print(f"Gemini response time: {elapsed:.2f} seconds")

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"AI service error: {str(error)}"
        )

    # Save AI response
    await messages_collection.insert_one({
        "conversation_id": ObjectId(conversation_id),
        "role": "assistant",
        "content": ai_reply,
        "created_at": datetime.now(timezone.utc)
    })

    # Update conversation timestamp
    await conversations_collection.update_one(
        {"_id": ObjectId(conversation_id)},
        {"$set": {"updated_at": datetime.now(timezone.utc)}}
    )

    return {
        "user_message": user_message,
        "ai_response": ai_reply,
        "conversation_id": conversation_id
    }

# 5. Streaming Chat with AI
@router.post("/chat/{conversation_id}/stream")
async def chat_with_ai_stream(conversation_id: str, data: dict):

    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid conversation ID"
        )

    user_message = data.get("content")

    if not isinstance(user_message, str) or not user_message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message content is required"
        )

    conversation = await conversations_collection.find_one(
        {"_id": ObjectId(conversation_id)}
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    # Save user message
    await messages_collection.insert_one({
        "conversation_id": ObjectId(conversation_id),
        "role": "user",
        "content": user_message.strip(),
        "created_at": datetime.now(timezone.utc)
    })

    # Get recent conversation history
    cursor = messages_collection.find(
        {"conversation_id": ObjectId(conversation_id)}
    ).sort("created_at", -1).limit(20)

    history = await cursor.to_list(length=20)
    history.reverse()

    chat_history = [
        {
            "role": message["role"],
            "content": message["content"]
        }
        for message in history
    ]

    # Generate and stream AI response
    async def generate_stream():

        full_response = ""

        try:
            start_time = time.perf_counter()

            async for chunk in generate_ai_response_stream(chat_history):

                full_response += chunk
                yield chunk

            elapsed = time.perf_counter() - start_time

            print(f"Gemini streaming time: {elapsed:.2f} seconds")

            # Save complete AI response
            if full_response:
                await messages_collection.insert_one({
                    "conversation_id": ObjectId(conversation_id),
                    "role": "assistant",
                    "content": full_response,
                    "created_at": datetime.now(timezone.utc)
                })

                await conversations_collection.update_one(
                    {"_id": ObjectId(conversation_id)},
                    {
                        "$set": {
                            "updated_at": datetime.now(timezone.utc)
                        }
                    }
                )

        except Exception as error:
            print(f"Streaming error: {error}")
            yield "\n\nSorry, something went wrong while generating the response."

    return StreamingResponse(
        generate_stream(),
        media_type="text/plain"
    )
