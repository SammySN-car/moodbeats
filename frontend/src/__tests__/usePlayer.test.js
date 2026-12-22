import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'

const { mockAudio, audioHandlers } = vi.hoisted(() => {
  // A plain function, not vi.fn: clearAllMocks must not forget the handlers registered at import.
  const audioHandlers = {}
  const mockAudio = {
    play: vi.fn().mockResolvedValue(undefined),
    pause: vi.fn(),
    addEventListener: (type, handler) => { audioHandlers[type] = handler },
    removeEventListener: vi.fn(),
    volume: 0.8,
    muted: false,
    src: '',
    currentTime: 0,
    duration: 30,
  }
  global.Audio = vi.fn(function () { return mockAudio })
  return { mockAudio, audioHandlers }
})

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: {} }),
    post: vi.fn().mockResolvedValue({ data: { status: 'ok' } })
  }
}))

import client from '../api/client'
import { usePlayer, PLAY_THRESHOLD_SECONDS } from '../shared/composables/usePlayer'

const flush = () => new Promise(resolve => setTimeout(resolve, 0))

function eventsSent() {
  return client.post.mock.calls
    .filter(([url]) => url === '/listening/event')
    .map(([, body]) => [body.song_id, body.event_type, body.duration_listened])
}

/** Start a preview and let the (mocked) audio element report that it is playing. */
async function startPreview(track) {
  const { playTrack } = usePlayer()
  await playTrack({ preview_url: `http://x/${track.id}.mp3`, ...track })
  audioHandlers.play()
}

describe('usePlayer', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  beforeEach(() => {
    vi.clearAllMocks()
    mockAudio.play.mockResolvedValue(undefined)
    mockAudio.src = ''
    mockAudio.currentTime = 0
    mockAudio.duration = 30
    mockAudio.volume = 0.8
    mockAudio.muted = false
    const { closePlayer } = usePlayer()
    closePlayer()
  })

  it('has initial state', () => {
    const { playerState } = usePlayer()
    expect(playerState.currentTrack).toBeNull()
    expect(playerState.isPlaying).toBe(false)
    expect(playerState.mode).toBe('preview')
    expect(playerState.volume).toBe(0.8)
  })

  it('togglePlay pauses when playing', () => {
    const { playerState, togglePlay } = usePlayer()
    playerState.currentTrack = { id: 1, title: 'Test', artist: 'Artist', preview_url: 'http://test.mp3' }
    playerState.isPlaying = true

    togglePlay()
    expect(mockAudio.pause).toHaveBeenCalled()
  })

  it('toggleMute toggles mute state', () => {
    const { playerState, toggleMute } = usePlayer()
    expect(playerState.isMuted).toBe(false)

    toggleMute()
    expect(playerState.isMuted).toBe(true)
    expect(mockAudio.muted).toBe(true)
  })

  it('setVolume updates state and audio', () => {
    const { playerState, setVolume } = usePlayer()
    setVolume(0.5)
    expect(playerState.volume).toBe(0.5)
    expect(mockAudio.volume).toBe(0.5)
  })

  it('closePlayer resets state', () => {
    const { playerState, closePlayer } = usePlayer()
    playerState.currentTrack = { id: 1, title: 'Test' }
    playerState.isPlaying = true

    closePlayer()
    expect(playerState.currentTrack).toBeNull()
    expect(playerState.isPlaying).toBe(false)
  })

  it('playTrack sets current track and mode', async () => {
    const { playerState, playTrack } = usePlayer()
    const track = { id: 10, title: 'Play Me', artist: 'Artist', preview_url: 'http://test.mp3' }

    await playTrack(track)

    expect(playerState.currentTrack).toEqual(track)
    expect(playerState.mode).toBe('preview')
    expect(playerState.isPlaying).toBe(true)
    expect(mockAudio.src).toBe('http://test.mp3')
  })

  it('skipTrack pauses and resets progress', () => {
    const { playerState, skipTrack } = usePlayer()
    playerState.currentTrack = { id: 1, title: 'Test' }
    playerState.isPlaying = true
    playerState.currentTime = 15
    playerState.progress = 50

    skipTrack()
    expect(mockAudio.pause).toHaveBeenCalled()
    expect(playerState.isPlaying).toBe(false)
    expect(playerState.currentTime).toBe(0)
    expect(playerState.progress).toBe(0)
  })

  it('reports a track left early as a skip only, not also as a play', async () => {
    vi.useFakeTimers()
    const { playTrack } = usePlayer()
    await startPreview({ id: 1, title: 'A' })
    vi.advanceTimersByTime(5000)

    await playTrack({ id: 2, title: 'B', preview_url: 'http://x/2.mp3' })

    expect(eventsSent()).toEqual([[1, 'skip', 5]])
  })

  it('reports a finished track once, as a play with its listening time', async () => {
    vi.useFakeTimers()
    await startPreview({ id: 1, title: 'A' })
    vi.advanceTimersByTime(29500)

    audioHandlers.ended()

    expect(eventsSent()).toEqual([[1, 'play', 29.5]])
  })

  it('counts a track listened past the threshold as a play when skipped', async () => {
    vi.useFakeTimers()
    const { skipTrack } = usePlayer()
    await startPreview({ id: 1, title: 'A' })
    vi.advanceTimersByTime((PLAY_THRESHOLD_SECONDS + 10) * 1000)

    skipTrack()

    expect(eventsSent()).toEqual([[1, 'play', PLAY_THRESHOLD_SECONDS + 10]])
  })

  it('does not count paused time as listening time', async () => {
    vi.useFakeTimers()
    const { closePlayer } = usePlayer()
    await startPreview({ id: 1, title: 'A' })
    vi.advanceTimersByTime(4000)
    audioHandlers.pause()
    vi.advanceTimersByTime(10 * 60 * 1000)

    closePlayer()

    expect(eventsSent()).toEqual([[1, 'skip', 4]])
  })

  it('reports the full-song stream once when it ends', async () => {
    client.get.mockResolvedValueOnce({ data: { video_id: 'yt1' } })
    const { playFullTrack, trackEnded } = usePlayer()
    await playFullTrack({ id: 7, title: 'Long' })

    trackEnded()

    expect(eventsSent().map(([id, type]) => [id, type])).toEqual([[7, 'play']])
  })

  it('ignores a preview lookup that finishes after another track was picked', async () => {
    let resolveSlow
    client.get.mockImplementationOnce(() => new Promise(resolve => { resolveSlow = resolve }))
    const { playerState, playTrack } = usePlayer()

    const slow = playTrack({ id: 1, title: 'Slow' })
    await playTrack({ id: 2, title: 'Fast', preview_url: 'http://x/fast.mp3' })
    resolveSlow({ data: { preview_url: 'http://x/slow.mp3' } })
    await slow

    expect(playerState.currentTrack.title).toBe('Fast')
    expect(mockAudio.src).toBe('http://x/fast.mp3')
  })

  it('stops the YouTube stream when switching back to the preview', async () => {
    client.get.mockResolvedValueOnce({ data: { video_id: 'yt1' } })
    const { playerState, playTrack } = usePlayer()
    const track = { id: 3, title: 'Both', preview_url: 'http://x/3.mp3' }
    await playTrack(track, 'full')
    expect(playerState.youtubeVideoId).toBe('yt1')

    await playTrack(track, 'preview')

    expect(playerState.youtubeVideoId).toBeNull()
    expect(mockAudio.src).toBe('http://x/3.mp3')
  })

  it('does not keep the previous video when the next lookup finds none', async () => {
    client.get.mockResolvedValueOnce({ data: { video_id: 'yt1' } }).mockResolvedValueOnce({ data: {} })
    const { playerState, playTrack } = usePlayer()
    await playTrack({ id: 4, title: 'First' }, 'full')

    await playTrack({ id: 5, title: 'Second' }, 'full')

    expect(playerState.youtubeVideoId).toBeNull()
    expect(playerState.isPlaying).toBe(false)
  })

  it('advances the queue when a track ends', async () => {
    const { playerState, setQueue } = usePlayer()
    const queue = [
      { id: 1, title: 'A', preview_url: 'http://x/1.mp3' },
      { id: 2, title: 'B', preview_url: 'http://x/2.mp3' }
    ]
    setQueue(queue, 0)
    await startPreview(queue[0])

    audioHandlers.ended()
    await flush()
    await flush()

    expect(playerState.currentTrack.id).toBe(2)
  })
})
