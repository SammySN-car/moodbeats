<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import client from '../../../api/client'

const router = useRouter()
const email = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)
const showPassword = ref(false)

async function handleLogin() {
  error.value = ''
  loading.value = true
  try {
    const res = await client.post('/auth/login', { email: email.value, password: password.value })
    localStorage.setItem('token', res.data.access_token)
    localStorage.setItem('userName', res.data.user_name)
    router.push('/')
  } catch (err) {
    error.value = err.response?.data?.detail || 'Sign-in did not work. Check your email and password and try again.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="auth-form">
    <header class="intro">
      <h1 class="page-title">Sign in</h1>
      <p class="page-lead">Pick up where you left off.</p>
    </header>
    <form @submit.prevent="handleLogin">
      <label class="field">
        <span>Email</span>
        <input v-model.trim="email" class="input-text" type="email" autocomplete="email" placeholder="you@example.com" required />
      </label>
      <label class="field">
        <span>Password</span>
        <span class="pw">
          <input v-model="password" class="input-text" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" required />
          <button v-if="password" class="peek" type="button" :aria-pressed="showPassword" @click="showPassword = !showPassword">{{ showPassword ? 'Hide' : 'Show' }}</button>
        </span>
      </label>
      <p v-if="error" class="alert-error" role="alert">{{ error }}</p>
      <button class="btn btn-primary w-full submit" type="submit" :disabled="loading">{{ loading ? 'Signing in…' : 'Sign in' }}</button>
    </form>
    <p class="switch">New to MoodBeats? <router-link to="/signup">Create an account</router-link></p>
  </section>
</template>

<style scoped>
.auth-form { width: min(100%, 400px); display: grid; gap: 22px; }
.intro { display: grid; gap: 8px; }
form { display: grid; gap: 16px; }
.field { display: grid; gap: 7px; }
.field > span:first-child { color: var(--muted); font-size: 0.85rem; font-weight: 500; }
.pw { position: relative; display: block; }
.pw .input-text { padding-right: 64px; }
.peek { position: absolute; top: 50%; right: 8px; transform: translateY(-50%); min-height: 30px; padding: 0 8px; border: 0; border-radius: var(--r-sm); background: transparent; color: var(--muted); font: 600 0.78rem var(--font); cursor: pointer; }
.peek:hover { color: var(--text); background: var(--surface-2); }
.submit { min-height: 46px; margin-top: 4px; }
.switch { color: var(--muted); font-size: 0.9rem; }
</style>
