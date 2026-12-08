<script setup>
import { useRouter, useRoute } from 'vue-router'
import { computed, ref, watch, onUnmounted, nextTick } from 'vue'
import { usePlayer } from '../shared/composables/usePlayer'
import BottomPlayer from '../features/player/components/BottomPlayer.vue'

const router = useRouter()
const route = useRoute()
const { playerState, togglePlay, toggleMode, skipTrack, prevInQueue, seek, toggleMute, closePlayer, nextInQueue, sendListeningEvent, setVolume } = usePlayer()

const userName = computed(() => localStorage.getItem('userName') || 'Listener')
const userInitials = computed(() => {
  return userName.value.split(' ').map(p => p[0]).slice(0, 2).join('').toUpperCase()
})

const sidebarCollapsed = ref(false)
const mobileOpen = ref(false)

const navigation = [
  {
    label: 'Listen',
    items: [
      {
        label: 'Home',
        route: '/home',
        icon: '<svg viewBox="0 0 24 24"><path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>'
      },
      {
        label: 'Discover',
        route: '/discover',
        icon: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>'
      },
      {
        label: 'Your Library',
        route: '/library',
        icon: '<svg viewBox="0 0 24 24"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>'
      }
    ]
  },
  {
    label: 'Insights',
    items: [
      {
        label: 'Import Music',
        route: '/import',
        icon: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>'
      },
      {
        label: 'Spotify Import',
        route: '/import-spotify',
        icon: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M8 15c3.5-1 7-1 10.5 0"/><path d="M7 12c4-1.5 8.5-1.5 12.5 0"/><path d="M6 9c5-2 11-2 16 0"/></svg>'
      },
      {
        label: 'Mood Analytics',
        route: '/analytics',
        icon: '<svg viewBox="0 0 24 24"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>'
      },
      {
        label: 'Playlists',
        route: '/playlists',
        icon: '<svg viewBox="0 0 24 24"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>'
      }
    ]
  }
]

const isActive = (path) => route.path === path

// YouTube IFrame API
const ytPlayer = ref(null)
let ytPlayerInstance = null
const ytOverlayActive = ref(true)

function loadYtApi() {
  if (window.YT && window.YT.Player) return Promise.resolve()
  return new Promise((resolve) => {
    window.onYouTubeIframeAPIReady = resolve
    const tag = document.createElement('script')
    tag.src = 'https://www.youtube.com/iframe_api'
    document.head.appendChild(tag)
  })
}

function initYtPlayer(videoId) {
  if (!videoId || !ytPlayer.value) return
  if (ytPlayerInstance) {
    try { ytPlayerInstance.destroy() } catch {}
  }
  ytPlayerInstance = new window.YT.Player(ytPlayer.value, {
    videoId,
    width: 320,
    height: 180,
    playerVars: { autoplay: 1, controls: 0, modestbranding: 1, rel: 0, origin: window.location.origin },
    events: {
      onStateChange(e) {
        if (e.data === 0) {
          if (playerState.currentTrack?.id) {
            sendListeningEvent(playerState.currentTrack.id, 'play', 0)
          }
          playerState.isPlaying = false
          playerState.currentTime = 0
          playerState.progress = 0
          if (playerState.queue.length > 0) {
            nextInQueue()
          }
        }
      }
    }
  })
}

watch(() => playerState.youtubeVideoId, async (newId) => {
  if (newId) {
    ytOverlayActive.value = true
    await loadYtApi()
    await nextTick()
    initYtPlayer(newId)
  }
})

onUnmounted(() => {
  if (ytPlayerInstance) {
    try { ytPlayerInstance.destroy() } catch {}
  }
})

const pageTitle = computed(() => {
  const item = navigation.flatMap(g => g.items).find(i => isActive(i.route))
  if (item) return item.label
  if (route.name === 'SongDetail') return 'Song'
  if (route.name === 'PlaylistDetail') return 'Playlist'
  return 'MoodBeats'
})

function logout() {
  localStorage.removeItem('token')
  localStorage.removeItem('userName')
  router.push('/login')
}

function navigate(path) {
  router.push(path)
  mobileOpen.value = false
}

const handleSeek = (val) => {
  seek(val)
}
</script>

<template>
  <div class="app-shell" :class="{ 'sidebar-collapsed': sidebarCollapsed }">
    <aside class="sidebar" aria-label="Primary navigation">
      <div class="brand-row">
        <router-link class="brand" to="/home" aria-label="MoodBeats home">
          <span class="brand-mark" aria-hidden="true">
            <span class="q q-energetic"></span><span class="q q-euphoric"></span>
            <span class="q q-sad"></span><span class="q q-chill"></span>
          </span>
          <span class="brand-word">MoodBeats</span>
        </router-link>

        <button
          class="icon-button collapse-button"
          type="button"
          :aria-label="sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'"
          @click="sidebarCollapsed = !sidebarCollapsed"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="m15 6-6 6 6 6" />
          </svg>
        </button>
      </div>

      <nav class="nav-groups">
        <div v-for="group in navigation" :key="group.label" class="nav-group">
          <p class="nav-label">{{ group.label }}</p>

          <router-link
            v-for="item in group.items"
            :key="item.route"
            class="nav-item"
            :class="{ active: isActive(item.route) }"
            :to="item.route"
            :aria-current="isActive(item.route) ? 'page' : undefined"
            @click="mobileOpen = false"
          >
            <span class="nav-icon" v-html="item.icon" aria-hidden="true"></span>
            <span class="nav-text">{{ item.label }}</span>
          </router-link>
        </div>
      </nav>

      <div class="sidebar-footer">
        <div class="profile-card">
          <div class="avatar">{{ userInitials }}</div>

          <div class="profile-copy">
            <strong>{{ userName }}</strong>
            <span>Free listener</span>
          </div>

          <button
            class="icon-button"
            type="button"
            aria-label="Sign out"
            @click="logout"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><polyline points="16 17 21 12 16 7" /><line x1="21" y1="12" x2="9" y2="12" />
            </svg>
          </button>
        </div>
      </div>
    </aside>

    <div v-if="mobileOpen" class="mobile-scrim" @click="mobileOpen = false"></div>

    <div class="main-column">
      <header class="topbar">
        <button
          class="mobile-menu icon-button"
          type="button"
          aria-label="Open navigation"
          @click="mobileOpen = !mobileOpen"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </button>

        <div class="breadcrumb">
          <span>MoodBeats</span>
          <span class="slash">/</span>
          <strong>{{ pageTitle }}</strong>
        </div>
      </header>

      <main class="content">
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>

    <BottomPlayer
      v-if="playerState.currentTrack"
      :track="playerState.currentTrack"
      :is-playing="playerState.isPlaying"
      :progress="playerState.progress"
      :duration="playerState.duration"
      :current-time="playerState.currentTime"
      :volume="playerState.volume"
      :muted="playerState.isMuted"
      :mode="playerState.mode"
      @toggle-play="togglePlay"
      @next="skipTrack"
      @previous="prevInQueue"
      @seek="handleSeek"
      @update:volume="setVolume"
      @toggle-mute="toggleMute"
      @close="closePlayer"
      @toggle-mode="(m) => toggleMode(m)"
    />

    <!-- Hidden YouTube player for full song mode -->
    <div v-if="playerState.youtubeVideoId" class="yt-container">
      <div ref="ytPlayer" class="yt-iframe"></div>
      <div v-if="ytOverlayActive" class="yt-overlay" @click="ytOverlayActive = false"></div>
    </div>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  background: var(--bg);
}

.sidebar {
  width: 248px;
  flex: 0 0 248px;
  height: 100vh;
  position: sticky;
  top: 0;
  padding: 22px 14px 16px;
  border-right: 1px solid var(--line);
  background: var(--bg);
  display: flex;
  flex-direction: column;
  transition: width 0.25s var(--ease);
}

.sidebar-collapsed .sidebar {
  width: 76px;
  flex-basis: 76px;
}

.brand-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 8px 30px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  color: var(--text);
  text-decoration: none;
}

.brand-word {
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

/* The mark is the mood plane in miniature: four quadrants, four moods. */
.brand-mark {
  display: grid;
  grid-template-columns: repeat(2, 9px);
  gap: 2px;
}
.brand-mark .q { width: 9px; height: 9px; border-radius: 2px; }
.q-energetic { background: var(--mood-energetic); }
.q-euphoric { background: var(--mood-euphoric); }
.q-sad { background: var(--mood-sad); }
.q-chill { background: var(--mood-chill); }

.icon-button {
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  border: 1px solid transparent;
  border-radius: var(--r-md);
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.icon-button:hover { color: var(--text); background: var(--surface-2); }
.icon-button svg {
  width: 19px;
  height: 19px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.collapse-button { width: 32px; height: 32px; }
.sidebar-collapsed .collapse-button svg { transform: rotate(180deg); }

.sidebar-collapsed .brand-word,
.sidebar-collapsed .nav-label,
.sidebar-collapsed .nav-text,
.sidebar-collapsed .profile-copy,
.sidebar-collapsed .profile-card > .icon-button {
  display: none;
}
.sidebar-collapsed .brand-row { flex-direction: column; gap: 14px; }

.nav-groups { display: flex; flex-direction: column; gap: 26px; }

.nav-label {
  margin: 0 10px 8px;
  color: var(--faint);
  font: 500 10px/1 var(--font-mono);
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 42px;
  padding: 0 10px;
  border-radius: var(--r-md);
  color: var(--muted);
  font-size: 14px;
  font-weight: 500;
  text-decoration: none;
}
.nav-item:hover { color: var(--text); background: var(--surface); }
.nav-item.active { color: var(--text); background: var(--surface-2); }

.nav-icon { width: 20px; height: 20px; display: grid; place-items: center; }
.nav-icon :deep(svg) {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.sidebar-footer { margin-top: auto; }

.profile-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 8px;
  border-top: 1px solid var(--line);
}

.avatar {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  flex: none;
  border-radius: 50%;
  color: var(--action-ink);
  background: var(--action);
  font: 600 11px/1 var(--font-mono);
}

.profile-copy { min-width: 0; display: flex; flex: 1; flex-direction: column; gap: 2px; }
.profile-copy strong {
  overflow: hidden;
  color: var(--text);
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.profile-copy span { color: var(--faint); font-size: 11px; }

.main-column { min-width: 0; flex: 1; padding-bottom: 110px; }

.topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  height: 64px;
  display: flex;
  align-items: center;
  padding: 0 32px;
  border-bottom: 1px solid var(--line);
  background: color-mix(in srgb, var(--bg) 92%, transparent);
}

.breadcrumb {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--faint);
  font-size: 13px;
}
.breadcrumb strong { color: var(--text); font-weight: 600; }
.slash { color: var(--line-strong); }

.mobile-menu { display: none; }

.content {
  min-height: calc(100vh - 64px);
  padding: 36px clamp(20px, 4vw, 56px) 30px;
}

.mobile-scrim { display: none; }

.page-enter-active, .page-leave-active { transition: opacity 0.18s var(--ease); }
.page-enter-from, .page-leave-to { opacity: 0; }

@media (max-width: 760px) {
  .sidebar {
    position: fixed;
    z-index: 50;
    top: 0;
    bottom: 0;
    left: 0;
    width: 260px;
    transform: translateX(-100%);
    transition: transform 0.25s var(--ease);
  }
  .sidebar-collapsed .sidebar { width: 260px; transform: translateX(-100%); }
  .app-shell:has(.mobile-scrim) .sidebar { transform: translateX(0); }
  .mobile-scrim {
    position: fixed;
    z-index: 45;
    inset: 0;
    display: block;
    background: rgba(8, 6, 12, 0.65);
  }
  .mobile-menu { display: grid; }
  .collapse-button { display: none; }
  .topbar { height: 58px; padding: 0 12px; }
  .breadcrumb { margin-left: 6px; }
  .content { min-height: calc(100vh - 58px); padding: 22px 16px 150px; }
}

.yt-container {
  position: fixed;
  bottom: 96px;
  right: 20px;
  width: 320px;
  height: 180px;
  border-radius: var(--r-md);
  overflow: hidden;
  box-shadow: var(--shadow-lg);
  z-index: 50;
  border: 1px solid var(--line-strong);
}
.yt-iframe { width: 100%; height: 100%; border: 0; position: relative; }
.yt-overlay { position: absolute; inset: 0; z-index: 1; cursor: pointer; }
.yt-iframe iframe,
.yt-iframe > iframe { width: 100% !important; height: 100% !important; border: 0; }
@media (max-width: 760px) {
  .yt-container { width: 200px; height: 112px; right: 12px; bottom: 150px; }
}
</style>

