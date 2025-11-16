import asyncio
from datetime import datetime
from sqlalchemy.orm import Session
from app.db import SessionLocal
from app.models_bridge import ResourceGenerator, TeamResourceInventory, Event
# app/game_loop.py

import logging
logger = logging.getLogger(__name__)

def start_global_loop():
    logger.info("[GameLoop] (disabled) No-op loop running.")
    return


#TICK_INTERVAL = 60  # seconds

#async def game_loop():
#    """Global background loop. Checks for active events and runs resource updates."""
#    print("[GameLoop] Global loop online...")

#    while True:
#        try:
#            db: Session = SessionLocal()
#            now = datetime.utcnow()

            # Fetch active events
#            active_events = db.query(Event).filter(Event.is_active == True).all()
#            if not active_events:
#                print("[GameLoop] No active events - sleeping.")
#                db.close()
#                await asyncio.sleep(TICK_INTERVAL)
#                continue

#            for event in active_events:
#                print(f"[GameLoop] Processing active event: {event.name}")
#
                # Process resource generators linked to active event targets
#                generators = db.query(ResourceGenerator).filter(ResourceGenerator.is_active == True).all()

#                for gen in generators:
#                    inv = db.query(TeamResourceInventory).filter(
#                        TeamResourceInventory.team_id == gen.controlled_by_team_id,
#                        TeamResourceInventory.resource_type_id == gen.resource_type_id
#                    ).first()

#                    if inv:
#                        generated = (gen.current_rate or 0) / 60.0  # per-minute tick
#                        inv.current_amount += generated
#                        inv.total_generated += generated
#                        inv.last_updated = now
#                        print(f"[GameLoop] +{generated:.2f} units -> Team {inv.team_id}")
#
#            db.commit()
#            db.close()
#
#        except Exception as e:
#            print(f"[GameLoop Error] {e}")
#
#        await asyncio.sleep(TICK_INTERVAL)

