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

// When the current track started playing, for the listened duration sent with play/skip events.
let playStartedAt = null
let lastEventSongId = null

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

/** Seconds since the current track started playing. */
function getEffectiveDuration() {
  if (!playStartedAt) return 0
  return (Date.now() - playStartedAt) / 1000
}

/** Report the current track as skipped if it played for over a second without a completed play. */
function reportSkipIfUnfinished() {
  if (playerState.currentTrack?.id && lastEventSongId !== playerState.currentTrack.id) {
    const duration = getEffectiveDuration()
    if (duration > 1) {
      sendListeningEvent(playerState.currentTrack.id, 'skip', duration)
    }
  }
}

audio.addEventListener('timeupdate', () => {
  playerState.currentTime = audio.currentTime
  playerState.duration = audio.duration || 30
  playerState.progress = (audio.currentTime / (audio.duration || 30)) * 100
})

audio.addEventListener('play', () => {
  playerState.isPlaying = true
  if (!playStartedAt) {
    playStartedAt = Date.now()
  }
})

audio.addEventListener('pause', () => {
  playerState.isPlaying = false
})

export function usePlayer() {
  // usePlayer() runs in many components; the shared audio element needs one 'ended' handler.
  if (!audio._autoPlayRegistered) {
    audio._autoPlayRegistered = true
    audio.addEventListener('ended', () => {
      if (playerState.currentTrack?.id && lastEventSongId !== playerState.currentTrack.id) {
        const duration = getEffectiveDuration()
        sendListeningEvent(playerState.currentTrack.id, 'play', duration)
        lastEventSongId = playerState.currentTrack.id
      }
      playStartedAt = null
      playerState.isPlaying = false
      playerState.currentTime = 0
      playerState.progress = 0

      if (playerState.queue.length > 0) {
        nextInQueue()
      }
    })
  }

  async function playTrack(track, mode = 'preview') {
    if (!track) return

    if (
      playerState.currentTrack?.title === track.title &&
      playerState.currentTrack?.artist === track.artist &&
      playerState.mode === mode
    ) {
      togglePlay()
      return
    }

    reportSkipIfUnfinished()
    lastEventSongId = null
    playStartedAt = null

    playerState.currentTrack = track
    if (track.id) {
      const qIdx = playerState.queue.findIndex(t => t.id === track.id)
      if (qIdx !== -1) playerState.queueIndex = qIdx
    }
    playerState.mode = mode
    playerState.currentTime = 0
    playerState.progress = 0

    if (mode === 'preview') {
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
      }

      if (previewUrl) {
        audio.src = previewUrl
        audio.play().catch(e => console.warn('Preview playback error:', e))
        playerState.isPlaying = true
        playStartedAt = Date.now()
        sendListeningEvent(track.id, 'play', 0)
        lastEventSongId = track.id
      } else {
        // No 30s preview exists for this track: stream the full song instead.
        await playFullTrack(track)
      }
    } else {
      await playFullTrack(track)
    }
  }

  async function playFullTrack(track) {
    if (!track) return
    playerState.currentTrack = track
    playerState.mode = 'full'
    playerState.isPlaying = true
    playerState.isLoadingYoutube = true
    audio.pause()

    playStartedAt = Date.now()
    sendListeningEvent(track.id, 'play', 0)
    lastEventSongId = track.id

    try {
      const res = await client.get('/songs/youtube-id', {
        params: { title: track.title, artist: track.artist || '' }
      })
      if (res.data?.video_id) {
        playerState.youtubeVideoId = res.data.video_id
      }
    } catch (err) {
      console.warn('Could not fetch YouTube ID:', err)
    } finally {
      playerState.isLoadingYoutube = false
    }
  }

  function skipTrack() {
    if (!playerState.currentTrack) return
    const duration = getEffectiveDuration()
    if (duration > 1 && playerState.currentTrack.id) {
      sendListeningEvent(playerState.currentTrack.id, 'skip', duration)
    }
    lastEventSongId = null
    playStartedAt = null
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

  function togglePlay() {
    if (!playerState.currentTrack) return
    if (playerState.mode === 'preview') {
      if (playerState.isPlaying) {
        audio.pause()
      } else if (audio.src) {
        audio.play().catch(e => console.warn('Play error:', e))
      }
    } else {
      playerState.isPlaying = !playerState.isPlaying
    }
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
    reportSkipIfUnfinished()
    lastEventSongId = null
    playStartedAt = null
    audio.pause()
    playerState.isPlaying = false
    playerState.currentTrack = null
    playerState.youtubeVideoId = null
  }

  function setQueue(tracks, startIndex = 0) {
    playerState.queue = tracks
    playerState.queueIndex = startIndex
  }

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

