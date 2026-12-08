from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import Base, engine
from ml.embedding_service import get_bi_encoder, get_cross_encoder
from ml.sentiment import get_sentiment_pipeline
from models import ensure_indexes
from routers import analytics, auth, listening, playlists, songs


# Lifespan: Pre-warm PyTorch Neural Models into RAM on server startup
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Pre-warming PyTorch Neural Models into RAM...")
    get_bi_encoder()  # Pre-loads all-MiniLM-L6-v2
    get_cross_encoder()  # Pre-loads ms-marco Cross-Encoder
    get_sentiment_pipeline()  # Pre-loads DistilBERT
    Base.metadata.create_all(bind=engine)
    ensure_indexes(engine)  # indexes added after a database was first created
    print("MoodBeats PyTorch RAG API is ready!")
    yield


app = FastAPI(title="MoodBeats API", version="6.0.0", lifespan=lifespan)

# Enable CORS for Vue 3 frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth.router)
app.include_router(songs.router)
app.include_router(playlists.router)
app.include_router(analytics.router)
app.include_router(listening.router)


@app.get("/")
def root():
    return {"status": "online", "message": "Welcome to MoodBeats API (Feedback Loop + Taste Profile + PyTorch RAG)"}
