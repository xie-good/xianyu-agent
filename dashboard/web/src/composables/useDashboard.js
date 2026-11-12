import { ref, onMounted, onUnmounted } from 'vue'
import { validatePayload, validBrowserToken } from '../lib/api.js'

export const dashboardKey = Symbol('dashboard')
const TOKEN_KEY = 'dashboard_token'

function readToken(storageName) {
  try { return window[storageName].getItem(TOKEN_KEY) || '' } catch { return '' }
}

export function useDashboard() {
  const chats = ref([])
  const stats = ref(null)
  const items = ref([])
  const conversation = ref(null)
  const activeChatId = ref(null)
  const loggedIn = ref(false)
  const checkingSession = ref(true)
  const submitting = ref(false)
  const requiresToken = ref(true)
  const loginError = ref('')
  const chatsError = ref('')
  const statsError = ref('')
  const itemsError = ref('')
  const conversationError = ref('')
  const chatsLoading = ref(false)
  const itemsLoading = ref(false)
  const conversationLoading = ref(false)
  const refreshing = ref(false)
  const lastSynced = ref(null)
  const remember = ref(Boolean(readToken('localStorage')))
  const accessToken = ref(readToken('localStorage') || readToken('sessionStorage'))
  let sessionVersion = 0
  let chatVersion = 0
  let chatController = null
  let timer = null
  let itemsRequested = false
  const controllers = new Set()

  const query = new URLSearchParams(location.search)
  if (query.has('token')) {
    const legacyToken = query.get('token')
    if (legacyToken) { accessToken.value = legacyToken; remember.value = true }
    query.delete('token')
    history.replaceState(null, '', location.pathname + (query.size ? '?' + query.toString() : '') + location.hash)
  }

  function clearStoredTokens() {
    try { localStorage.removeItem(TOKEN_KEY) } catch { /* Optional storage. */ }
    try { sessionStorage.removeItem(TOKEN_KEY) } catch { /* Optional storage. */ }
  }

  function logout(message = '') {
    sessionVersion++
    chatVersion++
    clearInterval(timer)
    controllers.forEach(controller => controller.abort())
    controllers.clear()
    clearStoredTokens()
    accessToken.value = ''
    loggedIn.value = false
    checkingSession.value = false
    submitting.value = false
    chats.value = []
    stats.value = null
    items.value = []
    conversation.value = null
    activeChatId.value = null
    lastSynced.value = null
    chatsError.value = statsError.value = itemsError.value = conversationError.value = ''
    chatsLoading.value = itemsLoading.value = conversationLoading.value = refreshing.value = false
    itemsRequested = false
    loginError.value = message
  }

  async function fetchJSON(url, controller = new AbortController()) {
    const version = sessionVersion
    const token = accessToken.value
    let timedOut = false
    controllers.add(controller)
    const timeout = setTimeout(() => { timedOut = true; controller.abort() }, 12000)
    try {
      if (token && !validBrowserToken(token)) throw new Error('工作台密码需使用可打印的 ASCII 字符，且不能包含首尾空格。')
      const response = await fetch(url, {
        headers: token ? { 'X-Dashboard-Token': token } : {},
        cache: 'no-store', signal: controller.signal,
      })
      if (version !== sessionVersion) throw new DOMException('登录状态已改变', 'AbortError')
      if (response.status === 401) {
        const message = token ? '密码不正确或已变更，请重新输入。' : ''
        logout(message)
        throw new Error(message || '请输入工作台密码')
      }
      if (!response.ok) {
        if (response.status === 503) throw new Error('暂时无法读取会话数据库，请确认机器人已生成数据。')
        throw new Error(response.status === 404 ? '这段会话已不存在，请刷新会话列表。' : '工作台暂时无法读取数据，请稍后重试。')
      }
      let body
      try { body = await response.json() } catch (error) {
        if (error.name === 'AbortError') throw error
        throw new Error('工作台响应无法解析，请检查服务后重试。')
      }
      if (version !== sessionVersion || controller.signal.aborted) throw new DOMException('请求已取消', 'AbortError')
      return validatePayload(url, body)
    } catch (error) {
      if (timedOut) throw new Error('连接超时，请检查工作台服务后重试。')
      if (error instanceof TypeError) throw new Error('无法连接工作台，请检查服务是否正在运行。')
      throw error
    } finally {
      clearTimeout(timeout)
      controllers.delete(controller)
    }
  }

  async function authenticate() {
    const version = sessionVersion
    submitting.value = true
    loginError.value = ''
    try {
      const session = await fetchJSON('/api/session')
      if (version !== sessionVersion) return
      requiresToken.value = session.requires_token
      loggedIn.value = true
      clearStoredTokens()
      if (accessToken.value) {
        try { (remember.value ? localStorage : sessionStorage).setItem(TOKEN_KEY, accessToken.value) } catch { /* Login also works without storage. */ }
      }
      refreshDashboard()
      clearInterval(timer)
      timer = setInterval(() => { if (!document.hidden) refreshDashboard() }, 10000)
    } catch (error) {
      if (version === sessionVersion && error.name !== 'AbortError' && error.message !== '请输入工作台密码') loginError.value = error.message
    } finally {
      if (version === sessionVersion) { checkingSession.value = false; submitting.value = false }
    }
  }

  async function login(password, keepSignedIn) {
    if (submitting.value || !password.trim()) return
    if (!validBrowserToken(password)) { loginError.value = '工作台密码需使用可打印的 ASCII 字符，且不能包含首尾空格。'; return }
    accessToken.value = password
    remember.value = keepSignedIn
    await authenticate()
  }

  async function loadChats() {
    const version = sessionVersion
    if (!lastSynced.value) chatsLoading.value = true
    try {
      const data = await fetchJSON('/api/chats')
      if (version !== sessionVersion) return false
      chats.value = data
      chatsError.value = ''
      return true
    } catch (error) {
      if (version === sessionVersion && loggedIn.value && error.name !== 'AbortError') chatsError.value = error.message
      return false
    } finally { if (version === sessionVersion) chatsLoading.value = false }
  }

  async function loadStats() {
    const version = sessionVersion
    try {
      const data = await fetchJSON('/api/stats')
      if (version !== sessionVersion) return false
      stats.value = data
      statsError.value = ''
      return true
    } catch (error) {
      if (version === sessionVersion && loggedIn.value && error.name !== 'AbortError') statsError.value = error.message
      return false
    }
  }

  async function loadItems() {
    if (!loggedIn.value || itemsLoading.value) return
    const version = sessionVersion
    itemsRequested = true
    itemsLoading.value = true
    try {
      const data = await fetchJSON('/api/items')
      if (version !== sessionVersion) return
      items.value = data
      itemsError.value = ''
    } catch (error) {
      if (version === sessionVersion && loggedIn.value && error.name !== 'AbortError') itemsError.value = error.message
    } finally { if (version === sessionVersion) itemsLoading.value = false }
  }

  async function loadConversation(chatId, silent = false) {
    if (silent && conversationLoading.value) return
    chatController?.abort()
    chatController = new AbortController()
    const currentChatVersion = ++chatVersion
    const version = sessionVersion
    if (!silent) conversationLoading.value = true
    try {
      const data = await fetchJSON('/api/chats/' + encodeURIComponent(chatId), chatController)
      if (currentChatVersion !== chatVersion || version !== sessionVersion || chatId !== activeChatId.value) return
      conversation.value = data
      conversationError.value = ''
    } catch (error) {
      if (currentChatVersion === chatVersion && version === sessionVersion && loggedIn.value && error.name !== 'AbortError') conversationError.value = error.message
    } finally {
      if (currentChatVersion === chatVersion && version === sessionVersion) conversationLoading.value = false
    }
  }

  function openChat(chatId) {
    if (chatId === activeChatId.value && conversation.value) return
    activeChatId.value = chatId
    conversation.value = null
    conversationError.value = ''
    loadConversation(chatId)
  }

  function closeChat() {
    chatVersion++
    chatController?.abort()
    activeChatId.value = null
    conversation.value = null
    conversationLoading.value = false
    conversationError.value = ''
  }

  async function refreshDashboard() {
    if (!loggedIn.value || refreshing.value) return
    const version = sessionVersion
    refreshing.value = true
    const requests = [loadChats(), loadStats()]
    if (activeChatId.value) requests.push(loadConversation(activeChatId.value, true))
    if (itemsRequested) requests.push(loadItems())
    try {
      const results = await Promise.all(requests)
      if (version === sessionVersion && results[0] && results[1]) lastSynced.value = new Date().toISOString()
    } finally { if (version === sessionVersion) refreshing.value = false }
  }

  function onVisibilityChange() { if (!document.hidden && loggedIn.value) refreshDashboard() }
  onMounted(() => { authenticate(); document.addEventListener('visibilitychange', onVisibilityChange) })
  onUnmounted(() => {
    sessionVersion++
    clearInterval(timer)
    controllers.forEach(controller => controller.abort())
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  return { chats, stats, items, conversation, activeChatId, loggedIn, checkingSession, submitting, requiresToken,
    loginError, chatsError, statsError, itemsError, conversationError, chatsLoading, itemsLoading,
    conversationLoading, refreshing, lastSynced, remember, login, logout, openChat, closeChat,
    loadItems, loadConversation, refreshDashboard }
}
