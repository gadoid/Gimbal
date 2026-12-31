<!-- CheckCallDialog.vue — 令牌「检查调用」(页面稿 P13;第五步 5-2)。个人令牌与
     项目令牌同一个弹窗:按种类(标准 / RAW / 临时调用)选场景、方案与执行配置,
     展示 这枚令牌发起会得到的预检结论(可跑与否、原因、范围缺项)、当前受支持的
     请求字段、脱敏示例与最近调用。只读:不发起执行、不登录预检、不新增对象;
     结论与示例取自后端(与发起同一道解析),curl 在端上按当前站点拼
     (utils/checkCall.ts,与令牌明文弹窗同一个生成器)。临时调用只在这枚令牌被
     授予时可选(项目令牌缺省不授予)。 -->
<template>
  <Dialog :open="open" @update:open="(v) => !v && onClose()">
    <DialogContent class="max-w-2xl">
      <DialogHeader>
        <DialogTitle>检查调用 · {{ token?.name ?? '' }}</DialogTitle>
        <DialogDescription>
          只读,不发起执行:按这枚令牌的范围预检,给出当前受支持的请求字段与脱敏示例。
          <template v-if="token?.kind === 'project'">项目令牌只用所属项目的凭证池。</template>
        </DialogDescription>
      </DialogHeader>

      <div v-if="token" class="flex flex-col gap-4">
        <!-- 种类 -->
        <div class="flex flex-wrap items-center gap-2" data-testid="check-call-kinds">
          <button
            v-for="k in kinds" :key="k" type="button"
            :class="['rounded-md border px-2.5 py-1 text-[0.8125rem]', kind === k
              ? 'border-signal bg-signal-soft text-signal' : 'border-signal-line text-signal-ink/80']"
            :data-testid="`check-call-kind-${k}`" @click="kind = k"
          >{{ CHECK_CALL_KIND_LABEL[k] }}</button>
          <span
            v-if="token.kind === 'project' && !allowAdhoc" class="text-caption text-signal-ink/60"
            data-testid="check-call-adhoc-locked"
          >临时调用未授予 —— 项目管理员在令牌管理里开启后可用</span>
        </div>

        <!-- 标准 / RAW:场景 / 方案 / 执行配置;临时调用只有执行配置(临时选择,
             不落任何对象) -->
        <div
          class="grid grid-cols-1 gap-3"
          :class="kind === 'adhoc' ? 'sm:grid-cols-1' : 'sm:grid-cols-3'"
        >
          <label v-if="kind !== 'adhoc'" class="flex flex-col gap-1 text-caption">
            <span class="text-signal-ink/60">场景</span>
            <select v-model="scenarioId" class="sel" data-testid="check-call-scenario">
              <option v-if="!scenarioId" value="">选一个场景…</option>
              <option v-for="s in scenarios" :key="s.scenarioId" :value="s.scenarioId">
                {{ s.name || s.scenarioId }} · {{ s.scenarioId }}
              </option>
            </select>
          </label>
          <label v-if="kind !== 'adhoc'" class="flex flex-col gap-1 text-caption">
            <span class="text-signal-ink/60">方案{{ kind === 'raw' ? '(RAW 不取方案)' : '' }}</span>
            <select v-model="schemeId" class="sel" data-testid="check-call-scheme" :disabled="kind === 'raw'">
              <option value="">默认方案</option>
              <option v-for="s in schemes" :key="s.schemeId" :value="s.schemeId">
                {{ s.name || s.schemeId }}{{ s.isDefault ? '(默认)' : '' }}
              </option>
            </select>
          </label>
          <label class="flex flex-col gap-1 text-caption">
            <span class="text-signal-ink/60">执行配置</span>
            <select v-model.number="execConfigId" class="sel" data-testid="check-call-config">
              <option :value="0">{{ noConfigLabel }}</option>
              <option v-for="c in configs" :key="c.id" :value="c.id">
                {{ c.name }}{{ c.isDefault ? '(项目默认)' : '' }}
              </option>
            </select>
          </label>
        </div>

        <!-- 结论 -->
        <div
          :class="['rounded-md border px-3 py-2 text-[0.8125rem]', verdictTone]"
          data-testid="check-call-verdict" role="status"
        >
          <b>{{ verdictTitle }}</b>
          <span v-if="verdictText" class="text-signal-ink/70"> {{ verdictText }}</span>
        </div>
        <!-- 生效条件摘要(动线评审高#1):回包 precheck 里已有但修前零消费 ——
             「这次按谁执行」在令牌面可见:实际环境 + 执行配置来源。只报回包
             事实,没有就不出(不猜)。 -->
        <p v-if="effectiveSummary" class="m-0 text-[0.8125rem] text-signal-ink/70"
          data-testid="check-call-effective">
          生效条件:{{ effectiveSummary }}
        </p>
        <ul v-if="result?.blocking.length" class="m-0 flex list-none flex-col gap-1 p-0 text-[0.8125rem]" data-testid="check-call-blocking">
          <li v-for="b in result.blocking" :key="b.code + b.message" class="flex gap-2">
            <code class="mono text-signal-ink/60">{{ b.code }}</code>
            <span>{{ b.message }}</span>
          </li>
        </ul>
        <div v-if="result?.scopeMissing.length" class="flex flex-wrap items-center gap-1.5 text-caption" data-testid="check-call-scope-missing">
          <span class="text-signal-ink/60">令牌范围缺项:</span>
          <span v-for="m in result.scopeMissing" :key="m.kind + m.name" class="chip-pill mono">
            {{ m.name }}{{ m.deleted ? '(已删)' : '' }}
          </span>
        </div>

        <!-- 示例 -->
        <div class="grid grid-cols-1 gap-3 lg:grid-cols-2">
          <div class="flex flex-col gap-1.5">
            <div class="flex items-center justify-between">
              <span class="text-caption text-signal-ink/60">调用示例(curl)</span>
              <Button v-if="result" variant="outline" size="sm" class="h-6" data-testid="check-call-copy-curl" @click="copy(curlText, '示例已复制')">复制</Button>
            </div>
            <pre class="code" data-testid="check-call-curl">{{ curlText }}</pre>
          </div>
          <div class="flex flex-col gap-1.5">
            <div class="flex items-center justify-between">
              <span class="text-caption text-signal-ink/60">请求体</span>
              <Button v-if="result" variant="outline" size="sm" class="h-6" data-testid="check-call-copy-body" @click="copy(bodyText, '请求体已复制')">复制</Button>
            </div>
            <pre class="code" data-testid="check-call-body">{{ bodyText }}</pre>
          </div>
        </div>

        <!-- 可用参数 -->
        <details class="rounded-md border border-signal-line" data-testid="check-call-fields">
          <summary class="cursor-pointer px-3 py-2 text-[0.8125rem]">
            当前受支持的请求字段({{ result?.fields.length ?? '' }})
          </summary>
          <table class="w-full border-t border-signal-line text-caption">
            <tbody>
              <tr v-for="f in result?.fields ?? []" :key="f.name">
                <td class="px-3 py-1.5 align-top mono whitespace-nowrap">
                  {{ f.name }}<span v-if="f.required" class="text-signal">*</span>
                </td>
                <td class="px-2 py-1.5 align-top mono text-signal-ink/60">{{ f.type }}</td>
                <td class="px-2 py-1.5 align-top text-signal-ink/80">{{ f.description }}</td>
              </tr>
            </tbody>
          </table>
        </details>

        <ul v-if="result" class="m-0 flex list-none flex-col gap-1 p-0 text-caption text-signal-ink/80" data-testid="check-call-notes">
          <li v-for="n in result.notes" :key="n">· {{ n }}</li>
        </ul>

        <!-- 调用记录 -->
        <div class="flex flex-col gap-1.5" data-testid="check-call-recent">
          <span class="text-caption font-semibold">最近调用(含被拒;完整列表见令牌详情)</span>
          <div
            v-for="c in recent" :key="c.id"
            class="flex items-center gap-2.5 rounded-md border border-signal-line bg-signal-card px-2.5 py-2 text-caption"
          >
            <!-- 回执入口(动线评审中#6):有执行号直链详情;没有但有
                 clientRef(临时调用不归属项目、执行归负责人)→ 按条目号
                 深链执行列表 ?client_ref=。 -->
            <a v-if="c.executionId" class="mono underline" :href="executionUrl(c.executionId)"
              data-testid="check-call-recent-exec">#{{ c.executionId }}</a>
            <a v-else-if="c.clientRef" class="mono underline"
              :href="`/executions?client_ref=${encodeURIComponent(c.clientRef)}`"
              :title="`按条目号 ${c.clientRef} 查回执(临时调用的执行记录归属令牌负责人)`"
              data-testid="check-call-recent-clientref">条 {{ c.clientRef }}</a>
            <span v-else class="mono text-signal-ink/60">—</span>
            <span class="min-w-0 flex-1 truncate">{{ c.scenarioName || (c.fn === 'adhoc' ? '临时调用' : '调用') }}</span>
            <span class="status-pill" :class="c.denied ? 'st-invalidated' : 'st-active'">{{ c.denied ? '被拒' : '通过' }}</span>
            <span class="whitespace-nowrap text-signal-ink/60">{{ relTime(c.at) }}</span>
          </div>
          <span v-if="recentState === 'loading'" class="text-caption text-signal-ink/60">读取中…</span>
          <span v-else-if="recentState === 'failed'" class="text-caption text-signal-ink/60">调用记录读取失败(不影响上面的结论)</span>
          <span v-else-if="!recent.length" class="text-caption text-signal-ink/60">暂无调用</span>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" data-testid="check-call-close" @click="onClose">关闭</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
/**
 * CheckCallDialog —— 令牌「检查调用」共用件(个人令牌 TokensSection 与项目令牌
 * ProjectTokensPanel 都挂它)。入参是一次临时选择,不落任何对象。
 */
import { computed, nextTick, ref, watch } from 'vue'
import {
  checkCallToken, getAccessToken,
  type CheckCallIn, type CheckCallKind, type CheckCallOut, type TokenRecentCall,
} from '@/api/access-tokens'
import { checkCallProjectToken, getProjectToken } from '@/api/project_tokens'
import { listRunSchemes, listProjectScenarios, listScenarioOptions } from '@/api/scenario-composer'
import { listExecConfigs, listProjectExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import { executionUrl } from '@/utils/links'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { toast } from '@/utils/toast'
import { copyText } from '@/utils/clipboard'
import {
  CHECK_CALL_KIND_LABEL, TOKEN_PLACEHOLDER, buildCurl, checkCallHost,
  type CheckCallTarget,
} from '@/utils/checkCall'

const props = defineProps<{
  open: boolean
  token: CheckCallTarget | null
  /** 深链预填(方案工作台反向进入):种类 / 场景 / 方案 */
  initial?: {
    kind?: CheckCallKind | null
    scenarioId?: string | null
    schemeId?: string | null
  } | null
}>()
const emit = defineEmits<{ (e: 'close'): void }>()

type SchemeRow = { schemeId: string; name: string; isDefault: boolean }

const kind = ref<CheckCallKind>('standard')
const scenarioId = ref('')
const schemeId = ref('')
const execConfigId = ref(0)
const scenarios = ref<{ scenarioId: string; name: string }[]>([])
const schemes = ref<SchemeRow[]>([])
const configs = ref<ExecConfigRow[]>([])
const result = ref<CheckCallOut | null>(null)
const loading = ref(false)
const error = ref('')
const recent = ref<TokenRecentCall[]>([])
const recentState = ref<'idle' | 'loading' | 'done' | 'failed'>('idle')
/** 序号守卫:选择改了之后,晚到的旧回包(成功或失败)不落 */
let seq = 0
/** 预填期间按住选择监听:深链带来的种类 / 场景 / 方案一次写进去,只在最后检查
 *  一次(否则每个监听各发一次,晚到的「按无方案重取」还会把预填的方案冲掉) */
let priming = false

/** 临时调用只在这枚令牌被授予时可选(个人令牌签发即授予;项目令牌显式授予;
 *  缺键按未授予 —— 旧后端 / 旧缓存) */
const allowAdhoc = computed(() => props.token?.kind === 'personal'
  || props.token?.allowAdhoc === true)
const kinds = computed<CheckCallKind[]>(() => (
  allowAdhoc.value ? ['standard', 'raw', 'adhoc'] : ['standard', 'raw']))

function onClose(): void { emit('close') }

/** 「不选」在各口径下意味着什么:标准 / RAW 走默认链(方案固定 > 项目默认);
 *  临时调用没有方案 —— 项目令牌落到项目默认行,个人令牌没有默认层 */
const noConfigLabel = computed(() => {
  if (kind.value !== 'adhoc') return '不选(默认链)'
  return props.token?.kind === 'project' ? '不选(项目默认行)' : '不选(没有默认层)'
})

const curlText = computed(() => buildCurl(
  checkCallHost(), result.value?.example ?? {}, TOKEN_PLACEHOLDER, result.value?.path))
const bodyText = computed(() => JSON.stringify(result.value?.example ?? {}, null, 2))

const verdictTone = computed(() => {
  if (error.value) return 'border-red-300 bg-red-50 text-red-700'
  if (result.value?.runnable === true) return 'border-green-300 bg-green-50 text-green-800'
  if (result.value?.runnable === false) return 'border-amber-300 bg-amber-50 text-amber-800'
  return 'border-signal-line bg-signal-soft text-signal-ink'
})
const verdictTitle = computed(() => {
  if (loading.value) return '检查中…'
  if (error.value) return '检查没有完成'
  if (result.value?.runnable === true) return '可跑'
  if (result.value?.runnable === false) return '不可跑'
  return kind.value === 'adhoc' ? '临时调用不预检' : '选一个场景后检查'
})
const verdictText = computed(() => {
  if (error.value) return error.value
  if (result.value?.runnable === true) return '这枚令牌发起会通过预检硬门。'
  if (result.value?.runnable === false) return '这枚令牌发起会被拒,原因如下。'
  if (kind.value === 'adhoc') return '示例与字段清单已给出;步骤写好后发起时才校验地址 / 版本 / 取用。'
  return ''
})

/** 生效条件摘要(动线评审高#1):precheck 回包的 envContext / execConfig
 *  来源上屏 —— 令牌检查不等于实际登录成功,但至少「按谁执行」可见。
 *  回包是 Record<string, unknown>(后端整份 PrecheckResult dict),按键取。 */
const effectiveSummary = computed(() => {
  const p = result.value?.precheck as
    | { envContext?: { environmentId: number } | null
        execConfigId?: number | null
        execConfigSource?: string | null }
    | null
    | undefined
  if (!p) return ''
  const parts: string[] = []
  if (p.envContext?.environmentId != null) parts.push(`环境 #${p.envContext.environmentId}`)
  if (p.execConfigSource != null || p.execConfigId != null) {
    const label = EXEC_SOURCE_LABEL[p.execConfigSource ?? ''] ?? p.execConfigSource ?? ''
    parts.push(label
      + (p.execConfigId != null ? ` #${p.execConfigId}` : ''))
  }
  return parts.join(' · ')
})

/** 令牌面不需要拉配置行取名(名称与权限上下文无关,只报来源与行号) */
const EXEC_SOURCE_LABEL: Record<string, string> = {
  scheme: '方案固定',
  personal: '我的配置',
  project: '项目配置',
  project_default: '跟随项目默认',
}

async function copy(text: string, ok: string): Promise<void> {
  if (await copyText(text)) toast.success(ok)
  else toast.error('复制失败,请手动选择文本')
}

function relTime(iso: string | null): string {
  if (!iso) return '—'
  const diff = Date.now() - Date.parse(iso)
  if (!Number.isFinite(diff)) return iso
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return iso.slice(0, 10)
}

async function loadCandidates(): Promise<void> {
  const t = props.token
  if (!t) return
  try {
    if (t.kind === 'project' && t.projectId != null) {
      const page = await listProjectScenarios(t.projectId, { page: 1, page_size: 200 })
      scenarios.value = page.items.map((it) => ({
        scenarioId: it.meta.scenarioId, name: it.meta.name ?? '' }))
      configs.value = await listProjectExecConfigs(t.projectId)
    } else {
      const page = await listScenarioOptions({ scope: 'all', page: 1, page_size: 200 })
      scenarios.value = page.items.map((it) => ({ scenarioId: it.scenarioId, name: it.name }))
      configs.value = await listExecConfigs()
    }
  } catch {
    // 候选读不到不阻塞:深链带来的场景照常可检,下拉只是空
    scenarios.value = props.initial?.scenarioId
      ? [{ scenarioId: props.initial.scenarioId, name: '' }] : []
    configs.value = []
  }
}

async function loadSchemes(sid: string, prefer?: string | null): Promise<void> {
  if (!sid) { schemes.value = []; schemeId.value = ''; return }
  try {
    const rows = await listRunSchemes(sid)
    schemes.value = rows.map((r) => ({ schemeId: r.schemeId, name: r.name, isDefault: r.isDefault }))
    if (prefer && rows.some((r) => r.schemeId === prefer)) schemeId.value = prefer
    else schemeId.value = ''
  } catch {
    schemes.value = []
    schemeId.value = prefer ?? ''
  }
}

async function loadRecent(): Promise<void> {
  const t = props.token
  if (!t) return
  recentState.value = 'loading'
  try {
    const d = t.kind === 'project' && t.projectId != null
      ? await getProjectToken(t.projectId, t.id) : await getAccessToken(t.id)
    recent.value = (d.recentCalls ?? []).slice(0, 5)
    recentState.value = 'done'
  } catch {
    recent.value = []
    recentState.value = 'failed'
  }
}

/** 按当前选择检查:标准 / RAW 要选了场景;临时调用不需要 */
async function run(): Promise<void> {
  const t = props.token
  if (!t) return
  if (kind.value !== 'adhoc' && !scenarioId.value) {
    seq += 1                       // 旧回包作废
    result.value = null; error.value = ''; loading.value = false
    return
  }
  const my = ++seq
  loading.value = true
  error.value = ''
  const body: CheckCallIn = { kind: kind.value }
  if (kind.value !== 'adhoc') {
    body.scenarioId = scenarioId.value
    if (kind.value === 'raw') body.schemeId = 'raw'
    else if (schemeId.value) body.schemeId = schemeId.value
  }
  // 三种都可显式选执行配置(临时调用:个人令牌只认本人个人行,项目令牌只认
  // 令牌所属项目的行;不选 = 项目默认行 / 默认链)
  if (execConfigId.value) body.execConfigId = execConfigId.value
  try {
    const out = t.kind === 'project' && t.projectId != null
      ? await checkCallProjectToken(t.projectId, t.id, body)
      : await checkCallToken(t.id, body)
    if (my !== seq) return
    result.value = out
  } catch (e) {
    if (my !== seq) return
    result.value = null
    error.value = String((e as Error)?.message ?? e) || '读取失败'
  } finally {
    if (my === seq) loading.value = false
  }
}

async function reset(): Promise<void> {
  priming = true
  try {
    seq += 1
    result.value = null; error.value = ''; loading.value = false
    schemes.value = []; configs.value = []; recent.value = []; recentState.value = 'idle'
    const init = props.initial
    kind.value = init?.kind === 'adhoc' && !allowAdhoc.value ? 'standard' : (init?.kind ?? 'standard')
    scenarioId.value = init?.scenarioId ?? ''
    execConfigId.value = 0
    void loadRecent()
    await loadCandidates()
    // 深链带来的场景不在候选里也照常可检(下拉补一行)
    if (scenarioId.value && !scenarios.value.some((s) => s.scenarioId === scenarioId.value)) {
      scenarios.value = [{ scenarioId: scenarioId.value, name: '' }, ...scenarios.value]
    }
    await loadSchemes(scenarioId.value, init?.schemeId ?? null)
    // 预填写进去的选择在这里冲完(监听被按住不各发一次);之后放开 —— 检查在途
    // 时用户改选择照常生效,晚到的旧回包由序号守卫丢掉
    await nextTick()
  } finally {
    priming = false
  }
  await run()
}

watch(() => props.open, (v) => { if (v) void reset() }, { immediate: true })
watch(kind, () => { if (!priming) void run() })
watch(scenarioId, async (sid) => {
  if (priming) return
  await loadSchemes(sid, null)
  void run()
})
watch([schemeId, execConfigId], () => { if (!priming) void run() })
</script>

<style scoped>
.sel {
  @apply w-full rounded-md border border-signal-line bg-signal-canvas px-2 py-1.5 text-[0.8125rem] text-signal-ink;
}
.code {
  @apply overflow-x-auto rounded-md bg-slate-900 px-3 py-2.5 text-[0.75rem] leading-relaxed text-slate-200;
}
</style>
