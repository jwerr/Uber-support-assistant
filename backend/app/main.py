from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db
from app.routers import chat, health, support, trips
from app.seed_data import seed

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed()  # idempotent — no-ops if data already exists
    yield


app = FastAPI(
    title="Uber AI Customer-Support Agent",
    description=(
        "Agentic support system that classifies rider/customer complaints, "
        "retrieves trip/order data, searches support policy via RAG, and "
        "recommends or auto-resolves an action — escalating high-risk cases "
        "to a human, similar in spirit to Uber's COTA system."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    # No cookies/auth tokens are used, so a wildcard origin is safe here and
    # avoids CORS failures from the exact hostname you happen to load the
    # frontend from (localhost vs 0.0.0.0 vs 127.0.0.1 vs a LAN IP).
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(support.router)
app.include_router(trips.router)
app.include_router(chat.router)
