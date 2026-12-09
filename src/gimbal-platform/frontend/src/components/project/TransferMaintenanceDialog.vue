<!-- TransferMaintenanceDialog.vue — 转移维护者(公共库里的行;表 B transfer =
     维护者 ∨ 平台 admin)。受让人取成员选择器 roster(在职、不含自己);受让
     资格由端点读表 D「公共行维护者 · 指定」判(422 transferee_invalid 带文案)
     —— 这里照常出入口,失败原样给出。场景 / 场景集走 /{resource}/{id}/transfer,
     集成模板走 /integration/tasks/{id}/transfer(连带解绑注册令牌、删除原维护者
     自己的实例,说明文案随行)。 -->
<template>
  <div v-if="open" class="overlay" @click.self="emit('close')">
    <div class="dialog" data-testid="transfer-dialog">
      <header class="d-head">
        <h3>转移维护者</h3>
        <button type="button" class="x" data-testid="transfer-x" @click="emit('close')">✕</button>
      </header>

      <p class="hint">
        把{{ RESOURCE_LABEL[resource] }} <b>{{ resourceName }}</b> 的维护者转给:
        <template v-if="isIntegration">
          转移后你不再能修改或删除这个公共模板;你名下的实例随之删除,注册令牌同时解绑(回调停发)。
        </template>
        <template v-else>转移后你不再能更新或下架它的公共版(原件仍归你)。</template>
      </p>

      <label class="field">新维护者
        <select v-model="transfereeId" data-testid="transferee-select" :disabled="busy">
          <option v-if="loading" value="" disabled>加载中…</option>
          <option v-else-if="roster.length === 0" value="" disabled>(没有可选的人)</option>
          <option v-for="u in roster" :key="u.id" :value="String(u.id)">
            {{ u.display_name || u.username }}
          </option>
        </select>
      </label>
      <p v-if="error" class="err" data-testid="transfer-error">{{ error }}</p>

      <footer class="d-foot">
        <button type="button" class="btn" data-testid="transfer-cancel" :disabled="busy" @click="emit('close')">
          取消
        </button>
        <button
          type="button"
          class="btn primary"
          data-testid="transfer-confirm"
          :disabled="busy || loading || !transfereeId"
          @click="submit"
        >转移</button>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getRoster, type RosterItem } from '@/api/handoff'
import { transferMaintenance } from '@/api/projects'
import { transferIntegrationTask } from '@/api/integration'
import { suiteErrDetail } from '@/api/suites'
import { toast } from '@/utils/toast'

const RESOURCE_LABEL = {
  scenarios: '场景', suites: '场景集', 'integration-tasks': '集成任务',
} as const

const props = defineProps<{
  open: boolean
  /** 集成模板的端点路径与前两类不同形(多一段 tasks),这里按资源分派 */
  resource: 'scenarios' | 'suites' | 'integration-tasks'
  resourceId: string | number
  resourceName: string
}>()
const emit = defineEmits<{ close: []; done: [] }>()

const isIntegration = computed(() => props.resource === 'integration-tasks')

const roster = ref<RosterItem[]>([])
const loading = ref(false)
const transfereeId = ref('')
const busy = ref(false)
const error = ref('')

watch(() => props.open, async (open) => {
  if (!open) return
  transfereeId.value = ''
  error.value = ''
  roster.value = []
  loading.value = true
  try {
    roster.value = (await getRoster()).items
  } catch {
    error.value = '成员列表加载失败'
  } finally {
    loading.value = false
  }
})

async function submit(): Promise<void> {
  if (!transfereeId.value || busy.value) return
  const who = roster.value.find((u) => String(u.id) === transfereeId.value)
  if (!who) return
  busy.value = true
  error.value = ''
  try {
    if (props.resource === 'integration-tasks') {
      await transferIntegrationTask(Number(props.resourceId), who.id)
    } else {
      await transferMaintenance(props.resource, props.resourceId, who.id)
    }
    toast.success(`维护者已转移给 ${who.display_name || who.username}`)
    emit('done')
    emit('close')
  } catch (e) {
    error.value = String(suiteErrDetail(e)?.message || (e as Error).message)
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.overlay { position: fixed; inset: 0; background: rgb(15 23 42 / 45%); display: flex; align-items: center; justify-content: center; z-index: 60; }
.dialog { background: var(--c-surface); border-radius: 0.625rem; width: min(34rem, 92vw); max-height: 84vh; overflow: auto; padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 0.75rem; }
.d-head { display: flex; align-items: center; justify-content: space-between; }
.d-head h3 { margin: 0; font-size: 1rem; }
.x { border: none; background: none; cursor: pointer; font-size: 0.9rem; color: var(--color-text-secondary); }
.hint { color: var(--color-text-strong); font-size: 0.85rem; margin: 0; }
.field { display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.85rem; }
.field select { padding: 0.375rem 0.5rem; border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; }
.err { color: var(--sl-bad); font-size: 0.82rem; margin: 0; }
.d-foot { display: flex; justify-content: flex-end; gap: 0.5rem; }
.btn { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; padding: 0.35rem 0.9rem; background: var(--c-surface); cursor: pointer; font-size: 0.85rem; }
.btn.primary { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.btn:disabled { opacity: 0.5; cursor: default; }
</style>
