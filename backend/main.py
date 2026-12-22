import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from config import settings
from database import Base, engine, get_db
from ml.embedding_service import get_bi_encoder, get_cross_encoder
from ml.faiss_service import faiss_service
from ml.knowledge_service import knowledge_service
from ml.sentiment import get_sentiment_pipeline
from models import ensure_indexes
from routers import analytics, auth, listening, playlists, songs

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the models now so the first playlist request does not pay the multi-second load.
    logger.info("Loading embedding, reranker and sentiment models")
    get_bi_encoder()
    get_cross_encoder()
    get_sentiment_pipeline()
    Base.metadata.create_all(bind=engine)
    ensure_indexes(engine)  # indexes added after a database was first created
    logger.info("MoodBeats API is ready")
    yield


app = FastAPI(title="MoodBeats API", version="6.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(songs.router)
app.include_router(playlists.router)
app.include_router(analytics.router)
app.include_router(listening.router)


@app.get("/")
def root():
    return {"status": "online", "message": "Welcome to MoodBeats API (Feedback Loop + Taste Profile + PyTorch RAG)"}


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    """Readiness check: the database answers a query, plus which optional search assets loaded.

    Returns 503 when the database is unreachable, so a load balancer can take the instance out."""
    try:
        db.execute(text("SELECT 1"))
        database_ok = True
    except Exception:
        logger.exception("Health check: database query failed")
        database_ok = False

    body = {
        "status": "ok" if database_ok else "unavailable",
        "database": database_ok,
        "faiss_index_loaded": bool(faiss_service.is_loaded),
        "knowledge_base_loaded": bool(knowledge_service.is_loaded),
    }
    return JSONResponse(body, status_code=200 if database_ok else 503)
