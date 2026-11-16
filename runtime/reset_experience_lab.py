#!/usr/bin/env python3

import os
import sys

import psycopg2
from dotenv import load_dotenv

load_dotenv()

# The experience to reset: first argument, else FORGERANGE_RESET_EXPERIENCE_ID,
# else the original lab experience. The database comes from POSTGRES_URL
# (.env) — no host or password is written into this file.
EXPERIENCE_ID = (
    (sys.argv[1] if len(sys.argv) > 1 else None)
    or os.getenv("FORGERANGE_RESET_EXPERIENCE_ID")
    or "4400c6d6-f33c-470e-a1c1-97976f8dcb81"
)
DATABASE_URL = os.getenv("POSTGRES_URL")

if not DATABASE_URL:
    sys.exit("POSTGRES_URL must be set (see .env.example).")


def main():
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    cur = conn.cursor()

    try:
        print("\n--- ForgeRange Lab Reset ---")
        print(f"Experience: {EXPERIENCE_ID}\n")

        cur.execute("""
            SELECT id, participant_id
            FROM experience_sessions
            WHERE experience_id = %s
            ORDER BY created_at DESC
        """, (EXPERIENCE_ID,))

        rows = cur.fetchall()
        sessions = [str(row[0]) for row in rows]

        if not sessions:
            print("No sessions found.")
            conn.commit()
            return

        print(f"Found {len(sessions)} sessions")
        for session_id, participant_id in rows:
            print(f"  session={session_id} participant={participant_id}")

        cur.execute("""
            UPDATE network_bridges
            SET
                allocated_session_id = NULL,
                state = 'available'
            WHERE allocated_session_id = ANY(%s::uuid[])
        """, (sessions,))
        print(f"Bridges released: {cur.rowcount}")

        cur.execute("""
            DELETE FROM experience_sessions
            WHERE id = ANY(%s::uuid[])
        """, (sessions,))
        print(f"Sessions removed: {cur.rowcount}")

        conn.commit()
        print("\nLab reset complete.\n")

    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()