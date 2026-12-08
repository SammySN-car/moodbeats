import { reactive } from 'vue'
import client from '../../api/client'

const cache = reactive({})

// Placeholder covers: plum night, each faintly tinted with one mood hue, so they stay quiet.
const gradients = [
  'linear-gradient(135deg, #2a2335 0%, #3d2f4d 100%)',
  'linear-gradient(135deg, #2a2335 0%, #4a2f36 100%)',
  'linear-gradient(135deg, #2a2335 0%, #463d2b 100%)',
  'linear-gradient(135deg, #2a2335 0%, #24413f 100%)',
  'linear-gradient(135deg, #2a2335 0%, #2c3456 100%)',
  'linear-gradient(135deg, #2a2335 0%, #4a2c43 100%)',
]

function getArtGradient(title) {
  if (!title) return gradients[0]
  let hash = 0
  for (let i = 0; i < title.length; i++) {
    hash = title.charCodeAt(i) + ((hash << 5) - hash)
  }
  return gradients[Math.abs(hash) % gradients.length]
}

function getCacheKey(song) {
  return `${song.title}__${song.artist || ''}`
}

export function useAlbumArt() {
  async function fetchAlbumArt(song) {
    if (!song?.title) return null
    const key = getCacheKey(song)
    if (cache[key] !== undefined) return cache[key]
    cache[key] = null
    try {
      const res = await client.get('/songs/album-art', {
        params: { title: song.title, artist: song.artist || '' }
      })
      cache[key] = res.data?.album_art_url || null
    } catch {
      cache[key] = null
    }
    return cache[key]
  }

  function getAlbumArt(song) {
    if (!song?.title) return null
    return cache[getCacheKey(song)]
  }

  function getArtFallback(title) {
    return getArtGradient(title)
  }

  function fetchBatch(songs) {
    songs.forEach(s => fetchAlbumArt(s))
  }

  return { fetchAlbumArt, getAlbumArt, getArtFallback, fetchBatch, cache }
}
