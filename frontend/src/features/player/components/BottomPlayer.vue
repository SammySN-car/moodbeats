<template>
  <section v-if="track" class="player" :class="`mood-${moodKey}`" aria-label="Now playing">
    <div class="player-inner">
      <div class="track-info">
        <button class="art-button" type="button" aria-label="Open track details" @click="$router.push(`/library/${track.id}`)">
          <img
            v-if="track.album_art_url || track.album_art || getAlbumArt(track)"
            :src="track.album_art_url || track.album_art || getAlbumArt(track)"
            :alt="`${track.title || 'Track'} artwork`"
            loading="lazy"
          />
          <span v-else class="art-fallback" :style="{ background: artGradient }">
            {{ track.title?.charAt(0) || 'M' }}
          </span>
        </button>

        <div class="track-copy">
          <strong>{{ track.title || 'Untitled track' }}</strong>
          <span>{{ track.artist || 'Unknown artist' }}</span>
          <span class="mode-badge">{{ mode === 'full' ? 'Full song' : '30-second preview' }}<template v-if="track.mood"> · {{ track.mood }}</template></span>
        </div>
      </div>

      <div class="transport">
        <div class="transport-buttons">
          <button class="control-button" type="button" aria-label="Previous track" @click="emit('previous')">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m19 5-9 7 9 7V5ZM5 5v14"/></svg>
          </button>

          <button class="play-button" type="button" :aria-label="isPlaying ? 'Pause' : 'Play'" @click="emit('toggle-play')">
            <svg v-if="isPlaying" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>
            <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 10 7-10 7V5Z"/></svg>
          </button>

          <button class="control-button" type="button" aria-label="Next track" @click="emit('next')">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 5 9 7-9 7V5Zm14 0v14"/></svg>
          </button>
        </div>

        <div class="progress-row">
          <time>{{ formatTime(currentTime) }}</time>
          <input class="progress" type="range" min="0" max="100" :value="progress" aria-label="Track progress" @input="emit('seek', Number($event.target.value))" />
          <time>{{ formatTime(duration) }}</time>
        </div>
      </div>

      <div class="player-actions">
        <button class="mode-toggle" type="button" @click="emit('toggle-mode', mode === 'preview' ? 'full' : 'preview')">
          {{ mode === 'preview' ? 'Play full song' : 'Back to preview' }}
        </button>

        <button class="control-button volume-button" type="button" :aria-label="muted ? 'Unmute' : 'Mute'" @click="emit('toggle-mute')">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 10v4h4l5 4V6l-5 4H4Zm12.5-2a5.5 5.5 0 0 1 0 8M16 5a9 9 0 0 1 0 14"/></svg>
        </button>

        <input class="volume" type="range" min="0" max="100" :value="muted ? 0 : Math.round(volume * 100)" aria-label="Volume" @input="emit('update:volume', Number($event.target.value) / 100)" />

        <button class="control-button close-button" type="button" aria-label="Close player" @click="emit('close')">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>
        </button>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, watch, computed } from 'vue'
import { useAlbumArt } from '../../../shared/composables/useAlbumArt'

const { fetchAlbumArt, getAlbumArt, getArtFallback } = useAlbumArt()

const props = defineProps({
  track: { type: Object, default: null },
  isPlaying: { type: Boolean, default: false },
  progress: { type: Number, default: 0 },
  duration: { type: Number, default: 30 },
  currentTime: { type: Number, default: 0 },
  volume: { type: Number, default: 0.8 },
  muted: { type: Boolean, default: false },
  mode: { type: String, default: 'preview' }
})

const emit = defineEmits([
  'toggle-play',
  'previous',
  'next',
  'seek',
  'toggle-mute',
  'close',
  'update:volume',
  'toggle-mode'
])

// Album art from shared cache
const albumArt = ref(null)
const artGradient = ref(getArtFallback(''))

const KNOWN_MOODS = ['euphoric', 'chill', 'sad', 'energetic', 'romantic']
const moodKey = computed(() => {
  const m = (props.track?.mood || '').toLowerCase()
  return KNOWN_MOODS.includes(m) ? m : 'neutral'
})

watch(() => props.track, (t) => {
  if (!t) return
  artGradient.value = getArtFallback(t.title)
  if (!t.album_art_url && !t.album_art) {
    fetchAlbumArt(t).then(url => { albumArt.value = url })
  }
}, { immediate: true })

const formatTime = (seconds) => {
  const value = Number(seconds) || 0
  return `${Math.floor(value / 60)}:${String(Math.floor(value % 60)).padStart(2, '0')}`
}
</script>

<style scoped>
.player {
  --mood: var(--mood-neutral);
  position: fixed;
  z-index: 40;
  right: 0;
  bottom: 0;
  left: 0;
  padding: 12px 22px 14px;
  border-top: 1px solid var(--line);
  background: var(--surface);
  box-shadow: inset 0 3px 0 var(--mood);
}
.mood-euphoric { --mood: var(--mood-euphoric); }
.mood-chill { --mood: var(--mood-chill); }
.mood-sad { --mood: var(--mood-sad); }
.mood-energetic { --mood: var(--mood-energetic); }
.mood-romantic { --mood: var(--mood-romantic); }

.player-inner {
  max-width: 1440px;
  min-height: 60px;
  margin: auto;
  display: grid;
  grid-template-columns: minmax(200px, 1fr) minmax(280px, 1.3fr) minmax(200px, 1fr);
  align-items: center;
  gap: 24px;
}

.track-info { min-width: 0; display: flex; align-items: center; gap: 12px; }
.art-button {
  width: 52px;
  height: 52px;
  flex: none;
  padding: 0;
  overflow: hidden;
  border: 0;
  border-radius: var(--r-sm);
  background: var(--surface-3);
  color: var(--text);
  cursor: pointer;
}
.art-button img { width: 100%; height: 100%; display: block; object-fit: cover; }
.art-fallback { width: 100%; height: 100%; display: grid; place-items: center; font: 600 1.2rem var(--font-display); }

.track-copy { min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.track-copy strong, .track-copy span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.track-copy strong { color: var(--text); font-size: 0.92rem; font-weight: 600; }
.track-copy span { color: var(--muted); font-size: 0.8rem; }
.mode-badge { font: 400 0.68rem var(--font-mono) !important; color: var(--faint) !important; }

.transport { display: flex; flex-direction: column; gap: 6px; }
.transport-buttons { display: flex; align-items: center; justify-content: center; gap: 10px; }

.control-button {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 0;
  border-radius: var(--r-md);
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.control-button:hover { color: var(--text); background: var(--surface-3); }
.control-button svg, .play-button svg {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.play-button {
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: var(--action);
  color: var(--action-ink);
  cursor: pointer;
}
.play-button:hover { background: #ffffff; }
.play-button svg { stroke-width: 2.2; }

.progress-row { display: flex; align-items: center; gap: 10px; color: var(--faint); font: 400 0.68rem var(--font-mono); }
.progress, .volume { height: 4px; flex: 1; accent-color: var(--text); cursor: pointer; }

.player-actions { display: flex; align-items: center; justify-content: flex-end; gap: 6px; }
.mode-toggle {
  min-height: 32px;
  padding: 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-full);
  background: transparent;
  color: var(--text);
  font: 500 0.76rem var(--font);
  white-space: nowrap;
  cursor: pointer;
}
.mode-toggle:hover { background: var(--surface-3); }
.volume { max-width: 90px; }

@media (max-width: 760px) {
  .player { padding: 10px 12px 12px; }
  .player-inner { display: flex; flex-wrap: wrap; gap: 8px 12px; }
  .track-info { width: 100%; }
  .transport { min-width: 180px; flex: 1; }
  .player-actions { flex: 0 0 auto; }
  .volume-button, .volume { display: none; }
}
@media (max-width: 420px) {
  .transport { width: 100%; }
  .mode-toggle { padding: 0 10px; }
}
</style>
