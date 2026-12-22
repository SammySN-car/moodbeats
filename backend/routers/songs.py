import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import get_db
from ml.embedding_service import get_text_embedding_tensor
from ml.knowledge_service import knowledge_service
from ml.lyrics_fetcher import fetch_lyrics
from ml.sentiment import analyze_sentiment
from models import Song, User
from schemas import SongResponse, SpotifyImportRequest, SpotifySearchResult, iTunesImportRequest
from utils.auth import get_current_user
from utils.spotify import (
    fetch_spotify_track_info,
    find_youtube_video_id,
    parse_track_id,
    search_artist_discography,
    search_itunes,
    search_spotify_tracks,
)

router = APIRouter(prefix="/api/songs", tags=["Songs"])


@router.get("/youtube-id")
def get_youtube_id(title: str, artist: str | None = "", current_user: User = Depends(get_current_user)):
    """Find official audio on YouTube via yt-dlp."""
    vid = find_youtube_video_id(artist or "", title)
    return {"video_id": vid}


@router.get("/search", response_model=list[SpotifySearchResult])
def search_tracks(q: str, limit: int = Query(default=10, ge=1, le=50), current_user: User = Depends(get_current_user)):
    if not q or len(q.strip()) < 2:
        raise HTTPException(status_code=400, detail="Search query must be at least 2 characters")
    try:
        return search_spotify_tracks(q.strip(), limit=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Search failed: {e!s}") from e


@router.get("/artist")
def search_artist(name: str, limit: int = 50, current_user: User = Depends(get_current_user)):
    """Fetch artist discography via consolidated iTunes search."""
    if not name or len(name.strip()) < 2:
        raise HTTPException(status_code=400, detail="Artist name must be at least 2 characters")
    try:
        return search_artist_discography(name.strip(), limit=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Artist search failed: {e!s}") from e


@router.post("/import", response_model=SongResponse, status_code=status.HTTP_201_CREATED)
def import_spotify_song(
    payload: SpotifyImportRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    try:
        track_id = parse_track_id(payload.spotify_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    # Importing a track the user already has returns the existing song.
    existing = db.query(Song).filter(Song.user_id == current_user.id, Song.spotify_id == track_id).first()
    if existing:
        return existing

    try:
        track_info = fetch_spotify_track_info(payload.spotify_url)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch track: {e!s}") from e

    lyrics_text = fetch_lyrics(track_info["artist"], track_info["title"])
    sentiment_score = analyze_sentiment(lyrics_text) if lyrics_text else 0.0

    audio_features = {
        "tempo": track_info["tempo"],
        "energy": track_info["energy"],
        "danceability": track_info["danceability"],
        "valence": track_info["valence"],
        "acousticness": track_info.get("acousticness", 0.3),
        "instrumentalness": track_info.get("instrumentalness", 0.0),
        "speechiness": track_info.get("speechiness", 0.05),
    }
    mood_label, mood_strength, _ = knowledge_service.classify_mood_from_features(audio_features)

    profile_text = knowledge_service.build_song_profile(
        title=track_info["title"],
        artist=track_info["artist"],
        genre=track_info.get("genre", "pop"),
        mood=mood_label,
        tempo=track_info["tempo"],
        energy=track_info["energy"],
        danceability=track_info["danceability"],
        valence=track_info["valence"],
        lyrics_sentiment=sentiment_score,
    )
    embedding_vec = get_text_embedding_tensor(profile_text)

    new_song = Song(
        user_id=current_user.id,
        spotify_id=track_info["spotify_id"],
        spotify_url=track_info["spotify_url"],
        title=track_info["title"],
        artist=track_info["artist"],
        album_art_url=track_info["album_art_url"],
        preview_url=track_info["preview_url"],
        duration_sec=track_info["duration_sec"],
        tempo=track_info["tempo"],
        energy=track_info["energy"],
        danceability=track_info["danceability"],
        valence=track_info["valence"],
        lyrics_sentiment=sentiment_score,
        mood=mood_label,
        mood_confidence=mood_strength,
        embedding=json.dumps(embedding_vec),
        genre=track_info.get("genre", "pop"),
        acousticness=audio_features.get("acousticness", 0.0),
        instrumentalness=audio_features.get("instrumentalness", 0.0),
        speechiness=audio_features.get("speechiness", 0.0),
        liveness=track_info.get("liveness", 0.0),
    )
    db.add(new_song)
    db.commit()
    db.refresh(new_song)
    return new_song


@router.post("/import-itunes", response_model=SongResponse, status_code=status.HTTP_201_CREATED)
def import_itunes_song(
    payload: iTunesImportRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Import a song from iTunes by title + artist search."""
    results = search_itunes(payload.title + " " + payload.artist, limit=1)
    if not results:
        raise HTTPException(status_code=404, detail="Song not found on iTunes")

    track = results[0]
    itunes_id = str(track.get("trackId", ""))

    existing = db.query(Song).filter(Song.user_id == current_user.id, Song.spotify_id == itunes_id).first()
    if existing:
        return existing

    title = track.get("trackName", payload.title)
    artist = track.get("artistName", payload.artist)
    preview_url = track.get("previewUrl")
    album_art = track.get("artworkUrl100", "")
    duration_ms = track.get("trackTimeMillis", 0)

    mood_label, mood_strength, _ = knowledge_service.classify_mood_from_features(
        {
            "tempo": 100.0,
            "energy": 0.5,
            "danceability": 0.5,
            "valence": 0.5,
            "acousticness": 0.3,
            "instrumentalness": 0.0,
            "speechiness": 0.05,
        }
    )

    profile_text = knowledge_service.build_song_profile(
        title=title,
        artist=artist,
        genre=track.get("primaryGenreName", "pop"),
        mood=mood_label,
        tempo=100.0,
        energy=0.5,
        danceability=0.5,
        valence=0.5,
        lyrics_sentiment=0.0,
    )
    embedding_vec = get_text_embedding_tensor(profile_text)

    new_song = Song(
        user_id=current_user.id,
        spotify_id=itunes_id,
        spotify_url=track.get("trackViewUrl", ""),
        title=title,
        artist=artist,
        album_art_url=album_art,
        preview_url=preview_url,
        duration_sec=duration_ms / 1000.0,
        tempo=100.0,
        energy=0.5,
        danceability=0.5,
        valence=0.5,
        lyrics_sentiment=0.0,
        mood=mood_label,
        mood_confidence=mood_strength,
        embedding=json.dumps(embedding_vec),
        genre=track.get("primaryGenreName", "pop"),
    )
    db.add(new_song)
    db.commit()
    db.refresh(new_song)
    return new_song


def _library_query(db: Session, user_id: int, mood: str | None, q: str | None, saved: bool | None = None):
    """The user's songs, optionally narrowed to one mood, to titles or artists matching q, and by saved."""
    query = db.query(Song).filter(Song.user_id == user_id)
    if mood:
        query = query.filter(Song.mood == mood.lower())
    if q and q.strip():
        # Escape LIKE wildcards: a search for "100%" or "my_song" must match those characters.
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        query = query.filter(or_(Song.title.ilike(pattern, escape="\\"), Song.artist.ilike(pattern, escape="\\")))
    if saved is not None:
        query = query.filter(Song.saved == saved)
    return query


_SONG_SORTS = {
    "newest": (Song.created_at.desc(), Song.id.desc()),
    "oldest": (Song.created_at.asc(), Song.id.asc()),
    "title": (Song.title.asc(), Song.id.asc()),
    "artist": (Song.artist.asc(), Song.title.asc(), Song.id.asc()),
    "most_played": (Song.play_count.desc(), Song.id.desc()),
    "energy": (Song.energy.desc(), Song.id.desc()),
    "valence": (Song.valence.desc(), Song.id.desc()),
}


@router.get("", response_model=list[SongResponse])
def list_songs(
    mood: str | None = None,
    q: str | None = Query(default=None, max_length=200),
    sort: Literal["newest", "oldest", "title", "artist", "most_played", "energy", "valence"] = "newest",
    saved: bool | None = Query(default=None, description="Only saved (true) or only unsaved (false) songs"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = _library_query(db, current_user.id, mood, q, saved)
    return query.order_by(*_SONG_SORTS[sort]).offset(offset).limit(limit).all()


@router.get("/count")
def count_songs(
    mood: str | None = None,
    q: str | None = Query(default=None, max_length=200),
    saved: bool | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"count": _library_query(db, current_user.id, mood, q, saved).count()}


def _first_itunes_field(title: str, artist: str, field: str) -> str | None:
    results = search_itunes(f"{title} {artist}", entity="song", limit=1)
    return (results[0].get(field) or None) if results else None


@router.get("/album-art")
def get_album_art(title: str, artist: str, current_user: User = Depends(get_current_user)):
    """Fetch album art from iTunes on-demand."""
    return {"album_art_url": _first_itunes_field(title, artist, "artworkUrl100")}


@router.get("/preview-url")
def get_preview_url(title: str, artist: str, current_user: User = Depends(get_current_user)):
    """Fetch 30s preview URL from iTunes on-demand."""
    return {"preview_url": _first_itunes_field(title, artist, "previewUrl")}


@router.get("/{song_id}", response_model=SongResponse)
def get_song(song_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    song = db.query(Song).filter(Song.id == song_id, Song.user_id == current_user.id).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")
    return song


@router.delete("/{song_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_song(song_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    song = db.query(Song).filter(Song.id == song_id, Song.user_id == current_user.id).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")
    db.delete(song)
    db.commit()
