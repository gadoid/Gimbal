<!-- ImportFromSpaceDialog.vue — 项目侧的「从我的空间引入…」:从我名下的私有
     空间里挑一个场景 / 场景集,交给 PromotionDialog(目标 = 当前项目)走析出
     分析与直通 / 审批。与私有空间行菜单的「引入到项目…」是同一条流程的两
     个入口,这里项目是主动方。只列我自己的私有空间;能不能引入由目标项目的
     promotion.request 判(入口由宿主按它显隐,端点终裁)。 -->
<template>
  <div v-if="open" class="overlay" @click.self="emit('close')">
    <div class="dialog" data-testid="import-space-dialog">
      <header class="d-head">
        <h3>从我的空间引入{{ KIND_LABEL[kind] }}</h3>
        <button type="button" class="x" data-testid="import-space-x" @click="emit('close')">✕</button>
      </header>

      <p class="hint">
        选一个你私有空间里的{{ KIND_LABEL[kind] }}:无冲突直接复制进本项目,有冲突转项目管理员审批;原件留在你的空间里。
      </p>

      <label class="field">我的空间
        <select
          v-model="spaceId"
          data-testid="import-space-select"
          :disabled="loadingSpaces"
          @change="loadItems"
        >
          <option v-if="loadingSpaces" value="" disabled>加载中…</option>
          <option v-else-if="spaceError" value="" disabled>(空间列表加载失败)</option>
          <option v-else-if="!spaces.length" value="" disabled>(你没有私有空间)</option>
          <option v-for="s in spaces" :key="s.id" :value="String(s.id)">
            {{ s.name }}{{ s.isDefault ? '(默认)' : '' }}{{ s.status === 'archived' ? '(已归档)' : '' }}
          </option>
        </select>
      </label>
      <button v-if="spaceError" type="button" class="btn" data-testid="import-space-retry" @click="retrySpaces">
        重试
      </button>

      <label class="field">搜索
        <input v-model="q" data-testid="import-space-q" placeholder="按名称搜索" :disabled="!spaceId">
      </label>
      <div class="pick" data-testid="import-space-items">
        <div v-if="loadingItems" class="muted pad">加载中…</div>
        <div v-else-if="itemsError" class="err pad" data-testid="import-space-items-error">
          {{ KIND_LABEL[kind] }}列表加载失败
          <button type="button" class="link" @click="loadItems">重试</button>
        </div>
        <div v-else-if="!items.length" class="muted pad" data-testid="import-space-empty">
          这个空间里没有匹配的{{ KIND_LABEL[kind] }}
        </div>
        <template v-else>
          <label
            v-for="it in items"
            :key="it.id"
            class="pick-row"
            :data-testid="`import-space-item-${it.id}`"
          >
            <input v-model="pickedId" type="radio" name="import-space-pick" :value="it.id">
            <span class="pick-name">{{ it.name }}</span>
            <span class="pick-id">{{ it.id }}</span>
          </label>
        </template>
      </div>

      <footer class="d-foot">
        <button type="button" class="btn" data-testid="import-space-cancel" @click="emit('close')">取消</button>
        <button
          type="button"
          class="btn primary"
          data-testid="import-space-next"
          :disabled="!pickedId"
          @click="next"
        >下一步</button>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { listProjectScenarios } from '@/api/scenario-composer'
import { listProjectSuites } from '@/api/suites'
import { listMemberProjects, type ProjectOut } from '@/api/projects'

const KIND_LABEL = { scenario: '场景', suite: '场景集' } as const
const PAGE = 100

const props = defineProps<{
  open: boolean
  kind: 'scenario' | 'suite'
}>()
const emit = defineEmits<{
  close: []
  /** 选定的源(我私有空间里的行);宿主接着打开 PromotionDialog */
  select: [sourceId: string, sourceName: string]
}>()

interface PickItem { id: string; name: string }

const spaces = ref<ProjectOut[]>([])
const loadingSpaces = ref(false)
const spaceError = ref(false)
const spaceId = ref('')
const q = ref('')
const items = ref<PickItem[]>([])
const loadingItems = ref(false)
const itemsError = ref(false)
const pickedId = ref('')

async function loadSpaces(): Promise<void> {
  loadingSpaces.value = true
  spaceError.value = false
  try {
    spaces.value = (await listMemberProjects())
      .filter((p) => p.kind === 'private')
      .sort((a, b) => Number(b.isDefault ?? false) - Number(a.isDefault ?? false)
        || a.name.localeCompare(b.name))
    spaceId.value = spaces.value[0] ? String(spaces.value[0].id) : ''
  } catch {
    spaces.value = []
    spaceId.value = ''
    spaceError.value = true
  } finally {
    loadingSpaces.value = false
  }
}

async function retrySpaces(): Promise<void> {
  await loadSpaces()
  await loadItems()
}

let loadSeq = 0

/** 按当前空间 + 关键词取候选;迟到的旧响应不覆盖新结果。 */
async function loadItems(): Promise<void> {
  const seq = ++loadSeq
  const sid = spaceId.value
  pickedId.value = ''
  items.value = []
  if (!sid) return
  loadingItems.value = true
  itemsError.value = false
  try {
    const pid = Number(sid)
    const params = { q: q.value.trim() || undefined, page: 1, page_size: PAGE }
    const list = props.kind === 'scenario'
      ? (await listProjectScenarios(pid, params)).items.map((r) => ({
          id: r.meta.scenarioId, name: r.meta.name || r.meta.scenarioId,
        }))
      : (await listProjectSuites(pid, params)).items.map((s) => ({
          id: String(s.suiteId), name: s.name,
        }))
    if (seq === loadSeq) items.value = list
  } catch {
    if (seq === loadSeq) itemsError.value = true
  } finally {
    if (seq === loadSeq) loadingItems.value = false
  }
}

let qTimer: ReturnType<typeof setTimeout> | undefined

watch(() => props.open, async (open) => {
  clearTimeout(qTimer)
  if (!open) return
  q.value = ''
  await loadSpaces()
  await loadItems()
})

watch(q, () => {
  clearTimeout(qTimer)
  if (!props.open) return
  qTimer = setTimeout(() => { if (props.open) void loadItems() }, 300)
})

function next(): void {
  const it = items.value.find((x) => x.id === pickedId.value)
  if (!it) return
  emit('select', it.id, it.name)
  emit('close')
}
</script>

<style scoped>
.overlay { position: fixed; inset: 0; background: rgb(15 23 42 / 45%); display: flex; align-items: center; justify-content: center; z-index: 60; }
.dialog { background: var(--c-surface); border-radius: 0.625rem; width: min(38rem, 92vw); max-height: 84vh; overflow: auto; padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 0.75rem; }
.d-head { display: flex; align-items: center; justify-content: space-between; }
.d-head h3 { margin: 0; font-size: 1rem; }
.x { border: none; background: none; cursor: pointer; font-size: 0.9rem; color: var(--color-text-secondary); }
.hint { color: var(--color-text-strong); font-size: 0.85rem; margin: 0; }
.field { display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.85rem; }
.field select, .field input { padding: 0.375rem 0.5rem; border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; }
.pick { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; max-height: 18rem; overflow: auto; }
.pick-row { display: flex; align-items: center; gap: 0.5rem; padding: 0.35rem 0.6rem; cursor: pointer; font-size: 0.85rem; }
.pick-row:hover { background: var(--sl-accent-soft); }
.pick-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pick-id { color: var(--color-text-tertiary); font-size: 0.72rem; }
.pad { padding: 0.6rem; }
.muted { color: var(--color-text-tertiary); font-size: 0.78rem; margin: 0; }
.err { color: var(--sl-bad); font-size: 0.82rem; margin: 0; }
.link { border: none; background: none; color: var(--sl-accent); cursor: pointer; font-size: inherit; padding: 0 0.25rem; }
.d-foot { display: flex; justify-content: flex-end; gap: 0.5rem; }
.btn { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; padding: 0.35rem 0.9rem; background: var(--c-surface); cursor: pointer; font-size: 0.85rem; width: fit-content; }
.btn.primary { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.btn:disabled { opacity: 0.5; cursor: default; }
</style>
