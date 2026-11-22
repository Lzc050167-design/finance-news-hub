<template>
  <div ref="field" class="particle-field" aria-hidden="true">
    <canvas ref="canvas" class="hero-particles"></canvas>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

const field = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
type Star = { x: number; y: number; radius: number; alpha: number; phase: number; speed: number; drift: number }
let dispose = () => {}

onMounted(() => {
  const element = field.value
  const surface = canvas.value
  const context = surface?.getContext('2d', { alpha: true })
  if (!element || !surface || !context) return

  const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
  const lowPower = (navigator.hardwareConcurrency || 4) <= 4
  let stars: Star[] = []
  let width = 0, height = 0, frame = 0, lastTime = 0, elapsed = 0
  let visible = true

  // Only circular points and soft halos: no connecting lines or motion trails.
  function paint(delta: number) {
    context!.clearRect(0, 0, width, height)
    elapsed += delta
    for (const star of stars) {
      star.x = (star.x + delta * star.drift + width) % width
      star.y = (star.y + delta * star.drift * .3 + height) % height
      const shimmer = .76 + .24 * Math.sin(elapsed * star.speed + star.phase)
      const alpha = Math.min(1, star.alpha * shimmer * 1.4)
      if (star.radius > 1) {
        const glow = context!.createRadialGradient(star.x, star.y, 0, star.x, star.y, star.radius * 4)
        glow.addColorStop(0, `rgba(221,233,255,${alpha * .28})`)
        glow.addColorStop(1, 'rgba(221,233,255,0)')
        context!.fillStyle = glow
        context!.beginPath()
        context!.arc(star.x, star.y, star.radius * 4, 0, Math.PI * 2)
        context!.fill()
      }
      context!.fillStyle = `rgba(235,242,255,${alpha})`
      context!.beginPath()
      context!.arc(star.x, star.y, star.radius, 0, Math.PI * 2)
      context!.fill()
    }
  }

  function stop() {
    window.cancelAnimationFrame(frame)
    frame = 0
    lastTime = 0
  }

  function animate(now: number) {
    frame = 0
    if (!visible || document.hidden || motion.matches || !width || !height) return
    if (!lastTime || now - lastTime >= 1000 / 30) {
      paint(lastTime ? Math.min((now - lastTime) / 1000, .08) : 0)
      lastTime = now
    }
    frame = window.requestAnimationFrame(animate)
  }

  function resume() {
    stop()
    if (visible && !document.hidden && !motion.matches && width && height) {
      frame = window.requestAnimationFrame(animate)
    }
  }

  function resize() {
    const rect = element!.getBoundingClientRect()
    width = rect.width
    height = rect.height
    const dpr = Math.min(window.devicePixelRatio || 1, lowPower ? 1.5 : 2)
    surface!.width = Math.round(width * dpr)
    surface!.height = Math.round(height * dpr)
    context!.setTransform(dpr, 0, 0, dpr, 0, 0)
    if (!width || !height) { stop(); return }
    const count = Math.round(Math.min(lowPower ? 140 : 210, Math.max(45, Math.round(width * height / 3000))) * 1.96)
    stars = Array.from({ length: count }, () => ({
      x: Math.random() * width,
      y: Math.random() * height,
      radius: .35 + Math.pow(Math.random(), 2) * 1.25,
      alpha: .3 + Math.random() * .58,
      phase: Math.random() * Math.PI * 2,
      speed: .35 + Math.random() * .6,
      drift: .5 + Math.random() * 1.2,
    }))
    paint(0)
    resume()
  }

  const resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(element)
  const intersectionObserver = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting
    resume()
  })
  intersectionObserver.observe(element)
  document.addEventListener('visibilitychange', resume)
  motion.addEventListener('change', resume)
  resize()
  dispose = () => {
    stop()
    resizeObserver.disconnect()
    intersectionObserver.disconnect()
    document.removeEventListener('visibilitychange', resume)
    motion.removeEventListener('change', resume)
  }
})

onUnmounted(() => dispose())
</script>

<style scoped>
.particle-field { position:absolute; inset:0; overflow:hidden; pointer-events:none; }
.hero-particles { display:block; width:100%; height:100%; pointer-events:none; }
</style>

