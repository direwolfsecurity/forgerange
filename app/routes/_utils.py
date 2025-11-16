# /opt/forgerange/app/routes/_utils.py
from sqlalchemy.orm import Session
from app.db import SessionLocal   # ✅ fix here

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

