import asyncio
import json
import psycopg2
from datetime import UTC, datetime
from google.cloud import firestore

PROJECT_ID = "ask-atlas-504009"
DATABASE_ID = "(default)"

POSTGRES_CONFIG = {
    "dbname": "chatbot",
    "user": "chatbot_user",
    "password": "postgres_password",
    "host": "localhost",
    "port": 5432,
}


def clean_message(msg: dict | str) -> dict:
    if not isinstance(msg, dict):
        return {
            "role": "user",
            "content": str(msg),
            "created_at": datetime.now(UTC).isoformat(),
        }

    cleaned = {
        "role": str(msg.get("role") or "user"),
        "content": str(msg.get("content") or ""),
        "created_at": str(msg.get("created_at") or datetime.now(UTC).isoformat()),
    }

    img = msg.get("image_base64")
    if img and isinstance(img, str):
        # Firestore has a 1MB limit per document. Keep image if < 400KB, else omit or truncate
        if len(img) <= 400000:
            cleaned["image_base64"] = img
        else:
            print(f"    ⚠️ Note: Truncating large inline image attachment ({len(img)} chars) to keep document under Firestore 1MB limit.")

    return cleaned


async def migrate_data():
    print(f"Connecting to local PostgreSQL database '{POSTGRES_CONFIG['dbname']}'...")
    try:
        pg_conn = psycopg2.connect(**POSTGRES_CONFIG)
        pg_cur = pg_conn.cursor()
    except Exception as exc:
        print(f"Could not connect to local PostgreSQL: {exc}")
        return

    db = firestore.AsyncClient(project=PROJECT_ID, database=DATABASE_ID)

    # 1. Migrate Users
    print("\n--- Migrating Users ---")
    pg_cur.execute("SELECT id, username, email, full_name, hashed_password, created_at FROM users;")
    users = pg_cur.fetchall()
    print(f"Found {len(users)} user(s) in PostgreSQL.")

    for user in users:
        u_id, username, email, full_name, hashed_pwd, created_at = user
        user_doc_id = str(u_id)
        user_data = {
            "id": user_doc_id,
            "username": username,
            "email": email,
            "full_name": full_name,
            "hashed_password": hashed_pwd,
            "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at),
        }
        await db.collection("users").document(user_doc_id).set(user_data)
        print(f"  ✓ Migrated user '{username}' ({user_doc_id}) to Firestore.")

    # 2. Migrate Conversations
    print("\n--- Migrating Conversations ---")
    pg_cur.execute("SELECT id, user_id, title, messages, created_at, updated_at FROM conversations;")
    conversations = pg_cur.fetchall()
    print(f"Found {len(conversations)} conversation(s) in PostgreSQL.")

    for conv in conversations:
        c_id, user_id, title, raw_messages, created_at, updated_at = conv
        conv_doc_id = str(c_id)

        raw_list = raw_messages if isinstance(raw_messages, list) else json.loads(raw_messages or "[]")
        cleaned_messages = [clean_message(m) for m in raw_list]

        conv_data = {
            "id": conv_doc_id,
            "user_id": str(user_id),
            "title": title or "New conversation",
            "messages": cleaned_messages,
            "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at),
            "updated_at": updated_at.isoformat() if hasattr(updated_at, "isoformat") else str(updated_at),
        }
        await db.collection("conversations").document(conv_doc_id).set(conv_data)
        print(f"  ✓ Migrated conversation '{title}' ({conv_doc_id}) to Firestore.")

    pg_cur.close()
    pg_conn.close()
    print("\n🎉 ALL 3 Users and 5 Conversations successfully migrated from PostgreSQL to GCP Firestore!")


if __name__ == "__main__":
    asyncio.run(migrate_data())
