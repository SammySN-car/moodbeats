<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import client from '../../../api/client'
import { usePlayer } from '../../../shared/composables/usePlayer'
import { useAlbumArt } from '../../../shared/composables/useAlbumArt'

const route = useRoute()
const router = useRouter()
const { playTrack, setQueue, playerState } = usePlayer()
const { getAlbumArt, getArtFallback, fetchBatch } = useAlbumArt()

const playlist = ref(null)
const loading = ref(true)
const error = ref('')
const deleting = ref(false)

// Long playlists render in pages so the page stays fast.
const PAGE = 100
const shown = ref(PAGE)
const items = computed(() => playlist.value?.items || [])
const visibleItems = computed(() => items.value.slice(0, shown.value))
watch(visibleItems, (list) => fetchBatch(list.slice(-PAGE).map(i => i.song).filter(Boolean)))

const KNOWN_MOODS = ['euphoric', 'chill', 'sad', 'energetic', 'romantic']
const moodKey = (m) => (KNOWN_MOODS.includes((m || '').toLowerCase()) ? m.toLowerCase() : 'neutral')

const moodMix = computed(() => {
  const counts = {}
  for (const item of items.value) {
    if (item.song?.mood) counts[moodKey(item.song.mood)] = (counts[moodKey(item.song.mood)] || 0) + 1
  }
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  return Object.entries(counts).map(([key, n]) => ({ key, pct: (n / total) * 100 })).sort((a, b) => b.pct - a.pct)
})
const fmtPct = (p) => (p > 0 && p < 1 ? '<1' : String(Math.round(p)))


function formatDuration(sec) {
  if (!sec) return ''
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

function formatRelativeTime(dateStr) {
  if (!dateStr) return ''
  const minutes = Math.floor((Date.now() - new Date(dateStr).getTime()) / 60000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} days ago`
  return new Date(dateStr).toLocaleDateString()
}

const totalDuration = computed(() => items.value.reduce((sum, item) => sum + (item.song?.duration_sec || 0), 0))

function formatTotalDuration(sec) {
  if (!sec) return '0 min'
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  return h > 0 ? `${h} h ${m} min` : `${m} min`
}

const isCurrentTrack = (song) => playerState.currentTrack?.id === song?.id

function playSong(index) {
  const tracks = items.value.map(i => i.song).filter(Boolean)
  const song = items.value[index]?.song
  if (!song) return
  setQueue(tracks, tracks.findIndex(t => t.id === song.id))
  playTrack(song, playerState.mode || 'preview')
}

function playAll() {
  const tracks = items.value.map(i => i.song).filter(Boolean)
  if (tracks.length) {
    setQueue(tracks, 0)
    playTrack(tracks[0], playerState.mode || 'preview')
  }
}

async function deletePlaylist() {
  if (!confirm(`Delete "${playlist.value.name}"? This cannot be undone.`)) return
  deleting.value = true
  try {
    await client.delete(`/playlists/${playlist.value.id}`)
    router.push('/playlists')
  } catch {
    error.value = 'The playlist could not be deleted. Try again.'
    deleting.value = false
  }
}

async function fetchPlaylist() {
  loading.value = true
  try {
    const res = await client.get(`/playlists/${route.params.id}`)
    playlist.value = res.data
  } catch {
    error.value = 'This playlist could not be loaded. It may have been deleted.'
  } finally {
    loading.value = false
  }
}

onMounted(fetchPlaylist)
</script>

<template>
  <section class="page">
    <router-link class="btn btn-secondary btn-sm back" to="/playlists">← Playlists</router-link>

    <div v-if="loading" class="loading" aria-busy="true">
      <div class="skeleton head"></div>
      <div v-for="n in 8" :key="n" class="skeleton row"></div>
    </div>

    <p v-else-if="error && !playlist" class="alert-error" role="alert">{{ error }}</p>

    <template v-else-if="playlist">
      <header class="pl-head">
        <div class="pl-copy">
          <p class="page-eyebrow">Playlist</p>
          <h1 class="page-title">{{ playlist.name }}</h1>
          <p v-if="playlist.description" class="page-lead">{{ playlist.description }}</p>
          <p class="meta num">{{ items.length.toLocaleString('en') }} songs · {{ formatTotalDuration(totalDuration) }} · made {{ formatRelativeTime(playlist.created_at) }}</p>
        </div>
        <div class="pl-actions">
          <button class="btn btn-primary" type="button" :disabled="!items.length" @click="playAll">Play all</button>
          <button class="btn btn-danger" type="button" :disabled="deleting" @click="deletePlaylist">{{ deleting ? 'Deleting…' : 'Delete playlist' }}</button>
        </div>
      </header>

      <p v-if="error" class="alert-error" role="alert">{{ error }}</p>

      <div v-if="moodMix.length" class="mix" aria-label="Mood mix of this playlist">
        <div class="mix-bar" aria-hidden="true">
          <span v-for="m in moodMix" :key="m.key" :class="`fill-${m.key}`" :style="{ width: m.pct + '%' }"></span>
        </div>
        <ul class="mix-legend">
          <li v-for="m in moodMix" :key="m.key"><span class="dot" :class="`fill-${m.key}`"></span>{{ m.key }} <span class="num">{{ fmtPct(m.pct) }}%</span></li>
        </ul>
      </div>

      <p v-if="!items.length" class="empty">This playlist has no songs.</p>

      <ol v-else class="tracks">
        <li v-for="(item, idx) in visibleItems" :key="item.id">
          <button class="track" :class="{ active: isCurrentTrack(item.song) }" type="button" :disabled="!item.song" @click="playSong(idx)">
            <span class="num idx">{{ idx + 1 }}</span>
            <span class="art" :style="item.song && getAlbumArt(item.song) ? null : { background: getArtFallback(item.song?.title) }">
              <img v-if="item.song && getAlbumArt(item.song)" :src="getAlbumArt(item.song)" alt="" loading="lazy">
            </span>
            <span class="info">
              <span class="t">{{ item.song?.title || 'Song no longer in your library' }}</span>
              <span class="a">{{ item.song?.artist || '' }}</span>
            </span>
            <span v-if="item.song?.mood" class="badge" :class="`badge-${moodKey(item.song.mood)}`">{{ item.song.mood }}</span>
            <span class="num dur">{{ formatDuration(item.song?.duration_sec) }}</span>
          </button>
        </li>
      </ol>

      <div v-if="shown < items.length" class="more">
        <button class="btn btn-secondary" type="button" @click="shown += PAGE">
          Show {{ Math.min(PAGE, items.length - shown) }} more
        </button>
        <span class="more-note num">{{ shown }} of {{ items.length.toLocaleString('en') }}</span>
      </div>
    </template>
  </section>
</template>

<style scoped>
.page { max-width: 1100px; margin: auto; }
.back { margin-bottom: 26px; }

.pl-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 20px; margin-bottom: 20px; }
.pl-copy { display: grid; gap: 10px; min-width: 0; }
.meta { color: var(--muted); font-size: 0.75rem; }
.pl-actions { display: flex; gap: 8px; flex-shrink: 0; }

.mix { display: grid; gap: 10px; padding: 16px 0 20px; border-bottom: 1px solid var(--line); margin-bottom: 8px; }
.mix-bar { display: flex; height: 10px; border-radius: var(--r-full); overflow: hidden; background: var(--surface-3); }
.mix-bar span { height: 100%; }
.mix-legend { list-style: none; display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 0.85rem; text-transform: capitalize; }
.mix-legend li { display: inline-flex; align-items: center; gap: 6px; }
.mix-legend .dot { width: 8px; height: 8px; border-radius: 50%; }
.mix-legend .num { color: var(--muted); font-size: 0.72rem; }
.fill-euphoric { background: var(--mood-euphoric); }
.fill-chill { background: var(--mood-chill); }
.fill-sad { background: var(--mood-sad); }
.fill-energetic { background: var(--mood-energetic); }
.fill-romantic { background: var(--mood-romantic); }
.fill-neutral { background: var(--mood-neutral); }

.tracks { list-style: none; }
.track {
  width: 100%;
  display: grid;
  grid-template-columns: 40px 42px minmax(0, 1fr) auto 52px;
  align-items: center;
  gap: 12px;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--r-md);
  background: transparent;
  color: var(--text);
  text-align: left;
  font: inherit;
  cursor: pointer;
}
.track:hover { background: var(--surface); }
.track.active { background: var(--surface-2); }
.track:disabled { cursor: default; opacity: 0.6; }
.idx { color: var(--faint); font-size: 0.75rem; text-align: right; }
.track.active .idx { color: var(--text); }
.art { width: 42px; height: 42px; overflow: hidden; border-radius: var(--r-sm); }
.art img { width: 100%; height: 100%; object-fit: cover; }
.info { display: grid; min-width: 0; }
.t, .a { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.t { font-weight: 500; }
.a { color: var(--muted); font-size: 0.85rem; }
.dur { color: var(--faint); font-size: 0.75rem; text-align: right; }

.more { display: flex; align-items: center; gap: 14px; justify-content: center; padding: 24px 0 8px; }
.more-note { color: var(--faint); font-size: 0.75rem; }
.empty { padding: 48px 0; text-align: center; color: var(--muted); }

.loading { display: grid; gap: 6px; }
.skeleton { background: linear-gradient(90deg, var(--surface), var(--surface-3), var(--surface)); background-size: 200% 100%; animation: shimmer 1.3s infinite; border-radius: var(--r-md); }
.skeleton.head { height: 110px; margin-bottom: 16px; }
.skeleton.row { height: 54px; }

@media (max-width: 640px) {
  .pl-head { flex-direction: column; align-items: stretch; }
  .track { grid-template-columns: 30px 40px minmax(0, 1fr) 44px; }
  .track .badge { display: none; }
}
</style>
