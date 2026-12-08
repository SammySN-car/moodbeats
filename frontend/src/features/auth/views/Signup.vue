<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import client from '../../../api/client'

const router = useRouter()
const name = ref('')
const email = ref('')
const password = ref('')
const confirmPassword = ref('')
const error = ref('')
const loading = ref(false)

async function handleSignup() {
  error.value = ''
  if (password.value !== confirmPassword.value) {
    error.value = 'The two passwords are different. Type the same password in both fields.'
    return
  }
  loading.value = true
  try {
    await client.post('/auth/register', { name: name.value, email: email.value, password: password.value })
    router.push('/login')
  } catch (err) {
    error.value = err.response?.data?.detail || 'The account could not be created. Try again in a moment.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="auth-form">
    <header class="intro">
      <h1 class="page-title">Create an account</h1>
      <p class="page-lead">Your library and playlists stay with your account.</p>
    </header>
    <form @submit.prevent="handleSignup">
      <label class="field">
        <span>Name</span>
        <input v-model.trim="name" class="input-text" autocomplete="name" required />
      </label>
      <label class="field">
        <span>Email</span>
        <input v-model.trim="email" class="input-text" type="email" autocomplete="email" placeholder="you@example.com" required />
      </label>
      <label class="field">
        <span>Password <small>at least 6 characters</small></span>
        <input v-model="password" class="input-text" type="password" autocomplete="new-password" required minlength="6" />
      </label>
      <label class="field">
        <span>Confirm password</span>
        <input v-model="confirmPassword" class="input-text" type="password" autocomplete="new-password" required minlength="6" />
      </label>
      <p v-if="error" class="alert-error" role="alert">{{ error }}</p>
      <button class="btn btn-primary w-full submit" type="submit" :disabled="loading">{{ loading ? 'Creating account…' : 'Create account' }}</button>
    </form>
    <p class="switch">Already have an account? <router-link to="/login">Sign in</router-link></p>
  </section>
</template>

<style scoped>
.auth-form { width: min(100%, 400px); display: grid; gap: 22px; }
.intro { display: grid; gap: 8px; }
form { display: grid; gap: 16px; }
.field { display: grid; gap: 7px; }
.field > span:first-child { color: var(--muted); font-size: 0.85rem; font-weight: 500; }
.field small { color: var(--faint); font-weight: 400; margin-left: 6px; }
.submit { min-height: 46px; margin-top: 4px; }
.switch { color: var(--muted); font-size: 0.9rem; }
</style>
