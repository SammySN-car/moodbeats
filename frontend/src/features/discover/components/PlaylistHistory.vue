<script setup>
import { ref, computed, onMounted } from 'vue'
import client from '../../../api/client'

const playlists = ref([])
const loading = ref(true)
const error = ref('')
const deleteError = ref('')

const visiblePlaylists = computed(() => playlists.value.filter(pl => (pl.items?.length || 0) > 0))

const KNOWN_MOODS = ['euphoric', 'chill', 'sad', 'energetic', 'romantic']
const moodKey = (m) => (KNOWN_MOODS.includes((m || '').toLowerCase()) ? m.toLowerCase() : 'neutral')

// A thin strip showing each playlist's real mood mix.
function mix(pl) {
  const counts = {}
  for (const item of pl.items || []) {
    if (item.song?.mood) counts[moodKey(item.song.mood)] = (counts[moodKey(item.song.mood)] || 0) + 1
  }
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  return Object.entries(counts).map(([key, n]) => ({ key, pct: (n / total) * 100 })).sort((a, b) => b.pct - a.pct)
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

async function fetchPlaylists() {
  loading.value = true
  try {
    const res = await client.get('/playlists', { params: { limit: 50 } })
    playlists.value = res.data
  } catch {
    error.value = 'Your playlists could not be loaded. Check that the server is running, then reload.'
  } finally {
    loading.value = false
  }
}

async function deletePlaylist(pl) {
  if (!confirm(`Delete "${pl.name}"? This cannot be undone.`)) return
  try {
    await client.delete(`/playlists/${pl.id}`)
    playlists.value = playlists.value.filter(p => p.id !== pl.id)
  } catch {
    deleteError.value = `"${pl.name}" could not be deleted. Try again.`
  }
}

onMounted(fetchPlaylists)
</script>

<template>
  <section class="page">
    <header class="heading">
      <p class="page-eyebrow">Playlists</p>
      <h1 class="page-title">Your playlists</h1>
      <p class="page-lead">Playlists you built on Discover or imported from Spotify.</p>
    </header>

    <p v-if="deleteError" class="alert-error" role="alert">{{ deleteError }}</p>

    <div v-if="loading" class="grid" aria-busy="true">
      <div v-for="n in 6" :key="n" class="skeleton"></div>
    </div>

    <p v-else-if="error" class="alert-error" role="alert">{{ error }}</p>

    <div v-else-if="!visiblePlaylists.length" class="empty">
      <h2>No playlists yet</h2>
      <p>Describe a mood on Discover and your first playlist appears here.</p>
      <router-link to="/discover" class="btn btn-primary">Go to Discover</router-link>
    </div>

    <ul v-else class="grid">
      <li v-for="pl in visiblePlaylists" :key="pl.id" class="card">
        <div class="strip" aria-hidden="true">
          <span v-for="m in mix(pl)" :key="m.key" :class="`fill-${m.key}`" :style="{ width: m.pct + '%' }"></span>
        </div>
        <router-link :to="`/playlists/${pl.id}`" class="card-link">
          <h2 class="card-title">{{ pl.name }}</h2>
        </router-link>
        <p v-if="pl.description" class="desc">{{ pl.description }}</p>
        <p v-if="pl.source_prompt" class="prompt">From “{{ pl.source_prompt }}”</p>
        <div class="card-foot">
          <span class="num meta">{{ pl.items.length.toLocaleString('en') }} songs · {{ formatRelativeTime(pl.created_at) }}</span>
          <button class="icon-del" type="button" :aria-label="`Delete ${pl.name}`" @click="deletePlaylist(pl)">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12" /></svg>
          </button>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.page { max-width: 1180px; margin: auto; }
.heading { display: grid; gap: 10px; margin-bottom: 26px; }
.alert-error { margin-bottom: 16px; }

.grid { list-style: none; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); gap: 14px; }
.card {
  position: relative;
  display: grid;
  gap: 8px;
  align-content: start;
  padding: 0 18px 14px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  background: var(--surface);
}
.card:hover, .card:focus-within { border-color: var(--line-strong); }
.strip { display: flex; height: 5px; margin: 0 -18px 10px; background: var(--surface-3); }
.strip span { height: 100%; }
.fill-euphoric { background: var(--mood-euphoric); }
.fill-chill { background: var(--mood-chill); }
.fill-sad { background: var(--mood-sad); }
.fill-energetic { background: var(--mood-energetic); }
.fill-romantic { background: var(--mood-romantic); }
.fill-neutral { background: var(--mood-neutral); }

.card-link { color: var(--text); text-decoration: none; }
/* The whole card opens the playlist; the delete button sits above this layer. */
.card-link::after { content: ''; position: absolute; inset: 0; }
.card-link:focus-visible { outline: none; }
.card:has(.card-link:focus-visible) { outline: 2px solid var(--focus); outline-offset: 2px; }
.card-title { font: 600 1.05rem/1.25 var(--font-display); letter-spacing: -0.015em; }
.desc { color: var(--muted); font-size: 0.88rem; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.prompt { color: var(--faint); font-size: 0.8rem; }
.card-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 4px; }
.meta { color: var(--muted); font-size: 0.72rem; }
.icon-del {
  position: relative;
  z-index: 1;
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: var(--r-sm);
  background: transparent;
  color: var(--faint);
  cursor: pointer;
}
.icon-del:hover { color: var(--danger); background: var(--red-soft); }
.icon-del svg { width: 17px; height: 17px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }

.empty { display: grid; gap: 8px; justify-items: center; padding: 64px 20px; border: 1px dashed var(--line-strong); border-radius: var(--r-lg); text-align: center; }
.empty h2 { font: 600 1.1rem var(--font-display); }
.empty p { color: var(--muted); }
.empty .btn { margin-top: 6px; }

.skeleton { height: 150px; border-radius: var(--r-lg); background: linear-gradient(90deg, var(--surface), var(--surface-3), var(--surface)); background-size: 200% 100%; animation: shimmer 1.3s infinite; }
</style>
