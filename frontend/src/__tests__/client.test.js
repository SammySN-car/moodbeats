import { describe, it, expect, beforeEach } from 'vitest'
import { handleUnauthorized } from '../api/client'

function unauthorized(headers = {}) {
  return { config: { headers }, response: { status: 401, data: { detail: 'Invalid email or password' } } }
}

describe('handleUnauthorized', () => {
  beforeEach(() => {
    localStorage.clear()
    window.history.replaceState({}, '', '/login')
  })

  it('leaves a failed sign-in to the form, keeping its error message', async () => {
    localStorage.setItem('userName', 'Ana')
    const error = unauthorized()

    await expect(handleUnauthorized(error)).rejects.toBe(error)

    expect(localStorage.getItem('userName')).toBe('Ana')
  })

  it('signs out when a request with a token is rejected', async () => {
    localStorage.setItem('token', 'expired')
    localStorage.setItem('userName', 'Ana')

    await expect(handleUnauthorized(unauthorized({ Authorization: 'Bearer expired' }))).rejects.toBeTruthy()

    expect(localStorage.getItem('token')).toBeNull()
    expect(localStorage.getItem('userName')).toBeNull()
  })

  it('passes other errors through untouched', async () => {
    localStorage.setItem('token', 't')
    const error = { config: { headers: { Authorization: 'Bearer t' } }, response: { status: 500 } }

    await expect(handleUnauthorized(error)).rejects.toBe(error)

    expect(localStorage.getItem('token')).toBe('t')
  })
})
