<script setup>
import { ref } from 'vue'
import client from '../../../api/client'

const playlistUrl = ref('')
const importing = ref(false)
const result = ref(null)
const error = ref('')

async function importPlaylist() {
  if (!playlistUrl.value.trim()) return
  importing.value = true
  error.value = ''
  result.value = null
  try {
    const res = await client.post('/playlists/import-spotify', { spotify_url: playlistUrl.value.trim() })
    result.value = res.data
  } catch (err) {
    error.value = err.response?.data?.detail || 'The playlist could not be imported. Check that the link is a public Spotify playlist.'
  } finally {
    importing.value = false
  }
}
</script>

<template>
  <section class="page">
    <header class="heading">
      <p class="page-eyebrow">Spotify import</p>
      <h1 class="page-title">Bring in a playlist</h1>
      <p class="page-lead">Paste a public Spotify playlist link. Songs already in your library are matched into a new MoodBeats playlist.</p>
    </header>

    <form class="url-form" @submit.prevent="importPlaylist">
      <input v-model="playlistUrl" class="input-text" type="url" placeholder="https://open.spotify.com/playlist/…" aria-label="Spotify playlist link" />
      <button class="btn btn-primary" type="submit" :disabled="importing || !playlistUrl.trim()">{{ importing ? 'Importing…' : 'Import playlist' }}</button>
    </form>

    <p v-if="error" class="alert-error" role="alert">{{ error }}</p>

    <section v-if="result" class="result" aria-live="polite">
      <h2 class="result-title">{{ result.playlist_name }}</h2>
      <dl class="stats">
        <div><dt>In the playlist</dt><dd class="num">{{ result.total_tracks }}</dd></div>
        <div><dt>Matched</dt><dd class="num ok">{{ result.matched_tracks }}</dd></div>
        <div><dt>Not in your library</dt><dd class="num">{{ result.unmatched_tracks }}</dd></div>
      </dl>
      <div v-if="result.unmatched_samples?.length" class="unmatched">
        <p>Some of the songs not in your library. Add them on the Import page to include them next time.</p>
        <ul>
          <li v-for="(track, i) in result.unmatched_samples" :key="i">{{ track }}</li>
        </ul>
      </div>
      <div class="result-actions">
        <router-link to="/playlists" class="btn btn-primary">See your playlists</router-link>
        <router-link to="/import" class="btn btn-secondary">Add missing songs</router-link>
      </div>
    </section>
  </section>
</template>

<style scoped>
.page { max-width: 820px; margin: auto; }
.heading { display: grid; gap: 10px; margin-bottom: 24px; }
.url-form { display: flex; gap: 10px; }
.url-form .input-text { flex: 1; }
.alert-error { margin-top: 16px; }

.result { display: grid; gap: 18px; margin-top: 24px; padding: 22px; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); }
.result-title { font: 600 1.25rem var(--font-display); letter-spacing: -0.02em; }
.stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.stats div { display: grid; gap: 4px; }
.stats dt { color: var(--muted); font: 500 0.68rem var(--font-mono); letter-spacing: 0.05em; text-transform: uppercase; }
.stats dd { font-size: 1.6rem; }
.stats .ok { color: var(--ok); }
.unmatched p { color: var(--muted); font-size: 0.88rem; margin-bottom: 8px; }
.unmatched ul { list-style: none; display: grid; }
.unmatched li { padding: 6px 0; border-bottom: 1px solid var(--line); color: var(--muted); font-size: 0.85rem; }
.result-actions { display: flex; flex-wrap: wrap; gap: 8px; }

@media (max-width: 560px) {
  .url-form { flex-direction: column; }
  .stats { grid-template-columns: 1fr; }
}
</style>
