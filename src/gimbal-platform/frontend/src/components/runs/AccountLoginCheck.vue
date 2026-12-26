<script setup lang="ts">
import { ref, watch } from 'vue'
import { testConnection } from '@/api/auth_sessions'
import { testProjectCredential } from '@/api/project_credentials'

const props = defineProps<{
  accountId: number
  pool: 'project' | 'personal'
  allowed: boolean
  projectId?: number | null
  /** 宿主记着的、这一账户在这一池里上一次的验证结论:参与者明细每次重取都
   *  整表重建,这一行跟着重挂 —— 账户没换,验证过的结论接着显示 */
  saved?: string
}>()
const emit = defineEmits<{ 'update:status': [status: string] }>()
const status = ref(props.saved ?? '未实际验证登录')
const testing = ref(false)
let epoch = 0
watch(() => [props.accountId, props.pool, props.projectId], () => {
  ++epoch
  testing.value = false
  status.value = props.saved ?? '未实际验证登录'
}, { immediate: true })
async function verify() {
  if (!props.allowed || testing.value || (props.pool === 'project' && props.projectId == null)) return
  const current = epoch
  testing.value = true
  try {
    const result = props.pool === 'project'
      ? await testProjectCredential(props.projectId!, props.accountId)
      : await testConnection(props.accountId)
    if (current === epoch) {
      status.value = result.ok ? '已验证登录' : '登录验证失败'
      emit('update:status', status.value)
    }
  } catch {
    if (current === epoch) {
      status.value = '验证未完成'
      emit('update:status', status.value)
    }
  } finally {
    if (current === epoch) testing.value = false
  }
}
</script>

<template>
  <div class="login-check">
    <span aria-live="polite">{{ testing ? '验证中…' : status }}</span>
    <button v-if="allowed" type="button" :disabled="testing" @click="verify">验证登录</button>
  </div>
</template>

<style scoped>
.login-check { font-size: .6875rem; color: var(--proof-muted); }
button { color: var(--sl-accent); margin-left: .375rem; }
</style>
