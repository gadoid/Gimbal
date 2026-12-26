<!--
  RunDialog.vue — 运行对话框弹层壳(执行设计 §1.5:剥壳后的壳)。

  内容本体在 RunConfigPanel.vue(方案 chip 两路径 + 绑定行 + 基础设置 +
  另存 + footer);本文件只负责 Teleport 弹层(overlay / 标题 / 关闭钮)。
  执行器页右栏不经过这里 —— 它直接内嵌 RunConfigPanel(footer=false,
  宽度自适应容器)。装配逻辑在 useRunAssembly;纯函数在 utils/run-bindings。
-->
<template>
  <Teleport v-if="visible" to="body">
    <div class="run-overlay" @click.self="$emit('close')">
      <div class="run-dialog" role="dialog" aria-modal="true">
        <header class="run-header">
          <div>
            <h2>运行编排</h2>
            <p class="muted">从 <code>{{ scenario?.meta?.name || scenario?.meta?.scenarioId || '—' }}</code> 触发执行</p>
          </div>
          <button class="icon-btn" @click="$emit('close')">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>
          </button>
        </header>

        <div class="run-body">
          <RunConfigPanel
            v-bind="panelProps"
            @cancel="$emit('close')"
            @confirm="(sel, opts) => $emit('confirm', sel, opts)"
            @save-as-scheme="(body) => $emit('saveAsScheme', body)"
            @refresh-schemes="$emit('refreshSchemes')"
          />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import RunConfigPanel from './RunConfigPanel.vue'
import type { DataSetSelection, ServiceBinding, SchemeV2 } from '@/api/scenario-composer'
import type { Scenario, DataSetSummary } from '@/types/scenario-composer'
import type { AssertionEntry, LegacyAssertionEntry } from '@/types/assertion-registry'
import type { ScenarioParticipant } from '@/types/plate'
import type { ParticipantOverride } from '@/api/runs'
import type { ExecChoice } from '@/utils/run-precheck'

const props = withDefaults(defineProps<{
  /** 弹层显隐(父级亦可直接 v-if;默认 true 兼容外部 v-if 用法) */
  visible?: boolean
  scenario?: Scenario | null
  /** 数据集清单:自建方案失效判定/概要行数与数据集名展示用 */
  dataSets?: DataSetSummary[]
  running?: boolean
  lastRunId?: string | null
  conflicts?: import('@/utils/run-conflicts').ConflictRow[]
  lastRunError?: string | null
  /** 运行方案(阶段② CRUD wire;default 置顶由宿主保证) */
  schemes: SchemeV2[]
  /** 深链预选(工作台「▶ 运行此方案」);null/不在列表 = 默认方案 */
  initialSchemeId?: string | null
  stagedScheme?: Pick<import('@/utils/run-once').RunOnce, 'schemeId' | 'schemeUid' | 'revision'> | null
  /** 绑定行 = 声明 ∪ 引用并集(D3);declaredUrl null = 未声明引用行 */
  serviceRows: { service: string; declaredUrl: string | null }[]
  /** 平台编排展示名(orchestration.steps[i].name,与 steps 同序) */
  stepOrchestrationNames?: string[]
  /** 断言注册表条目(spec v3 §2/§4):自建方案注入条目失效判定面 */
  assertionEntries?: Array<AssertionEntry | LegacyAssertionEntry>
  /** authz M2a S8:场景所属普通项目(面板据此显示凭证来源切换) */
  projectId?: number | null
  /** 死条目(悬空)id — 宿主预计算(useInjectableSurface 分组),失效判定沿用 */
  deadEntryIds?: string[]
  /** 第三步第二片:面板里带执行配置选择器(方案固定 / 跟随项目默认 / 显式
   *  选项目配置或我的配置;选择进发起、预检、预览三处) */
  execPicker?: boolean
  /** 第三步第二片:确认前先预检 —— 结论条三态,运行键只在「通过」时可用 */
  precheck?: boolean
  /** 深链预选凭证来源(方案卡快捷运行转弹窗时随 runCred=project 带来):
   *  'project' = 面板起初选「项目凭证」;null = 缺省(个人凭证) */
  initialCredentialSource?: 'personal' | 'project' | null
  /** 最近一次发起被拒的错误码(宿主给):方案对不上时面板重算预检 */
  lastRunErrorCode?: string | null
  /** 第三步第三片:场景声明的参与者(config.participants)—— 传了才出
   *  面板的「参与者」一节(明细表 + 就地补齐 / 临时调整,仅本次使用) */
  participantDecls?: ScenarioParticipant[]
  /** 第三步第三片 · 画布:从编排页顶部继承的调试条件 —— 执行配置选择器与
   *  调试期的临时调整当「仅这次提交」的初值(复制一份,之后与画布各管各的;
   *  null = 不继承)。同一份配置、同一个方案,调整落到的还是原来那一格 */
  initialExecChoice?: ExecChoice | null
  initialParticipantOverrides?: ParticipantOverride[] | null
}>(), {
  visible: true,
  initialExecChoice: null,
  initialParticipantOverrides: null,
  scenario: null,
  dataSets: () => [] as DataSetSummary[],
  running: false,
  lastRunId: null,
  lastRunError: null,
  initialSchemeId: null,
  stepOrchestrationNames: () => [] as string[],
  assertionEntries: () => [] as AssertionEntry[],
  deadEntryIds: () => [] as string[],
  execPicker: false,
  precheck: false,
  initialCredentialSource: null,
  lastRunErrorCode: null,
  participantDecls: () => [] as ScenarioParticipant[],
})

const emit = defineEmits<{
  close: []
  confirm: [
    dataSetSelection: DataSetSelection[],
    opts: {
      /** 溯源:本次执行按哪个方案发起(两态都带) */
      schemeId: string
      schemeName: string
      /** 0-based 含端点;null = 运行全部步骤(缺省同义) */
      stepTo?: number | null
      nRuns?: number
      parallel?: number
      serviceBindings?: Record<string, ServiceBinding>
      injectionEntryIds?: string[]
      /** authz M2a S8:'project' = 用场景所属项目的项目凭证 */
      credentialSource?: 'personal' | 'project'
      /** Q04:显式选定的执行配置 / 明确「跟随项目默认」(互斥;都不给 = 方案
       *  固定 > 项目默认) */
      execConfigId?: number
      execConfigMode?: 'project_default'
      expectedRevision?: number
      expectedSchemeUid?: string
      expectedResourceVersion?: string
      /** 请求级的临时调整(第三步第三片,Q05):[{key, service, identity}],
       *  与预检、生效预览同一份;随发起或取消清除 */
      participantOverrides?: ParticipantOverride[]
    },
  ]
  /** 另存为方案(仅默认方案态):当前绑定与参数存为自建方案 */
  saveAsScheme: [body: Omit<SchemeV2, 'schemeId' | 'isDefault'>]
  /** 预检判方案表旧了(版本不一致 / 方案已删):宿主重取方案表回填 schemes */
  refreshSchemes: []
}>()

/** 面板 props = 壳 props 去掉 visible(visible 是弹层概念,面板没有) */
const panelProps = computed(() => {
  const { visible: _visible, ...rest } = props
  return rest
})
void emit
</script>

<style scoped>
.run-overlay {
  position: fixed; inset: 0;
  background: rgba(15, 18, 25, 0.5);
  backdrop-filter: blur(0.5rem);
  display: flex; align-items: center; justify-content: center;
  z-index: 100;
  animation: fadeIn 0.2s;
}
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }

.run-dialog {
  width: 45rem; max-width: 92vw; max-height: 88vh;
  background: var(--c-surface); border-radius: 1rem;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.25);
  display: flex; flex-direction: column;
  animation: slideUp 0.25s ease-out;
}
@keyframes slideUp { from { transform: translateY(1rem); opacity: 0; } to { transform: translateY(0); opacity: 1; } }

.run-header {
  display: flex; align-items: flex-start; justify-content: space-between;
  padding: 1.5rem 1.75rem 1.25rem;
  border-bottom: 1px solid var(--proof-border);
}
.run-header h2 { margin: 0 0 0.25rem; font-size: 1.25rem; }
.run-header .muted { font-size: 0.8125rem; color: var(--proof-muted); }
.run-header .muted code { font-family: var(--font-mono); background: var(--soft-neutral-bg); padding: 0.0625rem 0.25rem; border-radius: 0.1875rem; }

.icon-btn {
  width: 2rem; height: 2rem;
  display: flex; align-items: center; justify-content: center;
  background: transparent; border: none; border-radius: 0.375rem;
  color: var(--proof-muted); cursor: pointer; transition: all 0.15s;
}
.icon-btn:hover { background: var(--proof-subtle); color: var(--proof-text); }

.run-body { padding: 1.25rem 1.75rem; flex: 1; overflow-y: auto; display: flex; flex-direction: column; }
</style>
