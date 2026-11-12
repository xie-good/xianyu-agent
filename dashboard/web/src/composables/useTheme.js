import { ref, watch } from 'vue'

function savedTheme() {
  try { return localStorage.getItem('dashboard_theme') === 'dark' ? 'dark' : 'light' } catch { return 'light' }
}

const theme = ref(savedTheme())
watch(theme, value => {
  document.documentElement.dataset.theme = value
  document.documentElement.style.colorScheme = value
  try { localStorage.setItem('dashboard_theme', value) } catch { /* Storage can be disabled by the browser. */ }
}, { immediate: true })

export function useTheme() {
  return { theme, toggleTheme: () => { theme.value = theme.value === 'light' ? 'dark' : 'light' } }
}
