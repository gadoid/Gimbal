<!-- PromotionDialog.vue — 「引入到项目…」:析出分析 → 无冲突直通复制 / 有冲突
     提交申请。两个入口共用:私有空间行菜单的「引入到项目…」(目标在弹窗里
     选,数据源 auth.projects 里我所在的协作项目);项目侧的「从我的空间
     引入…」(目标固定 = 当前项目,项目是主动方)。 -->
<template>
  <div v-if="open" class="overlay" @click.self="$emit('close')">
    <div class="dialog" data-testid="promo-dialog">
      <header class="d-head">
        <h3>引入到项目</h3>
        <button type="button" class="x" @click="$emit('close')">✕</button>
      </header>

      <p class="hint">
        {{ kind === 'scenario' ? '场景' : '场景集' }} <b>{{ sourceName }}</b>
        将复制进目标项目(原件保留在你的私有空间,可继续使用)。
      </p>

      <label class="field">目标项目
        <select
          v-if="fixedTarget"
          data-testid="promo-project"
          :value="String(targetProjectId)"
          disabled
        >
          <option :value="String(targetProjectId)">{{ targetProjectName }}</option>
        </select>
        <select
          v-else
          v-model="projectId"
          data-testid="promo-project"
          :disabled="busy"
          @change="analyze"
        >
          <option v-if="!memberProjects.length" value="" disabled>
            (没有可引入的项目 —— 须先是协作项目的成员)
          </option>
          <option v-for="p in memberProjects" :key="p.id" :value="String(p.id)">
            {{ p.name }}({{ projectRoleLabel(p.role) }})
          </option>
        </select>
      </label>

      <template v-if="analysis">
        <div v-if="analysis.blockers.length" class="warn" data-testid="promo-blockers">
          <p><b>存在阻断项,不能发起:</b></p>
          <ul>
            <li v-for="b in analysis.blockers" :key="b.scenarioId">
              {{ b.scenarioId }} —
              {{ b.reason === 'missing' ? '成员场景已删除'
                : b.reason === 'in_other_project' ? '成员场景在其他项目'
                  : '不是你名下的场景' }}
            </li>
          </ul>
        </div>
        <template v-else>
          <div v-if="!analysis.conflicts.length" class="ok" data-testid="promo-clean">
            无冲突 —— 提交即复制进项目。
          </div>
          <template v-else>
            <p class="warn" data-testid="promo-conflicts">
              <b>{{ analysis.conflicts.length }} 项 carry 值在两区解析不同</b>
              —— 提交后转项目管理员审批:
            </p>
            <table class="tbl">
              <thead><tr><th>服务</th><th>路径</th><th>我的(私有区)</th><th>项目层</th></tr></thead>
              <tbody>
                <tr v-for="c in analysis.conflicts" :key="`${c.service}.${c.path}`">
                  <td>{{ c.service }}</td>
                  <td>{{ c.path }}</td>
                  <td>{{ conflictText(c.sourceValue, c.sourceRemoved) }}</td>
                  <td>{{ conflictText(c.projectValue, c.projectRemoved, '缺口') }}</td>
                </tr>
              </tbody>
            </table>
          </template>
          <p v-if="analysis.slots.length" class="muted">
            引用条目:{{ analysis.slots.join('、') }}(凭证跟人走,进项目后成员各自装载)
          </p>
          <!-- 身份条目分区(阶段 4 §5):共享即授权的呈现面 —— 授权状态
              + 项目池账户就绪(执行解析不查授权表,这里只指引) -->
          <div v-if="analysis.identityEntries?.length"
               class="ident-entries" data-testid="promo-identity-entries">
            <p class="muted">身份条目(共享即授权):</p>
            <table class="tbl">
              <thead><tr><th>条目</th><th>基础服务/环境</th><th>授权</th><th>项目池账户</th></tr></thead>
              <tbody>
                <tr v-for="e in analysis.identityEntries" :key="e.aliasName">
                  <td class="mono">{{ e.aliasName }}</td>
                  <td>{{ e.baseService }}<template v-if="e.envLabel"> / {{ e.envLabel }}</template></td>
                  <td>{{ e.granted ? '已授权' : '批准时自动授权' }}</td>
                  <td>
                    <template v-if="e.projectAccountReady">✓ 就绪</template>
                    <template v-else>缺 —— 进项目后到「凭证」页签配置项目池账户</template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </template>
      <p v-else-if="error" class="err" data-testid="promo-error">{{ error }}</p>

      <footer class="d-foot">
        <button type="button" class="btn" :disabled="busy" @click="$emit('close')">取消</button>
        <button
          type="button"
          class="btn primary"
          data-testid="promo-submit"
          :disabled="busy || !projectId || !analysis || analysis.blockers.length > 0"
          @click="submit"
        >{{ submitLabel }}</button>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import {
  analyzePromotion, createPromotion, type PromotionAnalysis,
} from '@/api/project-promotions'
import { toast } from '@/utils/toast'
import { projectRoleLabel } from '@/utils/projectRole'

const props = defineProps<{
  open: boolean
  kind: 'scenario' | 'suite'
  sourceId: string
  sourceName: string
  /** 目标固定为这个项目(项目侧的「从我的空间引入…」:项目是主动方);
   *  不传 = 调用方在弹窗里选协作项目。 */
  targetProjectId?: number
  targetProjectName?: string
}>()
const emit = defineEmits<{ close: []; done: [] }>()

/** 计划切片 5:JSON 分型值展示(对象/数组 JSON 文本;墓碑/缺口标注)。 */
function conflictText(v: unknown, removed?: boolean, empty = '未设'): string {
  if (removed) return '已删除(墓碑)'
  if (v === null || v === undefined) return `(${empty})`
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

const auth = useAuthStore()
const projectId = ref('')
const analysis = ref<PromotionAnalysis | null>(null)
const busy = ref(false)
const error = ref('')

const fixedTarget = computed(() => props.targetProjectId != null)

// 门控③:目标只收协作项目(normal)—— auth.projects 还含公共项目与调用者的
// 私有空间;私有空间(通常 id 最小)混入后会成默认选中项,analyze 直接 404。
const memberProjects = computed(() =>
  (auth.projects ?? []).filter((p) => p.kind === 'normal'))

const submitLabel = computed(() => {
  if (!analysis.value) return '分析…'
  if (analysis.value.blockers.length) return '不可发起'
  return analysis.value.conflicts.length ? '提交申请' : '立即引入'
})

function detailMessage(e: unknown): string {
  return String((e as { response?: { data?: { detail?: { message?: string } } } })
    ?.response?.data?.detail?.message ?? (e as Error).message ?? e)
}

/** 析出分析。每次打开、每次换目标都显式跑一遍(不看 projectId 变没变 ——
 *  固定目标时它不变);迟到的旧响应不覆盖新结果。 */
let runSeq = 0

async function analyze(): Promise<void> {
  const seq = ++runSeq
  analysis.value = null
  error.value = ''
  const pid = projectId.value
  if (!props.open || !pid) return
  busy.value = true
  try {
    const out = await analyzePromotion(Number(pid), {
      kind: props.kind, sourceId: props.sourceId })
    if (seq === runSeq) analysis.value = out
  } catch (e) {
    if (seq === runSeq) error.value = detailMessage(e)
  } finally {
    if (seq === runSeq) busy.value = false
  }
}

watch(() => props.open, async (open) => {
  runSeq += 1            // 关闭后迟到的分析结果作废
  analysis.value = null
  error.value = ''
  busy.value = false
  if (!open) return
  projectId.value = fixedTarget.value
    ? String(props.targetProjectId)
    : memberProjects.value[0] ? String(memberProjects.value[0].id) : ''
  if (!projectId.value) {
    error.value = '你还不是任何协作项目的成员 —— 请先让项目管理员把你加进项目'
    return
  }
  await analyze()
})

async function submit(): Promise<void> {
  if (!projectId.value) return
  busy.value = true
  try {
    const out = await createPromotion(Number(projectId.value), {
      kind: props.kind, sourceId: props.sourceId })
    if (out.status === 'copied') {
      toast.success(`已复制进项目(副本:${out.copy?.scenarioId ?? out.copy?.suiteId})`)
    } else {
      toast.success('已提交引入申请,待项目管理员审批')
    }
    emit('done')
    emit('close')
  } catch (e) {
    error.value = detailMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.overlay { position: fixed; inset: 0; background: rgb(15 23 42 / 45%); display: flex; align-items: center; justify-content: center; z-index: 60; }
.dialog { background: var(--c-surface); border-radius: 0.625rem; width: min(40rem, 92vw); max-height: 84vh; overflow: auto; padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 0.75rem; }
.d-head { display: flex; align-items: center; justify-content: space-between; }
.d-head h3 { margin: 0; font-size: 1rem; }
.x { border: none; background: none; cursor: pointer; font-size: 0.9rem; color: var(--color-text-secondary); }
.hint { color: var(--color-text-strong); font-size: 0.85rem; margin: 0; }
.field { display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.85rem; }
.field select { padding: 0.375rem 0.5rem; border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; }
.tbl { width: 100%; border-collapse: collapse; font-size: 0.78rem; }
.tbl th, .tbl td { text-align: left; padding: 0.3rem 0.5rem; border-bottom: 1px solid var(--proof-border); }
.ok { color: var(--sl-ok); font-size: 0.85rem; }
.warn { color: var(--sl-warn); font-size: 0.85rem; }
.warn ul { margin: 0.25rem 0 0 1rem; padding: 0; }
.err { color: var(--sl-bad); font-size: 0.82rem; }
.muted { color: var(--color-text-tertiary); font-size: 0.78rem; margin: 0; }
.d-foot { display: flex; justify-content: flex-end; gap: 0.5rem; }
.btn { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; padding: 0.35rem 0.9rem; background: var(--c-surface); cursor: pointer; font-size: 0.85rem; }
.btn.primary { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.btn:disabled { opacity: 0.5; cursor: default; }
</style>
