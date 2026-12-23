<script setup lang="ts">
/** 方案工作台 · 存量方案绑定区(P10 起自成一段,归「执行选项」;原
 *  SchemeRunConfigSection 的 ①「用户与服务」,运行参数那一段拆去
 *  SchemeRunParamsSection;台账 §3.155)。
 *
 *  方案遗留链位的服务键 → 别名。纯展示组件:数据进 props、变更出事件;
 *  serviceRows 派生与持久化归壳。绑定口径 = utils/run-bindings 的
 *  explicitBindingOf / degradedAlias / aliasCandidates(单源,M2a S6 后
 *  绑定语义 = 「服务键 → 别名」;地址按身份环境标签取部署表)。
 *  绑了账户组合的方案:组合条目垫在这些显式绑定之下,遮蔽关系在组合卡
 *  里点出来(utils/scheme-workbench.comboShadowedServices)。 */
import { computed, onMounted, ref } from 'vue'
import type { ServiceBinding } from '@/api/scenario-composer'
import { listAllAliases, type ServiceAliasRow } from '@/api/service-aliases'
import {
  aliasCandidates, degradedAlias, explicitBindingOf,
} from '@/utils/run-bindings'

const props = withDefaults(defineProps<{
  serviceBindings: Record<string, ServiceBinding>
  /** 声明 ∪ 引用并集行(spec D3,RunDialog ServiceRow 同款);壳从 draft 派生 */
  serviceRows: { service: string; declaredUrl: string | null }[]
  /** 空方案指引卡上「去执行配置 ↗」的去处(宿主按场景在不在项目里、项目开没开
   *  执行配置模块定,与参与者区的「去维护执行配置」同一个;不给 = 个人配置页) */
  execConfigUrl?: string
}>(), { execConfigUrl: '/profile/exec-configs' })

const emit = defineEmits<{
  'update:serviceBindings': [v: Record<string, ServiceBinding>]
}>()

/** authz M2a S6:别名注册表自取(候选/降级判定面);不可达 → 候选空,
 *  降级不误报(注册表读全员)。 */
const aliasRows = ref<ServiceAliasRow[]>([])
const aliasNames = computed(() => aliasRows.value.map((a) => a.aliasName))
/** 分层⑤:方案是否还带着存量绑定(在场 → 照常编辑;空 → 指到执行配置) */
const hasBindings = computed(() => Object.keys(props.serviceBindings).length > 0)
onMounted(() => {
  // 同步抛兜底:http 层在无适配器/被 mock 环境可能同步炸(拿不到 Promise,
  // .catch 挂不上)— 包 try 后注册表不可达只是候选为空,不阻塞编辑。
  try {
    listAllAliases()
      .then((rows) => { aliasRows.value = rows })
      .catch(() => { /* 注册表不可达 → 候选空,不阻塞编辑 */ })
  } catch { /* 同上:同步抛同样静默 */ }
})

function candidatesOf(svc: string): ServiceAliasRow[] {
  return aliasCandidates(svc, aliasRows.value)
}

/** 行内变更 → 重装配整个绑定对象(受控口径:只显式条目落键,清空即移除;
 *  显式判定 = utils/run-bindings.explicitBindingOf 单源)。 */
function setRowBinding(svc: string, patch: ServiceBinding) {
  const next: Record<string, ServiceBinding> = { ...props.serviceBindings }
  const eb = explicitBindingOf({ ...props.serviceBindings[svc], ...patch })
  if (eb) next[svc] = eb
  else delete next[svc]
  emit('update:serviceBindings', next)
}

/** 降级(spec §9,口径 = utils/run-bindings.degradedAlias):存量 alias
 * 非空且已不在注册表(别名被删)→ 行标红警示;select 为该 alias 渲染
 *  disabled option,保住值可见可存,用户重选即恢复。 */
function degraded(svc: string): boolean {
  return degradedAlias(props.serviceBindings[svc]?.alias, aliasNames.value)
}
</script>

<template>
  <section class="wb-section" data-testid="scheme-legacy-bindings-section">
    <header class="zone-head">
      <!-- 标题沿用「用户与服务」:预检结论行把人指到这个名字上(views/runner/precheckLines) -->
      <span class="zone-name">用户与服务</span>
      <span class="zone-spacer"></span>
      <span class="zone-hint">方案遗留的绑定;地址由执行环境的部署地址给出,身份选择由「执行配置」承载</span>
    </header>
    <!-- 分层⑤:空方案(新建)指到执行配置 —— 方案字段保留兼容,存量
         绑定照常编辑(方案遗留链位),清空后回到指引态 -->
    <div v-if="!hasBindings" class="exec-pointer" data-testid="binding-pointer">
      <p class="hint">
        绑定已改由「执行配置」承载:在那里按系统维护 身份面 → 条目 与
        carry 业务参数,执行时选定配置即注入。方案只管内容侧(数据/步段/强度)。
      </p>
      <a class="pointer-link" :href="execConfigUrl" data-testid="binding-pointer-link">去执行配置 ↗</a>
    </div>
    <template v-else>
      <p class="hint legacy-note">
        存量方案绑定 —— 按方案遗留链位生效;新增绑定请改在「执行配置」维护。
      </p>
      <div v-if="serviceRows.length" class="bind-list">
        <div v-for="r in serviceRows" :key="r.service" class="bind-row"
        :class="{ 'is-degraded': degraded(r.service) }">
          <div class="bind-svc">
            <span class="svc-name">{{ r.service }}</span>
            <span v-if="r.declaredUrl" class="svc-declared" :title="r.declaredUrl">{{ r.declaredUrl }}</span>
            <span v-if="degraded(r.service)" class="svc-degraded" data-testid="binding-degraded-warn">别名已删,请重选</span>
          </div>
          <!-- 原生 select(与数据区/注入区原生控件约定一致,测试直驱) -->
          <select v-if="candidatesOf(r.service).length || degraded(r.service)"
            class="bind-alias" data-testid="binding-alias"
            :value="serviceBindings[r.service]?.alias ?? ''"
            @change="setRowBinding(r.service, { alias: ($event.target as HTMLSelectElement).value })">
            <option value="">— 用服务键本身 —</option>
            <option v-for="c in candidatesOf(r.service)" :key="c.aliasName" :value="c.aliasName">
              {{ c.slot ? `${c.aliasName}(条目 ${c.slot})` : c.aliasName }}
            </option>
            <!-- 已删别名:disabled option 显示原别名 — 值不丢(可见可存),不可再选 -->
            <option v-if="degraded(r.service)" :value="serviceBindings[r.service]!.alias" disabled>
              {{ serviceBindings[r.service]!.alias }}(已删)
            </option>
          </select>
          <span v-else class="svc-noalias">该服务暂无同基别名 — 用服务键本身</span>
        </div>
      </div>
      <p v-else class="hint">场景内暂无声明/引用的服务。</p>
    </template>
  </section>
</template>

<style scoped>
/* 分区卡片:对齐平台卡片体系(CaseDataSetsList .card / 编辑器 .meta) */
.wb-section {
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; padding: 0.75rem 1rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
/* zone-head 体系(CaseDataSetsList 同款):左竖线标题 + 弹性空位 + note */
.zone-head { display: flex; align-items: center; gap: 0.625rem; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--color-text-primary);
  padding-left: 0.625rem; border-left: 3px solid var(--accent);
}
.zone-spacer { flex: 1; }
.zone-hint { font-size: 0.6875rem; color: var(--color-text-secondary); }

/* 绑定行:列表行语言(分隔线 + 行距,atbl td 同款);
   M2a S6 后两列(服务 + 别名选择),URL 列已退役 */
.bind-list { display: flex; flex-direction: column; }
.bind-row {
  display: grid; grid-template-columns: minmax(7.5rem, 1fr) minmax(10rem, 13.75rem);
  gap: 0.5rem; align-items: center; padding: 0.5rem 0;
  border-bottom: 1px solid var(--soft-neutral-bg);
}
.bind-row:last-child { border-bottom: none; }
.bind-svc { min-width: 0; display: flex; flex-direction: column; gap: 0.0625rem; }
.svc-name {
  font-weight: 600; font-size: 0.8125rem; color: var(--color-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.svc-declared {
  font-family: var(--font-mono); font-size: 0.6875rem; color: var(--color-text-secondary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.svc-degraded { font-size: 0.6875rem; color: var(--proof-failed); }
/* 无同基候选 → 静默说明代替下拉(用服务键本身) */
.svc-noalias { font-size: 0.6875rem; color: var(--color-text-secondary); }
/* 降级行(spec §9,M2a S6):别名已删 — 底色微红 + 警示文案(与 RunConfigPanel .is-degraded 同口径) */
.bind-row.is-degraded { background: var(--proof-failed-bg); }
.bind-row.is-degraded .bind-alias { border-color: rgb(var(--proof-rgb-failed) / 0.4); }
.bind-alias {
  border: 1px solid var(--color-border-secondary); border-radius: 0.25rem;
  padding: 0.25rem 0.5rem; font-size: 0.8125rem; min-width: 0;
  background: var(--c-surface); color: var(--color-text-primary);
}
.bind-alias:focus {
  border-color: var(--accent); outline: none;
  box-shadow: 0 0 0 2px rgb(var(--proof-rgb-primary) / 0.15);
}

.hint { color: var(--color-text-secondary); }
/* 分层⑤:改指执行配置的指引卡(空方案)与存量提示 */
.exec-pointer {
  display: flex; flex-direction: column; gap: 0.375rem;
  padding: 0.625rem 0.75rem; border: 1px dashed var(--color-border-tertiary);
  border-radius: 0.5rem; background: var(--proof-subtle);
}
.exec-pointer .hint { margin: 0; }
.pointer-link { color: var(--sl-accent); font-size: 0.75rem; text-decoration: none; width: fit-content; }
.pointer-link:hover { text-decoration: underline; }
.legacy-note { margin: 0; font-size: 0.71875rem; }
@media (max-width: 1280px) { .bind-row { grid-template-columns: 1fr; } }
</style>
