import axios from 'axios'

const client = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000/api',
  headers: { 'Content-Type': 'application/json' }
})

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

/**
 * A 401 on a request that carried a token means the session expired: sign out and go to /login.
 * A 401 without a token (a wrong password on the sign-in form) is left to the caller, which shows
 * the message; reloading /login there used to wipe "Invalid email or password" off the form.
 */
export function handleUnauthorized(error) {
  const sentToken = Boolean(error.config?.headers?.Authorization)
  if (error.response?.status === 401 && sentToken) {
    localStorage.removeItem('token')
    localStorage.removeItem('userName')
    if (window.location.pathname !== '/login') window.location.href = '/login'
  }
  return Promise.reject(error)
}

client.interceptors.response.use((response) => response, handleUnauthorized)

export default client
