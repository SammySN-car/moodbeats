<script setup>
import { ref, onMounted, onUnmounted, computed, watch } from 'vue'
import client from '../../../api/client'
import { usePlayer } from '../../../shared/composables/usePlayer'
import { useAlbumArt } from '../../../shared/composables/useAlbumArt'

const { playTrack, playerState, setQueue, toggleSave } = usePlayer()
const { getAlbumArt, getArtFallback: getArtGradient, fetchBatch } = useAlbumArt()

const KNOWN_MOODS = ['euphoric', 'chill', 'sad', 'energetic', 'romantic']
const moodKey = (m) => (KNOWN_MOODS.includes((m || '').toLowerCase()) ? m.toLowerCase() : 'neutral')

function formatDuration(sec) {
  if (!sec) return ''
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

async function handleSave(song) {
  const res = await toggleSave(song)
  if (res) song.saved = !song.saved
}

const songs = ref([])
const loading = ref(true)
const loadingMore = ref(false)
const error = ref('')
const query = ref('')
const filter = ref('All')
const total = ref(null)
const pageSize = 30
const hasMore = computed(() => total.value !== null && songs.value.length < total.value)

const moods = ['All', 'Euphoric', 'Chill', 'Sad', 'Energetic']

// Search runs on the server across the whole library, debounced while typing.
let searchTimeout = null
const debouncedQuery = ref('')
watch(query, (val) => {
  clearTimeout(searchTimeout)
  searchTimeout = setTimeout(() => { debouncedQuery.value = val.trim() }, 350)
})

let requestId = 0
function currentParams() {
  const params = {}
  if (filter.value !== 'All') params.mood = filter.value.toLowerCase()
  if (debouncedQuery.value) params.q = debouncedQuery.value
  return params
}

async function fetchSongs(reset = false) {
  const id = ++requestId
  if (reset) {
    songs.value = []
    total.value = null
    loading.value = true
  } else {
    loadingMore.value = true
  }
  error.value = ''
  try {
    const params = currentParams()
    const [songsRes, countRes] = await Promise.all([
      client.get('/songs', { params: { ...params, offset: songs.value.length, limit: pageSize } }),
      reset ? client.get('/songs/count', { params }) : Promise.resolve(null),
    ])
    if (id !== requestId) return // a newer filter or search replaced this one
    songs.value.push(...songsRes.data)
    if (countRes) total.value = countRes.data.count
  } catch {
    if (id === requestId) error.value = 'Your library could not be loaded. Check that the server is running, then reload.'
  } finally {
    if (id === requestId) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

watch([filter, debouncedQuery], () => fetchSongs(true))

async function deleteSong(song) {
  if (!confirm(`Remove "${song.title}" from your library?`)) return
  try {
    await client.delete(`/songs/${song.id}`)
    songs.value = songs.value.filter(s => s.id !== song.id)
    if (total.value) total.value--
  } catch {
    error.value = `"${song.title}" could not be removed. Try again.`
  }
}

function isCurrentPlaying(song, type) {
  return playerState.currentTrack?.id === song.id && playerState.isPlaying && (!type || playerState.mode === type)
}

function playSong(song, mode = 'preview') {
  setQueue(songs.value, songs.value.findIndex(s => s.id === song.id))
  playTrack(song, mode)
}

watch(songs, () => { fetchBatch(songs.value.slice(-pageSize)) }, { deep: false })

const countLabel = computed(() => {
  if (total.value === null) return 'Counting…'
  const n = total.value.toLocaleString('en')
  return `${n} ${total.value === 1 ? 'song' : 'songs'}`
})

// Infinite scroll
const sentinel = ref(null)
let observer = null

onMounted(() => {
  fetchSongs(true)
  observer = new IntersectionObserver(
    (entries) => {
      if (entries[0].isIntersecting && hasMore.value && !loading.value && !loadingMore.value) fetchSongs(false)
    },
    { rootMargin: '300px' }
  )
})

watch(sentinel, (el) => {
  if (el) observer?.observe(el)
  else observer?.disconnect()
})

onUnmounted(() => observer?.disconnect())
</script>

<template>
  <section class="page">
    <header class="heading">
      <div class="heading-copy">
        <p class="page-eyebrow">Library</p>
        <h1 class="page-title">Your songs</h1>
      </div>
      <p class="count num" aria-live="polite">{{ countLabel }}</p>
    </header>

    <div class="toolbar">
      <label class="search">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
        <input v-model="query" type="search" placeholder="Search titles and artists" aria-label="Search titles and artists">
      </label>
      <div class="pills" role="group" aria-label="Filter by mood">
        <button
          v-for="mood in moods"
          :key="mood"
          type="button"
          class="pill"
          :class="[`pill-${mood.toLowerCase()}`, { active: filter === mood }]"
          :aria-pressed="filter === mood"
          @click="filter = mood"
        >
          <span v-if="mood !== 'All'" class="dot" aria-hidden="true"></span>{{ mood }}
        </button>
      </div>
    </div>

    <p v-if="error" class="alert-error" role="alert">{{ error }}</p>

    <div v-if="loading" class="rows" aria-busy="true" aria-label="Loading songs">
      <div v-for="n in 8" :key="n" class="skeleton row-skeleton"></div>
    </div>

    <div v-else-if="!songs.length && !error" class="empty">
      <template v-if="debouncedQuery || filter !== 'All'">
        <h2>No songs match</h2>
        <p>Nothing in your library matches<template v-if="debouncedQuery"> “{{ debouncedQuery }}”</template><template v-if="filter !== 'All'"> in {{ filter.toLowerCase() }}</template>. Try another word or choose All.</p>
      </template>
      <template v-else>
        <h2>Your library is empty</h2>
        <p>Import songs and they appear here with their mood.</p>
        <router-link to="/import" class="btn btn-primary">Import music</router-link>
      </template>
    </div>

    <div v-else-if="songs.length" class="table-wrap">
      <div class="table-head" aria-hidden="true">
        <span>#</span><span>Title</span><span>Artist</span><span>Mood</span><span>Genre</span>
        <span class="r">Time</span><span class="r">Plays</span><span class="r">Skips</span><span></span>
      </div>
      <div
        v-for="(song, index) in songs"
        :key="song.id"
        class="song-row"
        :class="{ playing: isCurrentPlaying(song) }"
        @dblclick="playSong(song)"
      >
        <span class="num idx">{{ index + 1 }}</span>
        <span class="title">
          <span class="mini-art" :style="getAlbumArt(song) ? null : { background: getArtGradient(song.title) }">
            <img v-if="getAlbumArt(song)" :src="getAlbumArt(song)" alt="" loading="lazy">
            <template v-else>{{ song.title?.charAt(0) || 'M' }}</template>
          </span>
          <span class="title-copy">
            <router-link :to="`/library/${song.id}`" class="title-link">{{ song.title }}</router-link>
            <span class="artist-sub">{{ song.artist }}</span>
          </span>
        </span>
        <span class="artist c-wide">{{ song.artist }}</span>
        <span class="c-wide"><span v-if="song.mood" class="badge" :class="`badge-${moodKey(song.mood)}`">{{ song.mood }}</span></span>
        <span class="genre c-wide">{{ song.genre || '' }}</span>
        <span class="num r c-wide">{{ formatDuration(song.duration_sec) }}</span>
        <span class="num r c-wide">{{ song.play_count || 0 }}</span>
        <span class="num r c-wide">{{ song.skip_count || 0 }}</span>
        <span class="row-actions">
          <button type="button" class="icon" :aria-label="`${isCurrentPlaying(song, 'preview') ? 'Pause' : 'Play preview of'} ${song.title}`" @click="playSong(song)">
            <svg v-if="isCurrentPlaying(song, 'preview')" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14" /></svg>
            <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12-7.5z" /></svg>
          </button>
          <button type="button" class="icon text" :aria-label="`Play full ${song.title}`" @click="playSong(song, 'full')">Full</button>
          <button type="button" class="icon" :class="{ saved: song.saved }" :aria-pressed="!!song.saved" :aria-label="`${song.saved ? 'Unsave' : 'Save'} ${song.title}`" @click="handleSave(song)">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" /></svg>
          </button>
          <button type="button" class="icon" :aria-label="`Remove ${song.title}`" @click="deleteSong(song)">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
          </button>
        </span>
      </div>

      <div ref="sentinel" class="sentinel"></div>
      <p v-if="loadingMore" class="list-note">Loading more songs…</p>
      <p v-else-if="!hasMore" class="list-note">That's every song{{ debouncedQuery || filter !== 'All' ? ' that matches' : '' }}.</p>
    </div>
  </section>
</template>

<style scoped>
.page { max-width: 1240px; margin: auto; }
.heading { display: flex; justify-content: space-between; align-items: end; gap: 16px; margin-bottom: 22px; }
.heading-copy { display: grid; gap: 10px; }
.count { color: var(--muted); font-size: 0.8rem; white-space: nowrap; }

.toolbar { display: grid; gap: 12px; margin-bottom: 20px; }
.search {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 14px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-md);
  background: var(--surface);
}
.search:focus-within { border-color: var(--text); }
.search svg { width: 18px; height: 18px; flex: none; fill: none; stroke: var(--muted); stroke-width: 2; stroke-linecap: round; }
.search input { width: 100%; height: 46px; border: 0; outline: 0; background: transparent; color: var(--text); font: 400 0.95rem var(--font); }
.search input::placeholder { color: var(--faint); }

.pills { display: flex; flex-wrap: wrap; gap: 8px; }
.pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 34px;
  padding: 0 13px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-full);
  background: transparent;
  color: var(--muted);
  font: 500 0.82rem var(--font);
  cursor: pointer;
}
.pill .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--pc); }
.pill:hover { color: var(--text); }
.pill.active { color: var(--action-ink); background: var(--action); border-color: var(--action); }
.pill-euphoric { --pc: var(--mood-euphoric); }
.pill-chill { --pc: var(--mood-chill); }
.pill-sad { --pc: var(--mood-sad); }
.pill-energetic { --pc: var(--mood-energetic); }

.alert-error { margin-bottom: 16px; }

.table-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); }
.table-head, .song-row {
  min-width: 920px;
  display: grid;
  grid-template-columns: 40px 1.6fr 1fr 0.8fr 0.7fr 0.45fr 0.4fr 0.4fr 150px;
  align-items: center;
  gap: 12px;
  padding: 0 16px;
}
.table-head { height: 42px; border-bottom: 1px solid var(--line); color: var(--faint); font: 500 0.66rem var(--font-mono); letter-spacing: 0.06em; text-transform: uppercase; }
.r { text-align: right; }
.song-row { min-height: 60px; border-bottom: 1px solid var(--line); color: var(--muted); font-size: 0.88rem; }
.song-row:last-of-type { border-bottom: 0; }
.song-row:hover { background: var(--surface-2); color: var(--text); }
.song-row.playing { background: var(--surface-2); }
.song-row.playing .title-link { text-decoration: underline; text-decoration-color: var(--text); }
.idx { color: var(--faint); font-size: 0.75rem; }
.title { display: flex; align-items: center; gap: 12px; min-width: 0; }
.title-link { overflow: hidden; color: var(--text); font-weight: 500; text-decoration: none; text-overflow: ellipsis; white-space: nowrap; }
.title-link:hover { text-decoration: underline; }
.artist { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mini-art { width: 36px; height: 36px; display: grid; place-items: center; flex: none; overflow: hidden; border-radius: var(--r-sm); color: var(--text); font: 600 0.85rem var(--font-display); }
.mini-art img { width: 100%; height: 100%; object-fit: cover; }
.genre { color: var(--faint); font-size: 0.8rem; text-transform: capitalize; }
.song-row .num { font-size: 0.75rem; }

.row-actions { display: flex; justify-content: flex-end; gap: 2px; }
.icon {
  min-width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  padding: 0 6px;
  border: 0;
  border-radius: var(--r-sm);
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.icon.text { font: 600 0.72rem var(--font); }
.icon:hover { color: var(--text); background: var(--surface-3); }
.icon svg { width: 17px; height: 17px; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }
.icon.saved { color: var(--mood-romantic); }
.icon.saved svg { fill: currentColor; }

.sentinel { height: 1px; }
.list-note { padding: 18px; text-align: center; color: var(--faint); font-size: 0.82rem; }

.empty { display: grid; gap: 8px; justify-items: center; padding: 64px 20px; border: 1px dashed var(--line-strong); border-radius: var(--r-lg); text-align: center; }
.empty h2 { font: 600 1.1rem var(--font-display); }
.empty p { color: var(--muted); max-width: 32rem; }
.empty .btn { margin-top: 6px; }

.rows { display: grid; gap: 4px; }
.skeleton { background: linear-gradient(90deg, var(--surface), var(--surface-3), var(--surface)); background-size: 200% 100%; animation: shimmer 1.3s infinite; }
.row-skeleton { height: 56px; border-radius: var(--r-sm); }

.title-copy { display: grid; min-width: 0; }
.artist-sub { display: none; overflow: hidden; color: var(--muted); font-size: 0.8rem; text-overflow: ellipsis; white-space: nowrap; }

@media (max-width: 640px) {
  .heading { align-items: start; flex-direction: column; gap: 6px; }
  /* On a phone the table becomes a list: number, title with artist, actions. */
  .table-head { display: none; }
  .song-row { min-width: 0; grid-template-columns: 26px minmax(0, 1fr) auto; gap: 10px; padding: 8px 10px; }
  .c-wide { display: none; }
  .artist-sub { display: block; }
  .row-actions .icon.text { display: none; }
}
</style>
