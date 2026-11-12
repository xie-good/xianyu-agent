<script setup>
import { provide } from 'vue'
import LoginView from './components/LoginView.vue'
import WorkspaceView from './components/WorkspaceView.vue'
import { dashboardKey, useDashboard } from './composables/useDashboard'

const dashboard = useDashboard()
provide(dashboardKey, dashboard)
const { loggedIn, checkingSession, submitting, loginError, remember, login } = dashboard
</script>

<template>
  <LoginView v-if="!loggedIn" :checking="checkingSession" :submitting="submitting" :error="loginError" :initial-remember="remember" @login="login" />
  <WorkspaceView v-else />
</template>
