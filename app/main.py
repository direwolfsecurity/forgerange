from fastapi import Depends, FastAPI
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from app.db import get_db

# ----------------------------------------
# Import ONLY the routes that actually exist
# ----------------------------------------

from app.routes import auth
from app.routes import users
from app.routes import user_admin
from app.routes import event
from app.routes import target as target_routes
from app.routes import proxmox
from app.routes import auth_me
from app.routes import organizations


#from app.routes import router_device
#from app.routes import resource_type
#from app.routes import resource_generator
#from app.routes import bank_account
#from app.routes import transaction
#from app.routes import team_resource_inventory
#from app.routes import resource_transaction
#from app.routes import service_check_log
#from app.routes import chat_message

# NEW anchor route
from app.routes import anchors as anchor_routes

# (team and submission might still exist; keep if present)
from app.routes import teams
from app.routes import submission

# ----------------------------------------

app = FastAPI(title="ForgeRange Backend", version="2.2")

# ----------------------------------------
# CORS
# ----------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://192.168.100.202:3000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------------
# ROUTES
# ----------------------------------------
# ----------------------------------------
# ROUTES
# ----------------------------------------

# Put ALL API routes under /api
app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(teams.router, prefix="/api/teams", tags=["Teams"])
app.include_router(anchor_routes.router, prefix="/api/anchors", tags=["Anchors"])
app.include_router(event.router, prefix="/api/events", tags=["Events"])
app.include_router(target_routes.router, prefix="/api/targets", tags=["Targets"])
app.include_router(proxmox.router, prefix="/api/proxmox", tags=["Proxmox"])
app.include_router(organizations.router, prefix="/api/orgs", tags=["Organizations"])

#app.include_router(router_device.router, prefix="/api/router-devices")
#app.include_router(resource_type.router, prefix="/api/resource-types")
#app.include_router(resource_generator.router, prefix="/api/generators")
#app.include_router(bank_account.router, prefix="/api/bank")
#app.include_router(transaction.router, prefix="/api/transactions")
#app.include_router(team_resource_inventory.router, prefix="/api/team-inventory")
#app.include_router(resource_transaction.router, prefix="/api/resource-tx")
#app.include_router(service_check_log.router, prefix="/api/check-logs")
#app.include_router(chat_message.router, prefix="/api/chat")
#app.include_router(user_admin.router, prefix="/api/admin")
#app.include_router(submission.router, prefix="/api/submissions")
app.include_router(auth_me.router, prefix="/api/auth", tags=["Auth"])



# ----------------------------------------
# Health
# ----------------------------------------
@app.get("/")
def root():
    return {"status": "ForgeRange backend online"}

@app.get("/health", tags=["System"])
def health_check(db=Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "reachable"}
    except Exception as e:
        return {"status": "degraded", "db_error": str(e)}

