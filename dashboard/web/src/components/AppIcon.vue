<script setup>
import {
  PhChatsCircle, PhChatCircleDots, PhChatText, PhPackage, PhUsers,
  PhMagnifyingGlass, PhArrowRight, PhArrowLeft, PhArrowClockwise,
  PhCaretLeft, PhCaretRight, PhLockKey, PhShieldCheck, PhEye,
  PhEyeSlash, PhSignOut, PhSun, PhMoon, PhClock, PhCheck,
  PhWarningCircle, PhX, PhCopy, PhArrowDown, PhRobot, PhDatabase,
  PhTray, PhCircleNotch, PhTag, PhArrowsClockwise, PhInfo,
} from '@phosphor-icons/vue'

defineProps({ name: { type: String, required: true }, size: { type: [Number, String], default: 20 }, weight: { type: String, default: 'regular' } })
const icons = {
  chats: PhChatsCircle, chat: PhChatCircleDots, message: PhChatText,
  package: PhPackage, users: PhUsers, search: PhMagnifyingGlass,
  arrowRight: PhArrowRight, arrowLeft: PhArrowLeft, refresh: PhArrowClockwise,
  chevronLeft: PhCaretLeft, chevronRight: PhCaretRight, lock: PhLockKey,
  shield: PhShieldCheck, eye: PhEye, eyeOff: PhEyeSlash, logout: PhSignOut,
  sun: PhSun, moon: PhMoon, clock: PhClock, check: PhCheck,
  warning: PhWarningCircle, close: PhX, copy: PhCopy, down: PhArrowDown,
  robot: PhRobot, database: PhDatabase, inbox: PhTray, spinner: PhCircleNotch,
  tag: PhTag, sync: PhArrowsClockwise, info: PhInfo,
}
</script>

<template>
  <component :is="icons[name] || icons.info" :size="size" :weight="weight" class="app-icon" aria-hidden="true" focusable="false" />
</template>
