# MoodBeats — Improvement Tracker

> Living document. Updated after every task.
> Sections: **Planned** → **In Progress** → **Done** → **Discovered (bugs/ideas)**

---

## 🔴 CRITICAL — Must Do First

- [x] **Feedback Loop / Implicit Signals**
  - Add `play_count`, `skip_count`, `saved`, `last_played_at`, `listening_duration_sec` to Song model or new `ListeningEvent` model
  - Wire frontend play/stop events back to API
  - Impact: Unlocks all personalization
  - Completed: 2026-09-01

- [x] **User Taste Profile Vector**
  - Compute per-user taste vector by averaging embeddings of top-played/saved songs
  - Bias RAG results toward actual user taste, not just the prompt
  - Impact: Recommendations feel personal, not generic
  - Completed: 2026-09-01

---

## 🗑️ REDUNDANT — Remove or Consolidate

- [x] **`ml/music_corpus.py` — empty file**
  - Deleted. 0 lines, 0 imports, 0 references.
  - Completed: 2026-08-31

- [x] **iTunes search duplicated 3 times**
  - Consolidated into `utils/spotify.py` with 4 functions:
    - `search_itunes()` — raw iTunes API (single source of truth)
    - `search_spotify_tracks()` — normalized search results
    - `search_artist_discography()` — artist discography with dedup
    - `verify_track_on_itunes()` — single track verification
  - All callers (`routers/songs.py`, `ml/rag_playlist_generator.py`) now import from `utils/spotify.py`
  - Completed: 2026-08-31

- [x] **YouTube scraper `find_verified_official_audio_yt()` in songs.py**
  - Replaced 50-line regex HTML scraper with `find_youtube_video_id()` using `yt-dlp`
  - Added `yt-dlp>=2024.0.0` to `requirements.txt`
  - Completed: 2026-08-31

- [x] **Hardcoded confidence scores in `mood_classifier.py`**
  - Renamed return value from `confidence` to `mood_strength` with docstring clarifying it's not a real probability
  - Completed: 2026-08-31

- [x] **Song model `lyrics` column — stored but never used after embedding**
  - Removed `lyrics` column from `models.py`
  - `lyrics_sentiment` still stored (used by mood classifier)
  - Raw lyrics fetched, sentiment-analyzed, embedded into profile text — then discarded (correct behavior)
  - Completed: 2026-08-31

- [ ] **`preview_url` stored but inconsistently used**
  - VERIFIED: `preview_url` IS used — required by `extract_audio_features_from_preview()` to download 30s audio for feature extraction
  - Kept. Not redundant.

- [x] **Duplicate `__pycache__` directories**
  - Handled by `.gitignore` — excluded from all git operations
  - Completed: 2026-08-31

---

## 🟡 HIGH — Important Next Steps

- [x] **Per-track "Why This Track?" explanations**
  - Added track_explanations list with per-track why_it_fits and playlist_fit rating
  - Completed: 2026-09-01

- [x] **Listening History endpoint**
  - Add `GET /api/history` returning recently played tracks with timestamps
  - Powers "recently played" UI in frontend
  - Impact: Retention + data for taste profile

- [ ] **Song Similarity / "More Like This"**
  - `GET /api/songs/{id}/similar` — cosine similarity against user's other song embeddings
  - Very cheap (just math on existing vectors)
  - Impact: Natural discovery flow

---

## 🟢 MEDIUM — Improvements

- [x] **Adaptive hybrid weights in RAG**
  - DONE: Replaced with RRF fusion + cross-encoder sigmoid normalization
  - Abstract prompts ("rainy night vibes") → weight dense higher
  - Specific prompts ("Eminem tracks") → weight sparse/BM25 higher
  - Impact: Better retrieval quality per query type

- [ ] **Fast-path for simple queries**
  - If prompt <5 words and contains known mood keywords, skip cross-encoder reranking
  - Direct embedding similarity search
  - Impact: Lower latency for common queries

- [ ] **Playlist edit operations**
  - Add/remove individual tracks from existing playlists
  - Reorder tracks within a playlist
  - Duplicate a playlist
  - Currently: can only create or delete
  - Impact: Basic CRUD completeness

- [ ] **Smart Queue**
  - Auto-fill next track based on similarity when current track ends
  - Or let user manually queue tracks
  - Currently: nothing plays after track ends
  - Impact: Continuous listening experience

---

## 🔵 NICE TO HAVE

- [ ] **Daily Auto-Mix**
  - Generate "Daily Mix" on first login based on recent listening patterns
  - No prompt required
  - Impact: Retention, passive discovery

- [ ] **Artist/Album metadata enrichment**
  - Store `album_name`, `genre`, `release_date` from iTunes (already fetched but discarded)
  - Enables better filtering and discovery
  - Impact: Richer library view

- [ ] **Embedding model upgrade**
  - Current: `all-MiniLM-L6-v2` (general-purpose text, ~59 MTEB)
  - Options: `Qwen3-Embedding-8B` (70.58 MTEB) or music-specific models
  - Impact: Better semantic search quality

- [ ] **Listening Insights / Stats**
  - Top tracks this week vs this month
  - Mood trends over time
  - Genre distribution chart
  - Currently: only mood distribution + basic averages
  - Impact: Engaging analytics dashboard

---

## ✅ DONE

### 2026-12-08 — "Mood Plane" Redesign, Honest Data & Library Speed
- New design system (see DESIGN_SYSTEM.md): plum-night neutrals, colour reserved for the four moods, Unbounded / Figtree / Martian Mono; replaces the amber "Aurora" glass look on every page, the player and sign-in
- Home: mood map plots a sample of analysed songs on valence × energy; each corner opens Discover for that mood (Discover now reads `?mood=`). New `GET /api/analytics/mood-map` returns only id, valence, energy and mood
- Library: server-side search across the whole library (`q` on `GET /api/songs` and `/api/songs/count`); fixed the table header rendering under the loading rows; valid markup (no buttons inside a button); phone layout is a list
- Library speed: indexes on songs (user, created) and (user, mood, created). First page 7–25 s → under 0.05 s on a 90k-song library. `ensure_indexes()` adds declared indexes to existing databases at startup
- Honest data: removed the fixed 100/80/60/40 % bars on Discover (now the real mood mix); no "Chill" shown for songs without a mood; song page lists 0.5 placeholder features as "not measured"; analytics compares library moods with plays instead of repeating the library split; import no longer marks "In Library" from the first 20 songs only
- Playlist detail renders 100 songs at a time; broken cover images fall back to the placeholder; playlist cards are keyboard links; top bar names Song and Playlist pages correctly
- Tests: 64/64 passing (44 pytest + 20 vitest), including new tests for mood-map, library search, history with deleted songs and index creation

### 2026-09-30 — Docs Refresh, Encoding & Deprecation Fixes
- Fixed mojibake encoding (`â€`/`â†`/`ðŸ`) across README.md, CHANGELOG.md, SongLibrary.vue — full-repo scan confirms all source files clean
- Replaced deprecated `datetime.utcnow()` with `datetime.now(timezone.utc).replace(tzinfo=None)` in models.py, auth.py, listening.py (pytest warnings 104 → 1)
- Fixed 11 UI/UX bugs from sandbox audit (seek percent, VITE_API_URL, mode toggle end-to-end, album-art nav, HomeView recommendations, euphoric mood, touch row actions, small-screen player)
- Full-song playback: playlists respect preview/full toggle (default full via YouTube)
- Playlist detail page: `GET /api/playlists/{id}`, `/playlists/:id` route, track list + Play All + Delete; empty playlists hidden from history
- Restored Spotify import song creation (`_upsert_song_from_spotify`) + manual playlist CRUD endpoints
- Installed 5 OpenCode skills: code-review, diagnosing-bugs, implement, fastapi-python, web-design-guidelines
- Refreshed MOODBEATS_AI_CONTEXT.md (v6.1), ARCHITECTURE_FLOW_AND_AUDIT.md status banner, USER_FLOW.md playlist flow
- Tests: 58/58 passing (38 pytest + 20 vitest), ruff check clean


### 2026-09-01 -- Feedback Loop and User Taste Profile

Backend:
- ListeningEvent model + Song aggregate fields + User taste fields
- routers/listening.py: POST /api/listening/event, GET /api/listening/history, POST /api/listening/taste
- pytorch_database_rag_search() accepts taste_vector, blends with query tensor
- Blend: final_query = (1 - TASTE_WEIGHT) * query + TASTE_WEIGHT * taste_vector

Frontend: usePlayer.js sends play/skip/save events, toggleSave()
DB migration: ALTER TABLE songs, CREATE TABLE listening_events
Verified: Another Love (14 plays) ranked #1 with taste bias (6.89 vs -0.03)

Testing:
- E2E test: 9/9 phases pass (frontend, auth, library, events, aggregates, history, taste, RAG generate, song detail)
- Backend: event recording verified, aggregate fields update correctly, taste vector computed from 5 songs
- Frontend: usePlayer.js sends fire-and-forget events, skipTrack with duration, toggleSave
- Bug fixes: SuggestedSong schema (spotify fields optional), history endpoint (song relationship loading)
- Playlist items: fixed positional index mapping (LLM returns [1,2,3] not DB IDs)
- Playlist suggestions: AI DJ now returns zero-shot recommendations even with 0 library matches

### 2026-09-01 -- RAG Pipeline Upgrade (Query Planner, RRF, MMR, Explanations)

New files:
- ml/query_planner.py: Ollama decomposes prompts with HyDE, expanded queries, mood/tempo/energy extraction, mood normalization, keyword-based mood override, stale response detection with retry
- rag_upgrade.md: Research findings and upgrade plan (15 sources)

Core RAG rewrite (ml/rag_playlist_generator.py):
- RRF fusion for dense + sparse scores (k=60)
- Metadata pre-filter with tolerance windows (+/-15 BPM, +/-0.15 energy, fuzzy mood match)
- MMR diversity reranking (lambda=0.7)
- Sigmoid-normalized cross-encoder scores (60% cross-encoder + 40% RRF weighted)
- Per-track explanations with playlist_fit rating

Config (config.py):
- TOP_K=10, RRF_K=60, MMR_LAMBDA=0.7, PLANNER_ENABLED=True, TASTE_WEIGHT=0.3

Bug fixes found during testing:
- Mood normalization: Ollama returns romantic for phonk/gym prompts. Added normalize_mood() map and _override_mood_from_keywords() with 5 keyword categories
- Metadata tolerance: relaxed from strict exact match to +/-15 BPM and +/-0.1 energy tolerance
- Cross-encoder scores: all negative raw scores needed sigmoid normalization to [0, 1] range
- KV-cache poisoning: Ollama reuses previous query response. Added random nonce per call, stale detection (romantic HyDE for party prompt), retry with fresh nonce
- HyDE correction: after mood override, HyDE description is corrected if it contradicts the new mood
- Unicode encoding: fixed Windows cp1252 encoding errors when writing files via PowerShell
- Response format: pytorch_database_rag_search() returns (score, song_object) tuples

Schema updates (schemas.py):
- PlaylistResponse now includes track_explanations, quality_score, quality_notes

Router updates (routers/playlists.py):
- Passes planner_plan to AI DJ
- Returns new response fields

Results (all 6 queries verified):
- phonk drift gym -> energetic (Deadwood, Sahara, OVERDOSE)
- chill lo-fi study -> chill (Cradles, Coffee, Death Bed)
- sad heartbreak -> sad (Another Love, Heat Waves, Lovely)
- summer party pop hits -> happy (Levitating, Levels, Wake Me Up) -- FIXED (was returning romantic)
- chill romantic dinner -> romantic (All of Me, Perfect, Thinking Out Loud)
- high energy EDM festival -> energetic (Deadwood, Sahara, OVERDOSE)

Completed: 2026-09-01



### 2026-09-01 -- Feedback Loop and User Taste Profile

Backend:
- ListeningEvent model + Song aggregate fields + User taste fields
- routers/listening.py: POST /api/listening/event, GET /api/listening/history, POST /api/listening/taste
- pytorch_database_rag_search() accepts taste_vector, blends with query tensor
- Blend: final_query = (1 - TASTE_WEIGHT) * query + TASTE_WEIGHT * taste_vector

Frontend: usePlayer.js sends play/skip/save events, toggleSave()
DB migration: ALTER TABLE songs, CREATE TABLE listening_events
Verified: Another Love (14 plays) ranked #1 with taste bias (6.89 vs -0.03)

Testing:
- E2E test: 9/9 phases pass (frontend, auth, library, events, aggregates, history, taste, RAG generate, song detail)
- Backend: event recording verified, aggregate fields update correctly, taste vector computed from 5 songs
- Frontend: usePlayer.js sends fire-and-forget events, skipTrack with duration, toggleSave
- Bug fixes: SuggestedSong schema (spotify fields optional), history endpoint (song relationship loading)

### 2026-09-01 -- Feedback Loop and User Taste Profile

Backend:
- ListeningEvent model + Song aggregate fields + User taste fields
- routers/listening.py: POST /api/listening/event, GET /api/listening/history, POST /api/listening/taste
- pytorch_database_rag_search() accepts taste_vector, blends with query tensor
- Blend: final_query = (1 - TASTE_WEIGHT) * query + TASTE_WEIGHT * taste_vector

Frontend: usePlayer.js sends play/skip/save events, toggleSave()
DB migration: ALTER TABLE songs, CREATE TABLE listening_events
Verified: Another Love (14 plays) ranked #1 with taste bias (6.89 vs -0.03)

Testing:
- E2E test: 9/9 phases pass (frontend, auth, library, events, aggregates, history, taste, RAG generate, song detail)
- Backend: event recording verified, aggregate fields update correctly, taste vector computed from 5 songs
- Frontend: usePlayer.js sends fire-and-forget events, skipTrack with duration, toggleSave
- Bug fixes: SuggestedSong schema (spotify fields optional), history endpoint (song relationship loading)

### 2026-09-01 -- RAG Pipeline Upgrade (Query Planner, RRF, MMR, Explanations)

**New files:**
- ml/query_planner.py -- Ollama decomposes prompts with HyDE, expanded queries, mood/tempo/energy extraction, mood normalization, keyword-based mood override, stale response detection with retry
- 
ag_upgrade.md -- Research findings and upgrade plan (15 sources)

**Core RAG rewrite (ml/rag_playlist_generator.py):**
- RRF fusion for dense + sparse scores (k=60)
- Metadata pre-filter with tolerance windows (+/-15 BPM, +/-0.15 energy, fuzzy mood match)
- MMR diversity reranking (lambda=0.7)
- Sigmoid-normalized cross-encoder scores (60% cross-encoder + 40% RRF weighted)
- Per-track explanations with playlist_fit rating

**Config (config.py):**
- TOP_K=10, RRF_K=60, MMR_LAMBDA=0.7, PLANNER_ENABLED=True, TASTE_WEIGHT=0.3

**Bug fixes found during testing:**
- Mood normalization: Ollama returns "romantic" for phonk/gym prompts. Added 
ormalize_mood() map and _override_mood_from_keywords() with 5 keyword categories
- Metadata tolerance: relaxed from strict exact match to +/-15 BPM and +/-0.1 energy tolerance
- Cross-encoder scores: all negative raw scores needed sigmoid normalization to [0, 1] range
- KV-cache poisoning: Ollama reuses previous query's response. Added random nonce per call, stale detection (romantic HyDE for party prompt), retry with fresh nonce
- HyDE correction: after mood override, HyDE description is corrected if it contradicts the new mood
- Unicode encoding: fixed Windows cp1252 encoding errors when writing files via PowerShell
- Response format: pytorch_database_rag_search() returns (score, song_object) tuples

**Schema updates (schemas.py):**
- PlaylistResponse now includes 	rack_explanations, quality_score, quality_notes

**Router updates (
outers/playlists.py):**
- Passes planner_plan to AI DJ
- Returns new response fields

**Results (all 6 queries verified):**
- phonk drift gym -> energetic (Deadwood, Sahara, OVERDOSE)
- chill lo-fi study -> chill (Cradles, Coffee, Death Bed)
- sad heartbreak -> sad (Another Love, Heat Waves, Lovely)
- summer party pop hits -> happy (Levitating, Levels, Wake Me Up) -- FIXED (was returning romantic)
- chill romantic dinner -> romantic (All of Me, Perfect, Thinking Out Loud)
- high energy EDM festival -> energetic (Deadwood, Sahara, OVERDOSE)

Completed: 2026-09-01


### 2026-08-31 — Redundant Code Cleanup
- Deleted `ml/music_corpus.py` (empty file)
- Consolidated iTunes search: 3 duplicated implementations → 1 unified `search_itunes()` in `utils/spotify.py`
- Added 3 new consolidated functions: `search_artist_discography()`, `verify_track_on_itunes()`, `search_spotify_tracks()`
- Updated `routers/songs.py` to use consolidated functions
- Updated `ml/rag_playlist_generator.py` to use consolidated functions
- Replaced YouTube HTML scraper (50 lines regex) with `yt-dlp` (3 lines)
- Added `yt-dlp>=2024.0.0` to `requirements.txt`
- Renamed `mood_confidence` → `mood_strength` in `mood_classifier.py` return
- Removed unused `lyrics` column from Song model
- Verified `preview_url` IS used (audio feature extraction) — kept
- Added `.gitignore` excluding `__pycache__`, `.pyc`, `node_modules`, `.db`
- Added AGPL-3.0 LICENSE (full text)
- Added README.md with architecture, API docs, setup instructions
- Added CHANGELOG.md improvement tracker
- Pushed to GitHub: https://github.com/SammySN-car/moodbeats

### 2026-08-30 — Initial Aurora Redesign
- Complete Vue 3 frontend with Aurora warm-dark theme
- FastAPI backend with PyTorch RAG pipeline
- Hybrid search: dense embeddings + BM25 + cross-encoder rerank
- Audio feature extraction: tempo, energy, danceability, valence (librosa)
- Ollama AI DJ for playlist generation

---

## 🐛 BUGS FOUND

> ### 2026-12-22 -- Backend and player hardening, CI
>
> - **AI DJ answered with positions, not IDs**: the prompt listed songs without their IDs. It now carries `id=<db id>`; `utils/curation.py` validates IDs, explanations, score and suggestions, so a malformed answer no longer 500s after the playlist was saved.
> - **Planner ranges** (`[null, null]`, strings, reversed, percentages) crashed `/generate` in the metadata filter; plans are now coerced field by field. Mood keywords match whole words ("crystal" no longer means sad).
> - **Taste vector** was the library average (unplayed songs filled the top 50); now played, then saved, songs only, unit length. A taste vector of the wrong shape is ignored instead of failing `/generate`.
> - **Listening counters** incremented in SQL (lost updates); history ties ordered by id; MMR honours `top_k`.
> - **Player** sent a play at track start (every skip was also a play, YouTube plays counted twice, listen time 0); stale lookups could start the wrong track; YouTube kept playing in preview mode; pause did nothing in full mode.
> - **Imports**: failed oEmbed lookups borrowed a random iTunes song's metadata; lyrics URLs were not encoded; Spotify playlist import linked "Stay" to "Stay With Me".
> - **Auth**: emails case-insensitive; a wrong password no longer reloads `/login` and hides the error.
> - **Perf**: playlists list batch-loads items (was ~250 queries per page); genre classifier script loaded once; library loaded only when FAISS returns nothing.
> - **CI**: `.github/workflows/ci.yml` runs ruff, pytest (99) and vitest (32) + build.

> ### 2026-12-08 -- History 500 from orphaned listening events
>
> - **GET /api/listening/history 500 (again)**: databases created before foreign keys were enforced hold listening events whose song was deleted (74 in the demo account). One such event failed the whole response because `HistoryItem.song` is required. Fixed by joining to `songs` so orphaned events are skipped; regression test `test_listening_history_skips_events_of_deleted_songs` recreates an orphan with foreign keys off.

> ### 2026-09-01 -- E2E Testing Bug Fixes
>
> - **GET /api/listening/history 500**: Fixed by ensuring the endpoint properly returns ListeningEvent ORM objects with song relationship loaded. The HistoryItem schema requires `song: SongResponse` which relies on SQLAlchemy lazy loading.
> - **POST /api/playlists/generate 500**: `SuggestedSong` schema required `spotify_url` and `spotify_id` as non-optional fields, but zero-shot song recommendations from AI DJ don't have Spotify IDs. Fixed by making both fields `Optional[str] = None` and adding `reason: Optional[str] = None`.
> - **E2E test: 9/9 phases pass**: Frontend serves HTML, auth works, library returns feedback fields, listening events record correctly, aggregates update, history returns events, taste vector computes, RAG playlist generates (201), song detail works.
> - **Playlist items=0 (all playlists empty)**: AI DJ LLM returns positional indices [1, 2, 3] instead of actual database IDs [43, 44, 45] because the prompt shows songs as a numbered list. Fixed by adding a mapping step in playlists.py that converts positional indices to real DB IDs using the ranked order from RAG search.
> - **No suggestions when 0 library songs match**: When RAG metadata filter returns 0 songs (e.g. "Workout energy" has no energetic songs in library), the fallback returned empty new_song_recommendations. Fixed by calling Ollama directly with a zero-shot suggestion prompt even when no library songs match.
> - Verified: "sad songs" returns 1 item + 3 recommendations. "Workout energy" returns 1 item + 3 recommendations (Turbulence, Bass Quake, Scary Monsters).

---

## 💡 IDEAS (Unsorted)

> (New ideas that come up during implementation)

- Mood-based color theming: auto-shift the UI accent color based on the currently playing track's mood
- Spotify OAuth: replace iTunes search with real Spotify Web API for higher-quality metadata
- Offline mode: cache song metadata and embeddings for offline browsing
- Collaborative playlists: share playlists between users
- Song lyrics display in the player (synced lyrics if available)