<!-- CopyTargetDialog.vue — 「复制…」的目标选择(场景 / 场景集共用)。
     候选 = 我有创建权的项目(表 C content.create:我的私有空间、我是可写
     角色的协作项目),读项目列表每行下发的 behaviors,前端不拼角色;落库
     端点仍按目标项目的创建门终裁(这里列得出 ≠ 一定成,比如并发下被移出
     项目)。场景可以改副本名;场景集连同成员场景一起复制,重名自动加后缀。 -->
<template>
  <div v-if="open" class="overlay" @click.self="emit('close')">
    <div class="dialog" data-testid="copy-dialog">
      <header class="d-head">
        <h3>复制{{ KIND_LABEL[kind] }}</h3>
        <button type="button" class="x" data-testid="copy-x" @click="emit('close')">✕</button>
      </header>

      <p class="hint">把{{ KIND_LABEL[kind] }} <b>{{ sourceName }}</b> 复制到:</p>

      <label class="field">目标项目
        <select v-model="targetId" data-testid="copy-target">
          <option v-if="loading" value="" disabled>加载中…</option>
          <option v-else-if="error" value="" disabled>(目标项目列表加载失败)</option>
          <option v-else-if="!options.length" value="" disabled>
            (没有可复制的目标 —— 须在某个项目里有创建权)
          </option>
          <option v-for="o in options" :key="o.projectId" :value="String(o.projectId)">
            {{ o.label }}
          </option>
        </select>
      </label>
      <button v-if="error" type="button" class="btn" data-testid="copy-retry" @click="load">
        重试
      </button>

      <label v-if="kind === 'scenario'" class="field">副本名称
        <input
          v-model="name"
          data-testid="copy-name"
          maxlength="64"
          placeholder="留空沿用「名称 (副本)」"
        >
      </label>
      <p v-else class="muted">场景集连同成员场景一起复制;目标项目里已有同名时自动加后缀。</p>
      <p class="muted">副本落进目标项目后归你所有,此后与原件各自独立。</p>

      <footer class="d-foot">
        <button type="button" class="btn" data-testid="copy-cancel" @click="emit('close')">取消</button>
        <button
          type="button"
          class="btn primary"
          data-testid="copy-confirm"
          :disabled="loading || !!error || !targetId"
          @click="confirm"
        >复制</button>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { listMemberProjects, type ProjectOut } from '@/api/projects'

const KIND_LABEL = { scenario: '场景', suite: '场景集' } as const

const props = defineProps<{
  open: boolean
  kind: 'scenario' | 'suite'
  sourceName: string
  /** 源所在项目:列在候选里时标「本项目」(排序见 rank) */
  sourceProjectId: number
}>()
const emit = defineEmits<{
  close: []
  /** 目标项目 + 副本名(场景;null = 沿用默认命名)。复制由宿主执行。 */
  confirm: [targetProjectId: number, name: string | null]
}>()

const projects = ref<ProjectOut[]>([])
const loading = ref(false)
const error = ref('')
const targetId = ref('')
const name = ref('')

/** 排序:默认私有空间 → 本项目 → 我的其它私有空间 → 协作项目(按名)。
 *  默认选第一位 = 默认私有空间(B5 拍板 2026-12-09:贴原「复制到我的」的
 *  语义;本项目退第二位,候选里仍标「本项目」)。 */
function rank(p: ProjectOut): number {
  if (p.kind === 'private' && p.isDefault) return 0
  if (p.id === props.sourceProjectId) return 1
  if (p.kind === 'private') return 2
  return 3
}

function labelOf(p: ProjectOut): string {
  if (p.id === props.sourceProjectId) return `本项目 · ${p.name}`
  if (p.kind === 'private') {
    return `我的空间 · ${p.name}${p.isDefault ? '(默认)' : ''}`
  }
  return `协作项目 · ${p.name}`
}

const options = computed(() => projects.value.map((p) => ({
  projectId: p.id, label: labelOf(p),
})))

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    projects.value = (await listMemberProjects())
      .filter((p) => p.behaviors['content.create'] === true)
      .sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name))
    targetId.value = projects.value[0] ? String(projects.value[0].id) : ''
  } catch {
    projects.value = []
    targetId.value = ''
    error.value = '目标项目列表加载失败'
  } finally {
    loading.value = false
  }
}

watch(() => props.open, async (open) => {
  if (!open) return
  name.value = ''
  targetId.value = ''
  await load()
})

function confirm(): void {
  if (!targetId.value) return
  const copyName = props.kind === 'scenario' ? name.value.trim() || null : null
  emit('confirm', Number(targetId.value), copyName)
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
.field select, .field input { padding: 0.375rem 0.5rem; border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; }
.muted { color: var(--color-text-tertiary); font-size: 0.78rem; margin: 0; }
.d-foot { display: flex; justify-content: flex-end; gap: 0.5rem; }
.btn { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; padding: 0.35rem 0.9rem; background: var(--c-surface); cursor: pointer; font-size: 0.85rem; width: fit-content; }
.btn.primary { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.btn:disabled { opacity: 0.5; cursor: default; }
</style>
