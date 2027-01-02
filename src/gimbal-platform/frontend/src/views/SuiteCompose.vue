<!-- SuiteCompose.vue — 新建/改结构画布(原型 10–13;第 4 步)。
     最小闭环:拖入(抽屉 → 画布/节点/前后置条)、连线(节点右侧圆点
     拉到目标)、环拒绝(就地提示)、结构状态条(五条规则实时推断);
     右侧检查器复用 UnitSettings;「完成编排」命名转正并落管理页。
     规则:打开 /suites/new 不落库,首次拖入创建草稿并换 URL;
     已有对象按详情能力位 edit 决定可否编辑(edit 为假或缺失 = 只读态:
     留在画布整页禁用并提示,出口到管理页 —— 授权体系切片 2c 前是直接
     重定向);新建对象以首次落库成功(目标项目创建门在 POST /suites)为
     可编辑;加载失败保持不可编辑、不重定向。 -->
<template>
  <div v-if="loaded" class="scp" data-testid="suite-compose">
    <!-- 加载失败:不可编辑、不重定向(不给假空态) -->
    <div v-if="loadFailed" class="scp-loadfail bad" data-testid="suite-compose-load-error">
      Suite 加载失败。
      <button type="button" data-testid="suite-compose-retry" @click="loadExisting()">重试</button>
      <RouterLink :to="suitesListTo">返回场景集</RouterLink>
    </div>
    <!-- 只读态提示(与方案工作台、编排器同一口径:整页禁用并给提示) -->
    <p v-if="readonly" class="scp-ro" role="status" data-testid="suite-compose-readonly">
      只读:当前权限不可修改这个场景集的结构。
      <RouterLink :to="`/suites/${suiteId}`" data-testid="suite-compose-ro-manage">去管理页查看</RouterLink>
    </p>
    <!-- 页头:草稿名可改;试跑选中段 + 完成编排(原型 12/13) -->
    <header class="scp-head">
      <div class="scp-head-main">
        <PageBack :to="suitesListTo" label="Suite" testid="suite-compose-back" />
        <div class="scp-title-row">
          <span class="icon-badge" aria-hidden="true"><SlibIcon name="stack" :size="15" /></span>
          <input
            v-model="name"
            class="scp-name"
            aria-label="Suite 名称"
            data-testid="suite-compose-name"
            :disabled="readonly"
            @change="onNameChange"
          />
          <span class="scp-save">{{ saveText }}</span>
        </div>
      </div>
      <div class="scp-actions">
        <button
          type="button"
          class="scp-ghost"
          data-testid="suite-compose-tryrun"
          :disabled="!canTryRun || readonly || running || saveState === 'saving'"
          :title="canTryRun ? '运行所选单元及其全部上游' : '先在画布选中一个单元'"
          @click="tryRunSelected"
        >试跑选中段</button>
        <button
          type="button"
          class="scp-primary"
          data-testid="suite-compose-finish"
          :disabled="!mainIds.length || readonly"
          @click="openFinish"
        >完成编排</button>
      </div>
    </header>

    <!-- 只读态:画布 / 抽屉 / 检查器整块 inert(指针、键盘都进不去),
         pointer-events 一并关掉 —— 滚轮落在它上面照常滚页面 -->
    <div
      class="scp-cols"
      :class="{ 'is-readonly': readonly }"
      :inert="readonly || undefined"
      :aria-disabled="readonly || undefined"
    >
      <!-- 左:场景抽屉(复用管理页组件) -->
      <ScenarioDrawer :member-ids="memberIdSet" @add="onDrawerAdd" />

      <!-- 中:前置条 / 画布 / 后置条 / 结构状态条 -->
      <section class="scp-center" aria-label="编排画布">
        <div
          class="scp-strip"
          data-testid="suite-compose-before"
          @dragover.prevent
          @drop.prevent="onStripDrop($event, 'before')"
        >
          <span class="scp-strip-title">前置区</span>
          <span class="scp-strip-hint">把节点拖进来就成为 setup,先于整个主体执行</span>
          <span v-for="sid in beforeIds" :key="sid" class="scp-strip-chip">
            <span class="mono">{{ refOf(sid) }}</span>{{ nameOf(sid) }}
            <button type="button" aria-label="移除前置" @click="removeMember(sid)">×</button>
          </span>
        </div>

        <div class="scp-canvas" @dragover.prevent @drop.prevent="onCanvasDrop">
          <VueFlow
            :nodes="flowNodes"
            :edges="flowEdges"
            :nodes-connectable="true"
            :min-zoom="0.3"
            :max-zoom="1"
            fit-view-on-init
            @connect="onConnect"
            @node-drag-stop="onDragStop"
            @node-click="onNodeClick"
            @edge-click="onEdgeClick"
            @pane-click="clearSelection"
          >
            <template #node-unit="p">
              <div
                class="scu" :class="{ sel: selection?.kind === 'unit' && selection.id === p.id }"
                :data-testid="`suite-compose-node-${p.id}`"
                @drop.stop.prevent="onNodeDrop($event, String(p.id))"
              >
                <span class="scu-ref mono">{{ p.data.ref }}</span>
                <span class="scu-name">{{ p.data.name }}</span>
                <Handle type="target" :position="Position.Left" class="scu-handle-in" />
                <Handle type="source" :position="Position.Right" class="scu-handle" />
              </div>
            </template>
            <template #node-slot="p">
              <div
                class="scs" :data-testid="`suite-compose-slot-${p.id}`"
                @drop.stop.prevent="onSlotDrop($event, String(p.id))"
              >
                <span class="scs-label">{{ p.data.label }}</span>
                <button type="button" class="scs-x" aria-label="移除空位" @click.stop="removeSlot(String(p.id))">×</button>
                <Handle type="target" :position="Position.Left" class="scu-handle-in" />
                <Handle type="source" :position="Position.Right" class="scu-handle" />
              </div>
            </template>
            <template #node-start="p">
              <div class="scstart" data-testid="suite-compose-start">{{ p.data.label }}</div>
            </template>
          </VueFlow>
          <div v-if="!mainIds.length && !slots.length" class="scp-empty" data-testid="suite-compose-empty">
            <strong>把入口场景拖到这里</strong>
            <span>通常是登录、准备数据这类第一步</span>
          </div>
          <div v-if="cycleMsg" role="status" class="scp-cycle" data-testid="suite-compose-cycle">{{ cycleMsg }}</div>
        </div>

        <div
          class="scp-strip"
          data-testid="suite-compose-after"
          @dragover.prevent
          @drop.prevent="onStripDrop($event, 'after')"
        >
          <span class="scp-strip-title">后置区</span>
          <span class="scp-strip-hint">teardown,主体失败也执行</span>
          <span v-for="sid in afterIds" :key="sid" class="scp-strip-chip">
            <span class="mono">{{ refOf(sid) }}</span>{{ nameOf(sid) }}
            <button type="button" aria-label="移除后置" @click="removeMember(sid)">×</button>
          </span>
        </div>

        <!-- 结构状态条:模式由结构推断(五条规则) -->
        <div class="scp-status" role="status" data-testid="suite-compose-status">
          <span class="scp-status-label">当前结构</span>
          <span class="scp-mode-chip">{{ MODE_LABEL[inference.mode] }}</span>
          <span class="mono scp-stats">{{ statsText }}</span>
          <span class="scp-why">{{ inference.reason }}</span>
          <button
            type="button" class="scp-q" aria-label="四种结构说明"
            data-testid="suite-compose-guide" @click="guideOpen = true"
          >?</button>
        </div>
      </section>

      <!-- 右:检查器(空态三步引导 / 选中单元 / 选中连线) -->
      <aside class="scp-rail" aria-label="检查器">
        <template v-if="!selection">
          <h2 class="scp-rail-title">三个动作搭一个 Suite</h2>
          <ol class="scp-steps">
            <li><b>拖入</b>:左侧场景拖到画布,成为一个单元</li>
            <li><b>连线</b>:从节点右侧圆点拉到下一个节点,表示「它跑完再跑这个」</li>
            <li><b>不连</b>:互不相连的单元彼此独立</li>
          </ol>
          <p class="scp-rail-note">不用先选模式:画出来的结构就是模式,底部状态条会实时告诉你。</p>
          <button type="button" class="scp-linklike" @click="guideOpen = true">四种结构分别是什么 →</button>
        </template>

        <template v-else-if="selection.kind === 'edge'">
          <span class="scp-rail-cap">选中连线</span>
          <div class="scp-sel-title mono">{{ selEdgeText }}</div>
          <p class="scp-rail-note">删除连线即移除这条 needs 依赖;单元保留。</p>
          <button
            type="button" class="scp-danger"
            data-testid="suite-compose-del-edge" @click="removeSelectedEdge"
          >删除这条连线</button>
        </template>

        <template v-else>
          <span class="scp-rail-cap">选中单元</span>
          <div class="scp-sel-title">{{ nameOf(selUnitId) }}</div>
          <div class="scp-sel-sid mono">{{ selUnitId }}</div>
          <label class="scp-field">别名 ref
            <input
              v-model="refDraft" class="mono scp-ref-in"
              data-testid="suite-compose-ref" @change="onRefChange"
            />
          </label>
          <div class="scp-field"><span class="scp-field-label">依赖</span>{{ needsText }}</div>
          <UnitSettings
            :member="selMember" :unit="units[selUnitId] || {}"
            :orchestrate="inference.mode === 'compose'"
            :schemes="schemeList" :dataset-rows="datasetRows" :loading="schemesLoading"
            :failed="schemesFailed" @retry="onRetrySchemes"
            @patch="(p) => onUnitPatch(selUnitId, p)"
          />
          <button
            type="button" class="scp-danger"
            data-testid="suite-compose-remove" @click="removeMember(selUnitId)"
          >从画布移除</button>
        </template>
      </aside>
    </div>

    <!-- 四种结构说明(原型 11) -->
    <StructureGuideDialog
      v-model="guideOpen"
      @start-skeleton="placeSkeleton"
      @dont-show-again="rememberGuideOff"
    />

    <!-- 试跑/完成后的预检(原型 30,复用);凭证看协作资格(runProjectId),
         执行配置看真实归属(suiteProjectId,第五轮 P1-01:私有空间也贯通) -->
    <SuiteRunPreflight
      :open="preflightOpen" :suite-id="suiteId ?? 0" :project-id="runProjectId"
      :exec-project-id="suiteProjectId"
      :scope="runScope" :running="running"
      @update:open="preflightOpen = $event"
      @close="preflightOpen = false"
      @run="onPreflightRun"
      @locate="onLocate"
    />

    <!-- 完成编排(原型 13 面板) -->
    <Teleport to="body">
      <Transition name="pop">
  <div v-if="finishOpen" class="scp-fmask" data-testid="suite-compose-finish-mask" @click.self="finishOpen = false">
        <div role="dialog" aria-labelledby="scp-fin-title" class="scp-finish">
          <h2 id="scp-fin-title">完成编排</h2>
          <label class="scp-field">名称
            <input v-model="finishName" data-testid="suite-compose-finish-name" />
          </label>
          <span v-if="finishNameErr" class="scp-ferr">{{ finishNameErr }}</span>
          <label class="scp-field">描述(可选)
            <input v-model="finishDesc" placeholder="这组场景验证什么" data-testid="suite-compose-finish-desc" />
          </label>
          <div class="scp-fsummary" data-testid="suite-compose-finish-summary">{{ finishSummary }}</div>
          <div v-if="finishCheck" class="scp-fcheck" :class="{ bad: finishCheckErr > 0 }">{{ finishCheck }}</div>
          <fieldset class="scp-fafter">
            <legend>保存后</legend>
            <label><input v-model="finishAfter" type="radio" value="manage" />进入管理页</label>
            <label><input v-model="finishAfter" type="radio" value="run" />立即运行(先过预检)</label>
          </fieldset>
          <div class="scp-facts">
            <button type="button" class="scp-ghost" @click="finishOpen = false">继续编辑</button>
            <button
              type="button" class="scp-primary"
              data-testid="suite-compose-finish-save" :disabled="finishing"
              @click="saveFinish"
            >保存</button>
          </div>
        </div>
      </div>
    </Transition>
    </Teleport>
  </div>
  <div v-else class="scp-loading">加载中…</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Handle, Position, VueFlow } from '@vue-flow/core'
import type { Connection, Edge, Node, NodeDragEvent } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import { useAuthStore } from '@/stores/auth'
import {
  createSuite, getSuite, patchSuite, putSuiteComposition, runSuite,
  suiteErrDetail, validateSuite,
  type MemberRole, type SuiteModeConfig, type SuiteUnitConfig,
  type SuiteCapabilities,
} from '@/api/suites'
import { suiteCaps } from '@/utils/rowActions'
import { privateSpaceModuleUrl } from '@/api/projects'
import { ApiError } from '@/api/http'
import { executionsBatchUrl } from '@/utils/links'
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'
import {
  MODE_LABEL, canvasEdgesFromSuite, edgeMakesCycle, estimateOrchRuns,
  inferStructure, orderByStructure,
} from '@/utils/suiteStructure'
import { useSuiteSchemes } from '@/composables/useSuiteSchemes'
import { useLeaveGuard } from '@/composables/useLeaveGuard'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ParticipantOverride } from '@/api/runs'
import ScenarioDrawer from '@/components/suites/ScenarioDrawer.vue'
import PageBack from '@/components/chrome/PageBack.vue'
import SlibIcon from '@/components/scenario-lib/SlibIcon.vue'
import UnitSettings from '@/components/suites/UnitSettings.vue'
import StructureGuideDialog from '@/components/suites/StructureGuideDialog.vue'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'

const GUIDE_OFF_KEY = 'suite-compose-guide-off'
const AUTOSAVE_MS = 800

const route = useRoute()
const router = useRouter()

/** 新建画布深链 /suites/new 经路由别名 :id(new) 进来 —— 该态 params.id
 *  是字面量 'new' 而非库内 id;归一为 null = 未落库(别名须声明与
 *  /suites/:id/compose 同名的必填参数,见 router/index.ts)。 */
function routeSuiteId(): number | null {
  const raw = route.params.id
  return raw === undefined || raw === 'new' ? null : Number(raw)
}

// ── 状态 ────────────────────────────────────────────────────────
const loaded = ref(false)
/** 两态可编辑位:已有对象 = 详情能力位 edit;新建对象 = 首次落库成功(目标项目
 *  创建门在 POST /suites,与手工新建同码)。所有保存入口最终由 save() 按它兜底。 */
const editable = ref(false)
const loadFailed = ref(false)
const suiteId = ref<number | null>(routeSuiteId())
const rev = ref(0)
const isDraft = ref(true)
const name = ref('未命名 Suite')
const description = ref('')
const visibility = ref('private')
const members = ref<{ scenarioId: string; role: MemberRole }[]>([])
const units = ref<Record<string, SuiteUnitConfig>>({})
/** 主体连线:consumer → [producer…](保存时按模式落 needs 或成员顺序)。 */
const edges = ref<Record<string, string[]>>({})
/** 画布节点坐标(mode_config.canvas 持久化;新单元自动布局)。 */
const positions = ref<Record<string, { x: number; y: number }>>({})
const memberNames = ref<Record<string, string>>({})
/** 骨架空位(原型 11「用这个结构开始」):纯本地,不落库。 */
const slots = ref<{ id: string; label: string; x: number; y: number }[]>([])
const slotEdges = ref<string[]>([])
const selection = ref<{ kind: 'unit' | 'edge'; id: string } | null>(null)
const cycleMsg = ref('')
const guideOpen = ref(false)
const preflightOpen = ref(false)
const running = ref(false)
const runScope = ref<{ only: string[] }>()
/** 「← Suite」/「返回场景集」的落点:**项目优先**(动线评审中#4,修前恒
 *  默认私有空间 —— 团队项目用户返回后落在私有空间,误以为场景集消失):
 *  详情带 projectId(普通/私有空间都算归属)→ 归属项目的 suites 模块页;
 *  没有(旧回包/解析失败)才落默认私有空间(运行时解析,解析不到回落
 *  项目列表)。与 SuiteManage 的 suitesBackTo 同口径。 */
const suitesListTo = ref('/projects')
/** S8 收口:suite 真实归属项目 —— 凭证来源的资格上下文(runProjectId
 *  再滤普通项目成员),**也是执行配置的工作选择上下文**(第五轮 P1-01:
 *  直接传给预检的 exec-project-id,私有空间也贯通 —— 修前被 runProjectId
 *  一并滤掉,配置选择器不显,同一套工作配置从不同入口得到不同参数) */
const suiteProjectId = ref<number | null>(null)
const authStore = useAuthStore()
/** 我是其成员的普通项目才显「项目凭证」选项(与编排器运行面板同口径) */
const runProjectId = computed<number | null>(() => {
  const pid = suiteProjectId.value
  if (pid == null) return null
  return authStore.projects.some((p) => p.id === pid && p.kind === 'normal')
    ? pid : null
})
const saveState = ref<'clean' | 'dirty' | 'saving'>('clean')
let saveTimer: number | null = null
let suppressSave = false
let disposed = false
let sessionConfirmed = false
let firstEditBanner: string | null = null
// P1-03(第八轮评审):编辑代次双计数 —— saveState 三态表达不了「上一份
// 修改正在保存 + 用户又产生了新修改」;在途请求的成功回调无条件把
// saveState 置 clean,会把新编辑吞掉(画布与库不一致,刷新即丢)。
// editVersion = 本地最新编辑序号;savedVersion = 服务端已确认保存的序号。
// dirty 由两数比较得出,保存成功只把 savedVersion 推到「本次保存发起时
// 的那份」—— 之后的新编辑仍 dirty,防抖再存(评审 §5.6 的状态模型)。
const editVersion = ref(0)
const savedVersion = ref(0)

const beforeIds = computed(() =>
  members.value.filter((m) => m.role === 'before').map((m) => m.scenarioId))
const afterIds = computed(() =>
  members.value.filter((m) => m.role === 'after').map((m) => m.scenarioId))
const mainIds = computed(() =>
  members.value.filter((m) => m.role === 'main').map((m) => m.scenarioId))
const memberIdSet = computed(() => new Set(members.value.map((m) => m.scenarioId)))

const inference = computed(() => inferStructure(mainIds.value, edges.value))

const statsText = computed(() => {
  const n = mainIds.value.length
  if (inference.value.mode === 'aggregate') return `${n} 单元`
  const runs = estimateOrchRuns(
    mainIds.value.map((scenarioId) => ({ scenarioId })),
    { units: units.value })
  if (inference.value.mode === 'compose') {
    let layers = 0
    const seen = new Set<string>()
    const depth = (id: string): number => {
      if (seen.has(id)) return 0
      seen.add(id)
      const ups = (edges.value[id] || []).filter((u) => mainIds.value.includes(u))
      return ups.length ? Math.max(...ups.map(depth)) + 1 : 0
    }
    for (const id of mainIds.value) layers = Math.max(layers, depth(id) + 1)
    return `${n} 单元 · ${layers} 层 · ${runs} runs`
  }
  return `${n} 单元 · ${runs} runs`
})

const saveText = computed(() => {
  if (readonly.value) return '只读'
  if (!suiteId.value) return '未保存 · 拖入第一个场景后自动创建草稿'
  if (saveState.value === 'saving') return '保存中…'
  if (saveState.value === 'dirty') return '未保存的改动…'
  return isDraft.value ? '草稿 · 已自动保存' : '已自动保存'
})

const canTryRun = computed(() =>
  !!suiteId.value && selection.value?.kind === 'unit'
  && mainIds.value.includes(selection.value.id))

/** 只读态(授权体系切片 2c;方案 §5.6「整页禁用并给提示」):已有对象、加载
 *  成功、而能力位 edit 为假或缺失。此前直接重定向到管理页 —— 同一个只读
 *  成员在这里、方案工作台、编排器有三种体验,现统一为原地禁用 + 提示。
 *  新建对象在首次落库前 editable 也是假,但那不是只读(首次拖入即建草稿),
 *  所以要看 suiteId。 */
const readonly = computed(() =>
  loaded.value && suiteId.value !== null && !editable.value && !loadFailed.value)

/** 改动画布的入口在只读态一律不动。inert 是第一道(指针、键盘都进不去),
 *  这里是第二道:结构说明弹层经 Teleport 渲染在画布之外,程序化调用
 *  (defineExpose 的 addEdge)也绕得开它。 */
function locked(): boolean {
  return readonly.value
}

// ── 画布节点/边(computed 只读;坐标在 applyDetail/addUnit 一次性落位)──
const layerMemo = ref<Record<string, number>>({})
function autoLayer(id: string): number {
  if (id in layerMemo.value) return layerMemo.value[id]
  const ups = (edges.value[id] || []).filter((u) => mainIds.value.includes(u))
  const lv = ups.length ? Math.max(...ups.map(autoLayer)) + 1 : 0
  layerMemo.value[id] = lv
  return lv
}
function computeAutoPos(id: string): { x: number; y: number } {
  const layer = autoLayer(id)
  const idx = Math.max(mainIds.value.indexOf(id), 0)
  return { x: 40 + layer * 240, y: 40 + idx * 96 }
}

const flowNodes = computed<Node[]>(() => {
  const out: Node[] = [{
    id: 'start', type: 'start', position: { x: -120, y: 40 + (mainIds.value.length - 1) * 48 },
    draggable: false, selectable: false, data: { label: '开始' },
  }]
  for (const sid of mainIds.value) {
    const u = units.value[sid] || {}
    out.push({
      id: sid, type: 'unit',
      position: positions.value[sid] ?? computeAutoPos(sid),
      data: { ref: u.ref || sid, name: nameOf(sid) },
    })
  }
  for (const s of slots.value) {
    out.push({ id: s.id, type: 'slot', position: { x: s.x, y: s.y }, data: { label: s.label } })
  }
  return out
})

const flowEdges = computed<Edge[]>(() => {
  const out: Edge[] = []
  for (const [consumer, producers] of Object.entries(edges.value)) {
    for (const p of producers) {
      if (!mainIds.value.includes(consumer) || !mainIds.value.includes(p)) continue
      out.push({
        id: `${p}->${consumer}`, source: p, target: consumer,
        style: { stroke: 'var(--color-text-tertiary)', strokeWidth: 1.6 },
      })
    }
  }
  for (const key of slotEdges.value) {
    const [a, b] = key.split('->')
    if (!nodeIdExists(a) || !nodeIdExists(b)) continue
    out.push({
      id: `slot:${key}`, source: a, target: b,
      style: { stroke: 'var(--proof-hover)', strokeWidth: 1.4, strokeDasharray: '5 4' },
    })
  }
  // 「开始」→ 入口单元(纯视觉;不参与推断)
  const inDeg: Record<string, number> = {}
  for (const id of mainIds.value) inDeg[id] = (edges.value[id] || []).length
  for (const r of mainIds.value.filter((id) => inDeg[id] === 0)) {
    out.push({
      id: `start->${r}`, source: 'start', target: r,
      style: { stroke: 'var(--color-border-secondary)', strokeWidth: 1.2 },
    })
  }
  return out
})

function nodeIdExists(id: string): boolean {
  return mainIds.value.includes(id) || slots.value.some((s) => s.id === id)
}

// ── 加载(/suites/:id/compose)───────────────────────────────────
onMounted(async () => {
  // 兜底先算(详情带归属项目时会被 applyDetail 覆盖 —— 项目优先,中#4);
  // 新建对象没有归属,恒用私有空间落点。晚到不覆盖(第七轮 P3-01):私有
  // 空间的异步解析慢于详情时,已确定的真实归属链接会被兜底盖回去 ——
  // 兜底只在尚未拿到归属时应用(suitesListTo 仍是初始 /projects)。
  void privateSpaceModuleUrl('suites').then((to) => {
    if (suiteProjectId.value == null) suitesListTo.value = to
  })
  const routeId = routeSuiteId()
  if (routeId === null) {
    // 新建对象:首次落库成功前不可编辑(ensureSuite 建草稿后翻开)
    loaded.value = true
    // 隐私模式/禁用存储下 getItem 会抛 — 引导弹层只是增强,不让页面挂掉
    try { if (!localStorage.getItem(GUIDE_OFF_KEY)) guideOpen.value = true } catch { /* 存储不可达 → 不弹引导 */ }
    return
  }
  await loadExisting(routeId)
})

/** 已有对象:加载成功后能力位 edit 为假或缺失 = 只读态(留在画布整页禁用
 *  并提示;授权体系切片 2c 前重定向到管理页);加载失败 → 不可编辑、
 *  不重定向(重试留在本页)。 */
async function loadExisting(routeId: number | null = routeSuiteId()): Promise<void> {
  if (routeId === null) return
  loadFailed.value = false
  try {
    const d = await getSuite(routeId)
    applyDetail(d)
    loaded.value = true
    if (editable.value) void loadFirstEditBanner()
  } catch {
    loadFailed.value = true
    loaded.value = true
  }
}

function applyDetail(d: {
  suiteId: number; name: string; description: string; visibility: string
  isDraft?: boolean; rev: number; mode: string
  projectId?: number | null
  capabilities?: SuiteCapabilities | null
  members: { scenarioId: string; name: string; role: MemberRole }[]
  modeConfig: SuiteModeConfig | null
}): void {
  // 详情带能力位:可编辑位随每次整包替换刷新(冲突重拉的 latest 同样带)
  if (d.capabilities) editable.value = suiteCaps(d.capabilities).edit
  suppressSave = true
  suiteId.value = d.suiteId
  suiteProjectId.value = d.projectId ?? null
  // 返回落点项目优先(动线评审中#4):详情带归属即指到那个项目
  if (d.projectId != null) suitesListTo.value = `/projects/${d.projectId}/suites`
  rev.value = d.rev
  isDraft.value = d.isDraft !== false
  name.value = d.name
  description.value = d.description || ''
  visibility.value = d.visibility
  members.value = d.members.map((m) => ({ scenarioId: m.scenarioId, role: m.role }))
  memberNames.value = Object.fromEntries(d.members.map((m) => [m.scenarioId, m.name]))
  const cfg = d.modeConfig || {}
  units.value = { ...(cfg.units as Record<string, SuiteUnitConfig>) ?? {} }
  positions.value = { ...(cfg.canvas as Record<string, { x: number; y: number }>) ?? {} }
  const main = members.value.filter((m) => m.role === 'main').map((m) => m.scenarioId)
  edges.value = canvasEdgesFromSuite(d.mode, main, units.value)
  layerMemo.value = {}
  for (const sid of main) {
    positions.value[sid] ??= computeAutoPos(sid)
  }
  saveState.value = 'clean'
  // P1-03:整包替换 = 服务端内容成为本地基线,两计数对齐;在途保存链
  // (串行化)随之作废 —— 冲突重拉的 latest 就是新的基线
  editVersion.value = savedVersion.value = 0
  saveInFlight = null
  // 抑制标志要撑到 watch 回调真正执行的那一刻:回调是异步刷新的,同步
  // 复位会让上面的加载赋值被当成用户改动 —— 打开页面即触发一次自动
  // 保存(推进 rev),立刻离开时已卸载的实例照样保存。nextTick 的回调
  // 排在本轮刷新之后,届时再解除
  void nextTick(() => { suppressSave = false })
}

async function loadFirstEditBanner(): Promise<void> {
  if (!suiteId.value) return
  if (visibility.value === 'public') {
    firstEditBanner = '此 Suite 已公开,改动立即对所有人可见'
    return
  }
}

// ── 名称(草稿名可直接改;patch 落库)────────────────────────────
function onNameChange(): Promise<void> {
  const trimmed = name.value.trim()
  if (!suiteId.value || !trimmed || !editable.value) return Promise.resolve()
  return patchSuite(suiteId.value, { name: trimmed }).then(() => {
    toast.success('已重命名')
  }).catch((e) => {
    const det = suiteErrDetail(e)
    toast.error(`重命名失败:${(det?.message as string) || (e as Error).message}`)
  })
}

// ── 自动保存(800ms 防抖;首改确认 + rev 冲突重拉)───────────────
watch([members, units, edges, positions], () => markDirty(), { deep: true })

function markDirty(): void {
  if (disposed || suppressSave || !suiteId.value || !editable.value) return
  editVersion.value += 1
  if (saveState.value !== 'saving') saveState.value = 'dirty'
  if (saveTimer !== null) window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => { saveTimer = null; void save() }, AUTOSAVE_MS)
}

// 卸载:不让定时器活得比组件久。防抖窗口内的改动立即落盘(不再由已卸载
// 的实例 800ms 后补发),失败后的重试定时器一并取消。
onBeforeUnmount(() => {
  disposed = true
  if (saveTimer !== null) {
    window.clearTimeout(saveTimer)
    saveTimer = null
    if (editVersion.value > savedVersion.value) void save()
  }
})

async function save(): Promise<boolean> {
  // P1-03-R1(复评):保存请求串行化 —— 同一时刻至多一个在途保存请求。
  // 修前 markDirty 推 editVersion 后,防抖定时器可以在上一发请求还在途时
  // 再发起第二发(拿的还是旧 rev)—— 慢网络下第二发撞 409,走「放弃本地
  // 修改」分支,在途期间的新编辑被冲掉(评审复评复现:保存 rev 序列
  // [4,4] 而非 [4,5])。所有入口(防抖 / 离开保护 / 完成编排 / 试跑)共享
  // 同一个在途 Promise:后到的调用等当前请求收尾,再看还有没有新编辑,
  // 有则带着**已更新的 rev** 续存。
  if (saveInFlight) {
    await saveInFlight.then(() => undefined, () => undefined)
    // 等待期间在途请求可能已经把 pending 的续存也跑完(它自己的回调里
    // scheduleSave);此刻仍 dirty 才继续,否则直接成功返回
    if (editVersion.value <= savedVersion.value) return true
    if (saveInFlight) {   // 续存已被排上且又在途(链式)—— 跟到底
      await saveInFlight.then(() => undefined, () => undefined)
      return editVersion.value <= savedVersion.value
    }
  }
  const id = suiteId.value
  // 兜底:不可编辑态一律不落库(所有保存入口最终经此)。P1-03:脏判定
  // 走「本地编辑序号 > 服务端已确认序号」,saving 期间的新编辑不会因
  // saveState 占着 'saving' 而被入口守卫吞掉(修前三态在这里丢编辑)
  if (!id || !editable.value || editVersion.value <= savedVersion.value) {
    return !editable.value ? false : true
  }
  const run = _doSave(id)
  saveInFlight = run.then(
    (ok) => { saveInFlight = null; return ok },
    (e) => { saveInFlight = null; throw e },
  )
  return saveInFlight
}

let saveInFlight: Promise<boolean> | null = null

async function _doSave(id: number): Promise<boolean> {
  if (!sessionConfirmed && firstEditBanner) {
    const banner = firstEditBanner
    const ok = await confirmAction(
      `${banner}。本次编辑会话此后不再提示,自动保存照常进行。继续?`,
      '首次改动提示', { type: 'warning', confirmButtonText: '继续编辑', cancelButtonText: '暂停保存' })
    if (!ok) return false
    sessionConfirmed = true
  }
  // P1-03:记下「本次保存覆盖到哪一份编辑」—— 成功回调只把 savedVersion
  // 推到这里;期间 markDirty 又推的 editVersion 仍然领先,继续 dirty
  const savingVersion = editVersion.value
  saveState.value = 'saving'
  const inf = inference.value
  const ordered = orderByStructure(inf, mainIds.value)
  const cleanedUnits: Record<string, SuiteUnitConfig> = {}
  for (const m of members.value) {
    const u = { ...(units.value[m.scenarioId] || {}) }
    // 非 compose 模式不携带 needs(422 needs_not_allowed);结构编码在成员顺序里
    u.needs = inf.mode === 'compose'
      ? (edges.value[m.scenarioId] || []).filter((x) => mainIds.value.includes(x))
      : undefined
    if (!u.ref) delete u.ref
    cleanedUnits[m.scenarioId] = u
  }
  const bodyMembers = [
    ...beforeIds.value.map((scenarioId) => ({ scenarioId, role: 'before' as MemberRole })),
    ...ordered.map((scenarioId) => ({ scenarioId, role: 'main' as MemberRole })),
    ...afterIds.value.map((scenarioId) => ({ scenarioId, role: 'after' as MemberRole })),
  ]
  try {
    const out = await putSuiteComposition(id, {
      rev: rev.value, mode: inf.mode, members: bodyMembers,
      modeConfig: { units: cleanedUnits, canvas: positions.value },
    })
    rev.value = out.rev
    // 首次保存的回包即详情(带真实归属):与 applyDetail 同口径同步(第六轮
    // P1-01)—— 修前 save() 只更新 rev/能力位,新建后经路由别名复用组件、
    // 不会再走 applyDetail,suiteProjectId 一直空到刷新
    if (out.projectId != null && suiteProjectId.value !== out.projectId) {
      suiteProjectId.value = out.projectId
      suitesListTo.value = `/projects/${out.projectId}/suites`
    }
    if (out.capabilities) editable.value = suiteCaps(out.capabilities).edit
    // P1-03:只认「保存发起那一刻」的编辑;之后的新编辑仍然未保存。
    // savedVersion 落后于 editVersion 时立即补一轮防抖(评审 §5.4 的
    // 「在途期间添加节点 → 第二次保存请求」必须发生)
    savedVersion.value = savingVersion
    if (editVersion.value > savedVersion.value) {
      saveState.value = 'dirty'
      if (saveTimer === null && !disposed) {
        saveTimer = window.setTimeout(() => { saveTimer = null; void save() }, AUTOSAVE_MS)
      }
    } else {
      saveState.value = 'clean'
    }
    return true
  } catch (e) {
    const det = suiteErrDetail(e) ?? {}
    if (e instanceof ApiError && e.hasCode('suite_rev_conflict')) {
      toast.error('Suite 已被修改,已拉取最新编排(你的未保存改动被放弃)')
      applyDetail((det.latest ?? {}) as Parameters<typeof applyDetail>[0])
      saveState.value = 'clean'
      // 版本核对齐:applyDetail 重置了编辑面,放弃的改动不再算未保存
      savedVersion.value = editVersion.value
      return false
    }
    saveState.value = 'dirty'
    toast.error(`保存失败:${(det?.message as string) || (e as Error).message}`)
    if (saveTimer === null && !disposed) {
      saveTimer = window.setTimeout(() => { saveTimer = null; void save() }, 3000)
    }
    return false
  }
}

// ── 离开保护(DP-07 useLeaveGuard:全站同一口径):自动保存是 800ms 防抖,
//    失败后 3s 重试 —— 两个窗口内离开会丢改动;dirty 时拦截,确认 = 立即
//    落盘再走,保存失败留在页面。recordKey 取库内 id:同记录换场景集(A→B)
//    同样是离开;/suites/new 首次落库换 URL(new → id)发生在标脏之前,不拦。
useLeaveGuard({
  dirty: () => editVersion.value > savedVersion.value,
  recordKey: (r) => r.params.id,
  title: '未保存的修改',
  message: '当前场景集有尚未保存的改动,离开将丢失这些改动。',
  confirmOptions: { type: 'warning', confirmButtonText: '保存并离开', cancelButtonText: '留在本页' },
  onConfirm: async () => {
    await save()
    return editVersion.value <= savedVersion.value
  },
})

// ── 拖入(抽屉 + 按钮同路径;空白 = 新单元,节点上 = 接在它后面)──
function nameOf(sid: string): string {
  return memberNames.value[sid] || sid
}
function refOf(sid: string): string {
  return units.value[sid]?.ref || sid
}

async function ensureSuite(): Promise<boolean> {
  if (suiteId.value) return true
  try {
    const s = await createSuite({})
    suiteId.value = s.suiteId
    rev.value = s.rev
    name.value = s.name
    visibility.value = s.visibility
    // 真实归属随首次落库同步(第六轮 P1-01):创建回包带 projectId,
    // 修前只在 applyDetail(编辑已有场景集)里同步 —— 新建画布直接
    // 运行时 suiteProjectId 还是 null,预检的执行配置上下文落 undefined,
    // 同一套工作配置从新建入口发起得到不同参数
    if (s.projectId != null) {
      suiteProjectId.value = s.projectId
      suitesListTo.value = `/projects/${s.projectId}/suites`
    }
    // 首次落库成功 = 目标项目创建门已过,此后可编辑
    editable.value = true
    // 同一路由记录的 alias 导航:组件实例复用,本地画布状态不丢
    await router.replace(`/suites/${s.suiteId}/compose`)
    return true
  } catch (e) {
    const det = suiteErrDetail(e)
    toast.error(`创建草稿失败:${(det?.message as string) || (e as Error).message}`)
    return false
  }
}

async function addUnit(
  scenarioId: string, role: MemberRole,
  pos?: { x: number; y: number }, afterId?: string,
): Promise<void> {
  if (memberIdSet.value.has(scenarioId)) {
    toast.info('该场景已在画布上')
    return
  }
  // 已有对象加载失败:suiteId 已随路由就位,但画布是空的假态 —— 不给本地
  //  编排(否则出现保存不上去的幽灵节点),重试成功后再编
  if (loadFailed.value) {
    toast.error('Suite 尚未加载成功,无法编排;请先重试加载')
    return
  }
  if (locked()) return
  if (!await ensureSuite()) return
  members.value = [...members.value, { scenarioId, role }]
  memberNames.value[scenarioId] = scenarioId
  layerMemo.value = {}
  if (role === 'main') {
    if (afterId && mainIds.value.includes(afterId) && afterId !== scenarioId) {
      edges.value = {
        ...edges.value,
        [scenarioId]: [...(edges.value[scenarioId] || []), afterId],
      }
    }
    layerMemo.value = {}
    positions.value[scenarioId] = pos ?? computeAutoPos(scenarioId)
    selection.value = { kind: 'unit', id: scenarioId }
    void loadSchemes(scenarioId)
  }
  markDirty()
}

function onDrawerAdd(scenarioId: string, role: MemberRole): void {
  void addUnit(scenarioId, role)
}

function scenarioFromDrop(ev: DragEvent): string | null {
  return ev.dataTransfer?.getData('application/x-gimbal-scenario') || null
}

async function onCanvasDrop(ev: DragEvent): Promise<void> {
  const sid = scenarioFromDrop(ev)
  if (!sid) return
  await addUnit(sid, 'main')
}

async function onNodeDrop(ev: DragEvent, nodeId: string): Promise<void> {
  const sid = scenarioFromDrop(ev)
  if (!sid) return
  if (mainIds.value.includes(nodeId)) {
    await addUnit(sid, 'main', undefined, nodeId)
  } else {
    await addUnit(sid, 'main')
  }
}

/** 拖到骨架空位上 = 填入:单元落在空位坐标,空位的连线转给单元。 */
async function onSlotDrop(ev: DragEvent, slotId: string): Promise<void> {
  const sid = scenarioFromDrop(ev)
  if (!sid) return
  const slot = slots.value.find((s) => s.id === slotId)
  if (!slot) return
  await addUnit(sid, 'main', { x: slot.x, y: slot.y })
  if (memberIdSet.value.has(sid) && mainIds.value.includes(sid)) {
    for (const key of slotEdges.value) {
      const [a, b] = key.split('->')
      const na = a === slotId ? sid : a
      const nb = b === slotId ? sid : b
      if (na !== nb) addEdge(na, nb)
    }
    removeSlot(slotId)
  }
}

async function onStripDrop(ev: DragEvent, role: MemberRole): Promise<void> {
  const sid = scenarioFromDrop(ev)
  if (!sid) return
  await addUnit(sid, role)
}

// ── 连线(右侧圆点拉线;成环就地拒绝)───────────────────────────
let cycleTimer: number | null = null
function flashCycle(msg: string): void {
  cycleMsg.value = msg
  if (cycleTimer !== null) window.clearTimeout(cycleTimer)
  cycleTimer = window.setTimeout(() => { cycleMsg.value = '' }, 4000)
}

function addEdge(producer: string, consumer: string): void {
  if (locked() || producer === consumer) return
  const bothUnit = mainIds.value.includes(producer) && mainIds.value.includes(consumer)
  if (bothUnit) {
    const cur = edges.value[consumer] || []
    if (cur.includes(producer)) return
    if (edgeMakesCycle(mainIds.value, edges.value, producer, consumer)) {
      flashCycle(`${refOf(producer)} → ${refOf(consumer)} 会形成环,连线已取消。依赖只能从早的指向晚的。`)
      return
    }
    edges.value = { ...edges.value, [consumer]: [...cur, producer] }
    layerMemo.value = {}
    markDirty()
    return
  }
  if (nodeIdExists(producer) && nodeIdExists(consumer)) {
    const key = `${producer}->${consumer}`
    if (!slotEdges.value.includes(key)) slotEdges.value = [...slotEdges.value, key]
  }
}

function onConnect(c: Connection): void {
  if (c.source && c.target) addEdge(c.source, c.target)
}

function onDragStop(ev: NodeDragEvent): void {
  if (locked()) return
  const id = String(ev.node.id)
  if (mainIds.value.includes(id)) {
    positions.value = { ...positions.value, [id]: { ...ev.node.position } }
    markDirty()
  }
}

function onNodeClick({ node }: { node: Node }): void {
  const id = String(node.id)
  if (mainIds.value.includes(id)) selection.value = { kind: 'unit', id }
}

function onEdgeClick({ edge }: { edge: Edge }): void {
  if (edge.source === 'start') return
  selection.value = { kind: 'edge', id: String(edge.id) }
}

function clearSelection(): void {
  selection.value = null
}

const selEdgeText = computed(() => {
  if (selection.value?.kind !== 'edge') return ''
  const raw = selection.value.id.replace(/^slot:/, '')
  const [a, b] = raw.split('->')
  return `${refOf(a)} → ${refOf(b)}`
})

function removeSelectedEdge(): void {
  if (locked() || selection.value?.kind !== 'edge') return
  const raw = selection.value.id.replace(/^slot:/, '')
  if (selection.value.id.startsWith('slot:')) {
    slotEdges.value = slotEdges.value.filter((k) => k !== raw)
  } else {
    const [a, b] = raw.split('->')
    const cur = edges.value[b] || []
    edges.value = { ...edges.value, [b]: cur.filter((x) => x !== a) }
    layerMemo.value = {}
    markDirty()
  }
  selection.value = null
}

function removeMember(sid: string): void {
  if (locked()) return
  members.value = members.value.filter((m) => m.scenarioId !== sid)
  const next: Record<string, string[]> = {}
  for (const [c, ps] of Object.entries(edges.value)) {
    if (c === sid) continue
    const kept = ps.filter((p) => p !== sid)
    if (kept.length) next[c] = kept
  }
  edges.value = next
  delete positions.value[sid]
  const nextUnits = { ...units.value }
  delete nextUnits[sid]
  units.value = nextUnits
  layerMemo.value = {}
  if (selection.value?.kind === 'unit' && selection.value.id === sid) {
    selection.value = null
  }
  markDirty()
}

// ── 检查器:单元设置(方案/数据行懒加载,同管理页)───────────────
const schemeList = ref<SchemeV2[]>([])
const datasetRows = ref<{ datasetId: string; name: string; rowCount: number }[]>([])
const schemesLoading = ref(false)
/** 方案清单读不到(≠ 没有方案,§3.88 同款③):面板错误说明 + 重试强刷 */
const schemesFailed = ref(false)
const { schemesOf, datasetOf } = useSuiteSchemes()
/** 检查器方案请求的序号:结果、错误、loading 都只认最近一次 —— 前一个
 *  单元晚到的失败 / 成功不再写当前单元的状态(§3.89 问题二)。 */
let schemesSeq = 0

async function loadSchemes(scenarioId: string, force = false): Promise<void> {
  const mine = ++schemesSeq
  schemesLoading.value = true
  schemesFailed.value = false
  schemeList.value = []
  datasetRows.value = []
  try {
    const list = await schemesOf(scenarioId, force)
    if (schemesSeq !== mine) return           // 期间换过单元:这一次作废
    if (list === null) {                  // 读不到,不当「无方案」
      schemesFailed.value = true
      return
    }
    schemeList.value = list
    const rows: { datasetId: string; name: string; rowCount: number }[] = []
    for (const s of list) {
      for (const ds of s.dataSetIds || []) {
        const d = await datasetOf(ds)
        if (d) rows.push({ datasetId: ds, name: d.name || ds, rowCount: d.rows.length })
      }
    }
    // 数据集晚到:期间换过单元,这一次作废(§3.90 问题三 —— datasetOf
    // 循环是 await,晚到的行不得顶掉当前单元的检查器)
    if (schemesSeq !== mine) return
    datasetRows.value = rows
  } finally {
    if (schemesSeq === mine) schemesLoading.value = false
  }
}

function onRetrySchemes(): void {
  if (selection.value?.kind === 'unit') void loadSchemes(selection.value.id, true)
}

watch(selection, (sel) => {
  if (sel?.kind === 'unit') void loadSchemes(sel.id)
})

const selUnitId = computed(() =>
  selection.value?.kind === 'unit' ? selection.value.id : '')

const selMember = computed(() => {
  const sid = selUnitId.value
  return {
    scenarioId: sid, name: nameOf(sid), module: '', visibility: 'private',
    role: members.value.find((m) => m.scenarioId === sid)?.role ?? 'main',
    sort: 0, addedAt: null,
  }
})

const refDraft = ref('')
watch(selection, (sel) => {
  if (sel?.kind === 'unit') refDraft.value = units.value[sel.id]?.ref || sel.id
})
function onRefChange(): void {
  if (locked() || selection.value?.kind !== 'unit') return
  const v = refDraft.value.trim()
  const sid = selection.value.id
  const cur = units.value[sid] || {}
  units.value = { ...units.value, [sid]: { ...cur, ref: v || sid } }
  markDirty()
}

const needsText = computed(() => {
  if (selection.value?.kind !== 'unit') return ''
  const ups = edges.value[selection.value.id] || []
  return ups.length ? ups.map(refOf).join(', ') : '无 · 入口'
})

function onUnitPatch(sid: string, patch: Partial<SuiteUnitConfig>): void {
  if (locked()) return
  units.value = {
    ...units.value,
    [sid]: { ...(units.value[sid] || {}), ...patch },
  }
  markDirty()
}

// ── 骨架空位(原型 11「用这个结构开始」)────────────────────────
let slotSeq = 0
function placeSkeleton(mode: string): void {
  guideOpen.value = false
  if (locked()) return
  slots.value = []
  slotEdges.value = []
  const mk = (label: string, x: number, y: number) =>
    ({ id: `slot-${++slotSeq}`, label, x, y })
  const link = (a: { id: string }, b: { id: string }) => `${a.id}->${b.id}`
  if (mode === 'chain') {
    const s = [mk('步骤 1', 40, 60), mk('步骤 2', 280, 60), mk('步骤 3', 520, 60)]
    slots.value = s
    slotEdges.value = [link(s[0], s[1]), link(s[1], s[2])]
  } else if (mode === 'fanout') {
    const src = mk('源', 40, 90)
    const vs = [mk('变体 1', 320, 30), mk('变体 2', 320, 150)]
    slots.value = [src, ...vs]
    slotEdges.value = [link(src, vs[0]), link(src, vs[1])]
  } else if (mode === 'compose') {
    const a = mk('准备', 40, 90)
    const b = mk('校验 1', 300, 30)
    const c = mk('校验 2', 300, 150)
    const d = mk('汇总', 560, 90)
    slots.value = [a, b, c, d]
    slotEdges.value = [link(a, b), link(a, c), link(b, d), link(c, d)]
  } else {
    slots.value = [mk('场景 1', 60, 30), mk('场景 2', 300, 30), mk('场景 3', 60, 150)]
  }
  toast.info('骨架已放好 —— 把场景拖进空位,拖满自动成结构')
}

function removeSlot(id: string): void {
  if (locked()) return
  slots.value = slots.value.filter((s) => s.id !== id)
  slotEdges.value = slotEdges.value.filter((k) => !k.startsWith(`${id}->`) && !k.endsWith(`->${id}`))
}

function rememberGuideOff(): void {
  try { localStorage.setItem(GUIDE_OFF_KEY, '1') } catch { /* 同上:写不进就每次再弹 */ }
}

// ── 试跑选中段(control.only;串联另可 toNode,管理页已覆盖)─────
async function tryRunSelected(): Promise<void> {
  const sel = selection.value
  const id = suiteId.value
  if (!id || locked() || !canTryRun.value || sel?.kind !== 'unit' || running.value) return
  // P1-03:运行前等最新编辑真正落库(不认 saveState 的 clean —— 在途
  // 保存成功回调置 clean 的那一刻可能又有新编辑)
  if (editVersion.value > savedVersion.value && !await save()) return
  if (editVersion.value > savedVersion.value || id !== suiteId.value || locked()) return
  const key = inference.value.mode === 'aggregate' ? sel.id : refOf(sel.id)
  runScope.value = { only: [key] }
  preflightOpen.value = true
}

// ── 完成编排(命名转正 → 管理页 / 预检)─────────────────────────
const finishOpen = ref(false)
const finishName = ref('')
const finishDesc = ref('')
const finishNameErr = ref('')
const finishAfter = ref<'manage' | 'run'>('manage')
const finishSummary = ref('')
const finishCheck = ref('')
const finishCheckErr = ref(0)
const finishing = ref(false)

async function openFinish(): Promise<void> {
  if (!suiteId.value || locked()) return
  if (editVersion.value > savedVersion.value) await save()
  finishName.value = name.value
  finishDesc.value = description.value
  finishNameErr.value = ''
  const inf = inference.value
  finishSummary.value = `${MODE_LABEL[inf.mode]} · ${mainIds.value.length} 单元`
    + (beforeIds.value.length ? ` + ${beforeIds.value.length} 前置` : '')
    + (afterIds.value.length ? ` + ${afterIds.value.length} 后置` : '')
    + ` · 预计 ${estimateOrchRuns(
      mainIds.value.map((scenarioId) => ({ scenarioId })), { units: units.value })} runs`
  finishCheck.value = '预检中…'
  finishCheckErr.value = 0
  finishOpen.value = true
  try {
    const out = await validateSuite(suiteId.value)
    const errs = out.items.filter((i) => i.level === 'error')
    const warns = out.items.filter((i) => i.level === 'warn')
    finishCheckErr.value = errs.length
    finishCheck.value = out.degraded ? '变量尚未校验，保存后请重新预检' : errs.length
      ? `${errs.length} 项错误 · ${warns.length} 项提示 —— 仍可保存;运行前须解决错误`
      : warns.length ? `✓ 可运行;${warns.length} 项提示(运行前会再检)` : '✓ 预检通过'
  } catch {
    finishCheck.value = '预检服务不可用(不拦保存)'
    finishCheckErr.value = 0
  }
}

async function saveFinish(): Promise<void> {
  const id = suiteId.value
  if (!id || finishing.value || running.value || saveState.value === 'saving') return
  const trimmed = finishName.value.trim()
  if (!trimmed) {
    finishNameErr.value = '名称必填(1–128 字符)'
    return
  }
  finishNameErr.value = ''
  finishing.value = true
  try {
    if (editVersion.value > savedVersion.value) {
      const ok = await save()
      if (!ok) return
    }
    await patchSuite(id, { name: trimmed, description: finishDesc.value.trim(), clearDraft: true })
    finishOpen.value = false
    if (finishAfter.value === 'run') {
      runScope.value = undefined
      preflightOpen.value = true
    } else {
      toast.success(`已保存「${trimmed}」`)
      void router.push(`/suites/${id}`)
    }
  } catch (e) {
    const det = suiteErrDetail(e)
    finishNameErr.value = (det?.message as string) || (e as Error).message
  } finally {
    finishing.value = false
  }
}

// ── 预检 → 运行(复用 30;结果同管理页导航)─────────────────────
async function onPreflightRun(
  credentialSource: 'personal' | 'project' = 'personal',
  participantOverrides: Record<string, ParticipantOverride[]> = {},
  execConfigId?: number,
  precheck?: { suiteRev: number; inputCredential: string },
): Promise<void> {
  const id = suiteId.value
  if (!id || running.value || !preflightOpen.value || editVersion.value > savedVersion.value) return
  running.value = true
  try {
    // 预检里的逐单元临时调整与执行配置随发起(第五步 5-4;评审 P1-01);空表不带键
    // P1-04:预检凭据随发起(X-Suite-Precheck + expectedRev)—— 预检之后
    // 编排/配置变了 → 409 precheck_input_changed,留在弹窗重新预检
    const r = await runSuite(id, {
      ...runScope.value,
      credentialSource,
      ...(execConfigId != null ? { execConfigId } : {}),
      ...(Object.keys(participantOverrides).length ? { participantOverrides } : {}),
    }, precheck)
    preflightOpen.value = false
    if ('executionId' in r) {
      toast.success(`编排执行已发起(#${r.executionId},${r.units} 个单元)`)
      void router.push(`/executions/${r.executionId}`)
    } else if ('batchId' in r) {
      void router.push(executionsBatchUrl(r.batchId))
    }
  } catch (e) {
    const det = suiteErrDetail(e)
    toast.error(`运行失败:${(det?.message as string) || (e as Error).message}`)
  } finally {
    running.value = false
  }
}

function onLocate(scenarioId: string): void {
  if (mainIds.value.includes(scenarioId)) {
    selection.value = { kind: 'unit', id: scenarioId }
  }
}

// 测试边界:jsdom 无法模拟连线手势,单测经此 seam 驱动同一逻辑
defineExpose({ addEdge, addUnit })
</script>

<style scoped>
.scp-loadfail {
  display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap;
  margin: 0.5rem 0 0.75rem; padding: 0.625rem 0.875rem; border-radius: 0.5rem;
  font-size: 0.8125rem;
}
.scp-loadfail.bad { color: var(--sl-bad, #b91c1c); background: rgb(239 68 68 / 10%); }
.scp-loadfail button,
.scp-loadfail a {
  border: 1px solid currentColor; border-radius: 0.375rem; background: transparent;
  padding: 0.125rem 0.625rem; font-size: 0.75rem; cursor: pointer; color: inherit;
  text-decoration: none;
}
/* 容器与管理页/列表页同款节奏(.slib 规范:1480 居中 + 56/32/48) */
.scp {
  box-sizing: border-box; max-width: 92.5rem; min-width: 0;
  margin: 0 auto; padding: 3.5rem 2rem 3rem;
  display: flex; flex-direction: column; gap: 0.75rem;
}
.scp-loading { padding: 2.5rem; color: var(--color-text-secondary); }

.scp-head { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; }
.scp-head-main { flex: 1 1 22.5rem; display: flex; flex-direction: column; gap: 0.125rem; }
.scp-title-row { display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap; }
.scp-name {
  font-size: 1.375rem; font-weight: 600; color: inherit; width: 18.75rem;
  border: 1px solid transparent; border-radius: 0.375rem; padding: 0 0.375rem;
  margin-left: -0.375rem; background: transparent;
}
.scp-name:hover, .scp-name:focus { border-color: rgb(var(--proof-rgb-primary) / 0.4); background: var(--c-surface); }
.scp-save { font-size: 0.75rem; color: var(--color-text-secondary); }
.scp-actions { display: flex; gap: 0.625rem; }
.scp-ghost {
  height: 2.25rem; padding: 0 0.875rem; border: 1px solid rgb(var(--proof-rgb-primary) / 0.4);
  border-radius: 0.375rem; background: var(--accent-soft); color: var(--accent);
  font: inherit; font-weight: 600; cursor: pointer;
}
.scp-ghost:disabled { border-color: var(--color-border-tertiary); background: var(--c-surface); color: var(--color-text-tertiary); cursor: not-allowed; }
.scp-primary {
  height: 2.25rem; padding: 0 1rem; border: 0; border-radius: 0.375rem;
  background: var(--accent); color: var(--proof-on-primary); font: inherit; font-weight: 600; cursor: pointer;
}
.scp-primary:disabled { opacity: 0.5; cursor: not-allowed; }

.scp-cols {
  display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: stretch;
}
/* 只读态:画布 / 抽屉 / 检查器整块淡化、不吃指针(连同 inert);
   滚轮落在它上面照常滚页面 */
.scp-cols.is-readonly { opacity: 0.75; pointer-events: none; }
.scp-ro {
  margin: 0 0 0.75rem; font-size: 0.8125rem; color: var(--color-text-secondary);
}
.scp-ro a { color: var(--sl-accent); }
.scp-center { flex: 999 1 40rem; min-width: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.scp-rail {
  flex: 1 1 16.25rem; max-width: 20rem; border: 1px solid var(--color-border-tertiary); border-radius: 0.625rem;
  padding: 0.875rem; display: flex; flex-direction: column; gap: 0.625rem;
  background: var(--c-surface); color: var(--color-text-primary);
}

.scp-strip {
  display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap;
  padding: 0.5rem 0.75rem; border: 1px dashed var(--color-border-secondary); border-radius: 0.5rem; background: var(--c-surface);
  min-height: 2.25rem;
}
.scp-strip-title { font-size: 0.75rem; font-weight: 600; color: var(--color-text-secondary); }
.scp-strip-hint { font-size: 0.75rem; color: var(--color-text-tertiary); }
.scp-strip-chip {
  display: inline-flex; align-items: center; gap: 0.375rem; padding: 0.125rem 0.625rem;
  border-radius: 0.25rem; background: var(--surface-raised); border: 1px solid var(--color-border-tertiary); font-size: 0.75rem;
}
.scp-strip-chip .mono { color: var(--color-text-secondary); font-size: 0.6875rem; }
.scp-strip-chip button { border: 0; background: none; cursor: pointer; color: var(--color-text-secondary); }

.scp-canvas {
  position: relative; height: 31.25rem; overflow: hidden;
  border: 1px solid var(--color-border-tertiary); border-radius: 0.625rem; background: var(--c-surface);
}
.scp-canvas :deep(.vue-flow__pane) {
  background-image: radial-gradient(var(--color-border-tertiary) 1px, transparent 1px);
  background-size: 16px 16px;
}
.scp-empty {
  position: absolute; left: 8.75rem; top: 40%; z-index: 4; pointer-events: none;
  width: 16.25rem; padding: 1.125rem; box-sizing: border-box;
  border: 2px dashed var(--accent-soft-border); border-radius: 0.625rem; background: var(--accent-soft);
  display: flex; flex-direction: column; align-items: center; gap: 0.125rem; color: var(--accent);
}
.scp-empty strong { font-weight: 600; }
.scp-empty span { font-size: 0.75rem; color: var(--color-text-secondary); }
.scp-cycle {
  position: absolute; right: 0.875rem; bottom: 0.875rem; z-index: 5; max-width: 20rem;
  padding: 0.5rem 0.625rem; border-radius: 0.375rem; background: var(--proof-failed-bg); color: var(--proof-failed);
  font-size: 0.75rem; box-shadow: 0 1px 6px rgb(var(--proof-rgb-primary) / 12%);
}

.scu {
  width: 11rem; height: 3.5rem; box-sizing: border-box; padding: 0.375rem 0.75rem;
  border: 1px solid var(--color-border-secondary); border-radius: 0.5rem; background: var(--c-surface); color: var(--color-text-primary);
  display: flex; flex-direction: column; justify-content: center; cursor: grab;
}
.scu.sel { border: 2px solid var(--accent); box-shadow: 0 1px 6px rgb(var(--proof-rgb-primary) / 12%); }
.scu-ref { font-size: 0.6875rem; color: var(--accent); }
.scu-name { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.scu-handle {
  width: 0.625rem !important; height: 0.625rem !important; right: -0.375rem !important;
  border: 2px solid var(--accent) !important; background: var(--c-surface) !important;
}
.scu-handle-in {
  width: 0.5rem !important; height: 0.5rem !important; left: -0.3125rem !important;
  border: 2px solid var(--accent-soft-border) !important; background: var(--c-surface) !important;
}
.scs {
  width: 9.375rem; height: 3rem; box-sizing: border-box; padding: 0.375rem 0.75rem;
  border: 1.5px dashed var(--accent); border-radius: 0.5rem; background: var(--accent-soft);
  opacity: 0.85; display: flex; align-items: center; justify-content: center; gap: 0.375rem;
}
.scs-label { color: var(--accent); font-size: 0.78125rem; font-weight: 600; }
.scs-x { border: 0; background: none; color: var(--color-text-tertiary); cursor: pointer; font-size: 0.875rem; }
.scstart {
  width: 5.5rem; height: 2.5rem; border-radius: 624.9375rem; background: var(--color-text-primary); color: var(--proof-blocked);
  display: flex; align-items: center; justify-content: center; font-weight: 600;
}

.scp-status {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem;
  padding: 0.625rem 0.875rem; border: 1px solid var(--accent-soft-border); border-radius: 0.5rem; background: var(--c-surface);
}
.scp-status-label { font-size: 0.75rem; color: var(--color-text-secondary); }
.scp-mode-chip {
  padding: 0.125rem 0.625rem; border-radius: 0.25rem; background: var(--accent-soft); color: var(--accent);
  font-weight: 600;
}
.scp-stats { font-size: 0.75rem; }
.scp-why { flex: 1 1 15rem; font-size: 0.75rem; color: var(--color-text-secondary); }
.scp-q {
  width: 1.5rem; height: 1.5rem; border: 1px solid var(--accent-soft-border); border-radius: 624.9375rem;
  background: var(--c-surface); color: var(--accent); font-weight: 600; cursor: pointer;
}

.scp-rail-title { margin: 0; font-size: 0.875rem; font-weight: 600; }
.scp-steps { margin: 0; padding-left: 1.125rem; display: flex; flex-direction: column; gap: 0.375rem; color: var(--color-text-secondary); }
.scp-steps b { color: var(--color-text-primary); }
.scp-rail-note { margin: 0; font-size: 0.75rem; color: var(--color-text-secondary); }
.scp-linklike { border: 0; background: none; color: var(--accent); cursor: pointer; padding: 0; font-size: 0.75rem; }
.scp-rail-cap { font-size: 0.6875rem; color: var(--color-text-secondary); }
.scp-sel-title { font-size: 0.875rem; font-weight: 600; }
.scp-sel-sid { font-size: 0.6875rem; color: var(--color-text-tertiary); }
.scp-field { display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.75rem; font-weight: 500; color: var(--color-text-secondary); }
.scp-field-label { font-weight: 500; }
.scp-ref-in, .scp-finish input {
  height: 1.875rem; padding: 0 0.5rem; border: 1px solid var(--color-border-tertiary); border-radius: 0.375rem;
  font: inherit; font-size: 0.78125rem; color: var(--color-text-primary);
}
.scp-danger {
  height: 1.875rem; border: 1px solid var(--color-border-tertiary); border-radius: 0.375rem;
  background: var(--c-surface); color: var(--proof-failed); font: inherit; font-size: 0.75rem; cursor: pointer;
}

.scp-fmask {
  position: fixed; inset: 0; z-index: 70; display: flex; align-items: center;
  justify-content: center; background: rgb(15 23 42 / 45%); padding: 1rem;
}
.scp-finish {
  width: min(26.25rem, 100%); background: var(--c-surface); border: 1px solid var(--accent-soft-border); border-radius: 0.625rem;
  padding: 1rem; display: flex; flex-direction: column; gap: 0.625rem; color: var(--color-text-primary);
  box-shadow: 0 20px 50px rgb(0 0 0 / 12%);
}
.scp-finish h2 { margin: 0; font-size: 0.875rem; }
.scp-ferr { color: var(--sl-bad); font-size: 0.75rem; }
.scp-fsummary {
  padding: 0.5rem 0.625rem; border-radius: 0.375rem; background: var(--surface-raised); font-size: 0.75rem;
}
.scp-fcheck { font-size: 0.75rem; color: var(--proof-passed); }
.scp-fcheck.bad { color: var(--sl-warn); }
.scp-fafter { margin: 0; padding: 0; border: 0; display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.75rem; }
.scp-fafter legend { font-weight: 500; color: var(--color-text-secondary); margin-bottom: 0.25rem; }
.scp-facts { display: flex; justify-content: flex-end; gap: 0.5rem; }

.mono { font-family: ui-monospace, Menlo, monospace; }
</style>
