import psycopg2
import json

conn = psycopg2.connect(dbname="chatbot", user="chatbot_user", password="postgres_password", host="localhost", port=5432)
cur = conn.cursor()
cur.execute("SELECT id, user_id, title, messages FROM conversations;")
rows = cur.fetchall()

for idx, r in enumerate(rows):
    print(f"\n=== CONVERSATION {idx+1} ===")
    print("ID:", r[0])
    print("User ID:", r[1])
    print("Title:", r[2])
    print("Messages Type:", type(r[3]))
    msgs = r[3]
    if isinstance(msgs, str):
        msgs = json.loads(msgs)
    print("Number of messages:", len(msgs))
    for m_idx, msg in enumerate(msgs):
        print(f"  Msg {m_idx+1} keys:", msg.keys() if isinstance(msg, dict) else type(msg))
        if isinstance(msg, dict):
            for k, v in msg.items():
                print(f"    {k}: {type(v)} (len/val: {len(str(v)) if isinstance(v, (str, list, dict)) else v})")

cur.close()
conn.close()
