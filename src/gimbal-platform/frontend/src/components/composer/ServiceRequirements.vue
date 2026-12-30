<!-- ServiceRequirements.vue — 编排页「配置」步「执行资源」里的需求表(改造计划 S08
     起与参与者卡、步骤里的账户行共用同一份结论;第三步第三片 · 画布起在这里)。

     按需求一行:服务 · 角色(执行人)+ 来源 | 引用的步骤 | 实际身份 | 账户 | 环境 | 来源 |
     补齐操作。两套结论,同一张表:
     · 有结论(场景已保存、没有未保存的改动):身份 / 账户 / 环境来自顶部的生效预览
       (useComposerDebug),与预检、取数、发起同一份解析;缺口给「补齐」,已匹配给「临时调整」;
     · 没有结论(草稿未保存 / 有未保存的改动):**本地缺项** —— 参与者那一格在当前配置里
       有没有映射(utils/config-candidates),只说「配置里指向哪个条目」,不说账户与登录,
       一律写「保存后复核」;只有缺的那几格标缺项,顶部汇总点名(新增 WMS 只提示所缺位置)。
     参与者那一行按声明认,不靠预览结论:有未保存的改动时仍是参与者行 —— 给禁用的
     「保存后更新」,不是「选择实例」(那是给没写执行人的步骤挑实例用的)。 -->
<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ServiceInstanceOverview } from '@/api/services'
import type { PreviewParticipant } from '@/api/runs'
import type { ScenarioParticipant } from '@/types/plate'
import type { ComposerDebug, LocalMapping } from '@/composables/useComposerDebug'
import { authRefsOf } from '@/utils/auth-refs'

const props = defineProps<{
  services: string[]
  auth: string[][]
  hooks: unknown[]
  overview: ServiceInstanceOverview | null
  participants: ScenarioParticipant[]
  debug?: ComposerDebug
}>()
defineEmits<{ adjust: [PreviewParticipant]; pick: [] }>()
const byActor = ref(false)
const preview = computed(() => props.debug?.stale.value ? null : props.debug?.preview.value)
/** 场景还没保存(没有稳定 scenarioId,后端无从解析) */
const unsaved = computed(() => props.debug?.ready.value === false)
/** 没有结论 = 走本地缺项(未保存 / 有未保存的改动 / 结论在途或读失败) */
const draft = computed(() => preview.value == null)

/** 本地结论的文字(改造计划 S08;收敛稿 §2.2 第 5 条):只说配置里的映射,不说账户与登录 */
function localOf(key: string, service: string): { text: string; gap: boolean } {
  const m: LocalMapping = props.debug?.localMappingOf(key, service) ?? { kind: 'no-config' }
  if (m.kind === 'mapped') {
    return { text: `配置「${m.configName}」里指向 ${m.identity} · 保存后复核`, gap: false }
  }
  if (m.kind === 'unknown') {
    return { text: `配置「${m.configName}」引用的参与者组合读不到 · 保存后复核`, gap: true }
  }
  if (m.kind === 'no-config') return { text: '没有当前配置,这一格没有映射来源 · 保存后复核', gap: true }
  return { text: `当前配置里没有这一格 · 配置「${m.configName}」· 保存后复核`, gap: true }
}

interface Requirement {
  service: string; actor: string; source: string; uses: Set<string>
  key: string; match: string
  target?: PreviewParticipant; declared: boolean
  /** 本地缺项(没有结论时才有值) */
  local?: { text: string; gap: boolean }
  identity?: string; account?: string; env?: string; origin?: string
}

const groups = computed(() => {
  const owners = new Map<string, string>()
  const systems = new Map<string, string>()
  for (const s of props.overview?.services ?? []) {
    systems.set(s.name, s.system)
    for (const inst of s.instances) for (const a of inst.identities) owners.set(a.aliasName, s.name)
  }
  const declarations = new Map<string, { service: string; name: string; key: string }>()
  for (const p of props.participants) for (const [service, label] of Object.entries(p.services)) {
    declarations.set(label, { service, name: p.display || p.key, key: p.key })
  }
  const rows = new Map<string, Requirement>()
  const envName = (id: number | null | undefined) => {
    if (id == null) return ''
    return props.debug?.envNames.value[id] ?? `环境 #${id}`
  }
  function add(key: string, svc: string, use: string) {
    const decl = declarations.get(key)
    const service = decl?.service || owners.get(key) || owners.get(svc) || svc
    const target = preview.value?.participants?.find(p => p.label === key)
    // 这一行取身份用的条目名:写了执行人按它;没写的步骤按服务键解析,取的是
    // 服务的默认条目(services[svc].alias)—— 此前拿服务名去 auths 里找,找不到
    // 就只剩地址
    const ref = key || preview.value?.services?.[svc]?.alias || svc
    const auth = preview.value?.auths?.[ref]
    const id = JSON.stringify([service, key])
    if (!rows.has(id)) {
      const actor = decl?.name || key || '未指定执行人'
      const source = decl ? '参与者' : key ? '已有显式引用' : '步骤推导'
      const row: Requirement = {
        service, actor, source, uses: new Set(), key, declared: !!decl, match: '—', target,
        identity: decl ? target?.identity ?? undefined : key || undefined,
        account: target?.account?.username ?? auth?.username,
        origin: decl
          ? (target ? (target.source === 'request_override' ? '调试调整' : '执行配置') : undefined)
          : (key ? '直接身份' : '服务默认条目'),
      }
      if (draft.value) {
        // 本地缺项:只有声明了的参与者那一格说得出「配置里有没有映射」
        row.local = decl ? localOf(decl.key, decl.service)
          : { text: decl === undefined && key ? '直接身份,不经过执行配置 · 保存后复核' : '按服务默认条目解析 · 保存后复核', gap: false }
      } else if (decl) {
        row.match = target?.identity
          ? [target.identity, target.account?.username || '取不到账户',
             target.source === 'request_override' ? '调试调整' : '执行配置'].join(' · ')
          : '未匹配'
      } else {
        row.match = auth?.username || (preview.value!.missingAuths?.includes(ref) ? '取不到账户'
          : preview.value!.services?.[svc]?.url || '—')
      }
      row.env = preview.value?.env?.environmentId != null
        ? envName(preview.value.env.environmentId) : undefined
      rows.set(id, row)
    }
    rows.get(id)!.uses.add(use)
  }
  props.services.forEach((svc, i) => {
    const refs = new Set(props.auth[i])
    if (owners.has(svc)) refs.add(svc)
    if (svc && !refs.size) add('', svc, '第 ' + (i + 1) + ' 步')
    for (const ref of refs) add(ref, svc, '第 ' + (i + 1) + ' 步')
  })
  props.hooks.forEach((h, i) => authRefsOf(h).forEach(k => add(k, '', i ? '后置' : '前置')))
  const result = new Map<string, Requirement[]>()
  for (const row of rows.values()) {
    const group = byActor.value ? row.actor : systems.get(row.service) || '系统待确认'
    if (!result.has(group)) result.set(group, [])
    result.get(group)!.push(row)
  }
  return [...result]
})

/** 本地缺项汇总(只点名缺的那几格):「N 处待补:仓管员 × wms.out(第 5 步)、…」 */
const gapSummary = computed(() => {
  const gaps = groups.value.flatMap(([, rows]) => rows.filter((r) => r.local?.gap))
  if (!gaps.length) return ''
  const names = gaps.map((r) => {
    const uses = [...r.uses]
    const steps = uses.filter((u) => u.startsWith('第 ')).map((u) => u.replace('步', '').replace('第 ', '')).sort((a, b) => Number(a) - Number(b))
    const where = steps.length ? `第 ${steps.join('、')} 步` : uses.join('、')
    return `${r.actor} × ${r.service || '服务待确认'}(${where})`
  })
  return `${gaps.length} 处待补:${names.join('、')}`
})
</script>

<template>
  <section class="req" data-testid="cfg-requirements">
    <header>
      <button v-for="(title, i) in ['按系统', '按参与者']" :key="title" type="button"
              :aria-pressed="byActor === !!i" @click="byActor = !!i">{{ title }}</button>
      <span v-if="unsaved" data-testid="req-draft-note">草稿未保存:先看本地缺项;身份、环境与地址保存后复核</span>
      <span v-else-if="debug?.stale.value" data-testid="req-stale-note">有未保存的改动:先看本地缺项,保存后更新实际匹配</span>
      <span v-else-if="debug?.loading.value">正在匹配…</span>
      <button v-else-if="debug?.previewError.value" type="button" @click="debug.refresh()">匹配失败，重试</button>
    </header>
    <p v-if="gapSummary" class="req-gaps" data-testid="req-gaps">{{ gapSummary }}</p>
    <p v-if="!groups.length">在步骤中选择接口和执行人后，这里会列出引用与匹配结果。</p>
    <div class="req-cols" v-if="groups.length && !draft"><span>需求</span><span>引用步骤</span><span>实际身份</span><span>账户</span><span>环境</span><span>来源</span><span></span></div>
    <div v-for="[group, rows] in groups" :key="group" class="group">
      <b>{{ group }}</b>
      <div v-for="(r, i) in rows" :key="i" class="line" :class="{ 'is-gap': r.local?.gap }"
           :data-testid="r.local?.gap ? 'req-row-gap' : undefined">
        <span class="req-need">{{ r.service || '服务待确认' }} · {{ r.actor }}<small>{{ r.source }}</small></span>
        <span class="req-uses">{{ [...r.uses].join('、') }}</span>
        <template v-if="draft">
          <span class="req-match" :class="r.local?.gap ? 'gap' : 'muted'">{{ r.local?.text }}</span>
        </template>
        <template v-else>
          <span class="req-identity">{{ r.identity ?? r.match }}</span>
          <span class="req-account">{{ r.account ?? '' }}</span>
          <span class="req-env">{{ r.env ?? '' }}</span>
          <span class="req-origin">{{ r.origin ?? '' }}</span>
        </template>
        <span class="req-act">
          <button v-if="r.target" type="button" @click="$emit('adjust', r.target)">
            {{ r.target.account ? '临时调整' : '补齐' }}
          </button>
          <!-- 参与者那一行按声明认,不靠预览结论:有未保存的改动时结论收起,
               这一行仍是参与者行 —— 给禁用的「保存后更新」,不是「选择实例」
               (那是给没写执行人的步骤挑实例用的) -->
          <button v-else-if="r.declared" type="button" disabled title="保存场景后更新匹配结果">保存后更新</button>
          <button v-else type="button" @click="$emit('pick')">选择实例</button>
        </span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.req { margin-bottom: 1rem; font-size: .8125rem; }
header, .line, .req-cols { display: flex; align-items: center; gap: .5rem; flex-wrap: wrap; }
.req-cols { color: var(--color-text-secondary); font-size: .75rem; padding: .25rem 0; border-bottom: 1px solid var(--color-border-tertiary); }
button { color: var(--sl-ink); border-radius: .375rem; padding: .25rem .5rem; }
button:hover { background: var(--soft-neutral-bg); }
button[aria-pressed=true] { background: var(--sl-ink); color: var(--c-surface); }
button:disabled { opacity: .6; cursor: not-allowed; }
.req-gaps { color: var(--sl-warn, #b45309); margin: .5rem 0 0; }
.group { margin-top: .75rem; }
.line { padding: .5rem 0; border-bottom: 1px solid var(--color-border-tertiary); }
.line.is-gap .req-match { font-weight: 600; }
.line button { color: var(--sl-accent); text-decoration: underline; }
.line button:disabled { color: var(--color-text-secondary); text-decoration: none; }
.line span { flex: 1 1 9rem; overflow-wrap: anywhere; }
.req-need { flex: 2 1 14rem; }
.req-uses, .req-account, .req-env, .req-origin { flex: 0 1 auto; }
.req-match.gap, .req-match.is-gap { color: var(--sl-warn, #b45309); }
.req-match.muted, .req-origin, .req-env { color: var(--color-text-secondary); }
small { display: block; opacity: .75; }
</style>
