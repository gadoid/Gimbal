<!-- EffectivePreviewDialog.vue — S7.3 生效预览(S5 resolve_effective_config
     的展示面):本次执行将生效的 环境标签/服务地址/身份条目装载/carry 逐值
     带来源。双宿主:项目配置页签(选场景)与运行配置面板(场景/方案已定,
     透传上下文)。不含明文凭证(后端契约)。registry C2b:装载表口径自
     槽位切条目(行 = 条目名 → 池内账户行,bindingId = 账户 id)。 -->
<template>
  <div v-if="open" :class="inline ? 'inline-host' : 'overlay'"
       @click.self="inline ? undefined : $emit('close')">
    <div class="dialog wide" :class="{ inline }" data-testid="preview-dialog">
      <!-- headless:宿主自己画标题栏(方案工作台的「生效预览」一段 —— 标题、
           收起、「保存后更新」都在宿主那一行) -->
      <header v-if="!headless" class="d-head">
        <h3>生效预览</h3>
        <button v-if="!inline" type="button" class="x" @click="$emit('close')">✕</button>
      </header>

      <div class="body">
        <div v-if="pickable" class="field">
          <label>场景
            <select v-model="pickedId" data-testid="preview-scenario" @change="run">
              <option value="" disabled>选择场景…</option>
              <option v-for="s in scenarios" :key="s.id" :value="s.id">
                {{ s.name }}({{ s.id }})
              </option>
            </select>
          </label>
        </div>
        <p v-else class="ctx muted">
          场景 <b>{{ scenarioId }}</b><template v-if="schemeId"> · 方案 {{ schemeId }}</template>
        </p>

        <p v-if="error" class="err" data-testid="preview-error">{{ error }}</p>
        <p v-else-if="loading" class="muted" data-testid="preview-loading">解析中…</p>

        <template v-else-if="cfg">
          <!-- 环境标签:来源 = 标签链哪一环(§8.2:身份 > 项目默认 > 平台默认) -->
          <section>
            <h4>执行环境</h4>
            <p v-if="cfg.env" data-testid="preview-env">
              <b>{{ envName(cfg.env.environmentId) }}</b>
              <span class="src">{{ envSourceLabel(cfg.env.environmentSource) }}</span>
            </p>
            <p v-else class="muted" data-testid="preview-env-none">链上无环境标签(地址不走部署表)</p>
          </section>

          <!-- 缺装载:执行会被拒(S5 预检失败即中止)— 置顶提示 -->
          <p v-if="cfg.missingAuths.length" class="warn" data-testid="preview-missing">
            <b>缺身份条目装载:</b>{{ cfg.missingAuths.join('、') }} —— 执行将被拒绝,请先在「凭证管理」补账户(条目按 ref 取池内账户)
          </p>

          <!-- 服务地址:②场景声明 vs ③部署地址 -->
          <section v-if="Object.keys(cfg.services).length">
            <h4>服务地址</h4>
            <table class="tbl" data-testid="preview-services">
              <thead><tr><th>服务</th><th>地址</th><th style="width:8.125rem">来源</th></tr></thead>
              <tbody>
                <tr v-for="(svc, key) in cfg.services" :key="key">
                  <td>{{ key }}<span v-if="svc.alias" class="muted"> · {{ svc.alias }}</span></td>
                  <td class="mono">{{ svc.url || '—' }}</td>
                  <td><span class="src">{{ PREVIEW_SOURCE_LABELS[svc.source] ?? svc.source }}</span></td>
                </tr>
              </tbody>
            </table>
          </section>

          <!-- 身份条目装载:条目 → 解析到的账户行(账户#/系统/环境/默认) -->
          <section v-if="Object.keys(cfg.auths).length">
            <h4>身份条目装载</h4>
            <table class="tbl" data-testid="preview-auths">
              <thead><tr><th>条目</th><th style="width:5rem">账户 #</th><th>系统</th><th style="width:5.625rem">环境</th><th style="width:4.375rem">默认</th><th style="width:5rem">来源</th><th style="width:6.875rem">取用</th></tr></thead>
              <tbody>
                <tr v-for="(a, slot) in cfg.auths" :key="slot">
                  <td>{{ slot }}</td>
                  <td>#{{ a.bindingId }}</td>
                  <td>{{ a.system || '—' }}</td>
                  <td>{{ a.envId != null ? envName(a.envId) : '不限' }}</td>
                  <td>{{ a.isDefault ? '是' : '否' }}</td>
                  <td>{{ a.source === 'project' ? '项目凭证' : '个人' }}</td>
                  <td>
                    <span v-if="a.slotSource === 'exec_config'" class="src"
                      :title="`执行配置绑定换用条目:${a.configuredSlot}`"
                    >执行配置 → {{ a.configuredSlot }}</span>
                    <span v-else class="muted">条目声明</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </section>

          <!-- 参与者(映射来源):步骤引用到的「参与者 × 服务」→ 所选取的执行配置里
               解析到的身份条目;null = 缺口(执行会被拒 participant_unmapped)——
               置顶点名,去处是执行配置。第三步第三片:行上另带用于哪几步、实际
               账户与来源(执行配置 / 本次临时调整 + 原条目);运行弹窗带了临时
               调整时预览按它解析。第四步第一片:孤立差异造成的缺口(行上带
               reason)点明是覆盖失效了,处置是删掉覆盖或让组合加回参与者 -->
          <section v-if="cfg.participants?.length">
            <h4>参与者</h4>
            <p v-if="participantGaps.length" class="warn" data-testid="preview-participant-gaps">
              <b>{{ participantGaps.length }} 个参与者还没有匹配身份条目:</b>{{ participantGaps.map(participantGapName).join('、') }}
              —— 执行会被拒绝<template v-if="!gapsAllOrphans">,请到执行配置里为「参与者 × 服务」指定身份条目</template><template v-if="orphanNote">;{{ orphanNote }}</template>
            </p>
            <table class="tbl" data-testid="preview-participants">
              <thead><tr><th>参与者</th><th>服务</th><th>认证标签</th><th>用于</th><th style="width:9rem">身份条目</th><th>账户</th><th style="width:9rem">来源</th></tr></thead>
              <tbody>
                <tr v-for="p in cfg.participants" :key="p.label" class="part-row"
                    :class="{ gap: !p.identity, over: p.source === 'request_override' }"
                    :data-testid="`preview-participant-${p.label}`">
                  <td>{{ p.display }}<span class="muted"> · {{ p.key }}</span></td>
                  <td>{{ p.service }}</td>
                  <td class="mono">{{ p.label }}</td>
                  <td>{{ participantUsedBy(p) || '—' }}</td>
                  <td><span v-if="p.identity" class="mono">{{ p.identity }}</span>
                      <span v-else class="gap-mark" :title="isOrphanGap(p) ? '配置里对它的覆盖已失效:引用的参与者组合里已经没有这个参与者' : undefined">{{ isOrphanGap(p) ? '未匹配(覆盖已失效)' : '未匹配' }}</span></td>
                  <td>
                    <span v-if="p.account">{{ p.account.username }}</span>
                    <span v-else class="muted">{{ p.identity ? '取不到账户' : '—' }}</span>
                  </td>
                  <td>
                    <span v-if="p.source === 'request_override'" class="src is-override" data-testid="preview-participant-source">本次临时<span v-if="p.originalIdentity"> · 原 {{ p.originalIdentity }}</span><span v-else-if="'originalIdentity' in p"> · 原为缺口</span></span>
                    <span v-else-if="p.source === 'exec_config'" class="src" data-testid="preview-participant-source">执行配置</span>
                    <span v-else class="muted">—</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </section>

          <!-- carry 逐值:服务键 → path → {value, source(层·键)} -->
          <section v-if="carryRows.length">
            <h4>carry 注入值</h4>
            <table class="tbl" data-testid="preview-carry">
              <thead><tr><th>服务</th><th>字段路径</th><th>值</th><th style="width:7.5rem">来源</th></tr></thead>
              <tbody>
                <tr v-for="r in carryRows" :key="`${r.service}.${r.path}`">
                  <td>{{ r.service }}</td>
                  <td class="mono">{{ r.path }}</td>
                  <td class="mono">{{ fmt(r.value) }}</td>
                  <td><span class="src">{{ carrySourceLabel(r.source) }}</span></td>
                </tr>
              </tbody>
            </table>
          </section>

          <section v-if="Object.keys(cfg.carryDefaults).length">
            <h4>carry 默认值(未命中服务/别名键的兜底)</h4>
            <table class="tbl" data-testid="preview-carry-defaults">
              <thead><tr><th>字段路径</th><th>值</th><th style="width:7.5rem">来源</th></tr></thead>
              <tbody>
                <tr v-for="(d, path) in cfg.carryDefaults" :key="path">
                  <td class="mono">{{ path }}</td>
                  <td class="mono">{{ fmt(d.value) }}</td>
                  <td><span class="src">{{ carrySourceLabel(d.source) }}</span></td>
                </tr>
              </tbody>
            </table>
          </section>

          <p v-if="!hasContent" class="muted" data-testid="preview-empty">
            该场景无服务地址 / 身份条目 / carry 注入。
          </p>
        </template>
      </div>

      <footer class="d-foot">
        <button type="button" class="btn" data-testid="preview-rerun" :disabled="loading" @click="run">重新解析</button>
        <button v-if="!inline" class="btn primary" @click="$emit('close')">关闭</button>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * EffectivePreviewDialog —— S7.3 生效预览。
 * 数据面 = api/runs previewEffectiveConfig(POST /runs/preview)。
 * pickable = 未固定场景Id 时由内部选(父级传 scenarios 列表);
 * 固定形态(运行面板)透传 schemeId/serviceBindings(环境随身份
 * 标签链解析,§8.2 后不再有请求级 environmentId)。
 */
import { computed, ref, watch } from 'vue'
// 错误形状取零依赖的 httpError(http.ts 转发导出同一个类):方案工作台把
// 本组件内嵌在页面里,那里的宿主用例以裸对象 mock 掉 @/api/http
import { ApiError } from '@/api/httpError'
import {
  previewEffectiveConfig, carrySourceLabel, PREVIEW_SOURCE_LABELS,
  type EffectiveConfigPreview, type ParticipantOverride,
} from '@/api/runs'
import {
  isOrphanGap, orphanGapNote, participantGapName, participantUsedBy,
} from '@/utils/participants'

const props = defineProps<{
  open: boolean
  /** 内嵌模式(执行配置页「生效预览」页签):去遮罩/关闭钮,贴页展示 */
  inline?: boolean
  /** 不出弹层自己的标题行(宿主的分区标题栏已经有了;只在内嵌时有意义) */
  headless?: boolean
  /** 固定场景(run 面板形态);缺省 = pickable(项目配置页形态) */
  scenarioId?: string
  scenarios?: Array<{ id: string; name: string }>
  schemeId?: string
  serviceBindings?: Record<string, { alias: string }>
  /** 环境名映射(父级已拉过环境列表时透传,避免重复请求) */
  envNames?: Record<number, string>
  /** authz M2a S8:凭证来源('project' = 项目凭证池;缺省个人) */
  credentialSource?: 'personal' | 'project'
  /** 执行配置分层②:显式选定(缺省 = 默认链);与执行同链 */
  execConfigId?: number
  /** Q04:明确「跟随项目默认」,方案固定了也不用;与 execConfigId 互斥 */
  execConfigMode?: 'project_default' | null
  /** 新版交互契约标记(改造计划 S05;§3.199 接上宿主):宿主经 execChoiceToRequest
   *  得到、原样透传;没有 = 不带键(旧规则) */
  execConfigContract?: 'v2' | null
  /** 方案版本校验(2026-12-16 第五份评审):父级手里的方案是第几版;带了
   *  就与库里的当前版本比,不一致 409 scheme_revision_conflict —— 预览的
   *  不再是「调用方以为的那个方案」。缺省 = 不校验。2026-12-17 第六份评审:
   *  版本 = 实体 + 修订,expectedSchemeUid 与它成对(只带一样后端 422) */
  expectedRevision?: number
  expectedSchemeUid?: string
  /** 请求级的临时调整(第三步第三片,Q05):运行弹窗里的那一份 —— 预览按它
   *  解析,与预检、发起同一份 */
  participantOverrides?: ParticipantOverride[]
}>()

const emit = defineEmits<{
  close: []
  /** 预览被判方案版本不一致(409 scheme_revision_conflict):宿主可据此
   *  重取方案、给出「刷新」入口(执行器);预览面自己只显示后端的话 */
  schemeConflict: []
}>()

const pickable = computed(() => !props.scenarioId)
const pickedId = ref('')
const loading = ref(false)
const error = ref('')
const cfg = ref<EffectiveConfigPreview | null>(null)

const carryRows = computed(() => {
  if (!cfg.value) return []
  const out: Array<{ service: string; path: string; value: unknown; source: string }> = []
  for (const [svc, paths] of Object.entries(cfg.value.carry)) {
    for (const [path, v] of Object.entries(paths)) {
      out.push({ service: svc, path, value: v.value, source: v.source })
    }
  }
  return out
})

const hasContent = computed(() => {
  const c = cfg.value
  return !!c && (
    Object.keys(c.services).length > 0
    || Object.keys(c.auths).length > 0
    || carryRows.value.length > 0
    || Object.keys(c.carryDefaults).length > 0
    || (c.participants?.length ?? 0) > 0)
})

/** 所选取的执行配置里没有映射的「参与者 × 服务」(identity 为 null) */
const participantGaps = computed(() =>
  (cfg.value?.participants ?? []).filter((p) => !p.identity))

/** 缺口里因孤立差异造成的(第四步第一片,行上带 reason):这一格不是没绑 ——
 *  执行配置条目引用的参与者组合里已经没有这个参与者,配置里对它的覆盖还在。
 *  缺口全是这种时不再说「请到执行配置里指定身份条目」(引用条目在那页只读),
 *  改说怎么办;混着时接在后面 */
const orphanNote = computed(() => {
  const orphans = participantGaps.value.filter(isOrphanGap)
  return orphans.length
    ? orphanGapNote(orphans.map(participantGapName).join('、')) : ''
})
const gapsAllOrphans = computed(() => participantGaps.value.length > 0 && !!orphanNote.value
  && participantGaps.value.every(isOrphanGap))

function envName(id: number | null): string {
  if (id == null) return '—'
  return props.envNames?.[id] ?? `环境 #${id}`
}

function envSourceLabel(source: string | null): string {
  if (!source) return ''
  return PREVIEW_SOURCE_LABELS[source] ?? source
}

function fmt(v: unknown): string {
  if (v == null) return 'null'
  if (typeof v === 'string') return v
  return JSON.stringify(v)
}

async function run(): Promise<void> {
  const sid = props.scenarioId ?? pickedId.value
  if (!sid) return
  // 序号:晚到的旧结论不盖新的(第三十一轮评审整改)—— 选场景形态换了一
  // 个、或用户又点了「重新解析」,慢的那次回来只剩错误面可落
  const my = ++runSeq
  loading.value = true
  error.value = ''
  try {
    const res = await previewEffectiveConfig({
      scenarioId: sid,
      schemeId: props.schemeId,
      serviceBindings: props.serviceBindings,
      credentialSource: props.credentialSource,
      execConfigId: props.execConfigId,
      ...(props.execConfigMode ? { execConfigMode: props.execConfigMode } : {}),
      ...(props.execConfigContract ? { execConfigContract: props.execConfigContract } : {}),
      ...(props.expectedRevision != null && props.expectedSchemeUid
        ? { expectedRevision: props.expectedRevision, expectedSchemeUid: props.expectedSchemeUid } : {}),
      ...(props.participantOverrides?.length
        ? { participantOverrides: props.participantOverrides.map((o) => ({ ...o })) } : {}),
    })
    if (my !== runSeq) return
    cfg.value = res
  } catch (e) {
    if (my !== runSeq) return
    cfg.value = null
    error.value = String((e as Error)?.message ?? e)
    if (e instanceof ApiError && e.code === 'scheme_revision_conflict') emit('schemeConflict')
  } finally {
    if (my === runSeq) loading.value = false
  }
}

let runSeq = 0

// immediate:内嵌形态挂载时就带着 open=true(方案工作台的「生效预览」分区,
// 靠 :key 重挂来换方案)—— 不 immediate 的话这一次永远不解析。选场景形态
// 没有 scenarioId,照旧等用户选。
watch(() => props.open, (o) => {
  if (o) {
    // 固定场景 → 直接解析;选场景形态 → 等用户选
    if (props.scenarioId) void run()
  } else {
    cfg.value = null
    error.value = ''
  }
}, { immediate: true })
watch(() => props.scenarioId, (sid) => {
  if (props.open && sid) void run()
})
</script>

<style scoped>
.overlay { position: fixed; inset: 0; background: rgb(15 23 42 / 45%); display: flex; align-items: center; justify-content: center; z-index: 60; }
/* 内嵌模式:不遮屏、不限高、无浮层阴影(页签内平铺) */
.inline-host { display: block; }
.dialog { background: var(--color-bg, #fff); border-radius: 0.625rem; width: min(35rem, calc(100vw - 2rem)); max-height: min(80vh, 45rem); display: flex; flex-direction: column; box-shadow: 0 20px 50px rgb(15 23 42 / 25%); }
.dialog.inline { width: 100%; max-height: none; border: 1px solid var(--sl-line); box-shadow: none; }
.dialog.wide { width: min(45rem, calc(100vw - 2rem)); }
.d-head { display: flex; align-items: center; justify-content: space-between; padding: 0.8rem 1.1rem; border-bottom: 1px solid var(--color-border-tertiary); }
.d-head h3 { margin: 0; font-size: 1rem; }
.x { border: none; background: none; cursor: pointer; color: var(--color-text-secondary); font-size: 1rem; }
.body { padding: 0.9rem 1.1rem; overflow-y: auto; display: flex; flex-direction: column; gap: 0.9rem; }
.d-foot { display: flex; justify-content: flex-end; gap: 0.5rem; padding: 0.7rem 1.1rem; border-top: 1px solid var(--color-border-tertiary); }
.field label { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.85rem; color: var(--color-text-strong); }
select { padding: 0.375rem 0.5rem; border-radius: 0.5rem; border: 1px solid rgb(var(--proof-rgb-muted) / 30%); background: transparent; }
.ctx { font-size: 0.85rem; }
section h4 { margin: 0 0 0.4rem; font-size: 0.85rem; color: var(--proof-text); }
.tbl { width: 100%; border-collapse: collapse; font-size: 0.8rem; }
.tbl th, .tbl td { text-align: left; padding: 0.35rem 0.5rem; border-bottom: 1px solid var(--proof-border); }
.tbl th { color: var(--color-text-secondary); font-weight: 500; }
.mono { font-family: ui-monospace, monospace; font-size: 0.78rem; }
.muted { color: var(--color-text-tertiary); font-size: 0.82rem; }
.src { display: inline-block; margin-left: 0.375rem; font-size: 0.7rem; padding: 0.0625rem 0.5rem; border-radius: 62.4375rem; background: var(--soft-neutral-bg); color: var(--color-text-strong); border: 1px solid var(--color-border-tertiary); }
.warn { background: rgb(var(--proof-rgb-warning) / 10%); border: 1px solid rgb(var(--proof-rgb-warning) / 40%); color: var(--proof-warning); border-radius: 0.5rem; padding: 0.5rem 0.7rem; font-size: 0.82rem; margin: 0; }
/* 参与者:缺口行整行黄底,「未匹配」醒目 */
.part-row.gap td { background: rgb(var(--proof-rgb-warning) / 6%); }
.part-row.over td { background: var(--proof-subtle); }
.src.is-override { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.gap-mark { color: var(--proof-warning); font-weight: 600; }
.err { color: var(--sl-bad); font-size: 0.82rem; }
.btn { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; padding: 0.35rem 0.9rem; background: var(--c-surface); cursor: pointer; font-size: 0.85rem; }
.btn.primary { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.btn:disabled { opacity: 0.6; cursor: not-allowed; }
</style>
