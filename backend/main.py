import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import Base, engine
from ml.embedding_service import get_bi_encoder, get_cross_encoder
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
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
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
