<script setup>
import { ref } from 'vue'
import client from '../../../api/client'
import { usePlayer } from '../../../shared/composables/usePlayer'

const { playTrack, playerState, setQueue } = usePlayer()
const searchMode = ref('artist')
const searchQuery = ref('')
const searchResults = ref([])
const isSearching = ref(false)
const artistQuery = ref('')
const artistTracks = ref([])
const isSearchingArtist = ref(false)
const importingTracks = ref({})
const spotifyUrl = ref('')
const isImporting = ref(false)
const importedSong = ref(null)
const error = ref('')
const toast = ref('')

const KNOWN_MOODS = ['euphoric', 'chill', 'sad', 'energetic', 'romantic']
const moodKey = (m) => (KNOWN_MOODS.includes((m || '').toLowerCase()) ? m.toLowerCase() : 'neutral')
const SUGGESTED_ARTISTS = ['Justin Bieber', 'The Weeknd', 'Taylor Swift', 'Eminem', 'Kordhell']

function showToast(message) {
  toast.value = message
  setTimeout(() => { toast.value = '' }, 3000)
}

function playArtistTrack(t, mode = 'preview') {
  setQueue(artistTracks.value, artistTracks.value.findIndex(x => x.spotify_id === t.spotify_id))
  playTrack(t, mode)
}

function playSearchTrack(t, mode = 'preview') {
  setQueue(searchResults.value, searchResults.value.findIndex(x => x.spotify_id === t.spotify_id))
  playTrack(t, mode)
}

async function handleSearch() {
  if (!searchQuery.value.trim()) return
  isSearching.value = true
  error.value = ''
  searchResults.value = []
  try {
    searchResults.value = (await client.get('/songs/search', { params: { q: searchQuery.value } })).data
  } catch (err) {
    error.value = err.response?.data?.detail || 'The search did not finish. Check your connection and try again.'
  } finally {
    isSearching.value = false
  }
}

async function handleArtistSearch(name) {
  const q = name || artistQuery.value
  if (!q?.trim()) return
  artistQuery.value = q
  isSearchingArtist.value = true
  error.value = ''
  artistTracks.value = []
  try {
    artistTracks.value = (await client.get('/songs/artist', { params: { name: q.trim(), limit: 50 } })).data
  } catch (err) {
    error.value = err.response?.data?.detail || 'The search did not finish. Check your connection and try again.'
  } finally {
    isSearchingArtist.value = false
  }
}

async function importiTunes(track) {
  const key = track.title
  importingTracks.value[key] = true
  error.value = ''
  try {
    await client.post('/songs/import-itunes', { title: track.title, artist: track.artist })
    importingTracks.value[key] = 'done'
    showToast(`Added “${track.title}” to your library`)
  } catch (err) {
    importingTracks.value[key] = false
    error.value = err.response?.data?.detail || `“${track.title}” could not be added. Try again.`
  }
}

async function importSpotifyUrl() {
  if (!spotifyUrl.value) return
  isImporting.value = true
  error.value = ''
  importedSong.value = null
  try {
    importedSong.value = (await client.post('/songs/import', { spotify_url: spotifyUrl.value })).data
    spotifyUrl.value = ''
    showToast(`Imported “${importedSong.value.title}”`)
  } catch (err) {
    error.value = err.response?.data?.detail || 'That link could not be imported. Check that it is a Spotify track link.'
  } finally {
    isImporting.value = false
  }
}

function isCurrentPlaying(t, m) {
  return playerState.currentTrack?.title === t.title && playerState.mode === m && playerState.isPlaying
}

const addLabel = (t) => (importingTracks.value[t.title] === 'done' ? 'Added' : importingTracks.value[t.title] ? 'Adding…' : 'Add to library')
</script>

<template>
  <section class="page">
    <header class="heading">
      <p class="page-eyebrow">Import</p>
      <h1 class="page-title">Add music</h1>
      <p class="page-lead">Find an artist or a song and add it. MoodBeats measures its mood when it arrives.</p>
    </header>

    <div class="tab-bar" role="tablist" aria-label="How to find music">
      <button class="tab-btn" role="tab" :aria-selected="searchMode === 'artist'" :class="{ active: searchMode === 'artist' }" type="button" @click="searchMode = 'artist'">By artist</button>
      <button class="tab-btn" role="tab" :aria-selected="searchMode === 'track'" :class="{ active: searchMode === 'track' }" type="button" @click="searchMode = 'track'">By song or link</button>
    </div>

    <p v-if="error" class="alert-error" role="alert">{{ error }}</p>

    <!-- By artist -->
    <div v-if="searchMode === 'artist'" role="tabpanel">
      <form class="search" @submit.prevent="handleArtistSearch()">
        <input v-model="artistQuery" class="input-text" type="search" placeholder="Artist name" aria-label="Artist name">
        <button class="btn btn-primary" type="submit" :disabled="isSearchingArtist || !artistQuery.trim()">{{ isSearchingArtist ? 'Searching…' : 'Search' }}</button>
      </form>

      <div class="suggest">
        <span class="suggest-label">Try:</span>
        <button v-for="a in SUGGESTED_ARTISTS" :key="a" class="btn btn-secondary btn-sm" type="button" @click="handleArtistSearch(a)">{{ a }}</button>
      </div>

      <div v-if="isSearchingArtist" class="grid" aria-busy="true">
        <div v-for="n in 6" :key="n" class="skeleton"></div>
      </div>

      <div v-else-if="!artistTracks.length" class="empty">
        <h2>Search for an artist</h2>
        <p>Their songs appear here. Preview any of them before you add it.</p>
      </div>

      <ul v-else class="grid">
        <li v-for="t in artistTracks" :key="t.spotify_id" class="track">
          <span class="art">
            <img v-if="t.album_art_url" :src="t.album_art_url" alt="" loading="lazy">
            <span v-else aria-hidden="true">{{ t.title?.charAt(0) || 'M' }}</span>
          </span>
          <span class="copy">
            <strong>{{ t.title }}</strong>
            <span>{{ t.artist }}<template v-if="t.album_name"> · {{ t.album_name }}</template></span>
          </span>
          <span class="actions">
            <button class="btn btn-secondary btn-sm" type="button" @click="playArtistTrack(t)">{{ isCurrentPlaying(t, 'preview') ? 'Pause' : 'Preview' }}</button>
            <button class="btn btn-sm" :class="importingTracks[t.title] === 'done' ? 'btn-secondary' : 'btn-primary'" type="button" :disabled="!!importingTracks[t.title]" @click="importiTunes(t)">{{ addLabel(t) }}</button>
          </span>
        </li>
      </ul>
    </div>

    <!-- By song or link -->
    <div v-if="searchMode === 'track'" role="tabpanel">
      <form class="search" @submit.prevent="handleSearch">
        <input v-model="searchQuery" class="input-text" type="search" placeholder="Song title" aria-label="Song title">
        <button class="btn btn-primary" type="submit" :disabled="isSearching || !searchQuery.trim()">{{ isSearching ? 'Searching…' : 'Search' }}</button>
      </form>

      <ul v-if="searchResults.length" class="grid">
        <li v-for="t in searchResults" :key="t.spotify_id" class="track">
          <span class="art">
            <img v-if="t.album_art_url" :src="t.album_art_url" alt="" loading="lazy">
            <span v-else aria-hidden="true">{{ t.title?.charAt(0) || 'M' }}</span>
          </span>
          <span class="copy">
            <strong>{{ t.title }}</strong>
            <span>{{ t.artist }}</span>
          </span>
          <span class="actions">
            <button class="btn btn-secondary btn-sm" type="button" @click="playSearchTrack(t)">{{ isCurrentPlaying(t, 'preview') ? 'Pause' : 'Preview' }}</button>
            <button class="btn btn-sm" :class="importingTracks[t.title] === 'done' ? 'btn-secondary' : 'btn-primary'" type="button" :disabled="!!importingTracks[t.title]" @click="importiTunes(t)">{{ addLabel(t) }}</button>
          </span>
        </li>
      </ul>

      <section class="url-section">
        <h2 class="sub-title">Have a Spotify link?</h2>
        <form class="search" @submit.prevent="importSpotifyUrl()">
          <input v-model="spotifyUrl" class="input-text" type="url" placeholder="https://open.spotify.com/track/…" aria-label="Spotify track link">
          <button class="btn btn-primary" type="submit" :disabled="isImporting || !spotifyUrl">{{ isImporting ? 'Importing…' : 'Import' }}</button>
        </form>
      </section>

      <div v-if="importedSong" class="imported">
        <span class="art">
          <img v-if="importedSong.album_art_url" :src="importedSong.album_art_url" alt="">
          <span v-else aria-hidden="true">{{ importedSong.title?.charAt(0) || 'M' }}</span>
        </span>
        <span class="copy">
          <strong>{{ importedSong.title }}</strong>
          <span>{{ importedSong.artist }}</span>
        </span>
        <span v-if="importedSong.mood" class="badge" :class="`badge-${moodKey(importedSong.mood)}`">{{ importedSong.mood }}</span>
        <router-link class="btn btn-secondary btn-sm" :to="`/library/${importedSong.id}`">Open song</router-link>
      </div>
    </div>

    <div v-if="toast" class="toast" role="status">{{ toast }}</div>
  </section>
</template>

<style scoped>
.page { max-width: 1100px; margin: auto; }
.heading { display: grid; gap: 10px; margin-bottom: 24px; }
.alert-error { margin-bottom: 16px; }

.search { display: flex; gap: 10px; }
.search .input-text { flex: 1; }

.suggest { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 12px; }
.suggest-label { color: var(--faint); font: 500 0.72rem var(--font-mono); letter-spacing: 0.04em; }

.grid { list-style: none; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 330px), 1fr)); gap: 10px; margin-top: 22px; }
.track, .imported {
  display: grid;
  grid-template-columns: 56px minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  background: var(--surface);
}
.track:hover { border-color: var(--line-strong); }
.art { width: 56px; height: 56px; display: grid; place-items: center; overflow: hidden; border-radius: var(--r-sm); background: var(--surface-3); font: 600 1.3rem var(--font-display); }
.art img { width: 100%; height: 100%; object-fit: cover; }
.copy { display: grid; min-width: 0; }
.copy strong, .copy span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.copy span { color: var(--muted); font-size: 0.82rem; }
.actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }

.url-section { display: grid; gap: 10px; margin-top: 32px; padding-top: 24px; border-top: 1px solid var(--line); }
.sub-title { font: 600 1rem var(--font-display); }

.imported { grid-template-columns: 56px minmax(0, 1fr) auto auto; margin-top: 16px; border-color: color-mix(in srgb, var(--ok) 40%, transparent); }

.empty { display: grid; gap: 6px; justify-items: center; margin-top: 22px; padding: 56px 20px; border: 1px dashed var(--line-strong); border-radius: var(--r-lg); text-align: center; }
.empty h2 { font: 600 1.05rem var(--font-display); }
.empty p { color: var(--muted); }

.skeleton { height: 78px; border-radius: var(--r-lg); background: linear-gradient(90deg, var(--surface), var(--surface-3), var(--surface)); background-size: 200% 100%; animation: shimmer 1.3s infinite; }

.toast { position: fixed; right: 24px; bottom: 110px; z-index: 100; padding: 12px 16px; border: 1px solid var(--line-strong); border-radius: var(--r-md); background: var(--surface-2); color: var(--text); font-size: 0.88rem; box-shadow: var(--shadow-lg); }

@media (max-width: 560px) {
  .search { flex-direction: column; }
  .track { grid-template-columns: 48px minmax(0, 1fr); }
  .art { width: 48px; height: 48px; }
  .actions { grid-column: 1 / -1; justify-content: flex-start; }
  .imported { grid-template-columns: 48px minmax(0, 1fr); }
}
</style>
