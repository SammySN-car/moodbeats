<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import client from '../../../api/client'
import { usePlayer } from '../../../shared/composables/usePlayer'
import { useAlbumArt } from '../../../shared/composables/useAlbumArt'

const router = useRouter()
const { playTrack, playerState, setQueue } = usePlayer()
const { getAlbumArt, getArtFallback: getArtGradient, fetchBatch } = useAlbumArt()

// The four moods sit in the four corners of the valence x energy plane.
const MOODS = [
  { key: 'energetic', label: 'Energetic', corner: 'top-left', hint: 'intense, darker' },
  { key: 'euphoric', label: 'Euphoric', corner: 'top-right', hint: 'intense, bright' },
  { key: 'sad', label: 'Sad', corner: 'bottom-left', hint: 'calm, darker' },
  { key: 'chill', label: 'Chill', corner: 'bottom-right', hint: 'calm, bright' },
]
const SAMPLE_PER_MOOD = 120

const recentlyPlayed = ref([])
const points = ref([])
const counts = ref({})
const mapLoading = ref(true)

const userName = computed(() => localStorage.getItem('userName') || 'Listener')
const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 12) return 'Good morning'
  if (h < 17) return 'Good afternoon'
  return 'Good evening'
})

const totalSongs = computed(() => Object.values(counts.value).reduce((a, b) => a + b, 0))
const moodShare = computed(() => MOODS.map(m => ({
  ...m,
  count: counts.value[m.key] || 0,
  pct: totalSongs.value ? Math.round(((counts.value[m.key] || 0) / totalSongs.value) * 100) : 0,
})))

function formatCount(n) {
  return new Intl.NumberFormat('en', { notation: n >= 10000 ? 'compact' : 'standard' }).format(n)
}

function formatDuration(sec) {
  if (!sec) return ''
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

// The server returns a random sample of analysed songs per mood (id, valence, energy, mood).
async function loadMap() {
  mapLoading.value = true
  try {
    const [dist, sample] = await Promise.all([
      client.get('/analytics/mood-distribution').catch(() => ({ data: {} })),
      client.get('/analytics/mood-map', { params: { per_mood: SAMPLE_PER_MOOD } }).catch(() => ({ data: [] })),
    ])
    counts.value = dist.data || {}
    points.value = (sample.data || []).map(s => ({ id: s.id, x: s.valence * 100, y: (1 - s.energy) * 100, mood: s.mood }))
  } finally {
    mapLoading.value = false
  }
}

async function loadRecent() {
  try {
    const res = await client.get('/listening/history', { params: { limit: 12 } })
    const seen = new Set()
    recentlyPlayed.value = res.data
      .map(h => h.song || h)
      .filter(s => s && !seen.has(s.id) && seen.add(s.id))
      .slice(0, 8)
    fetchBatch(recentlyPlayed.value)
  } catch (e) {
    console.warn('Recently played could not be loaded:', e)
  }
}

function playMood(mood) {
  router.push({ path: '/discover', query: { mood } })
}

function isCurrentPlaying(song) {
  return playerState.currentTrack?.id === song.id && playerState.isPlaying
}

onMounted(() => {
  loadMap()
  loadRecent()
})
</script>

<template>
  <section class="home">
    <header class="page-head">
      <p class="page-eyebrow">Home</p>
      <h1 class="page-title">{{ greeting }}, {{ userName }}</h1>
      <p class="page-lead">Your library on the mood map. Pick a corner to play that mood.</p>
    </header>

    <div class="home-grid">
      <figure class="mood-map" :aria-busy="mapLoading">
        <div class="plane">
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img"
               :aria-label="`${points.length} songs plotted by valence and energy`">
            <line x1="50" y1="0" x2="50" y2="100" class="axis" />
            <line x1="0" y1="50" x2="100" y2="50" class="axis" />
            <circle
              v-for="p in points"
              :key="p.id"
              :cx="p.x"
              :cy="p.y"
              r="0.85"
              :class="`pt pt-${p.mood}`"
            />
          </svg>

          <button
            v-for="m in moodShare"
            :key="m.key"
            type="button"
            class="corner"
            :class="[`corner-${m.corner}`, `c-${m.key}`]"
            @click="playMood(m.key)"
          >
            <span class="corner-name"><span class="dot" aria-hidden="true"></span>{{ m.label }}</span>
            <span class="corner-meta">{{ m.hint }} · <span class="num">{{ formatCount(m.count) }}</span> songs</span>
            <span class="corner-cta">Play {{ m.label.toLowerCase() }} →</span>
          </button>

          <p v-if="mapLoading" class="map-loading">Plotting your library…</p>
        </div>
        <figcaption class="axes">
          <span class="axis-y">energy ↑</span>
          <span class="axis-x">valence →</span>
          <span class="axis-note">{{ points.length }} analysed songs shown</span>
        </figcaption>
      </figure>

      <aside class="side">
        <section class="side-block">
          <h2 class="side-title">Your library</h2>
          <p class="side-total"><span class="num">{{ totalSongs.toLocaleString('en') }}</span> songs</p>
          <ul class="share">
            <li v-for="m in moodShare" :key="m.key">
              <span class="share-name"><span class="dot" :class="`d-${m.key}`"></span>{{ m.label }}</span>
              <span class="share-bar"><span :class="`d-${m.key}`" :style="{ width: m.pct + '%' }"></span></span>
              <span class="num share-pct">{{ m.pct }}%</span>
            </li>
          </ul>
        </section>

        <section class="side-block">
          <h2 class="side-title">Not sure where you are?</h2>
          <p class="side-copy">Describe the feeling in your own words and MoodBeats finds the spot on the map for you.</p>
          <router-link class="btn btn-primary" to="/discover">Describe a feeling</router-link>
        </section>

        <section v-if="playerState.currentTrack" class="side-block now">
          <h2 class="side-title">Now playing</h2>
          <div class="now-row">
            <div class="now-art" :style="{ background: getArtGradient(playerState.currentTrack.title) }">
              <img v-if="getAlbumArt(playerState.currentTrack)" :src="getAlbumArt(playerState.currentTrack)" alt="">
            </div>
            <div class="now-copy">
              <strong>{{ playerState.currentTrack.title }}</strong>
              <span>{{ playerState.currentTrack.artist }}</span>
            </div>
          </div>
        </section>
      </aside>
    </div>

    <section v-if="recentlyPlayed.length" class="recent">
      <div class="recent-head">
        <h2 class="section-title">Recently played</h2>
        <router-link class="btn btn-secondary btn-sm" to="/library">Open library</router-link>
      </div>
      <div class="recent-row">
        <button
          v-for="(song, idx) in recentlyPlayed"
          :key="song.id"
          type="button"
          class="recent-card"
          @click="setQueue(recentlyPlayed, idx); playTrack(song, 'preview')"
        >
          <span class="cover" :class="{ playing: isCurrentPlaying(song) }">
            <img v-if="getAlbumArt(song)" :src="getAlbumArt(song)" alt="" loading="lazy">
            <span v-else class="cover-fallback" :style="{ background: getArtGradient(song.title) }">{{ song.title?.charAt(0) || '♪' }}</span>
          </span>
          <strong>{{ song.title }}</strong>
          <span class="artist">{{ song.artist }}<template v-if="song.duration_sec"> · <span class="num">{{ formatDuration(song.duration_sec) }}</span></template></span>
        </button>
      </div>
    </section>
  </section>
</template>

<style scoped>
.home { max-width: 1240px; margin: auto; }
.page-head { display: grid; gap: 10px; margin-bottom: 28px; }

.home-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(260px, 1fr);
  gap: 28px;
  align-items: start;
}

/* Signature: the mood plane */
.mood-map { margin: 0; }
.plane {
  position: relative;
  aspect-ratio: 1 / 1;
  max-height: 620px;
  border: 1px solid var(--line);
  border-radius: var(--r-xl);
  background:
    linear-gradient(var(--line) 1px, transparent 1px) 0 0 / 25% 25%,
    linear-gradient(90deg, var(--line) 1px, transparent 1px) 0 0 / 25% 25%,
    var(--surface);
  overflow: hidden;
}
.plane svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.axis { stroke: var(--line-strong); stroke-width: 0.25; vector-effect: non-scaling-stroke; }
.pt { opacity: 0.85; }
.pt-euphoric { fill: var(--mood-euphoric); }
.pt-chill { fill: var(--mood-chill); }
.pt-sad { fill: var(--mood-sad); }
.pt-energetic { fill: var(--mood-energetic); }
.pt-romantic { fill: var(--mood-romantic); }

.corner {
  position: absolute;
  width: min(44%, 230px);
  display: grid;
  gap: 4px;
  padding: 12px 14px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-md);
  background: color-mix(in srgb, var(--bg) 82%, transparent);
  color: var(--text);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s var(--ease), background-color 0.15s var(--ease);
}
.corner:hover, .corner:focus-visible { border-color: var(--c); background: color-mix(in srgb, var(--bg) 70%, var(--c) 8%); }
.corner-top-left { top: 14px; left: 14px; }
.corner-top-right { top: 14px; right: 14px; }
.corner-bottom-left { bottom: 14px; left: 14px; }
.corner-bottom-right { bottom: 14px; right: 14px; }
.c-energetic { --c: var(--mood-energetic); }
.c-euphoric { --c: var(--mood-euphoric); }
.c-sad { --c: var(--mood-sad); }
.c-chill { --c: var(--mood-chill); }
.corner-name { display: flex; align-items: center; gap: 8px; font: 600 0.95rem var(--font-display); letter-spacing: -0.01em; }
.corner-name .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--c); }
.corner-meta { color: var(--muted); font-size: 0.78rem; }
.corner-cta { color: var(--text); font-size: 0.8rem; font-weight: 600; opacity: 0.75; }
.corner:hover .corner-cta { opacity: 1; }

.map-loading { position: absolute; inset: 0; display: grid; place-items: center; color: var(--muted); font-size: 0.9rem; }

.axes { display: flex; flex-wrap: wrap; gap: 6px 18px; margin-top: 10px; color: var(--faint); font: 400 0.72rem var(--font-mono); }
.axis-note { margin-left: auto; }

/* Side panel */
.side { display: grid; gap: 14px; }
.side-block { display: grid; gap: 10px; padding: 18px; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); }
.side-block .btn { justify-self: start; }
.side-title { font: 600 0.75rem/1 var(--font-mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
.side-total { font-family: var(--font-display); font-weight: 600; font-size: 1.8rem; letter-spacing: -0.02em; }
.side-total .num { font-family: var(--font-display); }
.side-copy { color: var(--muted); }

.share { list-style: none; display: grid; gap: 10px; }
.share li { display: grid; grid-template-columns: 96px 1fr 44px; align-items: center; gap: 10px; font-size: 0.88rem; }
.share-name { display: flex; align-items: center; gap: 8px; }
.share-name .dot { width: 8px; height: 8px; border-radius: 50%; }
.share-bar { height: 6px; border-radius: var(--r-full); background: var(--surface-3); overflow: hidden; }
.share-bar span { display: block; height: 100%; border-radius: inherit; }
.share-pct { text-align: right; color: var(--muted); font-size: 0.75rem; }
.d-euphoric { background: var(--mood-euphoric); }
.d-chill { background: var(--mood-chill); }
.d-sad { background: var(--mood-sad); }
.d-energetic { background: var(--mood-energetic); }

.now-row { display: flex; align-items: center; gap: 12px; }
.now-art { width: 48px; height: 48px; flex: none; overflow: hidden; border-radius: var(--r-sm); }
.now-art img { width: 100%; height: 100%; object-fit: cover; }
.now-copy { display: grid; min-width: 0; }
.now-copy strong, .now-copy span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.now-copy span { color: var(--muted); font-size: 0.85rem; }

/* Recently played */
.recent { margin-top: 40px; }
.recent-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.section-title { font-family: var(--font-display); font-weight: 600; font-size: 1.25rem; letter-spacing: -0.02em; }
.recent-row { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(150px, 170px); gap: 16px; overflow-x: auto; padding-bottom: 6px; }
.recent-card { display: grid; gap: 4px; padding: 0; border: 0; background: none; color: var(--text); text-align: left; cursor: pointer; }
.recent-card .cover { position: relative; display: block; aspect-ratio: 1; overflow: hidden; border-radius: var(--r-md); background: var(--surface-2); margin-bottom: 6px; }
.recent-card .cover.playing { outline: 2px solid var(--text); outline-offset: 2px; }
.recent-card img, .cover-fallback { width: 100%; height: 100%; object-fit: cover; display: grid; place-items: center; font: 600 2rem var(--font-display); }
.recent-card strong { overflow: hidden; font-size: 0.9rem; text-overflow: ellipsis; white-space: nowrap; }
.recent-card .artist { overflow: hidden; color: var(--muted); font-size: 0.8rem; text-overflow: ellipsis; white-space: nowrap; }
.recent-card .num { font-size: 0.72rem; }

@media (max-width: 960px) {
  .home-grid { grid-template-columns: 1fr; }
}
@media (max-width: 520px) {
  .corner { width: 46%; padding: 9px 10px; }
  .corner-meta, .corner-cta { display: none; }
  .corner-top-left, .corner-top-right { top: 8px; }
  .corner-bottom-left, .corner-bottom-right { bottom: 8px; }
  .corner-top-left, .corner-bottom-left { left: 8px; }
  .corner-top-right, .corner-bottom-right { right: 8px; }
  .share li { grid-template-columns: 84px 1fr 40px; }
}
</style>
