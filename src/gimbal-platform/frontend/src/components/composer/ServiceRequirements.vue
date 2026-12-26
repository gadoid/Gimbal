<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ServiceInstanceOverview } from '@/api/services'
import type { PreviewParticipant } from '@/api/runs'
import type { ScenarioParticipant } from '@/types/plate'
import type { ComposerDebug } from '@/composables/useComposerDebug'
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
const groups = computed(() => {
  const owners = new Map<string, string>()
  const systems = new Map<string, string>()
  for (const s of props.overview?.services ?? []) {
    systems.set(s.name, s.system)
    for (const inst of s.instances) for (const a of inst.identities) owners.set(a.aliasName, s.name)
  }
  const declarations = new Map<string, { service: string; name: string }>()
  for (const p of props.participants) for (const [service, label] of Object.entries(p.services)) {
    declarations.set(label, { service, name: p.display || p.key })
  }
  interface Requirement {
    service: string; actor: string; source: string; uses: Set<string>
    match: string; target?: PreviewParticipant; declared: boolean
  }
  const rows = new Map<string, Requirement>()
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
    if (!rows.has(id)) rows.set(id, {
      service, target, uses: new Set(), actor: decl?.name || key || '未指定执行人',
      source: decl ? '参与者' : key ? '已有显式引用' : '步骤推导', declared: !!decl,
      match: !preview.value ? '—' : decl
        ? target?.identity ? [target.identity, target.account?.username || '取不到账户',
          target.source === 'request_override' ? '调试调整' : '执行配置'].join(' · ') : '未匹配'
        : auth?.username || (preview.value.missingAuths?.includes(ref) ? '取不到账户'
          : preview.value.services?.[svc]?.url || '—'),
    })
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
</script>

<template>
  <section class="req" data-testid="cfg-requirements">
    <header>
      <button v-for="(title, i) in ['按系统', '按参与者']" :key="title" type="button"
              :aria-pressed="byActor === !!i" @click="byActor = !!i">{{ title }}</button>
      <span v-if="debug?.stale.value">保存后更新实际匹配</span>
      <span v-else-if="debug?.loading.value">正在匹配…</span>
      <button v-else-if="debug?.previewError.value" type="button" @click="debug.refresh()">匹配失败，重试</button>
    </header>
    <p v-if="!groups.length">在步骤中选择接口和执行人后，这里会列出引用与匹配结果。</p>
    <div v-for="[group, rows] in groups" :key="group" class="group">
      <b>{{ group }}</b>
      <div v-for="(r, i) in rows" :key="i" class="line">
        <span>{{ r.service || '服务待确认' }} · {{ r.actor }}<small>{{ r.source }}</small></span>
        <span>{{ [...r.uses].join('、') }}</span>
        <span>{{ r.match }}</span>
        <button v-if="r.target" type="button" @click="$emit('adjust', r.target)">
          {{ r.target.account ? '临时调整' : '补齐' }}
        </button>
        <!-- 参与者那一行按声明认,不靠预览结论:有未保存的改动时结论收起,
             这一行仍是参与者行 —— 给禁用的「保存后更新」,不是「选择实例」
             (那是给没写执行人的步骤挑实例用的) -->
        <button v-else-if="r.declared" type="button" disabled title="保存场景后更新匹配结果">保存后更新</button>
        <button v-else type="button" @click="$emit('pick')">选择实例</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.req { margin-bottom: 1rem; font-size: .8125rem; }
header, .line { display: flex; align-items: center; gap: .5rem; flex-wrap: wrap; }
button { color: var(--sl-ink); border-radius: .375rem; padding: .25rem .5rem; }
button:hover { background: var(--soft-neutral-bg); }
button[aria-pressed=true] { background: var(--sl-ink); color: var(--c-surface); }
.line button { color: var(--sl-accent); text-decoration: underline; }
.group { margin-top: .75rem; }
.line { padding: .5rem 0; border-bottom: 1px solid var(--color-border-tertiary); }
.line span { flex: 1 1 9rem; overflow-wrap: anywhere; }
small { display: block; opacity: .75; }
</style>
