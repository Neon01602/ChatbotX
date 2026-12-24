
import asyncio
from app.database import client, database

async def test_connection():
    try:
        await client.admin.command("ping")
        print("MongoDB Connected Successfully!")
        print("Database:", database.name)

    except Exception as error:
        print("Connection Failed:", repr(error))

    finally:
        await client.close()

asyncio.run(test_connection())
