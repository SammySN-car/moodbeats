<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import client from '../../../api/client'
import { usePlayer } from '../../../shared/composables/usePlayer'
import { useAlbumArt } from '../../../shared/composables/useAlbumArt'

const route = useRoute()
const { playTrack, toggleSave, setQueue, playerState } = usePlayer()
const { getArtFallback } = useAlbumArt()

const song = ref(null)
const loading = ref(true)
const error = ref('')
const albumArt = ref(null)

const KNOWN_MOODS = ['euphoric', 'chill', 'sad', 'energetic', 'romantic']
const moodKey = computed(() => {
  const m = (song.value?.mood || '').toLowerCase()
  return KNOWN_MOODS.includes(m) ? m : 'neutral'
})

function formatDuration(sec) {
  if (!sec) return ''
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

// Measured audio features as 0-100 bars; anything missing is listed once as "not measured".
const FEATURES = [
  ['energy', 'Energy'], ['valence', 'Valence'], ['danceability', 'Danceability'],
  ['acousticness', 'Acousticness'], ['instrumentalness', 'Instrumentalness'],
  ['speechiness', 'Speechiness'], ['liveness', 'Liveness'], ['mood_confidence', 'Mood confidence'],
]
// Songs that were never analysed keep valence and energy at exactly 0.5.
const analysed = computed(() => {
  const s = song.value
  return s && typeof s.valence === 'number' && typeof s.energy === 'number' && !(s.valence === 0.5 && s.energy === 0.5)
})

// Before analysis these three hold the 0.5 placeholder; showing it as 50% would be invented.
const PLACEHOLDER_FEATURES = ['energy', 'valence', 'danceability']
function isMeasured(key) {
  const v = song.value?.[key]
  if (typeof v !== 'number') return false
  return analysed.value || !(PLACEHOLDER_FEATURES.includes(key) && v === 0.5)
}
const measured = computed(() => FEATURES
  .filter(([key]) => isMeasured(key))
  .map(([key, label]) => ({ key, label, pct: Math.round(song.value[key] * 100) })))
const notMeasured = computed(() => FEATURES
  .filter(([key]) => !isMeasured(key))
  .map(([, label]) => label.toLowerCase()))

const sentiment = computed(() => {
  const v = song.value?.lyrics_sentiment
  if (typeof v !== 'number' || v === 0) return null
  return `${v > 0 ? '+' : ''}${Math.round(v * 100)}`
})

const isPlaying = (mode) => playerState.currentTrack?.id === song.value?.id && playerState.isPlaying && playerState.mode === mode

async function fetchSong() {
  try {
    const res = await client.get(`/songs/${route.params.id}`)
    song.value = res.data
  } catch {
    error.value = 'This song could not be loaded. It may have been removed from your library.'
  } finally {
    loading.value = false
  }
}

async function fetchAlbumArt() {
  if (!song.value) return
  try {
    const res = await client.get('/songs/album-art', { params: { title: song.value.title, artist: song.value.artist || '' } })
    albumArt.value = res.data?.album_art_url || null
  } catch {
    albumArt.value = null
  }
}

async function handleSave() {
  if (!song.value) return
  const res = await toggleSave(song.value)
  if (res) song.value.saved = !song.value.saved
}

function play(mode) {
  setQueue([song.value], 0)
  playTrack(song.value, mode)
}

onMounted(async () => {
  await fetchSong()
  await fetchAlbumArt()
})
</script>

<template>
  <section class="song-detail">
    <button class="btn btn-secondary btn-sm back" type="button" @click="$router.back()">← Back</button>

    <div v-if="loading" class="loading" aria-busy="true">Loading song…</div>

    <p v-else-if="error" class="alert-error" role="alert">{{ error }}</p>

    <div v-else-if="song" class="detail-grid">
      <div class="art-col">
        <div class="art" :style="albumArt ? null : { background: getArtFallback(song.title) }">
          <img v-if="albumArt" :src="albumArt" :alt="`Cover of ${song.title}`">
          <span v-else aria-hidden="true">{{ song.title?.charAt(0) || 'M' }}</span>
        </div>
        <div class="play-actions">
          <button class="btn btn-primary" type="button" @click="play('preview')">{{ isPlaying('preview') ? 'Pause' : 'Play preview' }}</button>
          <button class="btn btn-secondary" type="button" @click="play('full')">{{ isPlaying('full') ? 'Pause' : 'Full song' }}</button>
          <button class="btn btn-secondary save" type="button" :class="{ saved: song.saved }" :aria-pressed="!!song.saved" @click="handleSave">
            {{ song.saved ? 'Saved' : 'Save' }}
          </button>
        </div>
      </div>

      <div class="info">
        <header class="info-head">
          <span v-if="song.mood" class="badge" :class="`badge-${moodKey}`">{{ song.mood }}</span>
          <h1 class="title">{{ song.title }}</h1>
          <p class="artist">{{ song.artist }}</p>
        </header>

        <dl class="facts">
          <div v-if="song.genre"><dt>Genre</dt><dd>{{ song.genre }}</dd></div>
          <div v-if="song.duration_sec"><dt>Length</dt><dd class="num">{{ formatDuration(song.duration_sec) }}</dd></div>
          <div v-if="song.tempo"><dt>Tempo</dt><dd class="num">{{ Math.round(song.tempo) }} BPM</dd></div>
          <div v-if="sentiment"><dt>Lyrics sentiment</dt><dd class="num">{{ sentiment }}</dd></div>
          <div><dt>Plays</dt><dd class="num">{{ song.play_count || 0 }}</dd></div>
          <div><dt>Skips</dt><dd class="num">{{ song.skip_count || 0 }}</dd></div>
          <div v-if="song.total_listen_sec"><dt>Listened</dt><dd class="num">{{ formatDuration(song.total_listen_sec) }}</dd></div>
          <div v-if="song.last_played_at"><dt>Last played</dt><dd>{{ new Date(song.last_played_at).toLocaleDateString() }}</dd></div>
        </dl>

        <div class="analysis">
          <figure class="spot">
            <div class="spot-plane" :class="{ empty: !analysed }">
              <span
                v-if="analysed"
                class="spot-dot"
                :class="`d-${moodKey}`"
                :style="{ left: song.valence * 100 + '%', top: (1 - song.energy) * 100 + '%' }"
              ></span>
              <span v-else class="spot-empty">Not analysed yet</span>
            </div>
            <figcaption>Where it sits: valence → , energy ↑</figcaption>
          </figure>

          <div class="features">
            <h2 class="features-title">Audio features</h2>
            <ul v-if="measured.length" class="bars">
              <li v-for="f in measured" :key="f.key">
                <span class="bar-label">{{ f.label }}</span>
                <span class="bar"><span :style="{ width: f.pct + '%' }"></span></span>
                <span class="num bar-pct">{{ f.pct }}</span>
              </li>
            </ul>
            <p v-if="notMeasured.length" class="not-measured">Not measured: {{ notMeasured.join(', ') }}.</p>
          </div>
        </div>

        <a v-if="song.spotify_url" :href="song.spotify_url" target="_blank" rel="noopener noreferrer" class="btn btn-secondary spotify">Open in Spotify ↗</a>
      </div>
    </div>
  </section>
</template>

<style scoped>
.song-detail { max-width: 1100px; margin: auto; padding-bottom: 40px; }
.back { margin-bottom: 28px; }
.loading { padding: 100px 0; text-align: center; color: var(--muted); }

.detail-grid { display: grid; grid-template-columns: minmax(0, 340px) minmax(0, 1fr); gap: 44px; align-items: start; }

.art-col { position: sticky; top: 88px; display: grid; gap: 16px; }
.art { aspect-ratio: 1; overflow: hidden; border-radius: var(--r-xl); display: grid; place-items: center; color: var(--text); font: 600 5rem var(--font-display); }
.art img { width: 100%; height: 100%; object-fit: cover; }
.play-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.play-actions .btn { flex: 1 1 auto; }
.save.saved { border-color: var(--mood-romantic); color: var(--mood-romantic); }

.info { display: grid; gap: 28px; min-width: 0; }
.info-head { display: grid; gap: 10px; justify-items: start; }
.title { font: 600 clamp(1.7rem, 3.6vw, 2.6rem)/1.08 var(--font-display); letter-spacing: -0.025em; }
.artist { color: var(--muted); font-size: 1.1rem; }

.facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 16px 20px; padding: 18px 0; border-block: 1px solid var(--line); }
.facts div { display: grid; gap: 4px; }
.facts dt { color: var(--faint); font: 500 0.68rem var(--font-mono); letter-spacing: 0.06em; text-transform: uppercase; }
.facts dd { font-weight: 600; text-transform: capitalize; }
.facts dd.num { text-transform: none; }

.analysis { display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 28px; align-items: start; }
.spot { margin: 0; display: grid; gap: 8px; }
.spot-plane {
  position: relative;
  aspect-ratio: 1;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background:
    linear-gradient(var(--line-strong), var(--line-strong)) 50% 0 / 1px 100% no-repeat,
    linear-gradient(var(--line-strong), var(--line-strong)) 0 50% / 100% 1px no-repeat,
    var(--surface);
}
.spot-dot { position: absolute; width: 16px; height: 16px; border-radius: 50%; transform: translate(-50%, -50%); box-shadow: 0 0 0 4px var(--bg); }
.spot-plane.empty { display: grid; place-items: center; background: var(--surface); }
.spot-empty { padding: 4px 8px; border-radius: var(--r-sm); background: var(--surface); color: var(--muted); font-size: 0.8rem; }
.spot figcaption { color: var(--faint); font: 400 0.68rem var(--font-mono); }
.d-euphoric { background: var(--mood-euphoric); }
.d-chill { background: var(--mood-chill); }
.d-sad { background: var(--mood-sad); }
.d-energetic { background: var(--mood-energetic); }
.d-romantic { background: var(--mood-romantic); }
.d-neutral { background: var(--mood-neutral); }

.features { display: grid; gap: 14px; }
.features-title { font: 600 0.72rem/1 var(--font-mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
.bars { list-style: none; display: grid; gap: 10px; }
.bars li { display: grid; grid-template-columns: 130px 1fr 32px; gap: 12px; align-items: center; font-size: 0.88rem; }
.bar { height: 6px; border-radius: var(--r-full); background: var(--surface-3); overflow: hidden; }
.bar span { display: block; height: 100%; border-radius: inherit; background: var(--text); }
.bar-pct { text-align: right; color: var(--muted); font-size: 0.72rem; }
.not-measured { color: var(--faint); font-size: 0.82rem; }

.spotify { justify-self: start; }

@media (max-width: 860px) {
  .detail-grid { grid-template-columns: 1fr; gap: 28px; }
  .art-col { position: static; max-width: 360px; }
  .analysis { grid-template-columns: 1fr; }
  .spot { max-width: 220px; }
}
@media (max-width: 480px) {
  .bars li { grid-template-columns: 108px 1fr 30px; }
}
</style>
