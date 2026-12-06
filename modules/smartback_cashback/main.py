import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

try:
    from .database import init_db
    from .router import router as cashback_router
except (ImportError, ValueError):
    from database import init_db
    from router import router as cashback_router

# Initialize database schema
init_db()

app = FastAPI(
    title="SmartBack Cashback & Loyalty Engine",
    description="ERP Module for Multi-Merchant Affiliate Deep-Linking, SmartPoints Loyalty, LINE Claims, and Gamified Rewards",
    version="2.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(cashback_router)

if __name__ == "__main__":
    uvicorn.run("modules.smartback_cashback.main:app", host="127.0.0.1", port=8765, reload=True)
