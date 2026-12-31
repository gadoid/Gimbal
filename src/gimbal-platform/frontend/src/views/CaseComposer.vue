<!--
  CaseComposer.vue — V3 用例编排专用页面 (现代化设计版)
  严格按 PRD-case-composer.md §4 实现:
  - 一个页面承载 4 步流程 (Meta / Resource / Config / Canvas)
  - TopNav + 页内 stepper-bar + footer 导航三段式布局 (4 步共享同一 head)
  - ④ Canvas 内嵌选接口的 Catalog Panel (匹配原型图 content.png)
  - Case 层已解散: Scenario 即执行主体,数据集直接挂场景
  - 顶部 action 区: 收藏 / 复制 / 删除 / 运行

  视觉规范:
  - Heroicons-style 24px SVG icons
  - 8px grid spacing, rounded-xl (12px) cards
  - Subtle elevation (1px border + 0/2/8 shadow)
  - 渐变 accent (indigo 500→600)
  - Inter 字体
-->
<template>
  <div ref="rootEl" class="composer-shell" :class="{ 'has-run-open': runDialogOpen }">
    <!-- ═══════ Top action bar (sticky) ═══════ -->
    <header class="topbar">
      <div class="topbar-inner">
        <button class="back-btn" @click="goScenarioList" title="返回场景库">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M19 12H5M12 19l-7-7 7-7"/>
          </svg>
        </button>
        <div class="title-block">
          <!-- C 组去重:收拢模式下统一面包屑由顶栏(Topbar)
               承载,页面级 crumb 与之逐字重复 —— 收拢态隐藏,保留标题。 -->
          <div v-if="chromeMode !== 'collapsed'" class="crumb">
            <span @click="goScenarioList">场景库</span>
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M9 18l6-6-6-6"/></svg>
            <span class="scenario-id">{{ meta.name || definition.scenarioId }}</span>
          </div>
          <h1 class="title" :class="{ expired: meta.expire }">
            {{ meta.name || '未命名编排' }}
            <span v-if="scenario?.starred" class="star-pill">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>
              已收藏
            </span>
            <!-- ① 基本信息的 expire 实时同步:过期场景顶栏置灰标记 -->
            <span v-if="meta.expire" class="expire-pill">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
              已过期
            </span>
          </h1>
        </div>

        <div class="topbar-actions">
          <!-- Status indicator -->
          <!-- 只读态(行级能力位 edit=false / 新建目标不可写):不自动保存、
               不显保存入口;已有场景仍可运行服务端版本 -->
          <span v-if="!editable" class="ro-pill" data-testid="composer-readonly" :title="readonlyTitle">
            {{ readonlyText }}
          </span>
          <div v-else class="save-state" :class="saveState">
            <span class="dot"></span>
            <span class="label">
              <template v-if="saveState === 'saving'">保存中…</template>
              <template v-else-if="saveState === 'dirty'">未保存</template>
              <template v-else-if="lastSavedAt">{{ relTime(lastSavedAt) }} 已保存</template>
              <template v-else>草稿</template>
            </span>
          </div>

          <button class="icon-btn" :class="{ active: scenario?.starred }" @click="onToggleStar" title="收藏">
            <svg width="18" height="18" viewBox="0 0 24 24" :fill="scenario?.starred ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="2">
              <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>
            </svg>
          </button>
          <!-- 复制 / 删除读场景的行能力位(与列表 ⋯ 菜单同一份登记;授权体系
               切片 2c 前无门控 —— 动线稿 B8);未落库的新场景没有这两件事 -->
          <button v-if="canDuplicate" class="icon-btn" data-testid="composer-duplicate" @click="onDuplicate" title="复制">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/>
            </svg>
          </button>
          <button v-if="canDelete" class="icon-btn danger" data-testid="composer-delete" @click="onDelete" title="删除">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2"/>
            </svg>
          </button>

          <div class="divider"></div>

          <!-- 导出菜单 — 在每个 step 都可见,平台侧始终持有当前 draft;
               触发器为顶栏图形按钮同款(下载形图标) -->
          <ScenarioExportMenu />

          <button class="primary-btn" :disabled="!canRun" @click="openRunDialog">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>
            运行
          </button>
        </div>
      </div>
    </header>

    <!-- System-mismatch warning (PRD §5.1 §9) -->
    <div v-if="systemMismatch" class="system-warn">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
        <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
      </svg>
      <span><strong>系统不匹配:</strong> {{ systemMismatch }}</span>
    </div>

    <!-- 公共场景常驻横幅(被引用分支不复存在,ADR-0003 #20)。 -->
    <div v-if="liveEditBanner" class="live-edit-banner" data-testid="scenario-live-banner">
      {{ liveEditBanner }}
    </div>

    <!-- ═══════ Stepper (glassmorphic sticky) ═══════ -->
    <div class="stepper-bar">
      <div
        class="stepper-inner"
        :style="{ '--progress': progressPct }"
      >
        <div
          v-for="(s, i) in STEPS"
          :key="s.key"
          class="step"
          :class="{ active: i === stepIdx, done: i < stepIdx, pending: i > stepIdx }"
          @click="onStepClick(i)"
        >
          <div class="step-dot">
            <svg v-if="i < stepIdx" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>
            <span v-else>{{ i + 1 }}</span>
          </div>
          <div class="step-info">
            <div class="step-label">{{ s.label }}</div>
            <div class="step-hint">{{ s.hint }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- ═══════ 调试条件(第三步第三片 · 画布;页面稿 P07)═══════
         跨四步保留:执行配置 / 凭证来源 / 调试期的临时调整。画布每步的缺项
         标识、「检查此步」、取数旁「将用谁」与取数请求都按它;有未保存的改动时
         结论标「保存后更新」。编辑区之外 —— 只读态也看得见 -->
    <ComposerDebugBar
      ref="debugBar"
      :debug="debug"
      :scenario-id="savedScenarioId"
      :scenario-name="meta.name"
      :project-id="runProjectId"
      :dirty="debug.stale.value"
      @open-preview="debugPreviewOpen = true"
    />
    <EffectivePreviewDialog
      :open="debugPreviewOpen"
      :scenario-id="savedScenarioId ?? undefined"
      :scheme-id="debug.scheme.value?.schemeId"
      :env-names="debug.envNames.value"
      :credential-source="runProjectId != null ? debug.conditions.credentialSource : undefined"
      :exec-config-id="debugExec.execConfigId ?? undefined"
      :exec-config-mode="debugExec.execConfigMode ?? undefined"
      :exec-config-contract="debugExec.execConfigContract ?? undefined"
      :participant-overrides="debug.conditions.overrides"
      @close="debugPreviewOpen = false"
    />

    <!-- ═══════ Body (4 步 sub-views) ═══════ -->
    <!-- 只读态整页禁用(与方案工作台、场景集画布同一口径;授权体系切片 2c
         前只挂一枚标签、输入照常可改,保存时才拦):编辑区整块 inert,
         pointer-events 一并关掉 —— 滚轮落在它上面照常滚页面。步骤条的
         导航、运行、另存为在编辑区之外,不受影响。 -->
    <main class="body">
      <div
        class="body-split"
        :class="{ 'with-rail': showPoolRail, 'is-readonly': !editable }"
        :inert="!editable || undefined"
        :aria-disabled="!editable || undefined"
      >
        <div class="body-main">
          <transition name="slide" mode="out-in">
            <!-- ① Meta -->
            <CaseComposerMeta
              v-if="stepIdx === 0"
              key="meta"
              v-model="definition.meta"
            >
              <button v-if="editable" type="button" class="primary-btn ml-auto shrink-0"
                data-testid="composer-start" :disabled="saving || !meta.name?.trim() || !meta.module?.trim()"
                @click="onStepClick(3)">开始编排 →</button>
            </CaseComposerMeta>

            <!-- ② Resource -->
            <CaseComposerResource
              v-else-if="stepIdx === 1"
              key="resource"
              v-model:resource="definition.resource"
              v-model:resource-meta="orchestration.resourceMeta"
            />

            <!-- ③ Config -->
            <CaseComposerConfig
              v-else-if="stepIdx === 2"
              key="config"
              v-model="definition.config"
              v-model:auth-drafts="authDrafts"
              :scenario-id="scenarioId"
              :project-id="runProjectId"
              :assertion-entries="registry.entries"
              :dead-entry-ids="deadEntryIds"
              :debug="debug"
              @adjust="debugBar?.openAdjust($event)"
              :step-service-keys="stepServiceKeys"
              :step-auth-refs="stepAuthRefs"
              :save-state="saveState"
              @run-entry="onRunEntry"
            />

            <!-- ④ Canvas -->
            <CaseComposerCanvas
              v-else
              key="canvas"
              v-model:steps="definition.steps"
              v-model:orchestration="orchestration"
              v-model:field-states="uiFieldStates"
              :scenario-id="savedScenarioId"
              :plate-ref-of="plateRefOf"
              :service-kinds="serviceKinds"
              :auth-drafts="authDrafts"
              :scenario="scenario"
              :services="definition.config?.services ?? {}"
              :service-scope="definition.config?.service_scope ?? []"
              :participants="definition.config?.participants ?? []"
              :debug="debug"
              :scenario-name="meta.name"
              :focus-jump="focusJump"
              @update:services="onServicesUpdate"
              @update:participants="onParticipantsUpdate"
              @var-promote="onVarPromote"
              @seed-var="seedPoolVar"
              @registry-add="onRegistryAdd"
              @manage-scope="stepIdx = 2"
            />
          </transition>
        </div>

        <!-- 常量池 rail(步骤 0-2;步骤 3 挂在 Canvas col-info,同一组件) -->
        <aside v-if="showPoolRail" class="pool-rail">
          <ConstantPoolPanel :entries="constantsStore.entries" @seed-var="seedPoolVar" />
        </aside>
      </div>
    </main>

    <!-- ═══════ Footer nav-bar (下/上步, 保存, 验证) ═══════ -->
    <footer class="footer">
      <div class="footer-inner">
        <button class="ghost-btn" :disabled="stepIdx === 0 || saving" @click="onStepClick(stepIdx - 1)">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
          上一步：{{ STEPS[stepIdx - 1]?.label }}
        </button>

        <div class="footer-center">
          <button class="ghost-btn" :disabled="saving" @click="onPreview">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
            预校验 Plate
          </button>
          <button v-if="editable" class="primary-btn outline" :disabled="saving" @click="saveDraft(false)">
            <svg v-if="!saving" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 01-2-2V5a2 2 0 012-2h11l5 5v11a2 2 0 01-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/></svg>
            <svg v-else class="spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg>
            保存草稿
          </button>
          <!-- 另存为 —— 可编辑时先保存当前编辑再拷贝(副本 = 最新草稿);
               只读但有复制权时直接拷贝服务端版本、不保存原件。成功后跳转
               打开副本,原场景不动;重名 409 弹确认走 suggestion。 -->
          <button
            v-if="scenarioId && (editable || copyAllowed)"
            class="primary-btn outline"
            data-testid="save-as-btn"
            :disabled="saving || saveAsBusy"
            @click="saveAs"
          >另存为…</button>
        </div>

        <button
          v-if="stepIdx < STEPS.length - 1"
          class="primary-btn"
          @click="onStepClick(stepIdx + 1)"
        >
          下一步：{{ STEPS[stepIdx + 1].label }}
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
        </button>
        <button
          v-else
          class="primary-btn"
          :disabled="!canRun"
          @click="openRunDialog"
        >
          下一步：运行
          <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>
        </button>
      </div>
    </footer>

    <!-- ═══════ 步骤编辑(step4)回顶:字段编辑器列随字段数增长,页面较长;
         滚过 240px 浮现,bottom 76 避开 sticky footer;横向锚定 step 信息卡
         左缘(.backtop-btn 覆写 inline right) ═══════ -->
    <button
      v-if="stepIdx === 3 && showBacktop"
      type="button"
      class="backtop-btn"
      title="回到顶部"
      @click="scrollToTop"
    >
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 19V5" />
        <path d="M5 12l7-7 7 7" />
      </svg>
    </button>

    <!-- ═══════ Run dialog v2(方案 chip 两路径 + 声明∪引用并集绑定行)═══════ -->
    <RunDialog
      v-if="runDialogOpen"
      :scenario="scenario"
      :data-sets="dataSets"
      :running="runDispatching"
      :last-run-id="lastRunId"
      :last-run-error="lastRunError"
      :conflicts="conflicts"
      :last-run-error-code="lastRunErrorCode"
      :step-orchestration-names="stepNames"
      :schemes="runSchemes"
      :initial-scheme-id="initialSchemeId"
      :staged-scheme="runOnce"
      :initial-credential-source="initialCredentialSource
        ?? (runProjectId != null ? debug.conditions.credentialSource : null)"
      :initial-exec-choice="runOnce?.execChoice ?? debug.conditions.execChoice"
      :initial-participant-overrides="runOnce?.overrides ?? debug.conditions.overrides"
      :service-rows="runServiceRows"
      :assertion-entries="registry.entries"
      :dead-entry-ids="deadEntryIds"
      :project-id="runProjectId"
      :exec-picker="true"
      :precheck="true"
      :participant-decls="definition.config?.participants ?? []"
      @close="closeRunDialog"
      @confirm="onRunConfirm"
      @save-as-scheme="onSaveAsScheme"
      @refresh-schemes="onRefreshRunSchemes"
    />

    <!-- ═══════ 另存为 / 顶栏复制:统一走选目标项目弹窗 ═══════ -->
    <CopyTargetDialog
      :open="copyDialogOpen"
      kind="scenario"
      :source-name="meta.name || scenarioId || ''"
      :source-project-id="sourceProjectId"
      @close="copyDialogOpen = false"
      @confirm="onCopyTargetConfirm"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toast } from '@/utils/toast'
import ScenarioExportMenu from '@/components/ScenarioExportMenu.vue'
import CaseComposerMeta from '@/components/composer/CaseComposerMeta.vue'
import CaseComposerResource from '@/components/composer/CaseComposerResource.vue'
import CaseComposerConfig from '@/components/composer/CaseComposerConfig.vue'
import CaseComposerCanvas from '@/components/composer/CaseComposerCanvas.vue'
import RunDialog from '@/components/composer/RunDialog.vue'
import ComposerDebugBar from '@/components/composer/ComposerDebugBar.vue'
import EffectivePreviewDialog from '@/components/runs/EffectivePreviewDialog.vue'
import { useComposerDebug } from '@/composables/useComposerDebug'
import { provideExecEntries } from '@/composables/useExecEntries'
import { EXEC_CHOICE_FOLLOW, execChoiceToRequest } from '@/utils/run-precheck'
import ConstantPoolPanel from '@/components/composer/ConstantPoolPanel.vue'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import { provideInsertTarget, useInsertTarget } from '@/composables/useInsertTarget'
import { useLeaveGuard } from '@/composables/useLeaveGuard'
import { useSystemPrefill } from '@/composables/useSystemPrefill'
import { seedPoolVarIntoDefinition } from '@/utils/pool-var'
import { deriveSystem } from '@/utils/service-alias'
import { loadCatalogServiceNames, loadCatalogSystemByService } from '@/utils/catalog-services'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { useConstantsStore } from '@/stores/constants'
import { useScenarioComposerStore } from '@/stores/scenario-composer'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { showError } from '@/utils/errorFallback'
import { relTime } from '@/utils/datetime'
import { executionUrl, composerUrl } from '@/utils/links'
import { seedScenarioName } from '@/composables/useScenarioName'
import { confirmAction } from '@/utils/confirmAction'
import { lintDraft } from '@/utils/draft-lint'
import * as api from '@/api/scenario-composer'
import { getProjectContext, privateSpaceModuleUrl } from '@/api/projects'
import { scenarioCaps } from '@/utils/rowActions'
import { ApiError } from '@/api/http'
import type {
  DataSetSelection, SchemeV2, SaveScenarioResult,
} from '@/api/scenario-composer'
import type {
  Scenario, DataSetSummary, Orchestration, ScenarioDraft,
  AuthDraftView,
} from '@/types/scenario-composer'
import type { AssertionRegistry, RegistryMark } from '@/types/assertion-registry'
import { genEntryId, normalizeRegistry } from '@/utils/assertion-registry'
import { useInjectableSurface } from '@/composables/useInjectableSurface'
import { useRunAssembly, type RunConfirmOpts } from '@/composables/useRunAssembly'
import type { FieldState, ScenarioView, StepView } from '@/types/plate'
import { conflictRows, type ConflictRow } from '@/utils/run-conflicts'
import { consumeRun, type RunOnce } from '@/utils/run-once'
import { stepCall, stepEndpointId, stepService } from '@/types/plate'
import type { ScenarioParticipant } from '@/types/plate'
import { stepAuthRefs as stepAuthRefsOf } from '@/utils/auth-refs'
import { classifyServices } from '@/api/service-aliases'

const STEPS = [
  { key: 'meta',     label: '基本信息',    hint: 'scenarioId / name / system / owner' },
  { key: 'resource', label: '资源',        hint: 'mock / file' },
  { key: 'config',   label: '配置',        hint: 'timePolicy / retry / services / vars' },
  { key: 'canvas',   label: '步骤编辑',    hint: '从接口目录选接口, 编排业务流程' },
] as const

const route = useRoute()
const router = useRouter()
const store = useScenarioComposerStore()

const stepIdx = ref(0)
/** 跨路由定位(spec §5.3 期望列头→断言卡):focusStep/focusStrategy query
 *  解析产物,Canvas 挂载后一次性消费;null = 无跳转意图。 */
const focusJump = ref<{ stepIdx: number; strategyIdx: number } | null>(null)

/** 步骤引用键(每步一条,含重复)—— 配置卡范围自动收敛的输入
 *  (三级收敛:scope ∪ 步骤键,挂载期并集下次保存落库)。 */
const debugBar = ref<InstanceType<typeof ComposerDebugBar> | null>(null)
const stepServiceKeys = computed(() =>
  (definition.value.steps ?? [])
    .map((s) => stepService(s))
    .map((key) => key ?? ''))
/** 每一步声明的身份引用(请求里的 ${auth.<名字>} 模板 ∪ call.user)—— 配置步
 *  的参与者卡据此数「有几个步骤引用了它」,移除前确认(映射来源第二步第二片)。 */
const stepAuthRefs = computed(() =>
  (definition.value.steps ?? []).map((s) => stepAuthRefsOf(s)))
const scenarioId = computed(() => route.params.scenarioId as string | undefined)
/** 收拢态判定(C 组去重):统一面包屑在顶栏(Topbar),页面 crumb 隐藏 */
const chromeMode = computed(() => (route.meta?.chromeMode as 'full' | 'collapsed' | undefined) ?? 'full')
const saving = ref(false)
const dirty = ref(false)
const lastSavedAt = ref<Date | null>(null)
const saveState = ref<'clean' | 'dirty' | 'saving'>('clean')

// ── 防抖自动保存(仅已保存过的场景)──────────────────────────
// 编辑停顿 2.5s 自动落库;新建场景(无服务端身份)不自动 — 首存仍手动,
// 防半成品草稿污染场景库。失败静默:指示灯保持「未保存」,下次编辑再试。
const AUTOSAVE_DEBOUNCE_MS = 2500
let autoSaveTimer: ReturnType<typeof setTimeout> | null = null

function scheduleAutoSave(): void {
  if (autoSaveTimer !== null) clearTimeout(autoSaveTimer)
  autoSaveTimer = setTimeout(() => {
    autoSaveTimer = null
    void maybeAutoSave()
  }, AUTOSAVE_DEBOUNCE_MS)
}

async function maybeAutoSave(): Promise<void> {
  if (!scenario.value || !meta.value.name || !dirty.value) return
  if (!editable.value) return   // 只读态不自动保存(能力位 / 目标项目创建门)
  if (saving.value) {
    scheduleAutoSave()   // 手动/步进保存进行中 → 顺延一个窗口再试
    return
  }
  // D-1(§7.11):被引用 / 公共场景的**首次**改动落盘前弹一次提示
  // (自动保存同样绕不过防误伤;确认后本会话不再打断)。
  if (!sessionSharePrompted && liveEditBanner.value) {
    const ok = await promptFirstLiveEdit()
    if (!ok) return   // 暂停保存:dirty 保留,下一次编辑再提示
  }
  await saveDraft(false, false, true)
}

const scenario = ref<Scenario | null>(null)
const dataSets = ref<DataSetSummary[]>([])

// M4:字段状态增量(payload.ui.fieldStates,按步骤位置索引)——
// field_states 已出 step,Canvas 唯一写入方经 v-model 同步到这里。
const uiFieldStates = ref<Record<string, Record<string, FieldState>>>({})
/** 调用身份草稿(保存期通道):配置页 UsersCard 维护,
 *  saveDraft 组进 ScenarioDraft.authDrafts —— 保存成功即登记并清空。 */
const authDrafts = ref<AuthDraftView[]>([])

/** M1(6.1):系统 → meta.plate 声明的修订 —— Canvas 按它读契约/投影。 */
function plateRefOf(system: string): string {
  return definition.value.meta?.plate?.[system] || 'working'
}

// Local draft state — 容器: definition(plate) + orchestration(平台)
const definition = ref<ScenarioView>({
  kind: 'scenario',
  scenarioId: 'sc-new',
  meta: {
    name: '',
    description: '',
    module: '',
    priority: 1,
    author: '',
    owner: '',
    tags: [],
    version: 'v0.1.0',
    createTime: new Date().toISOString(),
    expire: false,
    requirementRef: [],
    system: ['fin'],
  },
  config: {
    setup: [],
    teardown: [],
    services: {},
    users: {},
    timePolicy: { kind: 'record' },
    retry: null,
    vars: {},
  },
  resource: {},
  steps: [],
})
// W11 三态:无锚步骤的服务键 → kind(external/unknown;后端 classify
// 读面)。锚定步骤不查 —— 受管与否由 meta.plate 直接表达。读面失败
// → 静默留空(徽标保守不出,不让告警面故障挡住编排)。
const serviceKinds = ref<Record<string, 'plate' | 'external' | 'unknown'>>({})
const unanchoredServices = computed(() => {
  const set = new Set<string>()
  for (const s of definition.value.steps || []) {
    if (stepEndpointId(s)) continue          // 锚定步骤走 meta.plate 口径
    const svc = stepService(s)
    if (svc) set.add(svc)
  }
  return [...set].sort()
})
watch(unanchoredServices, async (svcs) => {
  if (!svcs.length) { serviceKinds.value = {}; return }
  try {
    const out = await classifyServices(svcs)
    const map: Record<string, 'plate' | 'external' | 'unknown'> = {}
    for (const s of out.plate) map[s] = 'plate'
    for (const s of out.external) map[s] = 'external'
    for (const s of out.unknown) map[s] = 'unknown'
    serviceKinds.value = map
  } catch { /* 读面失败 → 徽标/告警静默退场 */ }
}, { immediate: true })

/** 编排容器(阶段④:V1 runSchemes sidecar 已下线 — 方案唯一读写面是
 *  方案工作台 CRUD,runSchemes ref 直连 listRunSchemes,不经这里)。 */
const orchestration = ref<Orchestration>({
  steps: [],
  resourceMeta: {},
})

/** 断言管理注册表(spec v3 §2)— 与 orchestration 同级住场景文档;
 *  编排器保存整包携带;条目编辑 UI 在测试数据页/独立路由
 *  AssertionRegistryEditor(编排器只做回路与标记入口)。 */
const registry = ref<AssertionRegistry>({ entries: [] })

/** registry 是否已从服务端水化(loadScenario 的 GET /draft 成功;新建场景
 *  无草稿恒 true)。false = 水化失败,本地 registry 可能空而服务端有存量
 *  条目 — saveDraft 前必须重试拉取,否则空 entries 整包 PUT 会把用户
 *  存量条目永久冲掉(终审 F2:加载失败不得静默擦除注册表)。 */
let registryHydrated = true

// ── 选系统预填(仅新建场景)──────────────────────────────
// meta 取 common 通用定义公共项;config 取 common 基座 + 各选中系统
// services/users/vars 合并;resource 取各系统并集。仅首次、且
// config/resource 未被编辑过时生效 — 详见 useSystemPrefill 契约。
const isNewScenario = computed(() => !scenarioId.value || scenarioId.value === 'new')
/** 01-04 查询上下文通道:已保存场景才有稳定 scenarioId(新建态不带,
 * 后端 query_context_required 文案提示先保存再查)。 */
const savedScenarioId = computed(() => (isNewScenario.value ? null : scenarioId.value ?? null))
// D6:预填种下的变量名传给 lintDraft 豁免(未接线素材 ≠ 用户手写死数据)
const { prefilledVars } = useSystemPrefill(definition, isNewScenario)

// S7.1 在项目内新建:?projectId= 深链(项目详情「场景」页签发起),
// 首次保存时透传给 POST /scenarios —— 门 = 项目成员,公共项目 422。
const createProjectId = computed(() => {
  if (!isNewScenario.value) return undefined
  const n = Number(route.query.projectId)
  return Number.isInteger(n) && n > 0 ? n : undefined
})

// 便利 getter (模板顶部 crumb / 标题 / canRun 用)
const meta = computed(() => definition.value.meta)
const steps = computed(() => definition.value.steps)

// Run dialog
const runDialogOpen = ref(false)
/** authz M2a S8:运行面板的项目上下文 —— 已存场景取详情回包的
 * projectId,新建态取 ?projectId= 深链;只认我所在的**普通**项目
 * (公共项目无项目凭证,私有区 null → 不显示凭证来源切换)。 */
const authStore = useAuthStore()
const runProjectId = computed<number | null>(() => {
  const raw = (scenario.value as { projectId?: number | null } | null)
    ?.projectId ?? createProjectId.value ?? null
  if (raw == null) return null
  return authStore.projects.some((p) => p.id === raw && p.kind === 'normal')
    ? raw : null
})
/** 新建场景不带 ?projectId 时缺省落创建者的默认私有空间(§4 契约规则;创建门在
 *  首存端点兜底):工作选择与配置清单按它取 —— 首存后场景的 projectId 就是它 */
const defaultPrivateId = computed<number | null>(() => {
  const p = authStore.projects.find((x) => x.kind === 'private' && x.isDefault === true)
  return p ? p.id : null
})
/** 工作选择按场景所属的项目(改造计划 S06)—— 含私有空间与公共项目,不像
 *  runProjectId 只认普通项目(那一个是为项目凭证池)。先把那个项目的授权请求
 *  发出去(stores/project 的 ensureReady:不动侧栏的项目视角),授权前读不到 =
 *  跟随。改造计划 S07 起它也是调试条件取配置清单与参与者组合的项目
 *  (configProjectId):未保存的场景按 ?projectId= 或默认私有空间取,首存前就能
 *  按当前配置选人。 */
const projectStore = useProjectStore()
const workingProjectId = computed<number | null>(() => {
  const raw = (scenario.value as { projectId?: number | null } | null)
    ?.projectId ?? createProjectId.value
    ?? (isNewScenario.value ? defaultPrivateId.value : null) ?? null
  return raw != null && Number.isInteger(raw) && raw > 0 ? raw : null
})
watch(workingProjectId, (pid) => { if (pid != null) projectStore.ensureReady(pid) }, { immediate: true })
/** 详情回包的行级能力位(GET /scenarios/:id 与每次保存回包都带;以回包替换
 *  scenario 时同步刷新)。缺位一律只读(授权体系切片 2c 删掉了「项目用户」
 *  的旧投影回落,方案 5.5)。 */
const rowCaps = computed(() => scenarioCaps(scenario.value?.capabilities))
/** 新建对象:目标项目的创建权限 —— 与后端 ensure_can_create_in_project 同语义,
 *  经 ProjectContext 表达(kind / status / 所有权 / 成员角色 → 表 C 的
 *  effectivePermissions['content.create'] ∧ active ∧ 非公共;授权体系切片 1g
 *  前读旧键 project.content.write,两者只在公共库上不同);无 ?projectId
 *  深链 = 我的默认私有空间(创建门在首存端点兜底)。加载失败保持不可编辑。 */
const newTargetWritable = ref<boolean | null>(createProjectId.value == null ? true : null)
async function probeNewTarget(): Promise<void> {
  const pid = createProjectId.value
  if (!isNewScenario.value || pid == null) return
  try {
    const ctx = await getProjectContext(pid)
    newTargetWritable.value = ctx.kind !== 'public' && ctx.status === 'active'
      && ctx.effectivePermissions['content.create'] === true
  } catch {
    newTargetWritable.value = false
  }
}
/** 两态可编辑位:已有对象 = 能力位 edit;新建对象 = 目标项目创建权限。
 *  所有保存入口最终由 saveDraft 按它兜底(手动 / 切步骤自动保存 / 运行弹窗
 *  前冲刷 / 防抖自动保存 / 另存为前保存 / 另存为方案)。 */
const editable = computed<boolean>(() => {
  if (scenario.value) return rowCaps.value.edit
  return isNewScenario.value && newTargetWritable.value === true
})
const copyAllowed = computed(() => rowCaps.value.copy)
/** 顶栏「复制」「删除」:读场景的行能力位(此前无门控 —— 动线稿 B8);
 *  未落库的新场景没有这两件事。 */
const canDuplicate = computed(() => !!scenario.value && copyAllowed.value)
const canDelete = computed(() => !!scenario.value && rowCaps.value.delete)
/** 运行入口:能力位 run(edit=false、run=true 是合法组合) */
const runAllowed = computed(() => rowCaps.value.run)
const readonlyText = computed(() => {
  if (scenario.value) return runAllowed.value ? '只读 · 可运行' : '只读'
  return isNewScenario.value ? '只读 · 目标项目不可新建场景' : '只读 · 场景加载失败'
})
const readonlyTitle = computed(() => {
  if (scenario.value) {
    // 整页禁用之后还能做什么,按位如实说(运行 / 另存为在编辑区之外)
    const still: string[] = []
    if (runAllowed.value) still.push('可运行服务端版本')
    if (copyAllowed.value) still.push('可另存为副本')
    return `当前权限不可编辑此场景,编辑区已整体禁用${still.length ? `(${still.join('、')})` : ''}`
  }
  return isNewScenario.value
    ? '公共项目只读、项目已归档或无写权限 —— 请到有写权限的项目新建'
    : '场景详情加载失败,保持只读;请刷新重试'
})
/** 调试条件(第三步第三片 · 画布;台账 §3.154):顶栏下面那一条,跨四步保留。
 *  结论只认已保存的那一份 —— 有未保存的改动时标「保存后更新」,保存成功
 *  (lastSavedAt 变)后重取;换场景时调试期的调整清掉(只属于那一个场景的
 *  编辑期间)。点「运行」时当「仅这次提交」的初值带进运行弹窗。
 *  执行配置的初值 = 场景所属项目的工作选择(改造计划 S06):调试条里改选是
 *  本次编辑期间的临时改选,不写回;「恢复工作选择」回去。 */
const debug = useComposerDebug({
  scenarioId: () => savedScenarioId.value,
  projectId: () => runProjectId.value,
  participants: () => definition.value.config?.participants ?? [],
  savedStamp: () => lastSavedAt.value?.getTime() ?? null,
  dirty: () => saveState.value !== 'clean',
  workingChoice: () => (workingProjectId.value == null
    ? EXEC_CHOICE_FOLLOW : projectStore.workingChoiceOf(workingProjectId.value)),
  // 配置清单与参与者组合按场景所属项目取(改造计划 S07;未保存的场景也取)
  configProjectId: () => workingProjectId.value,
  // 新入口开放状态按场景所属项目(改造计划 S15):v2 开着三个请求面才带契约标记
  entries: () => contractEntries.value,
})
/** 场景所属项目的新入口开放状态(S15):授权请求成功前读不到(null → 兜底:关) */
const contractEntries = computed(() => (workingProjectId.value == null
  ? null : projectStore.entriesOf(workingProjectId.value)))
// 树里的叶子(运行面板等)inject 这一份,不逐层透传
provideExecEntries(contractEntries)
const debugPreviewOpen = ref(false)
/** 「生效明细」弹层的入参与调试预览同一份:选择器的值 → 请求键 */
const debugExec = computed(() => execChoiceToRequest(debug.conditions.execChoice, contractEntries.value))

/** 深链预选(方案工作台「▶ 运行此方案」,阶段③):?runScheme=rs-xxx 传入;
 *  ?runCred=project 一并预选项目凭证(第三步第二片:方案卡快捷运行转弹窗)。
 *  关窗即清 — 深链语义是一次性的,再次从「运行」入口打开不复活旧预选。 */
const runOnce = ref<RunOnce | null>(null)
const initialSchemeId = ref<string | null>(null)
const initialCredentialSource = ref<'personal' | 'project' | null>(null)
function closeRunDialog() {
  runDialogOpen.value = false
  conflicts.value = []
  runOnce.value = null
  initialSchemeId.value = null
  initialCredentialSource.value = null
}
const runDispatching = ref(false)
const lastRunId = ref<string | null>(null)
const lastRunError = ref<string | null>(null)
/** 最近一次发起被拒的错误码(弹窗据此在「方案对不上」时重算预检;台账 §3.141) */
const conflicts = ref<ConflictRow[]>([])
const lastRunErrorCode = ref<string | null>(null)

const canRun = computed(() => !!scenario.value && steps.value.length > 0 && runAllowed.value)

/** stepTo 下拉的展示名:平台编排态 orchestration.steps[].name(plate Step 无 name) */
const stepNames = computed(() => orchestration.value.steps.map((s) => s.name))

/** 执行装配公共体(执行设计 §1.5):schemes / serviceRows 派生
 *  与 dispatch/另存动作的唯一来源 — 本页不再持有副本。取数在开窗时统一
 *  触发(load 内部含契约面 ensure 的消费面);页面级 dataSets/scenario 仍是
 *  编排编辑态,弹层展示与判定用装配体自己拉的服务端快照。 */
const {
  schemes: runSchemes,
  serviceRows: runServiceRows,
  load: loadRunAssembly,
  dispatch: dispatchRunAssembly,
  saveAsScheme: saveAsSchemeViaAssembly,
  refreshSchemes: refreshRunSchemes,
} = useRunAssembly(scenarioId)

/** 运行弹窗的「刷新方案」(第三步第二片):预检判弹窗手里的方案表旧了
 *  (方案在别处改过 / 被删)。重取方案表回填 schemes —— 面板按新表重选,
 *  结论条按新的方案指纹自动重算;取不到只提示,弹窗留着。 */
async function onRefreshRunSchemes() {
  try {
    await refreshRunSchemes()
  } catch {
    toast.error('方案表重取失败,请稍后重试')
  }
}

/** 打开运行弹框:dirty 时先 flush 落库(运行按 scenarioId 取服务端版本,
 *  不 flush 则跑的是最后一次保存的旧编排);flush 失败中止 — 宁可不跑,
 *  不跑旧版。装配取数(方案/绑定行/凭证池)由 watch(runDialogOpen) 统一
 *  触发(含深链入口)。 */
async function openRunDialog() {
  if (!scenarioId.value) return
  // 只读态运行服务端版本:不冲刷、不发原件写请求
  if (scenario.value && dirty.value && meta.value.name && editable.value) {
    const flushed = await saveDraft(false, false, true)
    if (!flushed) return
  }
  runDialogOpen.value = true
}

// 步骤条进度 (0% → 100%) — 当前 step 之前的部分用绿色,之后用灰色
const progressPct = computed(() => {
  const total = STEPS.length - 1
  if (total <= 0) return '0%'
  return `${Math.min(100, Math.max(0, (stepIdx.value / total) * 100))}%`
})

// Mark dirty on any draft change
// suppressDirty:loadScenario 的整包替换不是编辑 — deep watch 在赋值上
// 同样触发(pre-flush 微任务),不抑制则每次加载都伪 dirty → 加载即自动保存。
// editsDuringSave:保存进行中的编辑 — 不当场翻转 saveState(灯仍显 saving),
// 但 dirty 置位;保存成功后据此不清 dirty,防抖再存最新草稿(编辑不被吞)。
let suppressDirty = false
let editsDuringSave = false
// authDrafts 入脏链:身份草稿增删 = 未保存改动 —— 触发自动保存与
// 离开拦截,防「配了凭证没保存」静默丢失。uiFieldStates 同链:字段显示态
// (必填显隐之类)也是未保存改动 —— 此前只改显示态不标脏、不进自动保存,
// 导航即静默丢失(第三十一轮评审整改)。
watch([definition, orchestration, authDrafts, uiFieldStates], () => {
  if (suppressDirty) return
  dirty.value = true
  if (saveState.value === 'saving') {
    editsDuringSave = true   // 灯仍显 saving;保存完成后再转 dirty
  } else {
    saveState.value = 'dirty'
  }
  scheduleAutoSave()   // 编辑即重设防抖窗口(尾随去抖)
}, { deep: true })

// ── 把进行中对象同步到共享 draft store (任意 step / 任意时刻都可达) ──
const draftStore = useScenarioDraftStore()
watch(
  [definition, orchestration, registry, scenario],
  () => {
    draftStore.setDraft({
      definition: definition.value,
      orchestration: orchestration.value,
      assertion_registry: registry.value,
      scenarioId: scenario.value?.meta?.scenarioId ?? null,
    })
  },
  { deep: true, immediate: true },
)

// ── RunDialog props 装配(执行设计 §1.5:公共体收编,本页无副本)──────
// 开窗统一触发装配取数(手动「运行」/深链/配置签入口共用一个落点);
// 派生(serviceRows)与方案表都来自 useRunAssembly。
watch(runDialogOpen, (open) => { if (open) void loadRunAssembly() })

/** 判定面(spec 架构收敛 §2.1):可注入面 / 悬空判定 / 死因分组 / 契约在途
 *  信号唯一来源 = useInjectableSurface;本页只消费(与 RunPanelHost 同源)。 */
const surface = useInjectableSurface(steps, computed(() => registry.value.entries))
onMounted(() => surface.ensure())
/** 当前生效的死条目 = composable 的**门控后死集**:契约在途时「尚未判定」
 *  ≠「判死」,但**不依赖判定面**的死因(step-oob / legacy)恒在 intrinsic
 *  ⇒ 恒禁选。配置签列表的「悬空」标注与 RunDialog 自建方案失效判定
 *  读**同一份**派生(同一页同口径,不留第二个落点;阶段③ v2 无契约
 *  props — pending/degraded 只经 deadEntryIds 生效)。 */
const deadEntryIds = surface.deadIds

/** 配置签「加入本次执行」(spec v3 §5;阶段③:v2 无注入预填 — 预填语义随
 *  数据集/注入勾选区移入方案工作台,此入口保留为打开运行面板) */
function onRunEntry(_id: string) {
  openRunDialog()
}

/** Canvas"设为变量"上报:登记共享变量默认值(D8;vars 扁平 name→value,零 schema 变化) */
function onVarPromote(name: string, value: unknown) {
  const config = definition.value.config ?? { vars: {} }
  definition.value = {
    ...definition.value,
    config: { ...config, vars: { ...(config.vars ?? {}), [name]: value } },
  }
}

/**
 * Canvas「加入断言管理」标记(spec v3 §5):落 registry 条目,**按域分两种** ——
 *  * `inject` 请求侧:path 直取标记载荷(注入地址),value 预填字段当前字面量,
 *    asserts 留空由编辑器补。
 *  * `assert` 响应侧:字段路径是**断言目标**,落 `asserts[0].target`。`mode`
 *    必须是 **append** —— override 的语义是「覆写既有断言(匹配键 = 步骤+target)」,
 *    而新建的断言没有可覆写对象(前端判 override-no-match、后端 override 分支
 *    找不到匹配就什么都不做),用它等于这条断言永不生效。该条目没有注入面 ⇒
 *    注入地址留空,判 path-unresolvable(悬空灰)是**预期的草稿态**:用户到
 *    断言管理补齐地址后才在运行期生效(补齐前 dispatcher 整条 skip)。命名两态统一
 *    成「这条记录针对哪个地址」:请求侧 = 注入路径,响应侧草稿 = 绑定断言的响应字段。
 *
 * registry 不在 dirty watch 源(watch [definition, orchestration])→ 显式走与
 * 单字段编辑同款保存调度:置 dirty + 防抖自动保存,标记不丢。
 */
function onRegistryAdd(mark: RegistryMark) {
  if (mark.kind === 'assert') {
    registry.value.entries.push({
      id: genEntryId(),
      // 名字用绑定断言的响应字段地址 —— 草稿还没有注入路径,它此刻的身份就是这个
      name: mark.target,
      // 草稿:注入地址留空,待用户到断言管理补齐
      path: { stepIndex: mark.stepIndex, source: 'body', jsonpath: '' },
      value: '',
      asserts: [{
        stepIndex: mark.stepIndex,
        target: mark.target,
        operator: 'exists',
        expected: '',
        mode: 'append',
      }],
    })
    toast.success({
      message: '已加入断言管理(该响应字段已建为一条断言;注入地址留空,到断言管理补齐后才会生效)',
      duration: 5000,
    })
  } else {
    registry.value.entries.push({
      id: genEntryId(),
      // 名字用注入路径 —— 三元组的第一个元素即这条记录的身份,不另发明编号
      name: mark.jsonpath,
      path: { stepIndex: mark.stepIndex, source: mark.source, jsonpath: mark.jsonpath },
      value: mark.value,
      asserts: [],
    })
    toast.success({ message: '已加入断言管理(注入值已预填字段当前值,请到断言管理编辑)', duration: 4000 })
  }
  // 与 watch([definition, orchestration]) 体同款(dirty 标记 + 防抖调度)
  dirty.value = true
  if (saveState.value === 'saving') {
    editsDuringSave = true
  } else {
    saveState.value = 'dirty'
  }
  scheduleAutoSave()
}

/** Canvas 内联创建别名双写的声明面落库(config.services 整表替换) */
function onServicesUpdate(services: Record<string, string>) {
  definition.value = {
    ...definition.value,
    config: { ...definition.value.config, services },
  }
}

/** Canvas 就地新增参与者(声明面整表替换,与 services 同一做法;管理在配置步) */
function onParticipantsUpdate(participants: ScenarioParticipant[]) {
  definition.value = {
    ...definition.value,
    config: { ...definition.value.config, participants },
  }
}

const constantsStore = useConstantsStore()
const rootEl = ref<HTMLElement | null>(null)
const inserter = useInsertTarget()
provideInsertTarget(inserter)

/** 常量池 rail: 步骤 0-2(步骤 3 面板挂在 Canvas col-info) */
const showPoolRail = computed(() => stepIdx.value < 3)

/** 常量池播种(生成器 key 插入链): 快照拷贝进 config.vars,已存在不覆盖。 */
function seedPoolVar(name: string, spec: Record<string, unknown>): void {
  const result = seedPoolVarIntoDefinition(definition.value, name, spec)
  definition.value = result.definition
  if (!result.seeded) {
    toast.info(`config.vars 已有同名变量 ${name},使用现有值`)
  }
}

// ── 目录服务名集合(别名派生输入, spec D5/§1.6)──
// checkSystemMismatch 经 deriveSystem 派生 step 系统;与 Canvas/Config
// 共享 loader 的模块缓存 — 任一消费者先拉过则此处免费。失败静默降级为
// 空集合/空映射 → 派生退回点前缀启发式(现状行为),不阻塞加载。
const catalogNames = ref<Set<string>>(new Set())
/** 目录权威映射 service → system(endpoint 条目自带 system 字段)。 */
const systemByService = ref<Map<string, string>>(new Map())

// ── 离开防线(DP-07 useLeaveGuard:全站同一口径):dirty 时拦截(自动保存
//    把窗口缩到 ≤2.5s,这里是兜底;新建未保存场景无自动保存,全靠这里)。
//    确认 = 保存并离开;无名 / 未保存过的场景没有「保存并离开」可走 —— 确认
//    钮退化为直接离开;保存失败 → 留在页面(错误 toast 由 manual 路径弹出)。
//    recordKey = scenarioId:同记录换场景(A→B,检索面板 / 通知深链)同样是
//    离开被编辑的场景;?step= / ?runScheme= 等 query 变化不是。
//    原型修订 v2.2:未保存离开拦截走 confirmAction 两态收敛(原"放弃修改
//    并离开"捷径取消,想放弃可先手动放弃再离开)。
const canSaveDraft = computed(() => Boolean(scenario.value && meta.value.name))
useLeaveGuard({
  dirty: () => dirty.value,
  recordKey: (route) => route.params.scenarioId,
  title: '未保存的修改',
  message: () => `当前有未保存的修改${canSaveDraft.value ? '' : '(场景尚未保存过)'},离开将丢失本次编辑。`,
  confirmOptions: () => ({
    type: 'warning',
    confirmButtonText: canSaveDraft.value ? '保存并离开' : '离开',
    cancelButtonText: '留在本页',
  }),
  onConfirm: () => (canSaveDraft.value ? saveDraft(false, false, false) : true),
})

// ── 回顶(step4 字段编辑器长页面;el-backtop 内建行为的等价自绘)──
const showBacktop = ref(false)
function onScrollForBacktop() {
  showBacktop.value = window.scrollY >= 240
}
function scrollToTop() {
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
onMounted(() => window.addEventListener('scroll', onScrollForBacktop, { passive: true }))
onUnmounted(() => window.removeEventListener('scroll', onScrollForBacktop))

// ── lifecycle ──
onMounted(async () => {
  const stepParam = parseInt(route.query.step as string) || 1
  stepIdx.value = Math.max(0, Math.min(3, stepParam - 1))
  // focusStep/focusStrategy(spec §5.3,0-based):数据集期望列头跳转到达 —
  // 直入 ④ Canvas 向导页;跳转意图在场景加载完成后才置(修轮1:加载前
  // 置入会撞上 Canvas 空 steps,一次性消费被烧 — Canvas 侧另有空步栅栏
  // 双保险)
  const fs = Number(route.query.focusStep)
  const fy = Number(route.query.focusStrategy)
  const wantsFocus = Number.isInteger(fs) && Number.isInteger(fy) && fs >= 0 && fy >= 0
  if (wantsFocus) stepIdx.value = 3

  if (scenarioId.value && scenarioId.value !== 'new') {
    await loadScenario()
  } else {
    // 新建对象:探测目标项目创建权限(判定前不可编辑,防抢跑首存)
    void probeNewTarget()
  }
  if (wantsFocus) focusJump.value = { stepIdx: fs, strategyIdx: fy }
  // 工作台「▶ 运行此方案」深链(阶段③):?runScheme=rs-xxx 打开弹窗并预选;
  // 场景详情页「配置运行…」深链:?run=1 只打开弹窗、不预选(到了就选)。
  // 方案卡快捷运行转弹窗(第三步第二片)再带 ?runCred=project 预选项目凭证。
  // 前提:深链仅 onMounted 首载可达(draft 刚加载,dirty 恒 false),故
  // 直开弹窗不经 openRunDialog 的 dirty-flush;若未来把深链入口扩展到
  // 已加载页面(如页内跳转),必须改走 openRunDialog() 复用落库守卫。
  // 读取后 router.replace 清 query — 防刷新/分享时重复弹窗;方案列表由
  // watch(runDialogOpen) 统一拉取,到达后 RunDialog 的 schemes watch
  // 按 initialSchemeId 落位预选(列表先空不丢预选)。
  const runSchemeQ = route.query.runScheme
  const runCredQ = route.query.runCred
  const wantsRun = route.query.run === '1'
  if ((typeof runSchemeQ === 'string' && !!runSchemeQ) || wantsRun) {
    runDialogOpen.value = true
    initialSchemeId.value = typeof runSchemeQ === 'string' && runSchemeQ ? runSchemeQ : null
    if (route.query.runOnce) {
      runOnce.value = consumeRun(route.query.runOnce, scenarioId.value ?? '', initialSchemeId.value ?? '')
      if (!runOnce.value) toast.warning('临时调整已失效，请重新确认运行条件')
    }
    initialCredentialSource.value = runSchemeQ && runCredQ === 'project' ? 'project' : null
    router.replace({
      query: { ...route.query, runScheme: undefined, runOnce: undefined, runCred: undefined, run: undefined } })
  }
  // 目录名非阻塞拉取(fire-and-forget, 不 await):到达晚于下方首次
  // checkSystemMismatch → 由 watch 重算;失败静默降级。
  loadCatalogServiceNames()
    .then((ns) => { catalogNames.value = new Set(ns) })
    .catch(() => { /* 目录不可达 → 派生降级为整串(现状行为) */ })
  loadCatalogSystemByService()
    .then((m) => { systemByService.value = m })
    .catch(() => { /* 同上:同一拉取,失败时两者一起降级 */ })
  // Auto-compute system warning (PRD §5.1 §9): declared systems vs
  // services actually called by steps.
  if (scenario.value) checkSystemMismatch()
  if (rootEl.value) inserter.start(rootEl.value)
  void constantsStore.ensureEntries().catch(() => {})
})

// 运行成功后跳详情页的延迟定时器 — 组件卸载时必须清除，否则用户在
// 800ms 内手动离开后仍会被强行拉去 /executions/{id}。
let runNavTimer: ReturnType<typeof setTimeout> | null = null
onUnmounted(() => {
  if (runNavTimer !== null) {
    clearTimeout(runNavTimer)
    runNavTimer = null
  }
  if (autoSaveTimer !== null) {
    clearTimeout(autoSaveTimer)
    autoSaveTimer = null
  }
  inserter.stop()
})

/** Compare meta.system (declared) with the union of step systems
 *  (actual, 经 deriveSystem 权威派生 — endpoint_id 首段 / 目录
 *  service→system 映射,详见 service-alias.ts)。Mismatch is a yellow
 *  warning, not a hard error — the user can have a scenario that
 *  declares only `fin` but happens to call a `common.monitor` mock,
 *  for example. */
const systemMismatch = ref<string>('')
function checkSystemMismatch() {
  if (!scenario.value) return
  const declared = new Set(scenario.value.meta.system || [])
  const actual = new Set<string>()
  for (const s of scenario.value.steps as any[]) {
    const system = deriveSystem(stepCall(s) as any, catalogNames.value, systemByService.value)
    if (system) actual.add(system)
  }
  const missing = [...actual].filter(s => !declared.has(s) && s !== 'common')
  const extra = [...declared].filter(s => !actual.has(s) && s !== 'common')
  const parts: string[] = []
  if (missing.length) parts.push(`steps 调用了未声明的系统: ${missing.join(', ')}`)
  if (extra.length) parts.push(`声明但未使用的系统: ${extra.join(', ')}`)
  systemMismatch.value = parts.join(' · ')
}

// 目录名/系统映射异步到达(fire-and-forget)晚于 onMounted 首次比对 →
// 到达后重算一次,权威派生才真正生效;loader 失败时本 watch 不触发,
// 维持点前缀启发式降级(现状行为)。
watch([catalogNames, systemByService], () => {
  if (scenario.value) checkSystemMismatch()
})

watch(() => route.query.step, (q) => {
  if (q) {
    const n = parseInt(q as string)
    if (!isNaN(n)) stepIdx.value = Math.max(0, Math.min(3, n - 1))
  }
})

async function loadScenario() {
  suppressDirty = true   // 加载赋值不算编辑;nextTick 后 watch 已冲刷,复位
  try {
    const s = await api.getScenario(scenarioId.value!)
    scenario.value = s
    // 顶条面包屑取名(composer 已拿到 meta,顶条零额外请求)
    seedScenarioName(s.meta.scenarioId, s.meta.name)
    // 读侧返回 {meta, steps(plate dict), ...};重建 definition(plate 结构)。
    // meta 先整份铺开再覆盖编排器管理的字段 —— 未知键(尤其 meta.plate
    // 版本声明)必须原样保留:丢了它,锚点步骤的 call(6.2 已剥离派生
    // 字段)在 /convert 直通校验必炸(自举场景导出失效根因),
    // 保存还会把无版本声明的损坏写回库。scenarioId/updateTime/owner
    // 等平台键随铺开带回,保存侧 _strip_platform_meta 会剥掉,无碍。
    const prevConfig = definition.value.config
    const prevResource = definition.value.resource
    definition.value = {
      kind: 'scenario',
      scenarioId: s.meta.scenarioId,
      meta: {
        ...(s.meta as Record<string, unknown>),
        name: s.meta.name,
        description: s.meta.description,
        module: s.meta.module,
        priority: s.meta.priority,
        author: s.meta.author,
        owner: s.meta.owner,
        tags: s.meta.tags || [],
        version: s.meta.version || 'v0.1.0',
        createTime: s.meta.createTime || new Date().toISOString(),
        expire: s.meta.expire ?? false,
        requirementRef: [],
        system: s.meta.system || ['fin'],
      },
      config: (s as any).config ?? prevConfig,
      resource: (s as any).resource ?? prevResource,
      steps: (s.steps || []) as unknown as StepView[],
    }
    // orchestration 与 definition.steps 同序同长。
    // 优先用持久化值 (s.orchestration);缺失或长度不齐 (编辑过步骤后过期)
    // 时回退到默认重建 (全启用、展示名空、resourceMeta 空),保证 index 对齐。
    // (runSchemes sidecar 已随阶段④下线 — 方案读写全走 V2 CRUD。)
    const persistedOrch = s.orchestration
    const inSync = persistedOrch
      && persistedOrch.steps.length === definition.value.steps.length
    orchestration.value = inSync
      ? {
          steps: persistedOrch!.steps,
          resourceMeta: persistedOrch!.resourceMeta ?? {},
        }
      : {
          steps: definition.value.steps.map(() => ({ enabled: true, name: '' })),
          resourceMeta: {},
        }
    // 断言注册表(spec v2 §3):读侧 Scenario 不带该键,从 GET /draft 补 —
    // 重载后编排器保存(整包 PUT)才不会把存量条目冲掉。拉取失败不阻断
    // composer 加载(降级同 loadDataSets),但置 registryHydrated=false:
    // 本地空 registry 不可信,saveDraft 落盘前会先重试水化(终审 F2)。
    registryHydrated = false
    try {
      // 归一:旧场景 draft 该键经后端 default 补成 {}(无 entries,truthy,
      // ?? 兜不住)→ 直灌会在 registry.entries.length 崩配置签渲染;
      // 同一请求顺带水化 ui.fieldStates(M4,读侧 Scenario 不带该键)。
      const draftPayload = await api.getScenarioDraft(scenarioId.value!)
      registry.value = normalizeRegistry(draftPayload.assertion_registry)
      uiFieldStates.value = draftPayload.ui?.fieldStates || {}
      registryHydrated = true
    } catch (e) {
      showError('加载断言注册表', undefined, (e as Error).message)
    }
    await loadDataSets()
    dirty.value = false
    editsDuringSave = false
    saveState.value = 'clean'
    await nextTick()    // 等 deep watch 冲完加载赋值,再解除抑制
    suppressDirty = false
  } catch (e) {
    suppressDirty = false
    showError('加载场景', undefined, (e as Error).message)
  }
}

// ── 公共场景的常驻横幅 + 首改提示(被引用名单不复存在,ADR-0003 #20;
// 公共提示保留 —— 改动立即对所有人可见的防误伤仍必要)。自动保存
// 防误伤:首次改动落盘前弹一次(sessionSharePrompted 记会话内不再打断)。
let sessionSharePrompted = false

const liveEditBanner = computed<string | null>(() => {
  if (!scenario.value) return null
  if (scenario.value.visibility === 'public') {
    return '此场景已公开,改动立即对所有人可见'
  }
  return null
})

async function promptFirstLiveEdit(): Promise<boolean> {
  const { confirmAction } = await import('@/utils/confirmAction')
  const ok = await confirmAction(
    `${liveEditBanner.value}。本次编辑会话此后不再提示,自动保存照常进行。继续?`,
    '首次改动提示',
    { type: 'warning', confirmButtonText: '继续编辑', cancelButtonText: '暂停保存' },
  )
  if (ok) sessionSharePrompted = true
  return ok
}

/** 数据集直接挂场景(Case 层已解散)— 只需拉列表,无需自动建 1:1 配套行 */
async function loadDataSets() {
  if (!scenario.value) return
  try {
    dataSets.value = await api.listDataSets({
      scenarioId: scenario.value.meta.scenarioId,
    })
  } catch (e) {
    showError('加载数据集', undefined, (e as Error).message)
  }
}

// ── navigation ──
function onStepClick(idx: number) {
  if (idx === stepIdx.value) return
  if (idx > stepIdx.value && dirty.value && editable.value) {
    // Auto-save before advancing(manual=false:自动保存不弹 lint 提醒,防步步弹窗);
    // 只读态(edit=false、run=true 等)切步骤不触发保存
    saveDraft(false, false)
  }
  stepIdx.value = idx
  router.replace({
    path: route.path,
    query: { ...route.query, step: String(idx + 1) },
  }).catch(() => { /* dup nav */ })
}

// ── save / load / delete ──

/** 新建场景时生成唯一 scenarioId(满足后端正则 ^sc-[a-z0-9-]+$,3–128)。
 *  格式: sc-<name-slug>-<6位base36时间戳><3位随机>。
 *  slug 取 name 转小写、非 [a-z0-9] 替换为 -,合并去首尾;为空用 'scenario'。
 *  后端把此 id 作 DB 主键原样采用;撞了返 409,调用方捕获后重生成。 */
function genScenarioId(name: string): string {
  const slug = (name || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '') || 'scenario'
  const ts = Date.now().toString(36).slice(-6)
  const rnd = Math.floor(Math.random() * 36 * 36 * 36).toString(36).padStart(3, '0')
  const id = `sc-${slug}-${ts}${rnd}`
  return id.length > 128 ? id.slice(0, 128) : id
}

// ── 另存为 / 顶栏复制(统一走 CopyTargetDialog 选目标项目)────────────
const saveAsBusy = ref(false)
const copyDialogOpen = ref(false)
/** true = 另存为(保持当前步进);false = 顶栏复制(从第 1 步打开副本) */
const copyKeepStep = ref(false)
const sourceProjectId = computed(() =>
  (scenario.value as { projectId?: number | null } | null)?.projectId ?? 0)

/** 另存为 → 先按可编辑位决定是否冲刷当前草稿,再开 CopyTargetDialog 选
 *  目标项目与副本名(与列表 / 详情页「复制…」同一弹窗、同一套目标规则)。 */
async function saveAs() {
  const id = scenarioId.value
  if (!id || saveAsBusy.value) return
  if ((scenario.value as { projectId?: number | null } | null)?.projectId == null) {
    showError('另存为', undefined, '该场景没有项目归属,无法复制')
    return
  }
  saveAsBusy.value = true
  try {
    // 可编辑:副本 = 最新草稿(先保存原件);只读:直接拷贝服务端版本,
    // 不保存原件(只读成员无写权,运行/复制均按服务端版本)
    if (editable.value && !(await saveDraft(false, false, true))) {
      toast.error('当前草稿保存失败,已中止另存为')
      return
    }
    copyKeepStep.value = true
    copyDialogOpen.value = true
  } finally {
    saveAsBusy.value = false
  }
}

/** CopyTargetDialog confirm:目标项目由用户选,重名 409(name_taken)弹
 *  suggestion 确认重发;成功跳转打开副本(原场景不动)。 */
async function onCopyTargetConfirm(targetProjectId: number, name: string | null) {
  const id = scenarioId.value
  copyDialogOpen.value = false
  if (!id || saveAsBusy.value) return
  const srcPid = (scenario.value as { projectId?: number | null } | null)?.projectId
  if (srcPid == null) {
    showError(copyKeepStep.value ? '另存为' : '复制', undefined, '该场景没有项目归属,无法复制')
    return
  }
  saveAsBusy.value = true
  try {
    let saved: Scenario
    try {
      saved = await store.copyProjectScenario(srcPid, id, targetProjectId, name ?? undefined)
    } catch (e) {
      if (e instanceof ApiError && e.status === 409
          && e.hasCode('name_taken')
          && typeof (e.detail ?? {})?.suggestion === 'string') {
        const suggestion = (e.detail?.suggestion ?? '') as string
        const ok = await confirmAction(
          `已有同名场景。使用「${suggestion}」创建副本?`,
          '重名确认', { type: 'info', confirmButtonText: '使用后缀名' })
        if (!ok) return
        saved = await store.copyProjectScenario(srcPid, id, targetProjectId, suggestion)
      } else {
        throw e
      }
    }
    toast.success(`已创建副本:${saved.meta.name}`)
    router.push(copyKeepStep.value
      ? composerUrl(saved.meta.scenarioId, stepIdx.value + 1)
      : composerUrl(saved.meta.scenarioId))
  } catch (e) {
    showError(copyKeepStep.value ? '另存为' : '复制', undefined, (e as Error).message)
  } finally {
    saveAsBusy.value = false
  }
}

/** silent=true(防抖自动保存路径):失败不弹 toast,指示灯保持「未保存」,
 *  下次编辑重新调度 — 防后端掉线时每 2.5s 弹一次窗。
 *  返回是否成功 — openRunDialog/离开守卫据此决定「中止跑旧版/留在页面」。 */
async function saveDraft(advance = false, manual = true, silent = false): Promise<boolean> {
  // 兜底:只读态一律不落库(所有保存入口最终经此)
  if (!editable.value) {
    if (!silent) toast.warning(readonlyTitle.value)
    return false
  }
  if (!meta.value.name) {
    // scenarioId 不再前端必填校验:新建时自动生成,编辑时由路由回填并锁定。
    toast.warning('请先在 ① 基本信息 中填写 name')
    onStepClick(0)
    return false
  }
  // 保存前 lint(C10/§4.3):不拦截保存,只提醒;自动保存(步进)不弹 toast
  const lintWarns = lintDraft(
    definition.value as Parameters<typeof lintDraft>[0],
    { exemptVars: [...prefilledVars.value] })
  // W11:未接入服务告警(unknown = 别名表未登记;执行按外部处理、不计
  // 入库标准 —— 与保存告警同款非阻断口径,去服务注册登记或接入 plate)。
  const unknownSvcs = unanchoredServices.value.filter(
    (s) => serviceKinds.value[s] === 'unknown')
  if (unknownSvcs.length && manual) {
    lintWarns.push(`服务 ${unknownSvcs.join('、')} 未接入(未登记身份面)——`
      + '执行将按外部服务处理、不计入入库标准;可在「服务注册」'
      + '登记为第三方(external),或接入 plate 做版本管理')
  }
  if (lintWarns.length && manual) {
    toast.warning({ message: `草稿提醒:${lintWarns.join(';')}`, duration: 6000 })
  }
  // 新建场景:生成唯一 id 替换占位 'sc-new'。后端以此 id 作 DB 主键原样采用。
  // 编辑场景:definition.scenarioId 已由 loadScenario 从路由回填,update 时锁定不变。
  if (!scenario.value && definition.value.scenarioId === 'sc-new') {
    definition.value.scenarioId = genScenarioId(meta.value.name)
  }
  // 注册表未水化(加载时 GET /draft 失败)→ 保存前重试拉取:带未水化
  // (空)registry 的整包 PUT 会把存量条目永久冲掉(终审 F2)。重试成功
  // → 按 id 并集合并(失败窗口内本地新增不丢);仍失败 → 中止本次保存 —
  // 手动弹错,自动保存静默返回 false、指示灯保持「未保存」,下次窗口
  // 重试(与后端掉线时自动保存失败同款语义)。
  if (!registryHydrated) {
    try {
      const sid = scenario.value?.meta.scenarioId ?? definition.value.scenarioId
      // 同 loadScenario:旧场景 {} 形状归一,防 fetched.entries 崩
      const fetched = normalizeRegistry(
        (await api.getScenarioDraft(sid)).assertion_registry,
      )
      const localIds = new Set(registry.value.entries.map((e) => e.id))
      // 隔离区(I-01)随合并保留:两侧的 unrecognized 都不丢(原样写回)。
      const mergedUnrecognized = [
        ...(fetched.unrecognized ?? []),
        ...(registry.value.unrecognized ?? []),
      ]
      registry.value = {
        entries: [
          ...fetched.entries.filter((e) => !localIds.has(e.id)),
          ...registry.value.entries,
        ],
        ...(mergedUnrecognized.length ? { unrecognized: mergedUnrecognized } : {}),
      }
      registryHydrated = true
    } catch (e) {
      if (!silent) showError('加载断言注册表', undefined, (e as Error).message)
      return false
    }
  }
  saving.value = true
  saveState.value = 'saving'
  editsDuringSave = false   // 本次保存的编辑快照基线
  try {
    // 容器草稿:definition(plate) + orchestration(平台渲染)+
    // 手配凭证(保存期通道,凭证治理 §3.3 同事务落池;空 = 不发键)
    const draft: ScenarioDraft = {
      definition: definition.value,
      orchestration: orchestration.value,
      assertion_registry: registry.value,
      ui: { fieldStates: uiFieldStates.value },
      ...(authDrafts.value.length ? { authDrafts: authDrafts.value } : {}),
    }
    let result: SaveScenarioResult | undefined
    if (scenario.value) {
      result = await store.saveScenario(scenario.value.meta.scenarioId, draft)
    } else {
      // create:撞 id 时后端返 409 (scenario_id_exists),重生成 id 重试(最多 2 次)。
      // 切片 12:?projectId= 深链 → 项目路径创建(归属 = 路径项目);
      // 无深链 = 缺省归属面(创建者默认私有空间)。
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          result = createProjectId.value != null
            ? await api.createProjectScenario(createProjectId.value, draft)
            : await store.saveScenario(null, draft)
          break
        } catch (e: any) {
          // 收窄到撞号本身(评审 P3-2):/|409/ 会把手配落池的
          // auth_draft_* 409 也当撞号重试 —— 重生成 id 救不了重名,
          // 只会白耗两次重试才把真错 surfacing。
          if (attempt < 2 && /scenario_id_exists/.test(String(e?.message || e))) {
            definition.value.scenarioId = genScenarioId(meta.value.name)
            draft.definition = definition.value
            continue
          }
          throw e
        }
      }
      if (!result) throw new Error('create failed: id 撞号重试耗尽')
    }
    const saved = result.scenario
    scenario.value = saved
    // 保存(含改名)后同步面包屑缓存:顶条即时显示新名,不待刷新
    seedScenarioName(saved.meta.scenarioId, saved.meta.name)
    // 新建首次保存:路由仍停留 /composer/new → 替换为真实 id(F5 安全、
    // URL 可分享;router-view 无 key 不重挂载,内存态原样保留)。
    if (route.params.scenarioId === 'new') {
      router.replace(composerUrl(saved.meta.scenarioId, stepIdx.value + 1))
    }
    // 身份草稿落库:保存结果点名本次新建的身份 → toast + 清草稿 +
    // bump 注册表版本(Canvas registeredAliases 随之刷新)
    if (saved.newAuths?.length) {
      toast.success(`已新建调用身份:${saved.newAuths.join('、')}(已入服务注册)`)
      authDrafts.value = []
      store.bumpRegistryRev()
    }
    // 决策 1 登记闸 audit 态:X-Identity-Warnings 头点名未登记引用 ——
    // 保存已放行,黄条指引登记(阶段 0 载体的前端收口;enforce 态保存
    // 直接 422 到不了这)
    if (result.identityWarnings.length) {
      toast.warning({
        message: `未登记引用(已按 audit 放行):${result.identityWarnings.join('、')}`
          + ' — 请到「服务注册」登记条目,或改绑已有条目',
        duration: 8000,
      })
    }
    // 阶段 3 同 base 闸 audit 态:X-Identity-Base-Warnings 头点名跨 base
    // 引用 —— 保存已放行,黄条指引改绑(与存在性告警各自独立,互不吞并)
    if (result.baseWarnings.length) {
      toast.warning({
        message: `跨源引用(已按 audit 放行):`
          + result.baseWarnings.map((r0) =>
            `${r0.identity}(${r0.identityBase})@步骤${r0.index + 1}[${r0.service}]`).join('、')
          + ' — 条目与所在步骤服务不同源,请改绑同源条目',
        duration: 8000,
      })
    }
    // 服务引用注册化 audit 态(架构终态):未注册键 + 待迁移声明 ——
    // 保存已放行,黄条指引进注册/部署表;enforce 态保存直接 422 到不了这
    if (result.serviceWarnings.unregistered.length
        || result.serviceWarnings.declaredUrls.length) {
      const parts: string[] = []
      if (result.serviceWarnings.unregistered.length) {
        parts.push(`未注册服务键:${result.serviceWarnings.unregistered.join('、')}`)
      }
      if (result.serviceWarnings.declaredUrls.length) {
        parts.push(`内嵌地址声明待迁移:${result.serviceWarnings.declaredUrls.join('、')}`)
      }
      toast.warning({
        message: parts.join(';') + ' — 服务请到「服务注册」登记,地址配置到部署表(按环境)',
        duration: 8000,
      })
    }
    // 新建场景后拉一次数据集列表(空列表,但保持状态一致)
    if (!dataSets.value.length) await loadDataSets()
    lastSavedAt.value = new Date()
    if (!editsDuringSave) {
      dirty.value = false
      saveState.value = 'clean'
    } else {
      saveState.value = 'dirty'   // 保存中又有编辑:不清 dirty,防抖续存
    }
    if (advance) {
      onStepClick(Math.min(STEPS.length - 1, stepIdx.value + 1))
    }
    return true
  } catch (e) {
    if (!silent) showError('保存', undefined, (e as Error).message)
    return false
  } finally {
    saving.value = false
  }
}

async function onToggleStar() {
  if (!scenario.value) return
  try {
    await store.toggleStar(scenario.value.meta.scenarioId, !scenario.value.starred)
    scenario.value = { ...scenario.value, starred: !scenario.value.starred }
  } catch (e) {
    showError('操作', undefined, (e as Error).message)
  }
}

function onDuplicate() {
  if (!scenario.value || saveAsBusy.value) return
  const srcPid = (scenario.value as { projectId?: number | null } | null)?.projectId
  if (srcPid == null) {
    showError('复制', undefined, '该场景没有项目归属,无法复制')
    return
  }
  copyKeepStep.value = false
  copyDialogOpen.value = true
}

/** 「返回场景库」/删除完成的落点:**项目优先**(动线评审中#4,修前恒默认
 *  私有空间 —— 团队项目用户返回后落在私有空间,误以为场景消失):场景
 *  有归属项目(详情回包 projectId,普通/私有空间都算)→ 归属项目的
 *  scenarios 模块页;新建态带 ?projectId= 深链 → 目标项目;无归属 →
 *  默认私有空间(运行时解析,解析不到回落项目列表)。无权进那个项目时
 *  路由自己会落 403/重定向,不在这里猜权限。 */
async function goScenarioList(): Promise<void> {
  const pid = workingProjectId.value
  if (pid != null && (scenario.value != null || createProjectId.value != null)) {
    await router.push(`/projects/${pid}/scenarios`)
    return
  }
  await router.push(await privateSpaceModuleUrl('scenarios'))
}

async function onDelete() {
  if (!scenario.value) return
  const ok = await confirmAction(
    `确定删除场景 "${scenario.value.meta.name}"? 此操作不可恢复。`,
    '删除场景',
    // 不可恢复的删除 → 红色确认(原本靠已弃用的 confirmButtonClass,改传 danger)
    { type: 'warning', danger: true, confirmButtonText: '删除', cancelButtonText: '取消' },
  )
  if (!ok) return // 用户取消或 ESC 关闭
  try {
    await store.removeScenario(scenario.value.meta.scenarioId)
    toast.success('已删除')
    await goScenarioList()
  } catch (e) {
    showError('删除', undefined, (e as Error).message)
  }
}

async function onPreview() {
  if (!meta.value.name) {
    toast.warning('请先填写 name')
    return
  }
  // 新建场景:预校验也要发真实 id 给 plate /convert(替换占位 'sc-new')。
  if (!scenario.value && definition.value.scenarioId === 'sc-new') {
    definition.value.scenarioId = genScenarioId(meta.value.name)
  }
  saving.value = true
  try {
    const draft: ScenarioDraft = {
      definition: definition.value,
      orchestration: orchestration.value,
    }
    const res = await api.previewPlateDraft(draft)
    if (res.ok) {
      toast.success('Plate 预校验通过 ✓')
    } else {
      toast.warning(`Plate 校验失败: ${res.errors?.length || 0} 个错误`)
    }
  } catch (e) {
    showError('预校验', undefined, (e as Error).message)
  } finally {
    saving.value = false
  }
}

async function onRunConfirm(
  dataSetSelection: DataSetSelection[],
  opts: RunConfirmOpts,
) {
  if (!scenario.value) {
    toast.warning('请先保存草稿')
    return
  }
  runDispatching.value = true
  conflicts.value = []
  lastRunError.value = null
  lastRunErrorCode.value = null
  try {
    // RunRequest 装配收编在 useRunAssembly.dispatch(spec §6 配方键);
    // 本页只保留 composer 专属的后半段:toast + 关窗 + 800ms 导航延时
    // (runDispatching 保持 true 防确认键在窗口内双发)。
    const resp = await dispatchRunAssembly(dataSetSelection, opts)
    lastRunId.value = resp.runId
    toast.success(`运行已发起: ${resp.runId}`)
    // C6:调试执行 → 直达调试台(会话由后端持有,事件/输出/命令经代理)
    if (opts.debug && resp.executionId) {
      closeRunDialog()
      runDispatching.value = false
      void router.push(`/executions/${resp.executionId}/debug`)
      return
    }
    // 同走 closeRunDialog(而非只置 runDialogOpen):关窗同时清深链预选
    // initialSchemeId,否则下一次从「运行」入口打开会复活旧的深链预选
    // (Ruling 12 同款语义)。失败路径不关窗(原样保留错误态,可重试)。
    closeRunDialog()
    // Jump straight to the execution detail page. Older backends don't
    // return executionId — fall back to the list. runDispatching stays
    // true until navigation so the confirm button can't double-fire in
    // the 800ms toast window.
    runNavTimer = setTimeout(() => {
      runNavTimer = null
      runDispatching.value = false
      if (resp.executionId != null) router.push(executionUrl(resp.executionId))
      else router.push('/executions')
    }, 800)
  } catch (e) {
    lastRunError.value = (e as Error).message
    if (e instanceof ApiError && e.code === 'participant_override_conflict') conflicts.value = conflictRows(e.detail)
    lastRunErrorCode.value = e instanceof ApiError ? String(e.code) : null
    if (e instanceof ApiError && e.code === 'precheck_input_changed') {
      // 新版交互契约(改造计划 S05 / S08):后端在副作用之前拒的 —— 弹窗里按最新内容
      // 重检并单说一句(面板的结论条),不说成「运行失败」
      toast.info('预检之后输入有变化,没有发起 — 已按最新内容重新检查,通过后再确认一次')
    } else {
      showError('运行', undefined, (e as Error).message)
    }
    runDispatching.value = false
  }
}

/** 另存为方案(仅默认方案态):装配体 POST createRunScheme(重名 409)
 *  → 重取整表替换 runSchemes(新数组引用 → 面板绑定 watch 重置默认态
 *  绑定 = 已知 deferred 行为,接受)。失败弹错不关弹窗(409 重名等
 *  用户改名即可重试)。 */
async function onSaveAsScheme(body: Omit<SchemeV2, 'schemeId' | 'isDefault'>) {
  // 新建场景首次保存后路由仍停留 /composer/new — 路由参数不可作场景 id
  // (POST /api/scenarios/new/run-schemes 会 404);用持久化 scenario 的真实 id。
  if (!scenario.value) {
    toast.warning('场景尚未保存 — 请先保存场景,再另存为方案')
    return
  }
  if (!editable.value) {
    toast.warning('当前为只读,不可另存为方案')
    return
  }
  try {
    await saveAsSchemeViaAssembly(body)
    toast.success(`方案「${body.name}」已另存`)
  } catch (e) {
    showError('另存为方案', undefined, (e as Error).message)
  }
}
</script>

<style scoped>
/* ═══════ Shell ═══════ */
.composer-shell {
  min-height: 100vh;
  background: linear-gradient(180deg, var(--proof-subtle) 0%, var(--proof-subtle) 100%);
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'PingFang SC', sans-serif;
  color: var(--proof-text);
  display: flex;
  flex-direction: column;
}

/* ═══════ Top action bar ═══════ */
.topbar {
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: saturate(180%) blur(1.25rem);
  border-bottom: 1px solid var(--proof-border);
  position: sticky;
  top: 0;
  z-index: 50;
}
.topbar-inner {
  display: flex; align-items: center; gap: 0.75rem;
  padding: 0.625rem clamp(1rem, 3vw, 3rem);
  max-width: min(100%, 112.5rem);
  margin: 0 auto;
}
.back-btn {
  width: 2.25rem; height: 2.25rem;
  display: flex; align-items: center; justify-content: center;
  background: transparent; border: 1px solid var(--proof-border); border-radius: 0.5rem;
  color: var(--proof-muted); cursor: pointer; transition: all 0.15s;
}
.back-btn:hover { background: var(--proof-subtle); color: var(--proof-text); }

.title-block { flex: 1; min-width: 0; }
.crumb {
  display: flex; align-items: center; gap: 0.375rem;
  font-size: 0.75rem; color: var(--proof-muted);
  margin-bottom: 0.125rem;
}
.crumb span { cursor: pointer; transition: color 0.15s; }
.crumb span:hover { color: var(--proof-primary); }
.scenario-id { color: var(--proof-text); font-weight: 600; }
.title {
  margin: 0; font-size: 1.125rem; font-weight: 700; color: var(--proof-text);
  display: flex; align-items: center; gap: 0.5rem;
}
.star-pill {
  display: inline-flex; align-items: center; gap: 0.25rem;
  background: linear-gradient(135deg, var(--proof-light-warning) 0%, var(--proof-light-warning) 100%);
  color: #fff; font-size: 0.6875rem; font-weight: 600;
  padding: 0.125rem 0.5rem; border-radius: 62.4375rem;
}
/* 过期场景:标题置灰 + 灰 pill(与收藏金 pill 同构、语义相反) */
.title.expired { color: var(--color-text-tertiary); }
.expire-pill {
  display: inline-flex; align-items: center; gap: 0.25rem;
  background: var(--soft-neutral-bg); border: 1px solid var(--color-border-tertiary);
  color: var(--color-text-secondary); font-size: 0.6875rem; font-weight: 600;
  padding: 0.125rem 0.5rem; border-radius: 62.4375rem;
}

.topbar-actions { display: flex; align-items: center; gap: 0.5rem; }

.ro-pill { font-size: 0.75rem; padding: 0.125rem 0.625rem; border-radius: 62.4375rem; background: rgb(var(--proof-rgb-muted) / 10%); color: var(--color-text-strong); }
.save-state {
  display: flex; align-items: center; gap: 0.375rem;
  padding: 0.375rem 0.75rem;
  background: var(--proof-subtle); border-radius: 62.4375rem;
  font-size: 0.75rem; color: var(--proof-muted);
  margin-right: 0.5rem;
}
.save-state .dot {
  width: 0.5rem; height: 0.5rem; border-radius: 50%;
  background: var(--proof-light-passed); transition: all 0.2s;
}
.save-state.saving .dot { background: var(--proof-light-warning); animation: pulse 1s infinite; }
.save-state.dirty .dot { background: var(--proof-light-failed); }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }

.icon-btn {
  width: 2.25rem; height: 2.25rem;
  display: flex; align-items: center; justify-content: center;
  background: transparent; border: 1px solid var(--proof-border); border-radius: 0.5rem;
  color: var(--proof-muted); cursor: pointer; transition: all 0.15s;
}
.icon-btn:hover { background: var(--proof-subtle); color: var(--proof-text); }
.icon-btn.active { color: var(--proof-warning); border-color: rgb(var(--proof-rgb-warning) / 0.4); background: var(--proof-warning-bg); }
.icon-btn.danger:hover { color: var(--proof-failed); border-color: rgb(var(--proof-rgb-failed) / 0.4); background: var(--proof-failed-bg); }

.divider { width: 0.0625rem; height: 1.5rem; background: var(--proof-border); margin: 0 0.25rem; }

.primary-btn {
  display: inline-flex; align-items: center; gap: 0.375rem;
  background: linear-gradient(135deg, var(--proof-light-primary) 0%, var(--proof-light-primary) 100%);
  color: #fff; border: none; border-radius: 0.5rem;
  padding: 0.5rem 1rem; font-size: 0.8125rem; font-weight: 600;
  cursor: pointer; transition: all 0.15s;
  box-shadow: 0 1px 2px rgb(var(--proof-rgb-primary) / 0.2);
}
.primary-btn:hover { transform: translateY(-0.0625rem); box-shadow: 0 4px 12px rgb(var(--proof-rgb-primary) / 0.3); }
.primary-btn:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
.primary-btn.outline { background: var(--c-surface); color: var(--proof-primary); border: 1px solid rgb(var(--proof-rgb-primary) / 0.4); box-shadow: none; }
.primary-btn.outline:hover { background: var(--proof-selected); }
.spin { animation: spin 0.8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.ghost-btn {
  display: inline-flex; align-items: center; gap: 0.375rem;
  background: transparent; border: 1px solid var(--proof-border); border-radius: 0.5rem;
  padding: 0.5rem 0.875rem; font-size: 0.8125rem; color: var(--proof-muted);
  cursor: pointer; transition: all 0.15s;
}
.ghost-btn:hover { background: var(--proof-subtle); color: var(--proof-text); }
.ghost-btn:disabled { opacity: 0.4; cursor: not-allowed; }

/* ═══════ Stepper (4 步) ═══════ */
.stepper-bar {
  background: var(--c-surface);
  border-bottom: 1px solid var(--proof-border);
  position: sticky; top: 3.75rem; z-index: 40;
}
.stepper-inner {
  --pad: clamp(1rem, 3vw, 3rem);
  --dot-offset: 2rem; /* step padding-left (16) + dot 半径 (16) */
  position: relative;
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 0;
  padding: 1rem var(--pad);
  max-width: min(100%, 112.5rem); margin: 0 auto;
}
/* 贯穿整行的连续横线 — 用 --progress CSS 变量驱动已完成 vs 未完成的渐变 */
.stepper-inner::before {
  content: '';
  position: absolute;
  left: calc(var(--pad) + var(--dot-offset));
  right: calc(var(--pad) + var(--dot-offset));
  top: 50%;
  height: 0.125rem;
  transform: translateY(-50%);
  background: linear-gradient(
    to right,
    var(--proof-passed) 0%,
    var(--proof-passed) var(--progress, 0%),
    var(--proof-border) var(--progress, 0%),
    var(--proof-border) 100%
  );
  z-index: 0;
  pointer-events: none;
}
.step {
  position: relative;
  display: flex; align-items: center; gap: 0.75rem;
  padding: 0.75rem 1rem;
  cursor: pointer;
  transition: all 0.15s;
  z-index: 1;
}
.step:hover { background: var(--proof-subtle); }
.step-dot {
  width: 2rem; height: 2rem;
  display: flex; align-items: center; justify-content: center;
  border-radius: 50%;
  background: var(--soft-neutral-bg); color: var(--color-text-tertiary);
  font-weight: 700; font-size: 0.875rem;
  transition: all 0.2s;
  flex-shrink: 0;
}
.step-label { font-size: 0.875rem; font-weight: 600; color: var(--proof-text); }
.step-hint { font-size: 0.6875rem; color: var(--color-text-tertiary); margin-top: 0.0625rem; }
.step.active { background: linear-gradient(135deg, var(--proof-selected) 0%, var(--proof-selected) 100%); border-radius: 0.75rem; }
.step.active .step-dot { background: linear-gradient(135deg, var(--proof-light-primary) 0%, var(--proof-light-primary) 100%); color: #fff; box-shadow: 0 2px 8px rgb(var(--proof-rgb-primary) / 0.3); }
.step.active .step-label { color: var(--proof-primary); }
.step.done .step-dot { background: var(--proof-light-passed); color: #fff; }
.step.done .step-label { color: var(--proof-passed); }

/* ═══════ Body ═══════ */
.body {
  flex: 1;
  padding: 1.75rem clamp(1rem, 3vw, 3rem) 7.5rem;
  max-width: min(100%, 112.5rem);
  width: 100%;
  margin: 0 auto;
  box-sizing: border-box;
}

/* ═══════ Footer nav-bar ═══════ */
.footer {
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: saturate(180%) blur(1.25rem);
  border-top: 1px solid var(--proof-border);
  position: sticky; bottom: 0; z-index: 30;
  box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.04);
}
.footer-inner {
  display: flex; align-items: center; gap: 0.75rem;
  padding: 0.75rem clamp(1rem, 3vw, 3rem);
  max-width: min(100%, 112.5rem); margin: 0 auto;
}
.footer-center {
  flex: 1; display: flex; gap: 0.5rem; justify-content: center;
}

/* ── 步骤编辑回顶按钮:玻璃质感,hover 渐变上浮;锚定 step 信息卡左缘 ──
   分解:50% - min(50vw,900px) = 0(视口≤1800,body 满宽)或 (vw-1800)/2
   (body 限宽 1800 居中)+ clamp(.body 右内边距)→ 内容右缘;
   + 252px = col-info(300)+ 列距 16 − 按钮宽 44 − 20px 手调右移 → 按钮左缘
   在 step 信息卡左边线右侧 20px(探入卡内)。≤1280 三栏塌缩(信息面板下移)锚点失效,退回贴边。
   el-backtop 把 right 写进 inline style,须 !important 压制。 */
.backtop-btn {
  position: fixed;
  bottom: 4.75rem;
  z-index: 100;
  right: calc(50% - min(50vw, 56.25rem) + clamp(1rem, 3vw, 3rem) + 15.75rem) !important;
  width: 2.75rem;
  height: 2.75rem;
  border-radius: 0.75rem;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: saturate(180%) blur(0.75rem);
  border: 1px solid var(--proof-border);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  color: var(--proof-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.2s ease, color 0.2s ease,
    box-shadow 0.2s ease, transform 0.2s ease;
}
.backtop-btn:hover {
  background: linear-gradient(135deg, var(--proof-light-primary), var(--proof-light-primary));
  color: #fff;
  border-color: transparent;
  box-shadow: 0 6px 20px rgb(var(--proof-rgb-primary) / 0.35);
  transform: translateY(-0.125rem);
}
@media (max-width: 1280px) {
  .backtop-btn { right: 1.75rem !important; }
}

/* ═══════ Slide transition ═══════ */
.slide-enter-active, .slide-leave-active {
  transition: all 0.25s ease-out;
}
.slide-enter-from { opacity: 0; transform: translateY(0.5rem); }
.slide-leave-to { opacity: 0; transform: translateY(-0.5rem); }

/* System-mismatch warning */
.system-warn {
  display: flex; align-items: center; gap: 0.5rem;
  background: var(--proof-warning-bg); border: 1px solid rgb(var(--proof-rgb-warning) / 0.4); border-left: 4px solid var(--proof-warning);
  color: var(--proof-warning); padding: 0.625rem 1rem; margin: 0.5rem 1.5rem;
  border-radius: 0.5rem; font-size: 0.8125rem;
}
.system-warn svg { color: var(--proof-warning); flex-shrink: 0; }
.system-warn strong { color: var(--proof-warning); }

/* D-1(§7.11):被引用 / 公共场景常驻横幅(与 system-warn 同款形态) */
.live-edit-banner {
  background: var(--proof-warning-bg); border: 1px solid rgb(var(--proof-rgb-warning) / 0.4); border-left: 4px solid var(--proof-warning);
  color: var(--proof-warning); padding: 0.5rem 1rem; margin: 0.5rem 1.5rem;
  border-radius: 0.5rem; font-size: 0.78125rem;
}

/* ── 常量池 rail(步骤 0-2 右栏,body-split 布局;步骤 3 挂 Canvas col-info)── */
/* gap 16px 对齐 ①-③ 页 .c-page 卡片间隔(常量池 rail 与主内容同节奏) */
.body-split {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1rem;
  height: 100%;
  min-height: 0;
}
/* 只读态:编辑区整块淡化、不吃指针(连同 inert);滚轮落在它上面照常滚页面 */
.body-split.is-readonly { opacity: 0.75; pointer-events: none; }
.body-split.with-rail {
  grid-template-columns: minmax(0, 1fr) minmax(15rem, 18.75rem);
  /* 整体限宽 1280(c-page 上限)+16(间隔)+300(rail 上限)并居中:
     主单元恰为 1280 → c-page 撑满,rail 以精确 16px 贴主卡;
     否则 c-page 在更宽单元里居中,卡与 rail 之间夹 ~54px 死白 */
  max-width: 99.75rem;
  margin: 0 auto;
}
.body-main { min-width: 0; min-height: 0; }
.pool-rail {
  position: sticky;
  top: 0.5rem;
  align-self: start;
  max-height: calc(100vh - 1rem);
  overflow: auto;
}
@media (max-width: 1280px) {
  .body-split.with-rail { grid-template-columns: minmax(0, 1fr); }
  .pool-rail { position: static; max-height: none; }
}
</style>
