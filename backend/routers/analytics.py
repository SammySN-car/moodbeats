from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, func, not_
from sqlalchemy.orm import Session

from database import get_db
from models import Song, User
from schemas import SongResponse
from utils.auth import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/mood-distribution")
def get_mood_distribution(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    results = db.query(Song.mood, func.count(Song.id)).filter(Song.user_id == current_user.id).group_by(Song.mood).all()
    return {mood: count for mood, count in results if mood}


@router.get("/mood-map")
def get_mood_map(
    per_mood: int = Query(default=120, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """A random sample of analysed songs for each mood, to plot valence against energy.

    Only the plotted fields are returned. Songs still at the unanalysed 0.5 / 0.5 default are
    left out, so the map shows measured songs only."""
    analysed = and_(
        Song.valence.isnot(None),
        Song.energy.isnot(None),
        not_(and_(Song.valence == 0.5, Song.energy == 0.5)),
    )
    moods = [
        mood
        for (mood,) in db.query(Song.mood)
        .filter(Song.user_id == current_user.id, Song.mood.isnot(None))
        .distinct()
        .all()
    ]
    points = []
    for mood in moods:
        rows = (
            db.query(Song.id, Song.valence, Song.energy, Song.mood)
            .filter(Song.user_id == current_user.id, Song.mood == mood, analysed)
            .order_by(func.random())
            .limit(per_mood)
            .all()
        )
        points.extend(
            {"id": song_id, "valence": round(valence, 3), "energy": round(energy, 3), "mood": song_mood}
            for song_id, valence, energy, song_mood in rows
        )
    return points


@router.get("/stats")
def get_library_stats(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    total_songs = db.query(Song).filter(Song.user_id == current_user.id).count()
    avg_tempo = db.query(func.avg(Song.tempo)).filter(Song.user_id == current_user.id).scalar() or 0.0
    avg_energy = db.query(func.avg(Song.energy)).filter(Song.user_id == current_user.id).scalar() or 0.0

    return {
        "total_songs": total_songs,
        "avg_tempo_bpm": round(float(avg_tempo), 1),
        "avg_energy_pct": round(float(avg_energy) * 100, 1),
    }


_TOP_SONG_COLUMNS = {
    "plays": Song.play_count,
    "skips": Song.skip_count,
    "listen_time": Song.total_listen_sec,
}


@router.get("/top-songs", response_model=list[SongResponse])
def get_top_songs(
    by: Literal["plays", "skips", "listen_time"] = "plays",
    limit: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The user's most played, most skipped, or longest listened songs. Songs with a zero count are left out."""
    column = _TOP_SONG_COLUMNS[by]
    return (
        db.query(Song)
        .filter(Song.user_id == current_user.id, column > 0)
        .order_by(column.desc(), Song.id)
        .limit(limit)
        .all()
    )
