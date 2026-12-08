<script setup>
// Decorative mood plane for the brand panel: a fixed, seeded scatter in the four mood
// regions. It illustrates the idea; it is not anyone's data.
const CLUSTERS = [
  { mood: 'energetic', cx: 28, cy: 24 },
  { mood: 'euphoric', cx: 70, cy: 22 },
  { mood: 'sad', cx: 26, cy: 74 },
  { mood: 'chill', cx: 66, cy: 58 },
]
let seed = 7
const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
const dots = CLUSTERS.flatMap(c => Array.from({ length: 34 }, () => ({
  mood: c.mood,
  x: Math.min(97, Math.max(3, c.cx + (rand() - 0.5) * 38)),
  y: Math.min(97, Math.max(3, c.cy + (rand() - 0.5) * 34)),
})))
</script>

<template>
  <div class="auth-layout">
    <aside class="brand-panel" aria-hidden="true">
      <div class="brand">
        <span class="mark"><span class="q e"></span><span class="q u"></span><span class="q s"></span><span class="q c"></span></span>
        MoodBeats
      </div>
      <svg class="plane" viewBox="0 0 100 100">
        <line x1="50" y1="0" x2="50" y2="100" />
        <line x1="0" y1="50" x2="100" y2="50" />
        <circle v-for="(d, i) in dots" :key="i" :cx="d.x" :cy="d.y" r="1.1" :class="`p-${d.mood}`" />
      </svg>
      <p class="tagline">Every song has a place on the map: how bright it feels, how much energy it carries. Tell MoodBeats where you want to be.</p>
    </aside>

    <main class="form-side">
      <router-view v-slot="{ Component }">
        <transition name="page" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
  </div>
</template>

<style scoped>
.auth-layout {
  min-height: 100vh;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  background: var(--bg);
}

.brand-panel {
  display: grid;
  grid-template-rows: auto 1fr auto;
  gap: 28px;
  padding: 40px clamp(28px, 5vw, 64px);
  border-right: 1px solid var(--line);
  background: var(--surface);
}
.brand { display: flex; align-items: center; gap: 12px; font: 600 1.1rem var(--font-display); letter-spacing: -0.02em; }
.mark { display: grid; grid-template-columns: repeat(2, 10px); gap: 2px; }
.mark .q { width: 10px; height: 10px; border-radius: 2px; }
.q.e { background: var(--mood-energetic); }
.q.u { background: var(--mood-euphoric); }
.q.s { background: var(--mood-sad); }
.q.c { background: var(--mood-chill); }

.plane { align-self: center; justify-self: center; width: min(100%, 440px); aspect-ratio: 1; border: 1px solid var(--line); border-radius: var(--r-xl); background: var(--bg); }
.plane line { stroke: var(--line-strong); stroke-width: 0.3; }
.plane circle { opacity: 0.9; }
.p-energetic { fill: var(--mood-energetic); }
.p-euphoric { fill: var(--mood-euphoric); }
.p-sad { fill: var(--mood-sad); }
.p-chill { fill: var(--mood-chill); }
.tagline { max-width: 30rem; color: var(--muted); font-size: 0.98rem; }

.form-side { display: grid; place-items: center; padding: 40px 20px; }

.page-enter-active, .page-leave-active { transition: opacity 0.18s var(--ease); }
.page-enter-from, .page-leave-to { opacity: 0; }

@media (max-width: 860px) {
  .auth-layout { grid-template-columns: 1fr; }
  .brand-panel { grid-template-rows: auto; padding: 20px 20px 0; border: 0; background: transparent; }
  .plane, .tagline { display: none; }
  .form-side { place-items: start center; padding: 28px 20px 40px; }
}
</style>
