<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { useTheme } from '../composables/useTheme'

const props = defineProps({ checking: Boolean, submitting: Boolean, error: String, initialRemember: Boolean })
const emit = defineEmits(['login'])
const { theme, toggleTheme } = useTheme()
const password = ref('')
const visible = ref(false)
const remember = ref(props.initialRemember)
const passwordField = ref(null)
const formError = computed(() => props.error || '')

function focusPassword() { nextTick(() => passwordField.value?.focus()) }
watch(() => props.checking, value => { if (!value) focusPassword() })
watch(() => props.error, value => { if (value) { visible.value = false; nextTick(() => passwordField.value?.select()) } })
onMounted(() => { if (!props.checking) focusPassword() })
function submit() { if (password.value.trim() && !props.submitting) emit('login', password.value, remember.value) }
</script>

<template>
  <main class="login-page">
    <section class="login-panel login-card" aria-labelledby="login-title">
      <header class="login-topbar">
        <span class="login-brand">闲鱼客服</span>
        <button class="icon-button" type="button" :aria-label="theme === 'light' ? '切换到深色模式' : '切换到浅色模式'" :title="theme === 'light' ? '切换到深色模式' : '切换到浅色模式'" @click="toggleTheme"><AppIcon :name="theme === 'light' ? 'moon' : 'sun'" /></button>
      </header>
      <div class="login-form-wrap">
        <header class="login-heading"><h1 id="login-title">登录工作台</h1></header>
        <div v-if="checking" class="session-check" role="status"><AppIcon name="spinner" class="spin" /> 正在确认登录状态…</div>
        <form v-else class="login-form" @submit.prevent="submit">
          <label for="workspace-password">工作台密码</label>
          <div class="password-field" :class="{ invalid: formError }"><AppIcon name="lock" /><input id="workspace-password" ref="passwordField" v-model="password" :type="visible ? 'text' : 'password'" name="password" autocomplete="current-password" placeholder="请输入工作台密码" :disabled="submitting" :aria-invalid="Boolean(formError)" aria-describedby="password-error" required><button type="button" class="icon-button password-toggle" :aria-label="visible ? '隐藏密码' : '显示密码'" :aria-pressed="visible" :disabled="submitting" @click="visible = !visible"><AppIcon :name="visible ? 'eyeOff' : 'eye'" /></button></div>
          <div id="password-error" class="login-error" aria-live="polite"><template v-if="formError"><AppIcon name="warning" :size="17" /><span>{{ formError }}</span></template></div>
          <div class="form-options"><label class="checkbox-label"><input v-model="remember" type="checkbox" :disabled="submitting"><span>在这台设备保持登录</span></label></div>
          <button class="primary-button submit-button" type="submit" :disabled="submitting || !password.trim()"><AppIcon v-if="submitting" name="spinner" class="spin" /><span>{{ submitting ? '正在登录…' : '进入工作台' }}</span><AppIcon v-if="!submitting" name="arrowRight" /></button>
        </form>
        <details class="password-recovery">
          <summary>登录帮助</summary>
          <p>这是工作台独立密码，不是闲鱼账号密码。共享设备请勿勾选保持登录。忘记密码时，请修改服务端访问密码配置并重启服务。</p>
        </details>
      </div>
    </section>
  </main>
</template>
