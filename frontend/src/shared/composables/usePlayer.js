import { reactive } from 'vue'
import client from '../../api/client'

const audio = new Audio()

const playerState = reactive({
  currentTrack: null,
  mode: 'preview', // 'preview' (30s) or 'full' (YouTube Stream)
  isPlaying: false,
  currentTime: 0,
  duration: 30,
  progress: 0,
  volume: 0.8,
  isMuted: false,
  youtubeVideoId: null,
  isLoadingYoutube: false,
  queue: [],
  queueIndex: -1
})

audio.volume = playerState.volume

/** Listening this long (or to the end) counts as a play; anything shorter, past a second, is a skip. */
export const PLAY_THRESHOLD_SECONDS = 30

// Listening time of the current track, counted only while it is actually playing.
let listenedMs = 0
let segmentStartedAt = null
// Whether the current track's play/skip event has been sent; each track gets at most one.
let reported = false
// Incremented for every track request, so a slow lookup for an older request is discarded.
let playRequest = 0

function startClock() {
  if (segmentStartedAt === null) segmentStartedAt = Date.now()
}

function stopClock() {
  if (segmentStartedAt !== null) {
    listenedMs += Date.now() - segmentStartedAt
    segmentStartedAt = null
  }
}

function listenedSeconds() {
  const running = segmentStartedAt === null ? 0 : Date.now() - segmentStartedAt
  return (listenedMs + running) / 1000
}

function resetClock() {
  listenedMs = 0
  segmentStartedAt = null
  reported = false
}

/**
 * Send a listening event to the backend. Failures are only logged: analytics never block playback.
 */
async function sendListeningEvent(songId, eventType, durationListened = 0) {
  if (!songId) return
  try {
    await client.post('/listening/event', {
      song_id: songId,
      event_type: eventType,
      duration_listened: durationListened
    })
  } catch (err) {
    console.warn('[Feedback] Event failed:', err.message)
  }
}

/**
 * Report the current track once, when the listener leaves it: a play if it finished or ran past
 * PLAY_THRESHOLD_SECONDS, otherwise a skip (ignored under a second, e.g. a double click).
 */
function reportCurrentTrack(completed) {
  const songId = playerState.currentTrack?.id
  if (!songId || reported) return
  const seconds = Math.round(listenedSeconds() * 10) / 10
  if (completed || seconds >= PLAY_THRESHOLD_SECONDS) {
    sendListeningEvent(songId, 'play', seconds)
    reported = true
  } else if (seconds > 1) {
    sendListeningEvent(songId, 'skip', seconds)
    reported = true
  }
}

function isSameTrack(a, b) {
  if (!a || !b) return false
  if (a.id || b.id) return a.id === b.id
  return a.title === b.title && a.artist === b.artist
}

audio.addEventListener('timeupdate', () => {
  playerState.currentTime = audio.currentTime
  playerState.duration = audio.duration || 30
  playerState.progress = (audio.currentTime / (audio.duration || 30)) * 100
})

// The audio element only drives state in preview mode: pausing it when switching to the YouTube
// stream must not mark the (YouTube) playback as paused.
audio.addEventListener('play', () => {
  if (playerState.mode !== 'preview') return
  playerState.isPlaying = true
  startClock()
})

audio.addEventListener('pause', () => {
  if (playerState.mode !== 'preview') return
  playerState.isPlaying = false
  stopClock()
})

function nextInQueue() {
  if (playerState.queue.length === 0) return
  const nextIdx = playerState.queueIndex + 1
  if (nextIdx < playerState.queue.length) {
    playerState.queueIndex = nextIdx
    const nextTrack = playerState.queue[nextIdx]
    const nextMode = playerState.mode
    // Use setTimeout to break out of YouTube callback context
    setTimeout(() => {
      playTrack(nextTrack, nextMode)
    }, 0)
  }
}

function prevInQueue() {
  if (playerState.queue.length === 0) return
  const prevIdx = playerState.queueIndex - 1
  if (prevIdx >= 0) {
    playerState.queueIndex = prevIdx
    const prevTrack = playerState.queue[prevIdx]
    const prevMode = playerState.mode
    setTimeout(() => {
      playTrack(prevTrack, prevMode)
    }, 0)
  }
}

/** The current track (preview audio or YouTube stream) played to its end. */
function trackEnded() {
  stopClock()
  reportCurrentTrack(true)
  playerState.isPlaying = false
  playerState.currentTime = 0
  playerState.progress = 0
  nextInQueue()
}

audio.addEventListener('ended', () => {
  if (playerState.mode === 'preview') trackEnded()
})

function togglePlay() {
  if (!playerState.currentTrack) return
  if (playerState.mode === 'preview') {
    if (playerState.isPlaying) {
      audio.pause()
    } else if (audio.src) {
      audio.play().catch(e => console.warn('Play error:', e))
    }
  } else {
    // The layout watches isPlaying and pauses or resumes the YouTube player.
    playerState.isPlaying = !playerState.isPlaying
    if (playerState.isPlaying) startClock()
    else stopClock()
  }
}

async function playFullTrack(track) {
  if (!track) return
  const request = ++playRequest
  playerState.currentTrack = track
  playerState.mode = 'full'
  playerState.isPlaying = true
  playerState.isLoadingYoutube = true
  // Drop the previous video now: if this lookup fails it would otherwise keep playing (or be
  // replayed) under the new track's title.
  playerState.youtubeVideoId = null
  audio.pause()
  stopClock()

  try {
    const res = await client.get('/songs/youtube-id', {
      params: { title: track.title, artist: track.artist || '' }
    })
    if (request !== playRequest) return
    if (res.data?.video_id) {
      playerState.youtubeVideoId = res.data.video_id
      startClock()
    } else {
      playerState.isPlaying = false
    }
  } catch (err) {
    if (request !== playRequest) return
    console.warn('Could not fetch YouTube ID:', err)
    playerState.isPlaying = false
  } finally {
    if (request === playRequest) playerState.isLoadingYoutube = false
  }
}

async function playTrack(track, mode = 'preview') {
  if (!track) return

  const sameTrack = isSameTrack(playerState.currentTrack, track)
  if (sameTrack && playerState.mode === mode) {
    togglePlay()
    return
  }

  // Switching mode on the same track keeps its listening time; a new track reports the old one.
  if (!sameTrack) {
    stopClock()
    reportCurrentTrack(false)
    resetClock()
  }
  const request = ++playRequest

  playerState.currentTrack = track
  if (track.id) {
    const qIdx = playerState.queue.findIndex(t => t.id === track.id)
    if (qIdx !== -1) playerState.queueIndex = qIdx
  }
  playerState.mode = mode
  playerState.currentTime = 0
  playerState.progress = 0

  if (mode !== 'preview') {
    await playFullTrack(track)
    return
  }

  playerState.youtubeVideoId = null // stop a YouTube stream left from full mode
  let previewUrl = track.preview_url
  if (!previewUrl) {
    try {
      const res = await client.get('/songs/preview-url', {
        params: { title: track.title, artist: track.artist || '' }
      })
      previewUrl = res.data?.preview_url
    } catch (e) {
      console.warn('Could not fetch preview URL:', e)
    }
    // Another track was picked while this lookup ran: do not start this one over it.
    if (request !== playRequest) return
  }

  if (previewUrl) {
    audio.src = previewUrl
    audio.play().catch(e => console.warn('Preview playback error:', e))
    playerState.isPlaying = true
  } else {
    // No 30s preview exists for this track: stream the full song instead.
    await playFullTrack(track)
  }
}

export function usePlayer() {
  function skipTrack() {
    if (!playerState.currentTrack) return
    stopClock()
    reportCurrentTrack(false)
    resetClock()
    audio.pause()
    audio.currentTime = 0
    playerState.isPlaying = false
    playerState.currentTime = 0
    playerState.progress = 0
    nextInQueue()
  }

  function toggleMode(newMode) {
    if (!playerState.currentTrack) return
    const mode = newMode || (playerState.mode === 'preview' ? 'full' : 'preview')
    playTrack(playerState.currentTrack, mode)
  }

  function setVolume(val) {
    playerState.volume = val
    audio.volume = val
  }

  function seek(percent) {
    if (playerState.mode !== 'preview') return
    const pos = Math.max(0, Math.min(1, percent / 100))
    const newTime = pos * (audio.duration || 30)
    audio.currentTime = newTime
    playerState.currentTime = newTime
  }

  function toggleMute() {
    playerState.isMuted = !playerState.isMuted
    audio.muted = playerState.isMuted
  }

  function closePlayer() {
    stopClock()
    reportCurrentTrack(false)
    resetClock()
    playRequest++
    audio.pause()
    playerState.isPlaying = false
    playerState.currentTrack = null
    playerState.youtubeVideoId = null
  }

  function setQueue(tracks, startIndex = 0) {
    playerState.queue = tracks
    playerState.queueIndex = startIndex
  }

  async function toggleSave(track) {
    if (!track?.id) return
    try {
      const res = await client.post('/listening/event', {
        song_id: track.id,
        event_type: track.saved ? 'unsave' : 'save',
        duration_listened: 0
      })
      return res.data
    } catch (err) {
      console.warn('[Feedback] Save event failed:', err.message)
    }
  }

  return {
    playerState,
    playTrack,
    playFullTrack,
    skipTrack,
    toggleMode,
    togglePlay,
    trackEnded,
    seek,
    toggleMute,
    closePlayer,
    toggleSave,
    sendListeningEvent,
    setQueue,
    nextInQueue,
    prevInQueue,
    setVolume
  }
}
