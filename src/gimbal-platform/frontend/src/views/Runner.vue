<!--
  Runner.vue — 执行器(/run,执行设计 §1,按 1 号原型实现)。

  独立成页相对对话框的唯一实质增益(§1.1):「这次回归跑这 3 条」—— 左栏
  队列挑 N 条,右栏 RunConfigPanel 内嵌(footer=false,宽度自适应容器)
  给选中条配方案/绑定/参数,「启动可跑的 N 条」**前端逐条顺序调 runScenario**
  (§1.2:平台一次只发一条,队列 = N 条独立 execution,共用客户端生成的
  batchId 在执行记录里归并;队列不落库,是一次性的挑选)。

  原型落点:
  * 顶部「＋ 从场景库添加」→ 展开内联场景库面板(搜索,不滚动)
  * 左栏卡片不带状态 pill(§1.4):预检 = 普通文字行(ok 绿 / 可救琥珀 /
    跑不了红 + 「去方案工作台修复」),不发明用例生命周期
  * 右栏顶部「暂未支持」灰条 = 批级执行策略,一条说明,不是可操作控件
  * 底部启动条:启动的是**可跑的**那几条(跑不了的留在队列里等换方案)
  * 原型页尾图例/各内联长说明已并入页头与各区块的问号弹层
    (逐页收纳),页内不再常驻说明段
-->
<template>
  <ListPage width="wide" title="执行器" icon="play"
    :subtitle="pageTip">
    <template #actions>
      <Button variant="outline" size="sm" data-testid="runner-goto-executions"
        @click="router.push('/executions')">执行记录</Button>
      <Button size="sm" data-testid="runner-open-picker" @click="pickerOpen = !pickerOpen">
        {{ pickerOpen ? '收起场景库' : '＋ 从场景库添加' }}
      </Button>
    </template>

    <!-- 一次性队列说明(原型:蓝 chip;计数常驻,语义说明收进问号弹层) -->
    <template #lead>
      <div class="queue-lead" v-if="queue.length">
        <span class="lead-chip">本次执行 · {{ queue.length }} 条 · 一次性</span>
        <QTip :text="`引擎一次只接一条 — 队列是前端逐条顺序发起,产生 ${queue.length} 条独立执行,共用批次号在执行记录里归并。队列不落库,是一次性的挑选;要复用的是方案。`" />
      </div>
    </template>

    <div class="runner-grid">
      <!-- ═══════ 左栏:场景库面板 + 队列 ═══════ -->
      <div class="runner-left">
        <!-- 场景库选择器(§2.4 精神的执行器落点:搜索,不滚动) -->
        <div v-if="pickerOpen" class="runner-card picker-card">
          <div class="zone-head">
            <span class="zone-name">场景库</span>
            <QTip text="只列你能发起的:你自己的场景 — 别人的跑不了,发起要过属主闸。" />
            <span class="zone-spacer"></span>
            <span class="zone-hint">{{ pickerList.length }} 条可发起</span>
          </div>
          <input v-model="pickerQuery" class="picker-search" data-testid="runner-picker-search"
            placeholder="搜索名称 / 场景 id" />
          <div class="picker-list">
            <div v-if="filteredPicker.length === 0" class="picker-empty">
              {{ pickerList.length ? '没有匹配的场景' : '无可发起场景(发起要过属主闸)' }}
            </div>
            <div v-for="s in filteredPicker" :key="s.scenarioId" class="picker-row"
              :data-testid="`runner-add-${s.scenarioId}`">
              <span class="picker-name">{{ s.name || s.scenarioId }}</span>
              <span class="picker-tag" :class="s.visibility === 'public' ? 'is-public' : 'is-private'">
                {{ s.visibility === 'public' ? '公共' : '私有' }}
              </span>
              <span class="picker-sid mono">{{ s.scenarioId }}</span>
              <span class="zone-spacer"></span>
              <button v-if="inQueue(s.scenarioId)" class="picker-add is-in" disabled>✓ 在队列里</button>
              <button v-else class="picker-add" :data-testid="`runner-add-btn-${s.scenarioId}`"
                @click="addToQueue(s.scenarioId)">＋ 加入</button>
            </div>
          </div>
        </div>

        <div class="runner-card">
          <div class="zone-head">
            <span class="zone-name">执行队列</span>
            <QTip text="卡片上没有状态标 — 场景与方案都是无状态的。能显示的两类信息都不是场景状态:预检结果绑在「场景 × 当前所选方案 × 当前绑定」上,换方案就变;影响面(引用的接口有未处理适配变更)来自适配事件,技术运营可见,同样是普通文字行。" />
            <span v-if="queue.length" class="queue-count mono">{{ queue.length }}</span>
            <span class="zone-spacer"></span>
            <span class="zone-hint">{{ queue.length ? '每条各自配方案,不是一个方案' : '空' }}</span>
          </div>

          <div v-if="queue.length === 0" class="queue-empty">
            队列是空的 — 点右上「＋ 从场景库添加」挑几条。要跑单条,在编排页点「运行」也可以。
          </div>

          <div v-for="(item, i) in queue" :key="`${item.scenarioId}:${i}`"
            class="queue-item"
            :class="{ selected: i === selectedIdx, fatal: isFatal(item) }"
            :data-testid="`queue-item-${i}`"
            @click="selectedIdx = i">
            <div class="queue-item-main">
              <div class="queue-title">
                <span class="queue-name">{{ item.name }}</span>
                <span class="queue-sid mono">{{ item.scenarioId }}</span>
                <span v-if="isCustomized(item)" class="queue-custom" title="右栏改过方案原值以外的配置">已定制</span>
                <span class="zone-spacer"></span>
                <a class="queue-open" title="在编排页打开这条场景" @click.stop
                  :href="composerUrl(item.scenarioId)">打开编排 ↗</a>
              </div>
              <div class="queue-scheme">
                <span class="scheme-label">方案</span>
                <select class="scheme-select" data-testid="queue-scheme"
                  :value="item.schemeId"
                  @click.stop
                  @change="onItemSchemeChange(item, ($event.target as HTMLSelectElement).value)">
                  <option v-for="s in item.schemes" :key="s.schemeId" :value="s.schemeId">
                    {{ s.name }}{{ s.isDefault ? '(默认)' : '' }}
                  </option>
                </select>
                <span class="scheme-meta">{{ schemeMeta(item) }}</span>
              </div>
              <!-- 预检结果 = 普通文字行,不是状态 pill(§1.4:别发明用例生命周期) -->
              <div class="precheck-line" :data-testid="`precheck-${i}`">
                <template v-if="item.prechecking">预检中…</template>
                <template v-else-if="!item.precheck">
                  <span class="pc-faint">未预检(预检服务不可达 ≠ 不可跑,发起不拦)</span>
                </template>
                <template v-else-if="item.precheck.schemeValid">
                  <span class="pc-ok">预检通过</span>
                  <template v-if="item.precheck.unboundServices.length">
                    <span class="pc-warn">
                      {{ item.precheck.unboundServices.length }} 条服务引用未声明 — 现场填 URL 即可(右栏「用户与服务」)
                    </span>
                  </template>
                  <span
                    v-if="item.precheck.builtinAuthShadowed?.length"
                    class="pc-warn"
                    :data-testid="`precheck-shadowed-${i}`"
                  >
                    此场景依赖属主的内置凭证({{ item.precheck.builtinAuthShadowed.join('、') }}),你的凭证里没有同名别名 — 执行会在认证阶段失败;
                    <a class="pc-fix" @click.stop href="/profile/credentials">去「我的凭证」补齐 ↗</a>
                  </span>
                  <span
                    v-if="item.precheck.missingAuths?.length"
                    class="pc-warn"
                    data-testid="runner-missing-auths"
                  >凭证条目未装载:{{ item.precheck.missingAuths.join('、') }}<template v-if="item.precheck.projectMissingAuths != null && !item.precheck.projectMissingAuths.length"> — 项目凭证已覆盖,发起前在右侧切「项目凭证」即可</template><template v-if="item.precheck.envUnspecified"> — 若全数未装载,根因多是标签不可解析(见下)</template>;
                  </span>
                  <span
                    v-if="item.precheck.ambiguousAuths?.length"
                    class="pc-warn"
                    data-testid="runner-ambiguous-auths"
                  >身份条目命中多候选账户(同引用多行且无同标签唯一命中):{{ item.precheck.ambiguousAuths.join('、') }} — 发起会被预检硬门拦截(409);请调整条目环境标签或清理同名账户;
                  </span>
                  <span
                    v-if="item.precheck.envMixed"
                    class="pc-warn"
                    data-testid="runner-env-mixed"
                  >身份条目的环境标签不一致(混拼)— 发起会被预检硬门拦截;
                    <a class="pc-fix" @click.stop href="/service-admin">去「服务注册」统一条目标签 ↗</a>
                  </span>
                  <span
                    v-if="item.precheck.envUnspecified"
                    class="pc-warn"
                    data-testid="runner-env-unspecified"
                  >执行标签不可解析:条目标签 &gt; 项目默认 &gt; 平台默认 均未命中 — 发起会被预检硬门拦截;给身份条目设置标签,或建/设默认环境 ↗</span>
                  <span
                    v-for="(w, wi) in item.precheck.envWarnings ?? []"
                    :key="`envwarn-${wi}`"
                    class="pc-warn"
                    :data-testid="`runner-env-warning-${i}-${wi}`"
                  >{{ w }}</span>
                </template>
                <template v-else-if="item.precheck.execConfigError">
                  <!-- 配置不可用不是方案的问题:派发面同一配置是 404,要修的
                       是启动条的执行配置下拉,不是方案工作台 -->
                  <span class="pc-fatal" data-testid="runner-exec-config-error">{{ execConfigErrorText(item) }}</span>
                  <a class="pc-fix" data-testid="runner-exec-config-fix" @click.stop.prevent="focusExecConfig">选执行配置 ↗</a>
                </template>
                <template v-else>
                  <span class="pc-fatal">这个方案跑不了,换一个方案就能跑。</span>
                  <span v-if="item.precheck.deadDatasetIds.length" class="pc-fatal">
                    数据集 {{ item.precheck.deadDatasetIds.join('、') }} 已删除;
                  </span>
                  <span v-if="item.precheck.danglingEntryIds.length" class="pc-fatal">
                    {{ item.precheck.danglingEntryIds.length }} 条注入条目悬空;
                  </span>
                  <span v-if="!item.precheck.schemeFound" class="pc-fatal">方案已被删除。</span>
                  <a class="pc-fix" @click.stop :href="scenarioSchemesUrl(item.scenarioId)">去方案工作台修复 ↗</a>
                </template>
              </div>
            </div>
            <button class="queue-remove" title="移出队列" @click.stop="removeFromQueue(i)">×</button>
          </div>
        </div>
      </div>

      <!-- ═══════ 右栏:选中条的运行配置(RunConfigPanel 内嵌,footer=false) ═══════ -->
      <div class="runner-card runner-right">
        <div class="zone-head">
          <span class="zone-name">运行配置</span>
          <QTip text="右栏的改动即时应用到选中条 —— 方案、绑定、凭证来源、参数,改了就是发起时用的那一份;这里不直接发起,整批发起用下面的启动条。" />
          <span class="zone-spacer"></span>
          <span class="zone-hint" data-testid="runner-config-target">
            {{ selectedItem ? (selectedItem.name || selectedItem.scenarioId) : '—' }}
          </span>
        </div>

        <!-- 批级执行策略:原型顶部灰条 — 状态 pill 常驻,长说明收进问号(§1.2) -->
        <div class="policy-strip">
          <span class="policy-pill">暂未支持</span>
          <QTip text="批级执行策略(场景之间串行/并行、失败后停还是继续、整批统一绑定)本期不做 — 平台一次只发一条,没有承载它的数据结构;队列的真实含义 = 前端逐条顺序发起的 N 条独立执行。" />
        </div>

        <div v-if="!selectedItem" class="queue-empty">从队列里选一条,在这里配方案、绑定与参数。</div>
        <div v-else-if="assembly.loading.value" class="queue-empty">装配取数中…</div>
        <div v-else-if="assembly.loadError.value" class="queue-empty">
          装配失败:{{ assembly.loadError.value }}
        </div>
        <!-- 队列条持有运行配置,面板是它的编辑器:换选中条重新挂载(:key),
             挂载时从条目回填(initial-scheme-id / initial-opts),改动经
             change 即时写回。预检、发起、生效预览消费的是同一份 -->
        <RunConfigPanel
          v-else
          :key="`${selectedItem?.scenarioId}:${selectedIdx}`"
          :footer="false"
          :project-id="runProjectId"
          :exec-config-id="execConfigId ? Number(execConfigId) : null"
          :initial-scheme-id="selectedItem?.schemeId"
          :initial-opts="selectedItem?.payload?.opts ?? null"
          :scenario="assembly.scenario.value"
          :data-sets="assembly.dataSets.value"
          :schemes="assembly.schemes.value"
          :service-rows="assembly.serviceRows.value"
          :step-orchestration-names="assembly.stepNames.value"
          :assertion-entries="assembly.registry.value.entries"
          :dead-entry-ids="assembly.surface.deadIds.value"
          data-testid="runner-panel"
          @change="onPanelChange"
          @confirm="onPanelChange"
        />

        <!-- 启动条(原型右栏底):启动的是可跑的条,跑不了的留在队列里 -->
        <div class="launch-bar">
          <div class="launch-text">
            <template v-if="queue.length === 0">队列是空的</template>
            <template v-else>
              队列 {{ queue.length }} 条 · <strong>{{ runnableCount }} 条可跑</strong>
              <template v-if="blockedCount"> · {{ blockedCount }} 条当前方案跑不了(换方案或修复,不连坐)</template>
              <template v-if="precheckingCount"> · {{ precheckingCount }} 条预检中</template>
              · 逐条顺序发起 · 按批次在执行记录里归并
            </template>
          </div>
          <div class="launch-actions">
            <!-- 执行配置分层②:整批共用的执行上下文(以谁/带什么 carry/
                 圈哪些条目)——「(默认链)」= 不显式选,项目默认配置生效
                 (带它的 carry 覆盖与圈定,不自动换用条目);预检随同一个
                 选择下发,换选择整队重跑 -->
            <label class="exec-cfg-label" for="runner-exec-config">执行配置</label>
            <select id="runner-exec-config" class="exec-cfg-select"
              data-testid="runner-exec-config" v-model="execConfigId"
              :disabled="!queue.length || launching">
              <option value="">(默认链)</option>
              <option v-for="c in execConfigs" :key="c.id" :value="String(c.id)">
                {{ c.name }}{{ c.isDefault ? '(默认)' : '' }}
              </option>
            </select>
            <QTip text="执行配置 = 这批执行共用的一套外部条件:条目换用、carry 覆盖和圈定。显式选定一套 = 它的三样都生效。不选 = 项目的默认配置生效(没有项目默认配置 = 不带配置):只带它的 carry 覆盖和圈定,不自动换用条目。环境不由配置指定,按生效身份的标签解析(条目标签 > 项目默认 > 平台默认)。预览可自证每个值的来路。" />
            <Button v-if="queue.length" variant="outline" size="sm" :disabled="launching"
              data-testid="runner-clear" @click="clearQueue">清空</Button>
            <Button size="sm" data-testid="runner-launch"
              :disabled="runnableCount === 0 || launching"
              @click="launchQueue">
              {{ launching ? launchProgress : `启动可跑的 ${runnableCount} 条 ▸` }}
            </Button>
          </div>
        </div>
      </div>
    </div>
  </ListPage>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useRouter } from 'vue-router'
import ListPage from '@/layouts/ListPage.vue'
import QTip from '@/components/scenario-lib/QTip.vue'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import { Button } from '@/components/ui/button'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { listScenarioOptions, listRunSchemes, precheckRun, runScenario } from '@/api/scenario-composer'
import { ApiError } from '@/api/http'
import type { PrecheckResult, SchemeV2, DataSetSelection } from '@/api/scenario-composer'
import { listExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import type { ScenarioOptionsItem } from '@/types/scenario-composer'
import { buildRunRequest, useRunAssembly, type RunConfirmOpts } from '@/composables/useRunAssembly'
import { composerUrl, executionsBatchUrl, scenarioSchemesUrl } from '@/utils/links'

const router = useRouter()

/** 页头问号弹层 = 短定位 + 原页尾图例两段(逐页收纳批:页尾说明区不常驻) */
const pageTip = '发起执行的地方:搭一条队列 — 每条选方案 → 补齐绑定 → 一次启动。以前这是编排页里的运行对话框,只能从单条场景进,独立成页之后队列才成立'
  + '\n\n'
  + '设计重心从「单条运行对话框」变回「跑道 + 队列」。对话框是从某一条场景里弹出来的,天然只能跑一条;独立成页的唯一实质增益是「这次回归跑这 3 条」。批的真实含义:队列 = 前端逐条调 runScenario,N 条独立 execution 共用批次号在执行记录里归并;队列不落库,是一次性的挑选 — 要复用的是方案,「哪些场景一起跑」将来归套件。'
  + '\n\n'
  + '预检走服务端(POST /run/precheck,判定复用 preview-plate 装配链):失效判定服务端唯一实现,队列 N 条不必各装配一次。单条执行的总量闸(rows × 注入条目 × nRuns ≤ 200)由后端 dispatch 拦截;队列的跨执行合计待定。'

/** 单条队列项:一次性挑选,不落库(§1.2/§8)。队列条持有这条的运行配置:
 *  schemeId(卡片上的方案下拉与右栏的方案 chip 写同一个值)+ payload
 *  (右栏改动经 change 即时写回的绑定 / 凭证来源 / 参数);没动过右栏的
 *  条 payload 为空,按所选方案展平(默认方案 = 基线)。预检、发起、右栏的
 *  生效预览消费的都是这一份。 */
interface QueueItem {
  scenarioId: string
  name: string
  schemes: SchemeV2[]
  schemeId: string
  precheck: PrecheckResult | null
  prechecking: boolean
  /** 预检请求序号(台账 §3.88 做法):换方案、换执行配置都会重跑预检,
   *  晚到的旧结论不得覆盖新选择 */
  precheckSeq: number
  /** 这份预检结论所带的执行配置('' = 没带,后端按项目默认行预检)——
   *  execConfigError 的文案据此分「选定的那套」与「项目默认行」 */
  precheckCfgId: string
  payload: { selection: DataSetSelection[]; opts: RunConfirmOpts } | null
}

// ── 场景库面板(只列能跑的)──────────────────────────────────────
/** options 轻量形态(§4.2):picker 只要 id/name/visibility。 */
const pickerList = ref<ScenarioOptionsItem[]>([])
const pickerOpen = ref(false)
const pickerQuery = ref('')
const picking = ref(false)

const filteredPicker = computed(() => {
  const q = pickerQuery.value.trim().toLowerCase()
  if (!q) return pickerList.value
  return pickerList.value.filter((s) =>
    (s.name || '').toLowerCase().includes(q)
    || s.scenarioId.toLowerCase().includes(q))
})

// G2:检索下推服务端(300ms 防抖)—— options 端点有分页,本地过滤
// 只作用于已加载页,场景过百后第 101 条会静默丢失;带 q 重拉修复。
async function loadPicker(q = ''): Promise<void> {
  try {
    // 发起要过属主闸(owner ∨ 引用):一律只列自己创建的(scope=mine,
    // 含自己已发布的)。authz W3 起管理员对他人私有场景无执行权,
    // 「管理员全列」只会列出跑不了的场景
    const env = await listScenarioOptions({
      page_size: 100,
      q: q || undefined,
      scope: 'mine',
    })
    pickerList.value = env.items
  } catch (e) {
    showError('加载场景清单', e)
  }
}

onMounted(() => void loadPicker())
let pickerSeq = 0
watch(pickerQuery, (q) => {
  const seq = ++pickerSeq
  setTimeout(() => {
    if (seq !== pickerSeq) return
    void loadPicker(q.trim())
  }, 300)
})

function inQueue(sid: string): boolean {
  return queue.value.some((q) => q.scenarioId === sid)
}

// ── 队列 ─────────────────────────────────────────────────────────
const queue = ref<QueueItem[]>([])
const selectedIdx = ref(0)
const selectedItem = computed(() => queue.value[selectedIdx.value] ?? null)

async function addToQueue(sid: string) {
  if (!sid || inQueue(sid)) return
  if (picking.value) return
  picking.value = true
  try {
    const meta = pickerList.value.find((s) => s.scenarioId === sid)
    const schemes = await listRunSchemes(sid)
    const item: QueueItem = {
      scenarioId: sid,
      name: meta?.name || sid,
      schemes,
      schemeId: schemes.find((s) => s.isDefault)?.schemeId ?? schemes[0]?.schemeId ?? '',
      precheck: null,
      prechecking: true,
      precheckSeq: 0,
      precheckCfgId: '',
      payload: null,
    }
    queue.value.push(item)
    // push 后必须取响应式代理再交给预检:闭包里的 item 是原始对象,
    // 改它的字段不触发 computed(启动条的「可跑/预检中」计数会滞留)
    const reactiveItem = queue.value[queue.value.length - 1]!
    selectedIdx.value = queue.value.length - 1
    void precheckItem(reactiveItem)
  } catch (e) {
    showError('加入队列', e)
  } finally {
    picking.value = false
  }
}

function removeFromQueue(i: number) {
  queue.value.splice(i, 1)
  if (selectedIdx.value >= queue.value.length) selectedIdx.value = queue.value.length - 1
}

function clearQueue() {
  queue.value = []
  selectedIdx.value = 0
}

/** 换方案 = 换一个「用例 × 方案」判定面(§1.4):预检必须重跑,已应用的
 *  定制配置作废(它是绑在被换掉的方案上的)。 */
async function onItemSchemeChange(item: QueueItem, schemeId: string) {
  item.schemeId = schemeId
  item.payload = null
  item.precheck = null
  item.prechecking = true
  void precheckItem(item)
}

async function precheckItem(item: QueueItem) {
  const seq = ++item.precheckSeq
  const cfgId = execConfigId.value
  try {
    // 整批共用的执行配置随预检下发,口径与发起同一套:后端按派发同序解析
    // (省略 = 项目默认行)。不带的话,选了非默认配置时预检查的是默认行、
    // 发起用的是选定行
    const [res] = await precheckRun([{
      scenarioId: item.scenarioId, schemeId: item.schemeId,
      ...(cfgId ? { execConfigId: Number(cfgId) } : {}),
    }])
    if (seq !== item.precheckSeq) return   // 晚到:期间已换方案 / 换配置
    item.precheck = res
    item.precheckCfgId = cfgId
  } catch {
    if (seq !== item.precheckSeq) return
    item.precheck = null   // 预检不可达 ≠ 不可跑:留「未预检」文字行,发起不拦
  } finally {
    if (seq === item.precheckSeq) item.prechecking = false
  }
}

/** 方案判定终态(卡片红调的依据):预检落定且 schemeValid=false */
function isFatal(item: QueueItem): boolean {
  return !item.prechecking && item.precheck !== null && !item.precheck.schemeValid
}

const runnableCount = computed(() =>
  queue.value.filter((q) => !q.prechecking && q.precheck?.schemeValid).length)
const blockedCount = computed(() =>
  queue.value.filter((q) => isFatal(q)).length)
const precheckingCount = computed(() =>
  queue.value.filter((q) => q.prechecking).length)

/** 方案行的摘要文字(数据集组数 / 注入条数 / 次数)— 只读真实存量 */
function schemeMeta(item: QueueItem): string {
  const payload = item.payload && isCustomized(item) ? item.payload : null
  if (payload) {
    const parts: string[] = []
    parts.push(payload.selection.length ? `${payload.selection.length} 数据集` : '基线')
    if (payload.opts.nRuns && payload.opts.nRuns !== 1) parts.push(`${payload.opts.nRuns} 次`)
    if (payload.opts.parallel && payload.opts.parallel > 1) parts.push(`并发 ${payload.opts.parallel}`)
    return `定制 · ${parts.join(' · ')}`
  }
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  if (!scheme || scheme.isDefault) return '基线(无数据集 / 注入)'
  const parts: string[] = []
  parts.push(scheme.dataSetSelection.length ? `${scheme.dataSetSelection.length} 数据集` : '基线')
  if (scheme.injectionEntryIds.length) parts.push(`${scheme.injectionEntryIds.length} 注入条目`)
  parts.push(`${scheme.options.n_runs ?? 1} 次`)
  if ((scheme.options.parallel ?? 1) > 1) parts.push(`并发 ${scheme.options.parallel}`)
  return parts.join(' · ')
}

// ── 右栏装配(选中条一个装配体,选中变化即 load)───────────────────
const assembly = useRunAssembly(computed(() => selectedItem.value?.scenarioId ?? null))
/** S8 收口:选中条属我所在的普通项目 → 运行面板可切项目凭证 */
const authStore = useAuthStore()
const runProjectId = computed<number | null>(() => {
  const pid = (assembly.scenario.value as { projectId?: number | null } | null)
    ?.projectId ?? null
  if (pid == null) return null
  return authStore.projects.some((p) => p.id === pid && p.kind === 'normal')
    ? pid : null
})
const loadedFor = ref<string | null>(null)
watch(() => [selectedItem.value?.scenarioId, selectedItem.value?.schemeId] as const,
  async ([sid]) => {
    if (!sid) return
    if (loadedFor.value !== sid) {
      await assembly.load()
      loadedFor.value = sid
    }
  }, { immediate: true })

/** 右栏的任何改动即时写回选中条 —— 队列条持有运行配置,右栏是它的编辑器。
 *  (2026-12-15 评审 P1-01:此前右栏内嵌态没有确认键,面板里的方案 chip /
 *  绑定 / 凭证来源 / 参数到不了这里 —— 用户在生效预览里看到的是自建方案
 *  + 项目凭证,预检与发起用的却是卡片上的方案与方案原值。)
 *  方案变了 = 换判定面,预检重跑(同卡片上的方案下拉);绑定 / 凭证来源 /
 *  参数不在预检入参里,发起时随请求下发。 */
function onPanelChange(selection: DataSetSelection[], opts: RunConfirmOpts) {
  const item = selectedItem.value
  if (!item) return
  // 先换方案(它会清掉上一方案的配置),再存这一份
  if (opts.schemeId !== item.schemeId) onItemSchemeChange(item, opts.schemeId)
  item.payload = { selection, opts }
}

/** 右栏改过配置(超出方案自身的值):默认方案 = 带了参数 / 绑定 / 调试 /
 *  凭证来源;自建方案的参数只读,能改的只有凭证来源 */
function isCustomized(item: QueueItem): boolean {
  const opts = item.payload?.opts
  if (!opts) return false
  const scheme = item.schemes.find((s) => s.schemeId === opts.schemeId)
  if (scheme && !scheme.isDefault) return opts.credentialSource === 'project'
  return Object.keys(opts).some((k) => k !== 'schemeId' && k !== 'schemeName')
}

// ── 发起:前端逐条顺序调 runScenario(§1.2),共享 batchId ──────────
const launching = ref(false)
const launchProgress = ref('')

// 执行配置分层②:整批共用的执行上下文('' = 不显式选,项目默认配置生效)
const execConfigs = ref<ExecConfigRow[]>([])
const execConfigId = ref('')

/** 换执行配置 = 整队的判定面都变了:每条的预检结论是按上一套配置算的
 *  (省略 = 项目默认行,显式 = 选定行),必须整体重跑,同 onItemSchemeChange。
 *  发起中下拉已禁用,到不了这里。 */
watch(execConfigId, () => {
  if (launching.value) return
  for (const item of queue.value) {
    item.precheck = null
    item.prechecking = true
    void precheckItem(item)
  }
})

/** 执行配置不可用(后端 execConfigError,码同派发面 404
 *  exec_config_not_found):这条不可跑的原因在配置不在方案。文案按当时
 *  预检所带的配置分两种 —— 显式选定的那套不可用 / 没选时项目默认行不可用
 *  (默认行没有使用权限同样拒绝,不降为无配置)。 */
function execConfigErrorText(item: QueueItem): string {
  return item.precheckCfgId
    ? '选定的执行配置不可用(不存在或你无权使用)— 发起会被同样拒绝;换一套配置或改回「(默认链)」即可'
    : '项目默认执行配置不可用(你无权使用)— 发起会被同样拒绝;显式选一套你有权使用的配置即可'
}

/** 修复入口在启动条的下拉,不跳页:把焦点交过去 */
function focusExecConfig(): void {
  document.getElementById('runner-exec-config')?.focus()
}

onMounted(() => {
  void loadPicker()
  listExecConfigs().then((rows) => { execConfigs.value = rows })
    .catch(() => { execConfigs.value = [] })   // 读不到不阻塞发队列
})

function payloadOf(item: QueueItem): { selection: DataSetSelection[]; opts: RunConfirmOpts } {
  if (item.payload) return item.payload
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  if (scheme && !scheme.isDefault) {
    // 自建方案原样展平(与 RunConfigPanel confirm 同构,不允许运行时篡改)
    return {
      selection: scheme.dataSetSelection.map((x) => ({ ...x })),
      opts: {
        schemeId: scheme.schemeId,
        schemeName: scheme.name,
        ...(scheme.options.step_to != null ? { stepTo: scheme.options.step_to } : {}),
        ...(scheme.options.n_runs !== 1 ? { nRuns: scheme.options.n_runs } : {}),
        ...(scheme.options.parallel !== 1 ? { parallel: scheme.options.parallel } : {}),
        ...(Object.keys(scheme.serviceBindings).length
          ? { serviceBindings: { ...scheme.serviceBindings } } : {}),
        ...(scheme.injectionEntryIds.length
          ? { injectionEntryIds: [...scheme.injectionEntryIds] } : {}),
      },
    }
  }
  const dft = scheme ?? { schemeId: item.schemeId, name: '默认方案' }
  return { selection: [], opts: { schemeId: dft.schemeId, schemeName: dft.name } }
}

/** 客户端生成批次键(执行设计 §1.2):b-<base36 时间戳>-<随机>,执行记录
 *  据此把 N 条独立 execution 归并成一个批视图。 */
function genBatchId(): string {
  const rnd = Math.floor(Math.random() * 36 ** 4).toString(36).padStart(4, '0')
  return `b-${Date.now().toString(36)}-${rnd}`
}

/** 启动失败的错误行:M3 §8.5 预检硬门 409 七码(env_mixed /
 * env_unspecified / identity_missing / account_missing / account_ambiguous
 * / login_missing / address_missing)带结构化 code + 自含指引文案
 * (上下文名单在 message 里),标「预检未过」与网络/超闸类失败区分。 */
function fmtLaunchError(e: unknown): string {
  if (e instanceof ApiError && e.status === 409 && typeof e.code === 'string')
    return `预检未过(${e.code}):${e.message}`
  return e instanceof Error ? e.message : String(e)
}

/** 启动可跑的条(原型语义):预检未过的不连坐 — 留在队列里等换方案/修复,
 *  末尾汇总告知。全部不可跑时按钮本就禁用。 */
async function launchQueue() {
  if (launching.value) return
  const targets = queue.value.filter((q) => !q.prechecking && q.precheck?.schemeValid)
  if (targets.length === 0) return
  launching.value = true
  const batchId = genBatchId()
  const failures: string[] = []
  // 只移除**已成功发起**的队列项 —— 此前
  // clearQueue() 无条件清空,发起失败(409 硬门等)的条也被清走,与
  // 「留在队列等修复」的注释/文案矛盾。
  const launchedKeys = new Set<string>()
  const keyOf = (q: QueueItem) => `${q.scenarioId}:${q.schemeId}`
  let done = 0
  for (const item of [...targets]) {
    done += 1
    launchProgress.value = `发起中 ${done}/${targets.length}…`
    const { selection, opts } = payloadOf(item)
    try {
      await runScenario({
        ...buildRunRequest(item.scenarioId, selection, opts),
        // 分层②:整批共用的执行配置(显式选定才带;'' = 默认链)
        ...(execConfigId.value ? { execConfigId: Number(execConfigId.value) } : {}),
        batchId,
      })
      launchedKeys.add(keyOf(item))
    } catch (e) {
      // 单条失败不连坐(404 数据集被删 / 409 超闸与预检硬门等)— 记下继续,末尾汇总
      failures.push(`${item.name}:${fmtLaunchError(e)}`)
    }
  }
  launching.value = false
  const skipped = queue.value.length - targets.length
  const parts: string[] = []
  if (failures.length) {
    parts.push(`${targets.length - failures.length}/${targets.length} 条已发起,${failures.length} 条失败:${failures.join('；')}`)
    parts.push(`${failures.length} 条已留在队列,可修复后重发`)
  } else {
    parts.push(`已发起 ${targets.length} 条(批次 ${batchId})`)
  }
  if (skipped > 0) parts.push(`${skipped} 条未启动(方案跑不了,已留在队列)`)
  if (failures.length) toast.warning({ message: parts.join('；'), duration: 8000 })
  else toast.success(parts.join('；'))
  queue.value = queue.value.filter((q) => !launchedKeys.has(keyOf(q)))
  if (selectedIdx.value >= queue.value.length) selectedIdx.value = 0
  router.push(executionsBatchUrl(batchId))
}
</script>

<style scoped>
.runner-grid {
  display: grid; grid-template-columns: minmax(22.5rem, 5fr) minmax(0, 7fr);
  gap: 1rem; align-items: start;
}
.runner-left { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }

.runner-card {
  background: var(--c-surface); border: 1px solid var(--sl-line);
  border-radius: 0.625rem; padding: 0.75rem 1rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
.zone-head { display: flex; align-items: center; gap: 0.5rem; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--sl-ink);
  padding-left: 0.625rem; border-left: 3px solid var(--sl-accent);
}
.zone-spacer { flex: 1; }
.zone-hint { font-size: 0.6875rem; color: var(--proof-muted); }
.queue-count {
  font-size: 0.75rem; font-weight: 700; color: var(--sl-accent);
  background: var(--soft-accent-bg); border-radius: 62.4375rem; padding: 0 0.5rem;
}

/* ── 顶部一次性队列说明(原型 lead 区;计数 chip 常驻,语义在问号) ── */
.queue-lead {
  display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap;
  padding: 0.625rem 0.875rem; border-radius: 0.5rem;
  background: var(--proof-subtle); border: 1px solid var(--sl-line);
}
.lead-chip {
  flex: none; font-size: 0.6875rem; font-weight: 600;
  color: var(--sl-accent); background: var(--soft-accent-bg); border-radius: 0.25rem; padding: 0.125rem 0.5rem;
}

/* ── 场景库面板 ────────────────────────────────────────────────── */
.picker-search {
  width: 100%; padding: 0.4375rem 0.625rem; font-size: 0.8125rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface);
}
.picker-search:focus { outline: none; border-color: var(--sl-accent); }
.picker-list {
  max-height: 15.5rem; overflow-y: auto;
  border: 1px solid var(--proof-border); border-radius: 0.5rem;
}
.picker-empty {
  padding: 1.125rem 0.75rem; text-align: center; font-size: 0.75rem; color: var(--proof-muted);
}
.picker-row {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.4375rem 0.625rem; border-bottom: 1px solid var(--proof-border);
}
.picker-row:last-child { border-bottom: none; }
.picker-name {
  font-size: 0.78125rem; font-weight: 600; color: var(--sl-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 40%;
}
.picker-tag {
  flex: none; font-size: 0.625rem; font-weight: 600; padding: 0.0625rem 0.375rem; border-radius: 0.25rem;
}
.picker-tag.is-private { color: var(--proof-muted); background: var(--proof-subtle); }
.picker-tag.is-public { color: var(--proof-info); background: var(--proof-info-bg); }
.picker-sid { font-size: 0.65625rem; color: var(--proof-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.picker-add {
  flex: none; padding: 0.1875rem 0.625rem; font-size: 0.6875rem; font-weight: 600;
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
  background: var(--c-surface); color: var(--sl-accent); cursor: pointer;
}
.picker-add:hover { border-color: var(--sl-accent); background: var(--soft-accent-bg); }
.picker-add.is-in { color: var(--proof-muted); cursor: default; }

/* ── 队列项:卡片行,预检 = 文字行(无状态 pill,§1.4) ─────────── */
.queue-empty {
  padding: 1.25rem 0.75rem; text-align: center; font-size: 0.78125rem;
  color: var(--proof-muted);
  border: 1px dashed var(--sl-line); border-radius: 0.5rem;
}
.queue-item {
  display: flex; gap: 0.5rem; align-items: flex-start;
  padding: 0.625rem 0.75rem; cursor: pointer;
  border: 1px solid var(--sl-line); border-radius: 0.5rem;
  transition: border-color .15s, background .15s;
}
.queue-item:hover { background: var(--proof-subtle); }
.queue-item.selected { border-color: var(--sl-accent); background: var(--proof-selected); }
.queue-item.fatal { border-color: var(--sl-bad); background: var(--proof-failed-bg); }
.queue-item.fatal.selected { border-color: var(--sl-bad); background: var(--proof-failed-bg); }
.queue-item-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.375rem; }
.queue-title { display: flex; align-items: baseline; gap: 0.5rem; min-width: 0; }
.queue-name {
  font-weight: 600; font-size: 0.8125rem; color: var(--sl-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.queue-sid {
  font-size: 0.6875rem; color: var(--proof-muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.queue-custom {
  flex: none; font-size: 0.625rem; font-weight: 600; padding: 0.0625rem 0.375rem; border-radius: 62.4375rem;
  background: var(--soft-accent-bg); color: var(--sl-accent);
}
.queue-open {
  flex: none; font-size: 0.6875rem; color: var(--sl-accent); cursor: pointer; white-space: nowrap;
}
.queue-open:hover { text-decoration: underline; }
.queue-scheme { display: flex; align-items: center; gap: 0.5rem; font-size: 0.75rem; color: var(--proof-muted); flex-wrap: wrap; }
.scheme-label { flex: none; font-size: 0.6875rem; color: var(--proof-muted); }
.scheme-select {
  max-width: 12.5rem; padding: 0.1875rem 0.375rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface);
}
.scheme-meta { font-size: 0.6875rem; color: var(--proof-muted); }
.precheck-line { font-size: 0.71875rem; line-height: 1.7; }
.pc-ok { color: var(--sl-ok); font-weight: 600; }
.pc-warn { color: var(--sl-warn); }
.pc-faint { color: var(--proof-muted); }
.pc-fatal { color: var(--sl-bad); }
.pc-fix {
  color: var(--sl-bad); cursor: pointer; white-space: nowrap;
  border: 1px solid var(--sl-bad); border-radius: 0.375rem; padding: 0.0625rem 0.5rem; font-size: 0.6875rem;
}
.pc-fix:hover { background: var(--proof-failed-bg); }
.queue-remove {
  flex: none; width: 1.375rem; height: 1.375rem; border-radius: 0.375rem;
  border: none; background: transparent; color: var(--proof-muted);
  cursor: pointer; font-size: 0.875rem; line-height: 1;
}
.queue-remove:hover { background: var(--proof-failed-bg); color: var(--sl-bad); }

/* ── 右栏 ─────────────────────────────────────────────────────── */
.runner-right { min-width: 0; }
.policy-strip {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.5rem 0.75rem; border-radius: 0.5rem;
  background: #F3F5F8; border: 1px solid var(--sl-line);
}
.policy-pill {
  flex: none; font-size: 0.625rem; font-weight: 600; padding: 0.0625rem 0.5rem; border-radius: 62.4375rem;
  color: var(--proof-muted); background: var(--proof-subtle);
}

/* 启动条(原型右栏底) */
.launch-bar {
  display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap;
  padding-top: 0.75rem; border-top: 1px solid var(--sl-line);
}
.launch-text { flex: 1; min-width: 13.75rem; font-size: 0.71875rem; color: var(--proof-muted); line-height: 1.7; }
.launch-text strong { color: var(--sl-ink); }
.launch-actions { display: flex; gap: 0.5rem; align-items: center; }
.exec-cfg-label { font-size: 0.6875rem; color: var(--proof-muted); }
.exec-cfg-select {
  max-width: 11.25rem; padding: 0.1875rem 0.375rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface); color: var(--sl-ink);
}
.exec-cfg-select:disabled { color: var(--proof-muted); background: #F3F5F8; }

.mono { font-family: var(--font-mono, monospace); }

@media (max-width: 1280px) {
  .runner-grid { grid-template-columns: 1fr; }
}
</style>
