import json
import logging
from datetime import UTC, datetime

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import ListeningEvent, Song, User
from schemas import (
    HistoryItem,
    ListeningEventRequest,
    ListeningEventResponse,
    TasteProfileResponse,
)
from utils.auth import get_current_user

router = APIRouter(prefix="/api/listening", tags=["Listening Feedback"])
logger = logging.getLogger(__name__)

# The taste vector is recomputed on every Nth event a user records, not on each one.
TASTE_RECOMPUTE_INTERVAL = 10


@router.post("/event", response_model=ListeningEventResponse)
def record_listening_event(
    payload: ListeningEventRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record a play, skip, save, or unsave event."""
    song = (
        db.query(Song)
        .filter(
            Song.id == payload.song_id,
            Song.user_id == current_user.id,
        )
        .first()
    )
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")

    event = ListeningEvent(
        user_id=current_user.id,
        song_id=payload.song_id,
        event_type=payload.event_type,
        duration_listened=payload.duration_listened,
    )
    db.add(event)

    # Counters are incremented in SQL: read-modify-write in Python lost one of two events that
    # arrived together (a skip and the next track's play, or two open tabs).
    changes: dict = {}
    if payload.event_type == "play":
        changes = {
            Song.play_count: Song.play_count + 1,
            Song.last_played_at: datetime.now(UTC).replace(tzinfo=None),
            Song.total_listen_sec: Song.total_listen_sec + payload.duration_listened,
        }
    elif payload.event_type == "skip":
        changes = {
            Song.skip_count: Song.skip_count + 1,
            Song.total_listen_sec: Song.total_listen_sec + payload.duration_listened,
        }
    elif payload.event_type in ("save", "unsave"):
        changes = {Song.saved: payload.event_type == "save"}
    db.query(Song).filter(Song.id == song.id).update(changes, synchronize_session=False)
    db.commit()
    db.refresh(song)

    # Counted per user: the global event id would recompute on other users' activity.
    user_events = db.query(func.count(ListeningEvent.id)).filter(ListeningEvent.user_id == current_user.id).scalar()
    message = ""
    if user_events % TASTE_RECOMPUTE_INTERVAL == 0:
        _recompute_taste_vector(current_user, db)
        message = f"Taste vector recomputed (after {user_events} events)"

    return ListeningEventResponse(
        play_count=song.play_count,
        skip_count=song.skip_count,
        saved=song.saved,
        message=message,
    )


@router.get("/history", response_model=list[HistoryItem])
def get_listening_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=500),
):
    """Return the user's most recent listening events with song details.

    Events whose song has since been deleted are skipped; one such event used to fail the
    whole response, because every history item must carry its song."""
    events = (
        db.query(ListeningEvent)
        .join(Song, ListeningEvent.song_id == Song.id)
        .filter(ListeningEvent.user_id == current_user.id)
        .order_by(desc(ListeningEvent.created_at), desc(ListeningEvent.id))
        .limit(limit)
        .all()
    )
    return events


@router.get("/taste", response_model=TasteProfileResponse)
def get_taste_profile(current_user: User = Depends(get_current_user)):
    """Whether the user has a taste vector biasing their playlists, and when it was last computed.

    songs_used is not stored, so it is null here; POST /taste/recompute reports it."""
    return TasteProfileResponse(has_taste=bool(current_user.taste_vector), updated_at=current_user.taste_updated_at)


@router.post("/taste/recompute", response_model=TasteProfileResponse)
def recompute_taste_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Rebuild the taste vector now instead of waiting for the next automatic recompute."""
    return _recompute_taste_vector(current_user, db)


def _recompute_taste_vector(user: User, db: Session) -> TasteProfileResponse:
    """Average the embeddings of the most played songs (topped up with saved ones) into a unit vector.

    Only songs actually played count: ranking the whole library by play count filled the profile
    with never-played songs whenever fewer than TASTE_HISTORY_LIMIT had been played, so the taste
    vector drifted to the library average and the saved-songs fallback never ran."""
    top_songs = (
        db.query(Song)
        .filter(Song.user_id == user.id, Song.embedding.isnot(None), Song.play_count > 0)
        .order_by(desc(Song.play_count), Song.id)
        .limit(settings.TASTE_HISTORY_LIMIT)
        .all()
    )

    if len(top_songs) < 5:
        saved_songs = (
            db.query(Song)
            .filter(Song.user_id == user.id, Song.embedding.isnot(None), Song.saved)
            .order_by(Song.id)
            .all()
        )
        seen_ids = {s.id for s in top_songs}
        for s in saved_songs:
            if s.id not in seen_ids:
                top_songs.append(s)
            if len(top_songs) >= settings.TASTE_HISTORY_LIMIT:
                break

    if not top_songs:
        user.taste_vector = None
        user.taste_updated_at = None
        db.commit()
        return TasteProfileResponse(has_taste=False, songs_used=0)

    vectors = []
    for song in top_songs:
        try:
            vectors.append(np.array(json.loads(song.embedding), dtype=np.float32))
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    if vectors:
        # Embeddings of different sizes (a model change) cannot be averaged: keep the common one.
        dims = [v.shape for v in vectors]
        common = max(set(dims), key=dims.count)
        vectors = [v for v in vectors if v.shape == common]

    if not vectors:
        user.taste_vector = None
        user.taste_updated_at = None
        db.commit()
        return TasteProfileResponse(has_taste=False, songs_used=0)

    mean = np.mean(vectors, axis=0)
    norm = float(np.linalg.norm(mean))
    # Unit length, like the query embedding it is blended with: the mean of unit vectors is
    # shorter, which silently shrank the effective TASTE_WEIGHT.
    taste = (mean / norm if norm > 0 else mean).tolist()
    user.taste_vector = json.dumps(taste)
    user.taste_updated_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()

    logger.info("Taste vector recomputed for user %s from %d songs", user.id, len(vectors))
    return TasteProfileResponse(
        has_taste=True,
        songs_used=len(vectors),
        updated_at=user.taste_updated_at,
    )
