import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from config import settings
from database import get_db
from ml.embedding_service import get_text_embedding_tensor
from ml.faiss_service import faiss_service
from ml.knowledge_service import knowledge_service
from ml.query_planner import decompose_query
from ml.rag_playlist_generator import (
    enrich_discovered_songs,
    generate_ai_dj_synthesis,
    hybrid_faiss_rag_search,
    pytorch_database_rag_search,
)
from models import Playlist, PlaylistItem, Song, User
from schemas import (
    MoodPromptRequest,
    PlaylistCreate,
    PlaylistReorder,
    PlaylistResponse,
    PlaylistSongsAdd,
    PlaylistUpdate,
    SpotifyPlaylistImportRequest,
    SpotifyPlaylistImportResponse,
    SuggestedSong,
)
from utils.auth import get_current_user
from utils.curation import (
    clean_explanations,
    clean_quality_score,
    clean_recommendations,
    clean_text,
    resolve_ordered_ids,
)
from utils.spotify import extract_audio_features_from_preview

router = APIRouter(prefix="/api/playlists", tags=["Playlists"])


@router.get("", response_model=list[PlaylistResponse])
def list_playlists(
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    is_auto: bool | None = Query(default=None, description="Only AI-generated (true) or only manual/imported (false)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List the user's playlists, newest first."""
    # Items and their songs are loaded in two batched queries; lazy loading issued one query per
    # playlist plus one per track (about 250 queries for a page of 20 twelve-track playlists).
    query = (
        db.query(Playlist)
        .options(selectinload(Playlist.items).selectinload(PlaylistItem.song))
        .filter(Playlist.user_id == current_user.id)
    )
    if is_auto is not None:
        query = query.filter(Playlist.is_auto == is_auto)
    playlists = query.order_by(Playlist.created_at.desc(), Playlist.id.desc()).offset(offset).limit(limit).all()
    result = []
    for pl in playlists:
        try:
            result.append(_playlist_response(pl))
        except ValueError:
            # One malformed legacy row must not hide the user's other playlists.
            continue
    return result


def _playlist_response(pl: Playlist) -> PlaylistResponse:
    """The playlist without items whose song no longer exists.

    Filtered on the response, not on pl.items: assigning to the relationship marks the dropped
    items as orphans, which the delete-orphan cascade would delete on the session's next commit."""
    response = PlaylistResponse.model_validate(pl)
    response.items = [item for item in response.items if item.song is not None]
    return response


def _get_own_playlist(db: Session, playlist_id: int, user_id: int) -> Playlist:
    pl = db.query(Playlist).filter(Playlist.id == playlist_id, Playlist.user_id == user_id).first()
    if not pl:
        raise HTTPException(status_code=404, detail="Playlist not found")
    return pl


def _check_own_songs(db: Session, song_ids: list[int], user_id: int) -> None:
    owned = {sid for (sid,) in db.query(Song.id).filter(Song.id.in_(song_ids), Song.user_id == user_id).all()}
    invalid_ids = [sid for sid in song_ids if sid not in owned]
    if invalid_ids:
        raise HTTPException(
            status_code=400, detail=f"Invalid song IDs: {invalid_ids}. You can only add your own songs."
        )


@router.get("/{playlist_id}", response_model=PlaylistResponse)
def get_playlist(playlist_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get a single playlist with all its tracks."""
    return _playlist_response(_get_own_playlist(db, playlist_id, current_user.id))


@router.patch("/{playlist_id}", response_model=PlaylistResponse)
def update_playlist(
    playlist_id: int,
    data: PlaylistUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rename a playlist or change its description. Omitted fields are left unchanged."""
    pl = _get_own_playlist(db, playlist_id, current_user.id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)  # a playlist always keeps a name
    for field, value in changes.items():
        setattr(pl, field, value)
    db.commit()
    db.refresh(pl)
    return pl


@router.post("/{playlist_id}/songs", response_model=PlaylistResponse)
def add_playlist_songs(
    playlist_id: int,
    data: PlaylistSongsAdd,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Append songs to the end of a playlist. Songs already in it are skipped."""
    pl = _get_own_playlist(db, playlist_id, current_user.id)
    _check_own_songs(db, data.song_ids, current_user.id)

    present = {item.song_id for item in pl.items}
    last_position = db.query(func.max(PlaylistItem.position)).filter(PlaylistItem.playlist_id == pl.id).scalar() or 0
    for song_id in dict.fromkeys(data.song_ids):
        if song_id in present:
            continue
        last_position += 1
        db.add(PlaylistItem(playlist_id=pl.id, song_id=song_id, position=last_position))
    db.commit()
    db.refresh(pl)
    return pl


@router.delete("/{playlist_id}/songs/{song_id}", response_model=PlaylistResponse)
def remove_playlist_song(
    playlist_id: int,
    song_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a song from a playlist (the song stays in the library) and close the gap in positions."""
    pl = _get_own_playlist(db, playlist_id, current_user.id)
    items = [item for item in pl.items if item.song_id == song_id]
    if not items:
        raise HTTPException(status_code=404, detail="Song is not in this playlist")
    for item in items:
        db.delete(item)
    db.flush()
    db.refresh(pl)
    for position, item in enumerate(pl.items, start=1):
        item.position = position
    db.commit()
    db.refresh(pl)
    return pl


@router.put("/{playlist_id}/order", response_model=PlaylistResponse)
def reorder_playlist(
    playlist_id: int,
    data: PlaylistReorder,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Set the playlist's track order."""
    pl = _get_own_playlist(db, playlist_id, current_user.id)
    items_by_song = {item.song_id: item for item in pl.items}
    if len(data.song_ids) != len(set(data.song_ids)) or set(data.song_ids) != set(items_by_song):
        raise HTTPException(status_code=400, detail="song_ids must list every song in the playlist exactly once")
    for position, song_id in enumerate(data.song_ids, start=1):
        items_by_song[song_id].position = position
    db.commit()
    db.expire(pl, ["items"])
    db.refresh(pl)
    return pl


@router.post("", response_model=PlaylistResponse, status_code=status.HTTP_201_CREATED)
def create_playlist(
    data: PlaylistCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Create a playlist from a list of song IDs."""
    if data.song_ids:
        _check_own_songs(db, data.song_ids, current_user.id)

    new_playlist = Playlist(user_id=current_user.id, name=data.name, is_auto=False)
    db.add(new_playlist)
    db.commit()
    db.refresh(new_playlist)

    for idx, song_id in enumerate(data.song_ids):
        db.add(PlaylistItem(playlist_id=new_playlist.id, song_id=song_id, position=idx + 1))
    db.commit()
    db.refresh(new_playlist)
    return new_playlist


@router.delete("/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_playlist(playlist_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete a playlist."""
    db.delete(_get_own_playlist(db, playlist_id, current_user.id))
    db.commit()


@router.post("/generate", response_model=PlaylistResponse, status_code=status.HTTP_201_CREATED)
def generate_mood_playlist(
    payload: MoodPromptRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    plan = decompose_query(payload.prompt) if settings.PLANNER_ENABLED else None

    taste_vec = None
    if current_user.taste_vector:
        try:
            taste_vec = json.loads(current_user.taste_vector)
        except (json.JSONDecodeError, TypeError):
            taste_vec = None

    ranked_lib_songs = []
    if faiss_service.is_loaded:
        ranked_lib_songs = hybrid_faiss_rag_search(
            payload.prompt, db, user_id=current_user.id, planner_plan=plan, taste_vector=taste_vec
        )

    # The FAISS index may be missing or hold none of this user's songs. The library is loaded only
    # here: for a large library (the demo account has ~90K songs) it is the slowest step.
    if not ranked_lib_songs:
        user_songs = db.query(Song).filter(Song.user_id == current_user.id).all()
        ranked_lib_songs = pytorch_database_rag_search(
            payload.prompt, user_songs, planner_plan=plan, taste_vector=taste_vec
        )

    curation = generate_ai_dj_synthesis(payload.prompt, ranked_lib_songs, planner_plan=plan)

    ranked_ids = [s.id for _, s in ranked_lib_songs][: settings.MAX_PLAYLIST_SONGS]
    ordered_ids = resolve_ordered_ids(curation.get("ordered_library_ids"), ranked_ids)
    enriched_discoveries = enrich_discovered_songs(clean_recommendations(curation.get("new_song_recommendations")))

    new_playlist = Playlist(
        user_id=current_user.id,
        name=clean_text(curation.get("playlist_title"), "AI Curated Playlist", 200),
        description=clean_text(curation.get("ai_dj_note"), f"Vibe: {payload.prompt}", 2000),
        source_prompt=payload.prompt,
        is_auto=True,
    )
    db.add(new_playlist)
    db.flush()
    for idx, sid in enumerate(ordered_ids):
        db.add(PlaylistItem(playlist_id=new_playlist.id, song_id=sid, position=idx + 1))
    db.commit()
    db.refresh(new_playlist)

    response = PlaylistResponse.model_validate(new_playlist)
    response.new_recommendations = [
        SuggestedSong.model_validate({k: v for k, v in d.items() if k in SuggestedSong.model_fields})
        for d in enriched_discoveries
    ]
    response.track_explanations = clean_explanations(curation.get("track_explanations"), ordered_ids)
    response.quality_score = clean_quality_score(curation.get("quality_score"))
    quality_notes = curation.get("quality_notes")
    response.quality_notes = quality_notes if isinstance(quality_notes, str) else None
    return response


def parse_spotify_playlist_id(url: str) -> str:
    """Extract playlist ID from Spotify URL."""
    patterns = [
        r"spotify\.com/(?:embed/)?playlist/([a-zA-Z0-9]{22})",
        r"spotify:playlist:([a-zA-Z0-9]{22})",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    raise ValueError("Invalid Spotify playlist URL. Expected format: https://open.spotify.com/playlist/{id}")


_FEATURE_TAG = re.compile(r"\s*[(\[](?:feat\.?|ft\.?|with)\s[^)\]]*[)\]]", re.IGNORECASE)
_VERSION_SUFFIX = re.compile(r"\s+-\s+[^-]*\b(?:remaster(?:ed)?|version|edit|mix|live)\b.*$", re.IGNORECASE)


def _match_key(title: str, artists: str) -> tuple[str, str]:
    """(title, primary artist) normalised for matching: case, spacing, feat. tags, remaster suffixes."""
    clean_title = _VERSION_SUFFIX.sub("", _FEATURE_TAG.sub("", title or ""))
    primary_artist = (artists or "").split(",")[0]
    return " ".join(clean_title.lower().split()), " ".join(primary_artist.lower().split())


def _upsert_song_from_spotify(db: Session, user_id: int, track_data: dict) -> Song:
    """Find or create a Song from Spotify track data."""
    spotify_id = track_data["spotify_id"]

    existing = db.query(Song).filter(Song.user_id == user_id, Song.spotify_id == spotify_id).first()
    if existing:
        return existing

    preview_url = track_data.get("preview_url")
    tempo, energy, danceability, valence = extract_audio_features_from_preview(preview_url)

    genre = knowledge_service.classify_genre_from_features(
        {
            "tempo": tempo,
            "energy": energy,
            "danceability": danceability,
            "valence": valence,
            "acousticness": track_data.get("acousticness", 0.3),
            "instrumentalness": track_data.get("instrumentalness", 0.0),
            "speechiness": track_data.get("speechiness", 0.05),
            "liveness": track_data.get("liveness", 0.2),
        }
    )

    mood, mood_confidence, _ = knowledge_service.classify_mood_from_features(
        {
            "tempo": tempo,
            "energy": energy,
            "danceability": danceability,
            "valence": valence,
        }
    )

    profile_text = knowledge_service.build_song_profile(
        title=track_data["title"],
        artist=track_data["artist"],
        genre=genre,
        mood=mood,
        tempo=tempo,
        energy=energy,
        danceability=danceability,
        valence=valence,
        lyrics_sentiment=0.0,
    )
    embedding_vec = get_text_embedding_tensor(profile_text)

    new_song = Song(
        user_id=user_id,
        title=track_data["title"],
        artist=track_data["artist"],
        spotify_id=spotify_id,
        spotify_url=track_data.get("spotify_url", f"https://open.spotify.com/track/{spotify_id}"),
        album_art_url=track_data.get("album_art_url"),
        preview_url=preview_url,
        duration_sec=track_data.get("duration_ms", 0) / 1000.0,
        tempo=tempo,
        energy=energy,
        danceability=danceability,
        valence=valence,
        genre=genre,
        mood=mood,
        mood_confidence=mood_confidence,
        embedding=json.dumps(embedding_vec) if embedding_vec else None,
    )
    db.add(new_song)
    db.flush()
    return new_song


@router.post("/import-spotify", response_model=SpotifyPlaylistImportResponse)
def import_spotify_playlist(
    payload: SpotifyPlaylistImportRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Import a public Spotify playlist into MoodBeats.
    For each track:
      - If it already exists in the user's DB: links it to the playlist.
      - If it doesn't exist: creates a new Song with audio features,
        genre, and mood classification, then adds it to the playlist.
    """
    try:
        playlist_id_str = parse_spotify_playlist_id(payload.spotify_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        from spotify_scraper import SpotifyClient

        with SpotifyClient() as client:
            sp_playlist = client.get_playlist(f"https://open.spotify.com/playlist/{playlist_id_str}", max_tracks=None)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch Spotify playlist: {e!s}") from e

    if not sp_playlist or not sp_playlist.tracks:
        raise HTTPException(status_code=404, detail="Playlist not found or is empty")

    existing_songs = db.query(Song).filter(Song.user_id == current_user.id).all()
    existing_by_spotify_id = {}
    existing_by_title_artist = {}
    for s in existing_songs:
        if s.spotify_id:
            existing_by_spotify_id[s.spotify_id] = s
        existing_by_title_artist.setdefault(_match_key(s.title, s.artist or ""), s)

    playlist_song_ids = []
    imported_new = 0
    linked_existing = 0
    failed = 0
    failed_samples = []

    for pt in sp_playlist.tracks:
        t = pt.track
        artists_str = ", ".join(a.name for a in t.artists)
        title = t.name.strip()
        spotify_track_id = t.id

        album_art = None
        if t.images:
            album_art = t.images[0].url if hasattr(t.images[0], "url") else str(t.images[0])

        track_data = {
            "spotify_id": spotify_track_id,
            "title": title,
            "artist": artists_str,
            "preview_url": t.preview_url,
            "duration_ms": t.duration_ms or 0,
            "album_art_url": album_art,
            "spotify_url": f"https://open.spotify.com/track/{spotify_track_id}",
        }

        try:
            if spotify_track_id in existing_by_spotify_id:
                playlist_song_ids.append(existing_by_spotify_id[spotify_track_id].id)
                linked_existing += 1
                continue

            # Same song under another ID (an iTunes import, a remaster): equal normalised title and
            # primary artist. Substring matching used to link "Stay" to "Stay With Me", and a
            # track without artists to any song whose title contained its own.
            match = existing_by_title_artist.get(_match_key(title, artists_str))
            if match is not None:
                playlist_song_ids.append(match.id)
                linked_existing += 1
                continue

            new_song = _upsert_song_from_spotify(db, current_user.id, track_data)
            playlist_song_ids.append(new_song.id)
            imported_new += 1
            existing_by_spotify_id[spotify_track_id] = new_song
            existing_by_title_artist.setdefault(_match_key(title, artists_str), new_song)

        except Exception as e:
            failed += 1
            if len(failed_samples) < 10:
                failed_samples.append(f"{title} - {artists_str}: {str(e)[:80]}")

    db.commit()

    unique_ids = list(dict.fromkeys(playlist_song_ids))

    new_playlist = Playlist(
        user_id=current_user.id,
        name=sp_playlist.name or "Imported Playlist",
        description=f"Imported from Spotify by {sp_playlist.owner.name if sp_playlist.owner else 'Unknown'}",
        source_prompt=f"spotify:{playlist_id_str}",
        is_auto=False,
    )
    db.add(new_playlist)
    db.commit()
    db.refresh(new_playlist)

    for idx, song_id in enumerate(unique_ids):
        db.add(PlaylistItem(playlist_id=new_playlist.id, song_id=song_id, position=idx + 1))
    db.commit()
    db.refresh(new_playlist)

    return SpotifyPlaylistImportResponse(
        playlist_id=new_playlist.id,
        playlist_name=new_playlist.name,
        total_tracks=len(sp_playlist.tracks),
        imported_new=imported_new,
        linked_existing=linked_existing,
        failed=failed,
        failed_samples=failed_samples,
    )
