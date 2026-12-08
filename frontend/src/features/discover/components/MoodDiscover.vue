<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import client from '../../../api/client'
import { usePlayer } from '../../../shared/composables/usePlayer'
import { useAlbumArt } from '../../../shared/composables/useAlbumArt'

const route = useRoute()
const { playTrack, playerState, setQueue } = usePlayer()
const { fetchAlbumArt, getAlbumArt, getArtFallback: getArtGradient } = useAlbumArt()

function formatDuration(sec) {
  if (!sec) return ''
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}
const mood = ref('')
const isGenerating = ref(false)
const playlist = ref(null)
const error = ref('')
const addingTrack = ref({})
// Covers whose image failed to load fall back to the letter placeholder.
const brokenArt = ref(new Set())
const artFor = (song) => {
  const url = song.album_art_url || getAlbumArt(song)
  return url && !brokenArt.value.has(url) ? url : null
}

const moodTags = ['Euphoric', 'Chill', 'Sad', 'Energetic']
const KNOWN_MOODS = ['euphoric', 'chill', 'sad', 'energetic', 'romantic']

function moodKey(value) {
  const key = (value || '').toLowerCase()
  return KNOWN_MOODS.includes(key) ? key : 'neutral'
}

// The playlist's real mood mix: share of each mood among its songs.
const moodMix = computed(() => {
  const items = playlist.value?.items || []
  const counts = {}
  for (const item of items) {
    const key = item.song?.mood ? moodKey(item.song.mood) : null
    if (key) counts[key] = (counts[key] || 0) + 1
  }
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  return Object.entries(counts)
    .map(([key, n]) => ({ key, pct: (n / total) * 100 }))
    .sort((a, b) => b.pct - a.pct)
})
const fmtPct = (p) => (p > 0 && p < 1 ? '<1' : String(Math.round(p)))


async function handleSearch(moodText) {
  const prompt = moodText || mood.value
  if (!prompt.trim()) return
  isGenerating.value = true
  error.value = ''
  playlist.value = null
  try {
    const res = await client.post('/playlists/generate', { prompt })
    playlist.value = res.data
  } catch (err) {
    error.value = err.response?.data?.detail || 'The playlist could not be made. Try again, or describe the mood differently.'
  } finally {
    isGenerating.value = false
  }
}

// A mood picked on the Home map arrives as ?mood=euphoric
onMounted(() => {
  const asked = String(route.query.mood || '')
  const tag = moodTags.find(t => t.toLowerCase() === asked.toLowerCase())
  if (tag) {
    mood.value = tag
    handleSearch(tag)
  }
})

watch(playlist, (val) => {
  if (val?.items) val.items.forEach(item => fetchAlbumArt(item.song))
  if (val?.new_recommendations) val.new_recommendations.forEach(rec => fetchAlbumArt(rec))
}, { deep: true })

async function addToLibrary(rec) {
  addingTrack.value[rec.title] = true
  try {
    await client.post('/songs/import-itunes', { title: rec.title, artist: rec.artist })
    addingTrack.value[rec.title] = 'done'
  } catch (err) {
    console.warn('Import failed:', err.message)
    addingTrack.value[rec.title] = false
  }
}

function isCurrentPlaying(track, mode) {
  return playerState.currentTrack?.title === track.title && playerState.mode === mode && playerState.isPlaying
}

function playItem(item, mode = 'preview') {
  setQueue(playlist.value.items.map(i => i.song), playlist.value.items.findIndex(i => i.song.id === item.song.id))
  playTrack(item.song, mode)
}

function playRec(rec, mode = 'preview') {
  setQueue(playlist.value.new_recommendations, playlist.value.new_recommendations.findIndex(r => r.id === rec.id))
  playTrack(rec, mode)
}
</script>

<template>
  <section class="page">
    <header class="page-head">
      <p class="page-eyebrow">Discover</p>
      <h1 class="page-title">What do you want to feel?</h1>
      <p class="page-lead">Describe a mood, a memory or a moment, and MoodBeats builds a playlist from your library.</p>
    </header>

    <form class="mood-search" @submit.prevent="handleSearch()">
      <textarea v-model="mood" rows="2" placeholder="e.g. late train home, a bit tired but hopeful" aria-label="Describe your mood"></textarea>
      <button class="btn btn-primary" type="submit" :disabled="isGenerating || !mood.trim()">
        {{ isGenerating ? 'Building playlist…' : 'Build playlist' }}
      </button>
    </form>

    <div class="tags" role="group" aria-label="Quick moods">
      <button
        v-for="tag in moodTags"
        :key="tag"
        type="button"
        class="tag"
        :class="[`tag-${tag.toLowerCase()}`, { selected: mood === tag }]"
        :aria-pressed="mood === tag"
        @click="mood = tag; handleSearch(tag)"
      >
        <span class="dot" aria-hidden="true"></span>{{ tag }}
      </button>
    </div>

    <p v-if="error" class="alert-error" role="alert">{{ error }}</p>

    <section v-if="playlist" class="summary">
      <div class="summary-copy">
        <p class="page-eyebrow">Your playlist</p>
        <h2 class="summary-title">{{ playlist.name }}</h2>
        <p v-if="playlist.description" class="page-lead">{{ playlist.description }}</p>
        <p v-if="playlist.quality_score" class="quality"><span class="num">{{ playlist.quality_score }}</span> match quality</p>
      </div>
      <div v-if="moodMix.length" class="mix" aria-label="Mood mix of this playlist">
        <p class="mix-label">Mood mix · {{ playlist.items.length }} songs</p>
        <div class="mix-bar" aria-hidden="true">
          <span v-for="m in moodMix" :key="m.key" :class="`fill-${m.key}`" :style="{ width: m.pct + '%' }"></span>
        </div>
        <ul class="mix-legend">
          <li v-for="m in moodMix" :key="m.key"><span class="dot" :class="`fill-${m.key}`"></span>{{ m.key }} <span class="num">{{ fmtPct(m.pct) }}%</span></li>
        </ul>
      </div>
    </section>

    <div v-if="isGenerating" class="grid" aria-busy="true">
      <article v-for="n in 8" :key="n" class="card-song skeleton-card">
        <div class="skeleton art"></div>
        <div class="skeleton line"></div>
        <div class="skeleton short"></div>
      </article>
    </div>

    <div v-else-if="!playlist" class="empty">
      <h2>Your playlist appears here</h2>
      <p>Type a feeling above or pick a mood. Nothing plays until you press a song.</p>
    </div>

    <template v-else>
      <div v-if="playlist.items?.length" class="grid">
        <article v-for="item in playlist.items" :key="item.id" class="card-song">
          <button class="cover" type="button" :aria-label="`Play ${item.song.title}`" @click="playItem(item)">
            <img v-if="artFor(item.song)" :src="artFor(item.song)" alt="" loading="lazy" @error="brokenArt.add(artFor(item.song))">
            <span v-else class="cover-fallback" :style="{ background: getArtGradient(item.song.title) }">{{ item.song.title?.charAt(0) || 'M' }}</span>
          </button>
          <h3>{{ item.song.title }}</h3>
          <p class="artist">{{ item.song.artist }}</p>
          <div class="meta">
            <span v-if="item.song.mood" class="badge" :class="`badge-${moodKey(item.song.mood)}`">{{ item.song.mood }}</span>
            <span v-if="item.song.duration_sec" class="num duration">{{ formatDuration(item.song.duration_sec) }}</span>
          </div>
          <p v-if="playlist.track_explanations?.[item.id]" class="why">{{ playlist.track_explanations[item.id] }}</p>
          <div class="actions">
            <button type="button" class="btn btn-secondary btn-sm" :aria-pressed="isCurrentPlaying(item.song, 'preview')" @click="playItem(item)">{{ isCurrentPlaying(item.song, 'preview') ? 'Pause' : 'Preview' }}</button>
            <button type="button" class="btn btn-secondary btn-sm" :aria-pressed="isCurrentPlaying(item.song, 'full')" @click="playItem(item, 'full')">{{ isCurrentPlaying(item.song, 'full') ? 'Pause' : 'Full song' }}</button>
          </div>
        </article>
      </div>

      <template v-if="playlist.new_recommendations?.length">
        <div class="section-heading">
          <p class="page-eyebrow">Not in your library yet</p>
          <h2 class="section-title">You might also like</h2>
        </div>
        <div class="grid">
          <article v-for="rec in playlist.new_recommendations" :key="rec.title" class="card-song">
            <button class="cover" type="button" :aria-label="`Play ${rec.title}`" @click="playRec(rec)">
              <img v-if="artFor(rec)" :src="artFor(rec)" alt="" loading="lazy" @error="brokenArt.add(artFor(rec))">
              <span v-else class="cover-fallback" :style="{ background: getArtGradient(rec.title) }">{{ rec.title?.charAt(0) || 'M' }}</span>
            </button>
            <h3>{{ rec.title }}</h3>
            <p class="artist">{{ rec.artist }}</p>
            <div class="meta">
              <span v-if="rec.mood" class="badge" :class="`badge-${moodKey(rec.mood)}`">{{ rec.mood }}</span>
              <span v-if="rec.duration_sec" class="num duration">{{ formatDuration(rec.duration_sec) }}</span>
            </div>
            <div class="actions">
              <button type="button" class="btn btn-secondary btn-sm" @click="playRec(rec)">{{ isCurrentPlaying(rec, 'preview') ? 'Pause' : 'Preview' }}</button>
              <button
                type="button"
                class="btn btn-sm"
                :class="addingTrack[rec.title] === 'done' ? 'btn-secondary' : 'btn-primary'"
                :disabled="addingTrack[rec.title] === true || addingTrack[rec.title] === 'done'"
                @click="addToLibrary(rec)"
              >{{ addingTrack[rec.title] === 'done' ? 'Saved' : addingTrack[rec.title] ? 'Saving…' : 'Save to library' }}</button>
            </div>
          </article>
        </div>
      </template>
    </template>
  </section>
</template>

<style scoped>
.page { max-width: 1240px; margin: auto; }
.page-head { display: grid; gap: 10px; margin-bottom: 26px; max-width: 46rem; }

.mood-search {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  padding: 12px 12px 12px 16px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-lg);
  background: var(--surface);
}
.mood-search:focus-within { border-color: var(--text); }
.mood-search textarea {
  flex: 1;
  min-width: 0;
  resize: none;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--text);
  font: 400 1rem/1.5 var(--font);
}
.mood-search textarea::placeholder { color: var(--faint); }

.tags { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0 28px; }
.tag {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 36px;
  padding: 0 14px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-full);
  background: transparent;
  color: var(--text);
  font: 500 0.85rem var(--font);
  cursor: pointer;
}
.tag .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--tag-color); }
.tag:hover { background: var(--surface); }
.tag.selected { border-color: var(--tag-color); background: color-mix(in srgb, var(--tag-color) 12%, transparent); }
.tag-euphoric { --tag-color: var(--mood-euphoric); }
.tag-chill { --tag-color: var(--mood-chill); }
.tag-sad { --tag-color: var(--mood-sad); }
.tag-energetic { --tag-color: var(--mood-energetic); }

.alert-error { margin: 0 0 20px; }

.summary {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 420px);
  gap: 28px;
  padding: 22px;
  margin-bottom: 26px;
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  background: var(--surface);
}
.summary-copy { display: grid; gap: 8px; align-content: start; }
.summary-title { font-family: var(--font-display); font-weight: 600; font-size: 1.4rem; letter-spacing: -0.02em; }
.quality { color: var(--muted); font-size: 0.85rem; }
.quality .num { color: var(--text); font-size: 1rem; }

.mix { align-self: center; display: grid; gap: 10px; }
.mix-label { font: 500 0.7rem/1 var(--font-mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
.mix-bar { display: flex; height: 12px; overflow: hidden; border-radius: var(--r-full); background: var(--surface-3); }
.mix-bar span { height: 100%; }
.mix-legend { list-style: none; display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 0.85rem; text-transform: capitalize; }
.mix-legend li { display: inline-flex; align-items: center; gap: 6px; }
.mix-legend .num { color: var(--muted); font-size: 0.75rem; }
.mix-legend .dot { width: 8px; height: 8px; border-radius: 50%; }
.fill-euphoric { background: var(--mood-euphoric); }
.fill-chill { background: var(--mood-chill); }
.fill-sad { background: var(--mood-sad); }
.fill-energetic { background: var(--mood-energetic); }
.fill-romantic { background: var(--mood-romantic); }
.fill-neutral { background: var(--mood-neutral); }

.section-heading { display: grid; gap: 8px; margin: 40px 0 16px; }
.section-title { font-family: var(--font-display); font-weight: 600; font-size: 1.3rem; letter-spacing: -0.02em; }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 200px), 1fr)); gap: 16px; }
.card-song { min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.cover {
  position: relative;
  aspect-ratio: 1;
  width: 100%;
  margin-bottom: 6px;
  padding: 0;
  overflow: hidden;
  border: 0;
  border-radius: var(--r-md);
  background: var(--surface-2);
  cursor: pointer;
}
.cover img, .cover-fallback { width: 100%; height: 100%; object-fit: cover; display: grid; place-items: center; color: var(--text); font: 600 2.4rem var(--font-display); }
.cover::after {
  content: '▶';
  position: absolute;
  right: 10px;
  bottom: 10px;
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--action);
  color: var(--action-ink);
  font-size: 14px;
  opacity: 0;
  transform: translateY(4px);
  transition: opacity 0.15s var(--ease), transform 0.15s var(--ease);
}
.cover:hover::after, .cover:focus-visible::after { opacity: 1; transform: none; }
.card-song h3 { overflow: hidden; font-size: 0.95rem; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.artist { overflow: hidden; color: var(--muted); font-size: 0.85rem; text-overflow: ellipsis; white-space: nowrap; }
.meta { display: flex; align-items: center; gap: 8px; }
.duration { color: var(--faint); font-size: 0.72rem; }
.why { color: var(--muted); font-size: 0.8rem; line-height: 1.4; }
.actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }

.empty {
  display: grid;
  gap: 6px;
  justify-items: center;
  padding: 64px 20px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--r-lg);
  text-align: center;
}
.empty h2 { font-family: var(--font-display); font-weight: 600; font-size: 1.1rem; }
.empty p { color: var(--muted); max-width: 30rem; }

.skeleton { background: linear-gradient(90deg, var(--surface), var(--surface-3), var(--surface)); background-size: 200% 100%; animation: shimmer 1.3s infinite; }
.skeleton.art { aspect-ratio: 1; border-radius: var(--r-md); }
.skeleton.line { width: 75%; height: 12px; margin: 8px 0 4px; border-radius: 4px; }
.skeleton.short { width: 45%; height: 10px; border-radius: 4px; }

@media (max-width: 800px) {
  .summary { grid-template-columns: 1fr; }
}
@media (max-width: 520px) {
  .mood-search { flex-direction: column; align-items: stretch; }
  .mood-search .btn { width: 100%; }
  .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
}
</style>
