<script setup>
import { ref, computed, onMounted } from 'vue'
import client from '../../../api/client'

const stats = ref(null)
const libraryCounts = ref({})
const playCounts = ref({})
const playTotal = ref(0)
const loading = ref(true)
const error = ref('')

const ORDER = ['euphoric', 'chill', 'sad', 'energetic', 'romantic', 'happy']
const LABELS = { euphoric: 'Euphoric', chill: 'Chill', sad: 'Sad', energetic: 'Energetic', romantic: 'Romantic', happy: 'Happy' }
// "happy" shares the euphoric colour; any unknown mood falls back to neutral.
const fillClass = (key) => `fill-${key === 'happy' ? 'euphoric' : (LABELS[key] ? key : 'neutral')}`

function toShares(counts) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  if (!total) return []
  return Object.entries(counts)
    .sort(([a], [b]) => (ORDER.indexOf(a) + 99 * (ORDER.indexOf(a) < 0)) - (ORDER.indexOf(b) + 99 * (ORDER.indexOf(b) < 0)))
    .map(([key, n]) => ({ key, label: LABELS[key] || key, n, pct: (n / total) * 100 }))
}

const libraryShares = computed(() => toShares(libraryCounts.value))
const playShares = computed(() => toShares(playCounts.value))
const libraryTotal = computed(() => Object.values(libraryCounts.value).reduce((a, b) => a + b, 0))

// Side-by-side rows: library share and play share for every mood present in either.
const comparison = computed(() => {
  const keys = new Set([...Object.keys(libraryCounts.value), ...Object.keys(playCounts.value)])
  const lib = Object.fromEntries(libraryShares.value.map(s => [s.key, s.pct]))
  const play = Object.fromEntries(playShares.value.map(s => [s.key, s.pct]))
  return [...keys]
    .sort((a, b) => (lib[b] || 0) - (lib[a] || 0))
    .map(key => ({ key, label: LABELS[key] || key, lib: lib[key] || 0, play: play[key] || 0 }))
})

async function fetchAnalytics() {
  loading.value = true
  try {
    const [s, m, h] = await Promise.all([
      client.get('/analytics/stats'),
      client.get('/analytics/mood-distribution'),
      client.get('/listening/history', { params: { limit: 500 } }).catch(() => ({ data: [] })),
    ])
    stats.value = s.data
    libraryCounts.value = m.data || {}
    const plays = {}
    let n = 0
    for (const event of h.data || []) {
      if (event.event_type !== 'play' || !event.song?.mood) continue
      plays[event.song.mood] = (plays[event.song.mood] || 0) + 1
      n++
    }
    playCounts.value = plays
    playTotal.value = n
  } catch {
    error.value = 'Your listening insights could not be loaded. Check that the server is running, then reload.'
  } finally {
    loading.value = false
  }
}

const fmt = (n) => Number(n).toLocaleString('en')

onMounted(fetchAnalytics)
</script>

<template>
  <section class="page">
    <header class="heading">
      <p class="page-eyebrow">Mood analytics</p>
      <h1 class="page-title">How your library feels</h1>
      <p class="page-lead">The moods in your library, and the ones you actually play.</p>
    </header>

    <div v-if="loading" class="loading" aria-busy="true">Calculating…</div>
    <p v-else-if="error" class="alert-error" role="alert">{{ error }}</p>

    <template v-else-if="stats">
      <dl class="stats">
        <div><dt>Songs</dt><dd class="num">{{ fmt(stats.total_songs) }}</dd></div>
        <div><dt>Average tempo</dt><dd class="num">{{ stats.avg_tempo_bpm }}<small> BPM</small></dd></div>
        <div><dt>Average energy</dt><dd class="num">{{ stats.avg_energy_pct }}<small>%</small></dd></div>
        <div><dt>Plays counted</dt><dd class="num">{{ fmt(playTotal) }}</dd></div>
      </dl>

      <section class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Library mood mix</h2>
          <span class="num muted">{{ fmt(libraryTotal) }} songs with a mood</span>
        </div>
        <div v-if="libraryShares.length" class="stack" role="img" :aria-label="libraryShares.map(s => `${s.label} ${Math.round(s.pct)}%`).join(', ')">
          <span v-for="s in libraryShares" :key="s.key" :class="fillClass(s.key)" :style="{ width: s.pct + '%' }"></span>
        </div>
        <ul v-if="libraryShares.length" class="legend">
          <li v-for="s in libraryShares" :key="s.key">
            <span class="dot" :class="fillClass(s.key)"></span>{{ s.label }}
            <span class="num">{{ Math.round(s.pct) }}% · {{ fmt(s.n) }}</span>
          </li>
        </ul>
        <p v-else class="muted">No moods yet. Import songs and their moods appear here.</p>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Library versus what you play</h2>
          <span class="muted">from your last {{ fmt(500) }} listening events</span>
        </div>
        <template v-if="playTotal">
          <div class="compare-key" aria-hidden="true">
            <span><i class="k-lib"></i>In library</span>
            <span><i class="k-play"></i>Played</span>
          </div>
          <ul class="compare">
            <li v-for="row in comparison" :key="row.key">
              <span class="c-name"><span class="dot" :class="fillClass(row.key)"></span>{{ row.label }}</span>
              <span class="c-bars">
                <span class="c-bar lib"><span :class="fillClass(row.key)" :style="{ width: row.lib + '%' }"></span></span>
                <span class="c-bar play"><span :class="fillClass(row.key)" :style="{ width: row.play + '%' }"></span></span>
              </span>
              <span class="num c-pct">{{ Math.round(row.lib) }}% / {{ Math.round(row.play) }}%</span>
            </li>
          </ul>
        </template>
        <p v-else class="muted">No plays recorded yet. Play a few songs and this compares what you own with what you reach for.</p>
      </section>
    </template>
  </section>
</template>

<style scoped>
.page { max-width: 1100px; margin: auto; }
.heading { display: grid; gap: 10px; margin-bottom: 26px; }
.loading { padding: 80px 0; text-align: center; color: var(--muted); }

.stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1px; margin-bottom: 18px; overflow: hidden; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--line); }
.stats div { display: grid; gap: 6px; padding: 18px 20px; background: var(--surface); }
.stats dt { color: var(--muted); font: 500 0.68rem var(--font-mono); letter-spacing: 0.06em; text-transform: uppercase; }
.stats dd { font-size: 1.6rem; font-weight: 500; letter-spacing: -0.02em; }
.stats small { font-size: 0.85rem; color: var(--muted); }

.panel { display: grid; gap: 16px; padding: 22px; margin-bottom: 14px; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); }
.panel-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px; }
.panel-title { font: 600 1.15rem var(--font-display); letter-spacing: -0.02em; }
.muted { color: var(--muted); font-size: 0.82rem; }
.panel-head .num.muted { font-size: 0.72rem; }

.stack { display: flex; height: 18px; overflow: hidden; border-radius: var(--r-sm); background: var(--surface-3); }
.stack span { height: 100%; }
.legend { list-style: none; display: flex; flex-wrap: wrap; gap: 8px 22px; }
.legend li { display: inline-flex; align-items: center; gap: 8px; }
.legend .num { color: var(--muted); font-size: 0.72rem; }
.dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }

.compare-key { display: flex; gap: 18px; color: var(--muted); font-size: 0.8rem; }
.compare-key span { display: inline-flex; align-items: center; gap: 6px; }
.compare-key i { width: 18px; height: 6px; border-radius: 3px; background: var(--muted); }
.compare-key .k-play { opacity: 0.45; }
.compare { list-style: none; display: grid; gap: 12px; }
.compare li { display: grid; grid-template-columns: 110px minmax(0, 1fr) 96px; align-items: center; gap: 14px; }
.c-name { display: inline-flex; align-items: center; gap: 8px; }
.c-bars { display: grid; gap: 4px; }
.c-bar { height: 7px; border-radius: var(--r-full); background: var(--surface-3); overflow: hidden; }
.c-bar span { display: block; height: 100%; border-radius: inherit; }
.c-bar.play span { opacity: 0.45; }
.c-pct { text-align: right; color: var(--muted); font-size: 0.72rem; }

.fill-euphoric { background: var(--mood-euphoric); }
.fill-chill { background: var(--mood-chill); }
.fill-sad { background: var(--mood-sad); }
.fill-energetic { background: var(--mood-energetic); }
.fill-romantic { background: var(--mood-romantic); }
.fill-neutral { background: var(--mood-neutral); }

@media (max-width: 760px) {
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .compare li { grid-template-columns: 90px minmax(0, 1fr); }
  .c-pct { grid-column: 2; text-align: left; }
}
</style>
