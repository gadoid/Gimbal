<!-- AddToSuiteDialog.vue — 场景列表批量「加入场景集」的目标选择弹窗。
     勾选 N 个场景 → 本弹窗单选一个**可写入的**场景集 → POST /suites/{id}/members
     批量加入。加成员能力本身已由场景集详情的成员选择器覆盖,本弹窗只是
     反向入口(从场景侧聚到组)。

     目标口径:带 ``projectId``(项目内列表)= 只列本项目场景集,且只列当前
     主体可写的(行级能力位 ``capabilities.edit``,后端下发);缺省 = 旧全局面
     (scope=mine)。空态三分:尚未创建 / 无可写目标 / 加载失败(可重试)。

     安全边界(§6.3 / §20.6):成员场景须与套件同项目;命中 404/409/422
     (跨项目 / 超上限)原样 toast 后端人话。 -->
<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="ats-dialog">
      <DialogHeader>
        <DialogTitle>把 {{ scenarios.length }} 个场景加入场景集</DialogTitle>
      </DialogHeader>

      <div v-if="loading" class="muted">加载场景集列表…</div>
      <div v-else-if="loadFailed" class="ats-empty" data-testid="add-to-suite-error">
        场景集列表加载失败。
        <button type="button" class="linklike" data-testid="add-to-suite-retry" @click="loadTargets">重试</button>
      </div>
      <template v-else>
        <div v-if="!allSuites.length" class="ats-empty" data-testid="add-to-suite-empty">
          {{ inProject ? '本项目还没有场景集 —— 先到' : '你还没有 Suite —— 先到' }}
          <RouterLink :to="suitesUrl" class="linklike">场景集</RouterLink>
          新建一个,再回来批量加入。
        </div>
        <div v-else-if="!suites.length" class="ats-empty" data-testid="add-to-suite-no-target">
          本项目没有你可写入的场景集(加入成员需要项目管理员 / 开发者权限)。
        </div>
        <div v-else class="ats-list">
          <label
            v-for="s in suites"
            :key="s.suiteId"
            class="ats-item"
            :class="{ on: picked === s.suiteId }"
            :data-testid="`add-to-suite-item-${s.suiteId}`"
          >
            <input type="radio" :value="s.suiteId" v-model="picked" />
            <span class="ats-name" :title="s.name">{{ s.name }}</span>
            <span class="muted">{{ s.memberCount }} 成员</span>
          </label>
        </div>
      </template>

      <DialogFooter>
        <button type="button" class="btn-ghost" @click="emit('update:open', false)">取消</button>
        <button
          type="button"
          class="btn-primary"
          data-testid="add-to-suite-submit"
          :disabled="!picked || !suites.length || busy"
          @click="submit"
        >{{ busy ? '加入中…' : '加入' }}</button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import {
  addSuiteMembers, listProjectSuites, listSuites, suiteErrDetail, type SuiteSummary,
} from '@/api/suites'
import { privateSpaceModuleUrl } from '@/api/projects'
import { suiteCaps } from '@/utils/rowActions'
import { toast } from '@/utils/toast'

const props = defineProps<{
  open: boolean
  /** 待加入的场景(列表勾选产物;id 唯一,名称仅用于结果文案兜底)。 */
  scenarios: { id: string; name: string }[]
  /** 项目内入口:只列本项目、且当前主体可写的场景集;缺省 = 旧全局面 */
  projectId?: number | null
}>()
const emit = defineEmits<{
  'update:open': [value: boolean]
  /** 加入成功:场景集摘要 + 实际提交数(调用方据此清勾选/跳转)。 */
  added: [payload: { suiteId: number; suiteName: string; count: number }]
}>()

const loading = ref(false)
const loadFailed = ref(false)
const busy = ref(false)
/** 接口返回的全部候选项(空态「尚未创建 / 无可写目标」要区分总数) */
const allSuites = ref<SuiteSummary[]>([])
const picked = ref<number | null>(null)

const inProject = computed(() => props.projectId != null)
/** 空态「场景集」链接的非项目入口落点:默认私有空间的 suites 模块页(打开时现取) */
const fallbackSuitesUrl = ref('/projects')
const suitesUrl = computed(() =>
  inProject.value ? `/projects/${props.projectId}/suites` : fallbackSuitesUrl.value)
/** 可写目标:严格读行级能力位 edit —— 两个列表面(项目内 / 全局「我的」)都
 *  随行下发;缺位一律只读(授权体系切片 2c:此前缺位按可写放行) */
const suites = computed(() =>
  allSuites.value.filter((s) => suiteCaps(s.capabilities).edit))

async function loadTargets(): Promise<void> {
  loading.value = true
  loadFailed.value = false
  try {
    const page = inProject.value
      ? await listProjectSuites(props.projectId!, { page_size: 100 })
      : await listSuites({ scope: 'mine', page_size: 100 })
    allSuites.value = page.items
  } catch {
    allSuites.value = []
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

watch(() => props.open, (open) => {
  if (!open) return
  picked.value = null
  if (!inProject.value) {
    void privateSpaceModuleUrl('suites').then((to) => { fallbackSuitesUrl.value = to })
  }
  void loadTargets()
}, { immediate: true })  // 挂载即开(列表侧直接带 open=true 挂载)也能加载

/** 提交:后端闸直否即透出人话(跨项目/上限/非本人场景),无前端重试
 * 分支(私有成员进公共套件走 suite_member_cross_zone 422,先各自发布)。 */
async function submit(): Promise<void> {
  if (picked.value == null || busy.value) return
  busy.value = true
  try {
    const ids = props.scenarios.map((s) => s.id)
    await addSuiteMembers(picked.value, ids)
    const suite = suites.value.find((s) => s.suiteId === picked.value)
    const suiteName = suite?.name ?? `#${picked.value}`
    toast.success(`已把 ${props.scenarios.length} 个场景加入「${suiteName}」`)
    emit('added', {
      suiteId: picked.value, suiteName,
      count: props.scenarios.length,
    })
    emit('update:open', false)
  } catch (e) {
    const det = suiteErrDetail(e)
    toast.error(`加入失败:${(det?.message as string) || (e as Error).message}`)
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.ats-dialog { min-width: 23.75rem; }
.ats-list { display: flex; flex-direction: column; gap: 0.25rem; max-height: 20rem; overflow: auto; }
.ats-item {
  display: flex; align-items: center; gap: 0.625rem;
  padding: 0.5rem 0.625rem; border-radius: 0.5rem; cursor: pointer;
  border: 1px solid transparent;
}
.ats-item:hover { background: rgb(var(--proof-rgb-muted) / 8%); }
.ats-item.on { border-color: var(--accent-soft-border); background: var(--accent-soft); }
.ats-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ats-empty { padding: 0.75rem 0.25rem; font-size: 0.8125rem; color: var(--c-text-secondary, var(--color-text-secondary)); }
.muted { color: var(--c-text-tertiary, var(--color-text-tertiary)); font-size: 0.75rem; }
.linklike {
  background: none; border: none; padding: 0; cursor: pointer;
  color: var(--c-accent, var(--proof-primary)); text-decoration: underline;
}
</style>
