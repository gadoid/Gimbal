<!-- ExecutionsList.vue — 执行记录(执行设计 §3,按 3 号原型实现)。
     台账,判断留给别人:只负责把单子记准、把信号标出来。

     原型落点:
     * KPI 带 = 一张白卡,指标间细竖线分隔;通过率带绿/红微条
       (改制:全局通过率无判断价值 — 通过率由当前筛选结果
       客户端重算:搜执行号 = 该单用例口径,批次 = 批内全部执行,
       状态/时间 = 筛后执行集合;其余指标仍走服务端 summary)
     * 筛选行 = 搜索(场景/执行号)+ 状态 + 时间窗 + 批次 chip + 查询钮;
       条件改动不即时生效,点「查询」/回车统一发起(选中即查询会连打
       请求,也看不出哪个条件组合产出了当前列表)
     * 表列序:#(执行号) / 场景 / 方案 / 开始 / 行(通过/失败/总)/ 状态 / 信号 / 操作
     * 信号列(§3.2):连续第 N 次失败(琥珀)/ 认证快速失败(红,无行可分析)
       / 配置漂移依赖前置①(执行时注入快照),本期不出现 — 不发明系统没有的信号
     * 展开行只放两样(§3.3):执行时注入快照 + 下一步入口(详情 / 重跑)。
       「用这次执行做来源分析」的置灰占位 2026-12-09 去掉(梳理稿删除 4):
       功能没有实现,入口一直是灰的 —— 不发明假入口,也不留点不动的入口;
       字段来源分析(事实模式)落地时在「下一步」里加回
     * 同配置重跑(POST /executions/{id}/rerun,按 config_json 重建配方)
     * 原型页尾图例(台账定位 + 信号口径)与 KPI 口径行已并入页头/KPI 带
       的问号弹层(逐页收纳),页内不再常驻说明段 -->
<template>
  <ListPage title="执行记录" icon="history" width="wide" frame card :reset-key="page"
    :subtitle="pageTip">
    <!-- 分析组数据范围徽章(原范围条,2026-12-03 三轮精简:只读徽章,
         移入标题组问号后;范围由 URL 承载(?projectId=),回全局走侧栏入口 / 深链) -->
    <template #title-badge>
      <span class="scope-badge" data-testid="exec-scope-badge">
        数据范围：{{ filterProjectId ? projectScopeName : '全局' }}
      </span>
    </template>
    <!-- KPI 带 / 筛选行 / 批次横幅都落固定区(toolbar):列表体在滑轨里滚,
         这三段与页头、底部分页条都不动 -->
    <template #toolbar>
    <!-- ── KPI 带(§3.5;一张白卡,竖线分隔;execution 级量)────────── -->
    <div v-if="summary" class="kpi-band" data-testid="exec-kpi-band">
      <div class="kpi">
        <span class="kpi-num">{{ summary.activeExecutions }}</span>
        <span class="kpi-label">进行中</span>
        <span class="kpi-sub">排队 + 运行中</span>
      </div>
      <div class="kpi">
        <span class="kpi-num">{{ summary.totalExecutions }}</span>
        <span class="kpi-label">近 {{ summary.windowDays }} 天执行</span>
        <span class="kpi-sub">共 {{ summary.totalRuns }} 次运行</span>
      </div>
      <div class="kpi">
        <span class="kpi-num">{{ scopeStats.rate == null ? '—' : (scopeStats.rate * 100).toFixed(1) + '%' }}</span>
        <span class="kpi-label">通过率(随筛选重算)</span>
        <span class="kpi-pass-bar" :title="`通过 ${scopeStats.passed} · 失败 ${scopeStats.failed}`">
          <i :style="{ width: passBarWidth }"></i>
        </span>
        <span class="kpi-sub">口径:{{ rateScopeLabel }}</span>
      </div>
      <div class="kpi">
        <span class="kpi-num">{{ summary.avgDurationSec == null ? '—' : formatDuration(summary.avgDurationSec) }}</span>
        <span class="kpi-label">平均耗时(单)</span>
        <span class="kpi-sub">execution 级:开始 → 结束;行级分布等落库</span>
      </div>
      <div class="kpi" :class="{ 'kpi-warn': summary.repeatFailureScenarios > 0 }">
        <span class="kpi-num">{{ summary.repeatFailureScenarios }}</span>
        <span class="kpi-label">反复失败场景</span>
        <span class="kpi-sub">连挂 ≥3;点信号列看清是哪条</span>
      </div>
      <!-- 指标口径:原 kpi-foot 常驻行,逐页收纳批收进问号弹层 -->
      <div class="kpi-tip">
        <QTip text="计数为本人口径(owner 硬隔离,聚合不突破个体)· 通过率由筛选结果重算:搜执行号 = 该单条执行口径,批次 = 批内全部执行 · 点「查询」生效 · 列表每 10s 刷新" />
      </div>
    </div>

    <!-- ── 筛选(§3.4:搜索 + status / 时间范围 / 批次 + 查询钮)───────
         改制:筛选条件改动不再即时生效,统一点「查询」发起
         (选中即查询会连打请求,且看不出哪个条件组合产出了当前列表);
         批次 chip 来自信号列点选,选 + 查一步到位,仍即时生效。 -->
    <div class="filter-row w-full">
      <input v-model="query" class="filter-search" data-testid="exec-filter-search"
        placeholder="搜索场景 / 执行号" @keyup.enter="applyFilters" />
      <select v-model="filterStatus" class="filter-select" data-testid="exec-filter-status">
        <option value="">全部状态</option>
        <option v-for="(label, key) in STATUS_OPTIONS" :key="key" :value="key">{{ label }}</option>
      </select>
      <!-- 执行来源筛(页面稿 P15):四个 source_type 各筛各的;临时调用不归属项目
           (没有项目键):全局范围下照样命中,项目范围下与它叠加必为空(见下方提示) -->
      <select v-model="filterSource" class="filter-select" data-testid="exec-filter-source">
        <option value="">全部来源</option>
        <option v-for="(label, key) in SOURCE_OPTIONS" :key="key" :value="key">{{ label }}</option>
      </select>
      <select v-model="filterWindow" class="filter-select" data-testid="exec-filter-window">
        <option value="">全部时间</option>
        <option value="1">近 24 小时</option>
        <option value="7">近 7 天</option>
        <option value="30">近 30 天</option>
      </select>
      <span v-if="filterBatch" class="batch-chip" data-testid="exec-batch-chip">
        批次 {{ filterBatch }}
        <button class="batch-clear" title="清除批次筛" @click="clearBatch">×</button>
      </span>
      <!-- 条目号筛(动线评审中#6):令牌「最近调用」按条目号查回执的深链
           落点;与批次 chip 同款交互,清除即重查 -->
      <span v-if="filterClientRef" class="batch-chip" data-testid="exec-clientref-chip">
        条目 {{ filterClientRef }}
        <button class="batch-clear" title="清除条目号筛" @click="clearClientRef">×</button>
      </span>
      <Button size="sm" class="h-7" data-testid="exec-apply" @click="applyFilters">查询</Button>
      <span class="filter-spacer"></span>
      <span class="filter-count">
        共 {{ store.total }} 条 · <template v-if="failedTotal">失败 <strong>{{ failedTotal }}</strong> 条</template><template v-else>失败 0 条</template>
      </span>
    </div>

    <!-- 批次汇总横幅——批次筛生效时显示
         成员状态计数与时间跨度(只算本人可见的成员) -->
    <div v-if="appliedBatch && batchInfo" class="batch-banner w-full" data-testid="exec-batch-banner">
      <span class="batch-banner-title">批次 {{ batchInfo.batchId }}</span>
      <span>共 {{ batchInfo.total }} 条</span>
      <span v-for="(n, st) in batchInfo.counts" :key="st"
            :class="['batch-count', `status-${st}`]">{{ executionStatusText(String(st)) }} {{ n }}</span>
      <span class="batch-span">{{ batchSpanText }}</span>
    </div>

    <!-- 项目范围 × 临时调用:必为空的组合(临时调用不归属项目,没有项目键的行
         不进任何项目范围)—— 说一声,不让人对着空列表猜 -->
    <p
      v-if="filterProjectId != null && appliedSource === 'ad_hoc'"
      class="batch-banner w-full"
      data-testid="exec-source-scope-hint"
    >「临时调用」不归属项目:当前数据范围是「{{ projectScopeName }}」,按「临时调用」筛不出记录 —— 回全局范围(侧栏「执行记录」)再按来源筛。</p>
    </template>

    <div v-if="store.loading && store.list.length === 0" class="loading-state list-frame__state">加载中…</div>
    <Table v-else-if="filtered.length > 0" class="exec-table min-w-[73.75rem] table-fixed" wrapper-class="overflow-visible">
        <TableHeader>
          <TableRow>
            <TableHead class="w-[7%]">#</TableHead>
            <TableHead class="w-[20%]">场景</TableHead>
            <TableHead class="w-[11%]">方案</TableHead>
            <TableHead class="w-[13%]">开始</TableHead>
            <TableHead class="w-[9%]">行(通过 / 失败 / 总)</TableHead>
            <TableHead class="w-[8%]">状态</TableHead>
            <TableHead class="w-[24%]">信号</TableHead>
            <TableHead class="w-[8%] text-center">操作</TableHead>
          </TableRow>
        </TableHeader>
      <TableBody>
        <template v-for="row in filtered" :key="row.id">
          <TableRow :data-testid="`exec-list-row-${row.id}`" class="cursor-pointer"
            @click="expanded.has(row.id) ? expanded.delete(row.id) : expanded.add(row.id)">
            <TableCell><code class="mono exec-id">{{ row.id }}</code></TableCell>
            <TableCell>
              <div class="scenario-cell">
                <!-- Suite 层重构:suite_graph 执行显示 Suite 名并链到运行记录;
                     scenario_id 是占位 suite-<id>(非真实场景)。 -->
                <span class="scenario-name">
                  <template v-if="isSuiteGraph(row)">
                    <span class="suite-tag" title="Suite 编排执行(不计入成员场景的历史)">Suite 运行</span>
                    <router-link
                      v-if="row.suite_id"
                      :to="`/suites/${row.suite_id}?tab=runs`"
                      class="suite-link"
                      :data-testid="`exec-suite-link-${row.id}`"
                      @click.stop
                    >{{ row.scenario_display_name || row.scenario_id }}</router-link>
                    <template v-else>{{ row.scenario_display_name || row.scenario_id }}</template>
                  </template>
                  <template v-else>
                    <span v-if="sourceTag(row)" class="suite-tag" :data-testid="`exec-source-${row.id}`"
                      :title="SOURCE_TITLES[row.source_type ?? '']">{{ sourceTag(row) }}</span>
                    {{ row.scenario_display_name || row.scenario_id }}<template v-if="row.scenario_deleted">(已删)</template>
                  </template>
                </span>
                <!-- 场景 id 只在挂真实场景的形态显示:非场景形态的
                     scenario_id 是占位 id(评审 §3.2 前端收口,与后端
                     is_scenario_backed 同口径)。 -->
                <span v-if="isScenarioBacked(row.source_type)" class="mono scenario-sid">{{ row.scenario_id }}</span>
              </div>
            </TableCell>
            <TableCell>
              <span v-if="row.configSummary?.schemeName" class="scheme-cell">{{ row.configSummary.schemeName }}</span>
              <span v-else class="dim">—</span>
            </TableCell>
            <TableCell>
              <div class="when-cell">
                <span class="mono when-main">{{ formatStart(row.started_at) }}</span>
                <span class="when-dur">{{ durationOf(row) }}</span>
              </div>
            </TableCell>
            <TableCell>
              <span class="mono">
                {{ row.passed }} /
                <!-- 失败数字红色可点 → 详情自动展开行级表(失败用例清单) -->
                <button
                  v-if="row.failed > 0"
                  type="button"
                  class="fail-link"
                  :data-testid="`exec-failed-${row.id}`"
                  title="查看失败明细"
                  @click.stop="open(row.id, true)"
                >{{ row.failed }}</button>
                <template v-else>{{ row.failed }}</template>
                / {{ row.total_runs }}
              </span>
            </TableCell>
            <TableCell>
              <span :class="['status-tag', 'text-micro', 'font-semibold', `status-${row.status}`]">
                {{ executionStatusText(row.status) }}
              </span>
              <span v-if="row.cancel_requested && !isTerminalExecutionStatus(row.status)"
                    class="status-tag text-micro font-semibold status-canceled ml-1"
                    :title="row.cancel_note ?? '已请求取消'"
                    data-testid="cancel-pending">取消中</span>
            </TableCell>
            <!-- 信号列(§3.2):"这单值不值得点开"提到列表层 -->
            <TableCell class="signals-cell">
              <span v-if="row.batch_id" class="sig sig-batch" data-testid="signal-batch"
                :title="`批次 ${row.batch_id} — 点击只看这一批`"
                role="button" @click.stop="filterByBatch(row.batch_id!)">批 {{ shortBatch(row.batch_id) }}</span>
              <span v-if="row.consecutive_failures >= 2" class="sig sig-warn" :data-testid="`signal-streak-${row.id}`"
                title="同场景连续失败(按时间序计)">
                连续第 {{ row.consecutive_failures }} 次失败
              </span>
              <span v-if="row.configSummary?.authFailFast" class="sig sig-fail" data-testid="signal-auth-fail"
                :title="row.configSummary.authFailFast.error">
                认证快速失败 · 无行可分析
              </span>
            </TableCell>
            <TableCell class="text-center">
              <div class="flex items-center justify-center gap-0.5">
                <Button variant="link" size="sm" class="h-7 px-2" @click.stop="open(row.id)">详情</Button>
                <Button
                  v-if="row.capabilities?.cancel && row.cancelable"
                  variant="link" size="sm" class="h-7 px-2 text-warning"
                  @click.stop="cancel(row)"
                >取消</Button>
                <!-- 删除读行能力位 delete;「已收口」是资源态(端点 409
                     execution_not_terminal),与详情页同一口径合成 -->
                <Button
                  v-if="row.capabilities?.delete && isTerminalExecutionStatus(row.status)"
                  variant="link" size="sm" class="h-7 px-2 text-failed"
                  :data-testid="`exec-delete-${row.id}`"
                  @click.stop="removeRow(row)"
                >删除</Button>
              </div>
            </TableCell>
          </TableRow>
          <!-- 展开行(§3.3):只放两样 — 注入快照 / 下一步入口。
               刻意不放行级表格 — 那是详情页的密度,塞进来会把台账变成第二个详情页。 -->
          <TableRow v-if="expanded.has(row.id)" class="expand-row" :data-testid="`exec-expand-${row.id}`"
            @click.stop>
            <TableCell :colspan="8">
              <div class="expand-grid">
                <div class="expand-block">
                  <div class="expand-label">执行时注入快照(窄投影;完整 config 见详情页)</div>
                  <div v-if="row.configSummary?.schemeName" class="expand-line">
                    发起方案:<code class="mono">{{ row.configSummary.schemeName }}</code>
                    <span v-if="row.configSummary?.nRuns && row.configSummary.nRuns !== 1" class="mono dim">· {{ row.configSummary.nRuns }} 次</span>
                    <span v-if="row.configSummary?.parallel && row.configSummary.parallel > 1" class="mono dim">· 并发 {{ row.configSummary.parallel }}</span>
                    <span v-if="row.configSummary?.stepTo != null" class="mono dim">· 停于第 {{ row.configSummary.stepTo + 1 }} 步</span>
                  </div>
                  <!-- 认证注入/服务绑定(injectedAuths/serviceBindings)是凭证引用面,
                       M1 起不随列表行下发(PG迁移方案 §2.2 债 4 补刀)——详情页可见。 -->
                </div>
                <div class="expand-block">
                  <div class="expand-label">下一步</div>
                  <div class="expand-actions">
                    <Button variant="outline" size="sm" class="h-7" @click="open(row.id)">查看详情</Button>
                    <!-- suite_graph 不按 config 重放(重放只会重跑第一个场景,
                         后端已 409 拦截)→ 转去运行该 Suite(过预检)。 -->
                    <Button
                      v-if="isSuiteGraph(row) && row.suite_id"
                      variant="outline" size="sm" class="h-7"
                      :data-testid="`exec-rerun-suite-${row.id}`"
                      @click="router.push(`/suites/${row.suite_id}`)"
                    >重新运行 Suite</Button>
                    <!-- 重跑按钮读行能力位 rerun(授权体系切片 1g-③:资格由后端
                         按当前主体求值,不再按来源自判);在飞的单不出按钮。
                         点击先开「重跑前说明」(页面稿 P15),确认后才发起。 -->
                    <Button
                      v-else-if="row.capabilities?.rerun && row.status !== 'queued' && row.status !== 'running'"
                      variant="outline" size="sm" class="h-7" :data-testid="`exec-rerun-${row.id}`"
                      @click="rerun(row)"
                    >{{ isIntegrationRun(row) ? '按订阅重跑' : '同配置重跑' }}</Button>
                    <!-- 「用这次执行做来源分析」的置灰占位 2026-12-09 去掉(梳理稿
                         删除 4):功能没有实现,入口一直是灰的。字段来源分析(事实模式)
                         落地时在这里加回。 -->
                  </div>
                  <p class="expand-note">{{ isIntegrationRun(row)
                    ? '集成任务的重跑等同手动触发:按订阅当前的确认值与配置绑定重新发起,不回放原执行冻结的配置。'
                    : '重跑按当时的完整配方(config_json)重新发起,是一次独立执行,不进原批次。' }}</p>
                </div>
              </div>
            </TableCell>
          </TableRow>
        </template>
      </TableBody>
    </Table>

    <Alert v-else-if="store.lastError" variant="destructive" class="list-frame__state">
      <AlertTitle>加载执行记录失败：{{ store.lastError }}</AlertTitle>
    </Alert>
    <div v-else class="empty-state list-frame__state">
      <p>暂无执行记录 — 在执行器组一队,或在场景编排页点「运行」</p>
      <Button variant="outline" size="sm" class="mt-2" @click="router.push(runnerUrl())">去执行器</Button>
    </div>

    <!-- 重跑前说明(页面稿 P15):确认后才发起 -->
    <RerunPreviewDialog
      :open="previewTarget !== null"
      :execution-id="previewTarget?.id ?? null"
      :title="previewTarget?.title ?? ''"
      @close="previewTarget = null"
      @done="onRerunDone"
      @failed="onRerunFailed"
    />

    <!-- 原固定 limit 200 截断 → 服务端真分页;底栏恒在(空态也占位) -->
    <template #footer>
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="store.total"
        bar
        show-page-size
        show-jump
      />
    </template>
  </ListPage>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ListPage from '@/layouts/ListPage.vue'
import QTip from '@/components/scenario-lib/QTip.vue'
import { toast } from '@/utils/toast'
import { useExecutionsStore } from '@/stores/executions'
import {
  cancelExecution, getExecutionsSummary, listExecutions,
  remove, type ExecutionsSummary, type ExecutionStatus,
  getBatchSummary,
} from '@/api/executions'
import { executionStatusText, isTerminalExecutionStatus } from '@/utils/executionStatus'
import { isScenarioBacked } from '@/utils/executionKind'
import { executionUrl, runnerUrl } from '@/utils/links'
import { removeExecution } from '@/utils/removeExecution'
import { showError } from '@/utils/errorFallback'
import { getProject } from '@/api/projects'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Alert, AlertTitle } from '@/components/ui/alert'
import { Pagination } from '@/components/ui/pagination'
import RerunPreviewDialog from '@/components/executions/RerunPreviewDialog.vue'
import { usePagerSize } from '@/composables/usePagerSize'
import type { BatchSummary, ExecutionListItem } from '@/api/executions'

const route = useRoute()
const router = useRouter()

/** 页头问号弹层 = 短定位 + 原页尾图例三段(逐页收纳批:页尾说明区不常驻) */
const pageTip = '跑了什么、跑成什么样、当时用的什么配置 — 台账只记事实,判断留给字段来源分析'
  + '\n\n'
  + '这一页只做台账,判断留给别人。「为什么是这个结果」不在这里答 —— 留给字段来源分析(尚未实现);这里把单子记准、把信号标出来。展开行只放注入快照与下一步入口(详情 / 重跑),刻意不放行级表格 — 那是详情页的密度,塞进列表会把台账变成第二个详情页。'
  + '\n\n'
  + '信号三源:连续失败 = 同场景按时间序连挂(Execution 计数器);认证快速失败 = dispatch 侧凭证解析 fail-fast,未分发任何行,没有行可分析;配置漂移依赖执行时注入快照落库(前置①),上线前不出现在这一列。'
  + '\n\n'
  + '行 / 步骤结果的看头:行计数来自 Execution 计数器;步骤级结果 2026-11-09 起落库,单子的「报告」tab 给步骤/断言/提取,更早的执行只有实时日志与日志分析(原始工件保留 14 天)。同配置重跑按 config_json 重建配方 — 一次独立执行,不进原批次。批次 = 归并键,不是执行策略。'
const store = useExecutionsStore()

/** focusFailed:失败数字入口 → 详情页带 ?rows=failed 落「报告」tab
 *  (失败聚焦块即失败用例清单;行级表已退役 2026-11-12)。 */
function open(id: number, focusFailed = false) {
  router.push(focusFailed ? `${executionUrl(id)}?rows=failed` : executionUrl(id))
}

// ── KPI 带(时间窗随已应用的筛选联动;软失败不阻塞列表)────────────
const summary = ref<ExecutionsSummary | null>(null)

function refreshSummary() {
  const days = appliedWindow.value ? Number(appliedWindow.value) : 7
  // Promise.resolve 包一层:契约是「KPI 软失败绝不阻塞列表」—— 即便取数
  // 端点不可用(甚至同步抛),也只留空 KPI,不带走 onMounted 里的首拉。
  Promise.resolve(getExecutionsSummary(days, filterProjectId.value ?? undefined))
    .then((s) => { summary.value = s ?? null }).catch(() => { /* KPI 软失败 */ })
}

// 通过率 = 当前筛选结果重算(Σpassed / Σ(passed+failed),Execution 计数器;
// 搜执行号时自然收敛为该单的用例口径)——服务端全局通过率无判断价值。
const scopeStats = computed(() => {
  let passed = 0
  let failed = 0
  for (const r of store.list) {
    passed += r.passed
    failed += r.failed
  }
  const total = passed + failed
  return { passed, failed, total, rate: total ? passed / total : null }
})

/** 口径标签:批次 → 批内全部执行;纯数字搜索词 → 执行号前缀;其余 = 筛后集合 */
const rateScopeLabel = computed(() => {
  if (appliedBatch.value) return `批次 ${shortBatch(appliedBatch.value)} 内全部执行`
  const q = appliedQ.value.trim()
  if (/^\d+$/.test(q)) return `执行号 ${q}* 的全部执行`
  return '当前筛选到的执行'
})

const passBarWidth = computed(() => {
  const { rate } = scopeStats.value
  return rate == null ? '0%' : `${(rate * 100).toFixed(1)}%`
})

function formatDuration(sec: number): string {
  if (sec < 60) return `${sec.toFixed(1)}s`
  if (sec < 3600) return `${Math.floor(sec / 60)}m ${Math.round(sec % 60)}s`
  return `${(sec / 3600).toFixed(1)}h`
}

// ── 筛选(搜索 / status / 发起时间窗 / 批次归并;点「查询」统一生效)─
const STATUS_OPTIONS: Record<string, string> = {
  queued: '排队', running: '运行中', done: '完成', failed: '失败', canceled: '已取消',
}
// 草稿态(输入侧)与已应用态(查询侧)分离:草稿随便改,查询才落请求
const query = ref('')
// ?status= 深链(身份卡「今日执行失败」等入口;评审 P2-7):到达即预置
// 并随首查生效 —— 此前列表页不读这个参数,链接打开后没有过滤。
// Object.hasOwn 而非 in:原型链键(?status=constructor)不能当状态命中。
const filterStatus = ref(
  typeof route.query.status === 'string' && Object.hasOwn(STATUS_OPTIONS, route.query.status)
    ? route.query.status : '')
/** 执行来源筛(页面稿 P15):四个 source_type;?sourceType= 深链到达即预置。
 *  值集与后端 EXECUTION_SOURCE_TYPES 同一组(非法值后端 422,这里先不认)。 */
const SOURCE_OPTIONS: Record<string, string> = {
  scenario: '场景', suite: 'Suite 运行',
  integration_subscription: '集成订阅', ad_hoc: '临时调用',
}
/** 行上标记的悬停说明 */
const SOURCE_TITLES: Record<string, string> = {
  integration_subscription: '集成任务按订阅调度发起(3B);重跑按订阅当前确认值',
  ad_hoc: '入站临时调用:不挂场景、不归属项目,不支持重跑',
}
const filterSource = ref(
  typeof route.query.sourceType === 'string' && Object.hasOwn(SOURCE_OPTIONS, route.query.sourceType)
    ? route.query.sourceType : '')
const filterWindow = ref('')
/** 批次归并视图:执行器队列发起后 ?batch_id= 深链到达;chip 可清除。 */
const filterBatch = ref(typeof route.query.batch_id === 'string' ? route.query.batch_id : '')
/** 条目号(clientRef)过滤:令牌「最近调用」按条目号查回执的深链落点
 *  (动线评审中#6)—— 与 ?batch_id 同语义:到达即预置、随首查下推、
 *  清空即不带。列表 API 接受 clientRef 精确筛选(详情回显口径)。 */
const filterClientRef = ref(
  typeof route.query.client_ref === 'string' ? route.query.client_ref : '')
/** 项目过滤:项目详情头卡深链 ?projectId= 到达;
 *  chip 可清除 —— 列表与 KPI 带同口径(后端按 project_id 快照列收敛)。 */
const filterProjectId = ref<number | null>(
  typeof route.query.projectId === 'string' && /^\d+$/.test(route.query.projectId)
    ? Number(route.query.projectId)
    : null)

const appliedQ = ref(query.value)
const appliedStatus = ref(filterStatus.value)
const appliedSource = ref(filterSource.value)
const appliedWindow = ref(filterWindow.value)
const appliedBatch = ref(filterBatch.value)
const appliedClientRef = ref(filterClientRef.value)

// ── 分页(固定 limit 200 截断 → 服务端真分页;
//    每页行数存用户偏好)───────────────────────────────────────────
const page = ref(1)
const { pageSize } = usePagerSize('executions', 10)
watch(page, () => { void fetchFiltered().catch(() => undefined) })
watch(pageSize, () => {
  if (page.value !== 1) page.value = 1
  else void fetchFiltered().catch(() => undefined)
})

/** 搜索词/状态/时间窗下推服务端(M4):q = scenario_name/scenario_id
 * 子串 + 执行号前缀;列表取回后通过率等 KPI 随之重算。 */
const filtered = computed(() => store.list)
/** 失败单数 = 服务端全口径(与「共 N 条」同一筛选集合;客户端数当前页
 * 会在分页后与总数打架 — 已修)。 */
const failedTotal = ref(0)

function applyFilters(): void {
  appliedQ.value = query.value
  appliedStatus.value = filterStatus.value
  appliedSource.value = filterSource.value
  appliedWindow.value = filterWindow.value
  appliedBatch.value = filterBatch.value
  appliedClientRef.value = filterClientRef.value
  if (page.value !== 1) page.value = 1 // watch 拉取
  else void fetchFiltered()
  refreshSummary()
  void refreshBatch()
}

let listSeq = 0
async function fetchFiltered(): Promise<void> {
  const seq = ++listSeq
  const params: Parameters<typeof listExecutions>[0] = {
    page: page.value, pageSize: pageSize.value,
  }
  if (appliedQ.value.trim()) params.q = appliedQ.value.trim()
  if (appliedStatus.value) params.status = appliedStatus.value as ExecutionStatus
  if (appliedSource.value) params.sourceType = appliedSource.value
  if (appliedBatch.value) params.batchId = appliedBatch.value
  if (appliedClientRef.value) params.clientRef = appliedClientRef.value
  if (filterProjectId.value != null) params.projectId = filterProjectId.value
  if (appliedWindow.value) {
    params.createdFrom = new Date(
      Date.now() - Number(appliedWindow.value) * 86_400_000,
    ).toISOString()
  }
  try {
    const r = await listExecutions(params)
    if (seq === listSeq) {
      store.list = r.items
      store.total = r.total
      failedTotal.value = r.failedTotal
      store.lastError = ''
      // 结果集变小后停在越界页 → 回末页重取一次。
      if (r.items.length === 0 && page.value > 1) {
        page.value = Math.max(1, Math.ceil(r.total / pageSize.value))
        return
      }
    }
  } catch (e) {
    if (seq === listSeq) store.lastError = e instanceof Error ? e.message : 'fetch failed'
  }
}

// ── B5 批次汇总 ───────────────────────────────────────────────
const batchInfo = ref<BatchSummary | null>(null)
let batchSeq = 0
async function refreshBatch(): Promise<void> {
  const seq = ++batchSeq
  const id = appliedBatch.value
  if (!id) { batchInfo.value = null; return }
  try {
    const r = await getBatchSummary(id)
    if (seq === batchSeq) batchInfo.value = r
  } catch {
    if (seq === batchSeq) batchInfo.value = null   // 不可见/不存在:不显示横幅
  }
}
watch(appliedBatch, () => { void refreshBatch() }, { immediate: true })

const batchSpanText = computed(() => {
  const b = batchInfo.value
  if (!b?.startedAt) return ''
  const start = new Date(b.startedAt)
  if (b.active || !b.finishedAt) return `开始 ${start.toLocaleString()} · 进行中`
  const secs = Math.max(0, (new Date(b.finishedAt).getTime() - start.getTime()) / 1000)
  const dur = secs < 60 ? `${secs.toFixed(1)}s` : `${Math.floor(secs / 60)}m${Math.round(secs % 60)}s`
  return `开始 ${start.toLocaleString()} · 用时 ${dur}`
})

// 批次 chip = 信号列点选而来,选 + 查一步到位(仍即时生效)
function filterByBatch(batchId: string) {
  filterBatch.value = batchId
  applyFilters()
}
function clearBatch() {
  filterBatch.value = ''
  applyFilters()
}

function clearClientRef() {
  filterClientRef.value = ''
  applyFilters()
}

// V1.2 §2:分析组入口范围由 URL 显式承载 —— 侧栏分析组入口(项目态带
// ?projectId=)与顶部切换器在分析组页原地换范围都是同实例 query 变更,
// 这里统一同步为筛选并从第一页重读。
watch(() => route.query.projectId, (v) => {
  const n = typeof v === 'string' && /^\d+$/.test(v) ? Number(v) : null
  if (n === filterProjectId.value) return
  filterProjectId.value = n
  if (page.value !== 1) page.value = 1 // watch(page) 拉取
  else void fetchFiltered()
})

/** 分析组数据范围徽章的项目名(§3.4 防迷路:显示名而非裸编号);拉取失败
 *  回落「项目 #N」。 */
const projectScopeName = ref('')
watch(filterProjectId, (id) => {
  projectScopeName.value = id != null ? `项目 #${id}` : ''
  if (id == null) return
  getProject(id).then((p) => { projectScopeName.value = p.name })
    .catch(() => undefined)
}, { immediate: true })

/** 窄列里的批号截断(b-<ts36>-<rand4> → 尾段即可辨认) */
function shortBatch(b: string): string {
  return b.length > 14 ? b.slice(0, 10) + '…' : b
}

/** 开始时间:完整日期 + 时分(测试锚 'YYYY-MM-DD');queued 单可能未开始 */
function formatStart(started: string | null): string {
  if (!started) return '—'
  return started.slice(0, 16).replace('T', ' ')
}

/** 行内耗时:finished − started(execution 级;行级分布等落库) */
function durationOf(row: ExecutionListItem): string {
  if (!row.started_at || !row.finished_at) return ''
  const sec = (new Date(row.finished_at).getTime() - new Date(row.started_at).getTime()) / 1000
  if (!Number.isFinite(sec) || sec < 0) return ''
  return formatDuration(sec)
}

// ── 展开行(注入快照 + 下一步入口)────────────────────────────────
/** 展开行(§3.3):行点击切换;收起只藏视图,重开即时可见。 */
const expanded = ref<Set<number>>(new Set())

/** Suite 层重构:编排执行(成员场景历史不含它,重跑转去运行 Suite)。
 * N3 拆判定(评审 §3.2):Suite 链接/标签是 Suite 专属展示语义,直接
 * 比较 source_type === 'suite'(与 SuiteRunsTab 同理由)。重跑入口读行能力位
 * capabilities.rerun(授权体系切片 1g-③):临时调用(adhoc)恒 false、不给必
 * 409 的按钮;集成来源按订阅当前确认值重跑,文案与场景来源的「同配置重跑」分开。 */

function isSuiteGraph(row: ExecutionListItem): boolean {
  return row.source_type === 'suite'
}

function isIntegrationRun(row: ExecutionListItem): boolean {
  return row.source_type === 'integration_subscription'
}

/** 场景格上的来源标记:集成订阅 / 临时调用(Suite 有自己的标签;场景来源不标) */
function sourceTag(row: ExecutionListItem): string {
  const t = row.source_type ?? 'scenario'
  return t === 'integration_subscription' || t === 'ad_hoc' ? (SOURCE_OPTIONS[t] ?? '') : ''
}

// ── 重跑:先开「重跑前说明」(页面稿 P15),确认后发起 ──────────────
const previewTarget = ref<{ id: number; title: string; isIntegration: boolean } | null>(null)

function rerun(row: ExecutionListItem) {
  previewTarget.value = {
    id: row.id,
    title: row.scenario_display_name || row.scenario_id || `执行 #${row.id}`,
    isIntegration: isIntegrationRun(row),
  }
}

async function onRerunDone(resp: { runId?: string; executionId: number }) {
  const integration = previewTarget.value?.isIntegration ?? false
  previewTarget.value = null
  toast.success(resp.runId
    ? `重跑已发起: ${resp.runId} — 新执行 #${resp.executionId}`
    : integration
      ? `已按订阅当前确认值发起:新执行 #${resp.executionId}`
      : `重跑已发起:新执行 #${resp.executionId}`)
  await fetchFiltered().catch(() => undefined)
  router.push(executionUrl(resp.executionId))
}

function onRerunFailed(e: unknown) {
  const integration = previewTarget.value?.isIntegration ?? false
  previewTarget.value = null
  const err = e as { status?: number; detail?: { message?: unknown } }
  if (err.status === 404) {
    showError('重跑', undefined, '场景或数据集已被删除,原配方无法重建')
  } else if (err.status === 409 && !integration) {
    showError('重跑', undefined, '配方超出平台总量闸(单次最多 200 次运行)')
  } else {
    // 集成来源的 409 是认领冲突(订阅在飞 / 并发),服务端 message 有说明,原样透出
    showError('重跑', e)
  }
}

/** P4 协作式取消:资格(capabilities.cancel)∧ 状态(cancelable,服务端给)
 *  都为真才出按钮;说明文案(等在飞单元还是当前行)由服务端按任务体形态给,
 *  toast 原样显示、不按 kind 自推。409 = 点击时单子已终态(竞态),或 running
 *  的 graph 链不支持中途取消 —— 后者服务端 message 有说明,原样透出。 */
async function cancel(row: ExecutionListItem) {
  try {
    const res = await cancelExecution(row.id)
    toast.success(res.cancel_note ?? '已请求取消')
  } catch (e) {
    const err = e as { status?: number; detail?: { message?: unknown } }
    if (err.status === 409) {
      const msg = err.detail?.message
      toast.info(typeof msg === 'string' && msg ? msg : '该执行已结束,无法取消')
    } else {
      showError('取消', e)
      return
    }
  }
  await fetchFiltered().catch(() => undefined)
}

/** 删除(梳理稿「新增 7」):资格读行能力位 delete,与详情页同一套确认与提示
 *  (utils/removeExecution);此前列表里能取消、能重跑,删要进详情。删完重取
 *  当前页与 KPI(这单不再计入通过率)。 */
async function removeRow(row: ExecutionListItem) {
  const ok = await removeExecution(row.id, remove)
  if (!ok) return
  await fetchFiltered().catch(() => undefined)
  refreshSummary()
}

let handle: ReturnType<typeof setInterval> | null = null

/** M5-4 轮询治理:3s 整表 → 10s 且只刷 summary + 当前页;页面不可见
 *  暂停(visibilitychange),回来自下一拍继续 —— 台账不是实时监控台。 */
const POLL_MS = 10_000

function pollOnce(): void {
  fetchFiltered().catch(() => undefined)
  refreshSummary()
  // 批次进行中才跟刷横幅(终态批次不再变)
  if (appliedBatch.value && batchInfo.value?.active) void refreshBatch()
}

function startPolling(): void {
  if (handle === null) handle = setInterval(pollOnce, POLL_MS)
}
function stopPolling(): void {
  if (handle !== null) {
    clearInterval(handle)
    handle = null
  }
}

function onVisibility(): void {
  if (document.visibilityState === 'visible') startPolling()
  else stopPolling()
}

onMounted(async () => {
  refreshSummary()
  await fetchFiltered().catch(() => undefined)
  startPolling()
  document.addEventListener('visibilitychange', onVisibility)
})

onUnmounted(() => {
  stopPolling()
  document.removeEventListener('visibilitychange', onVisibility)
})

</script>

<style scoped>
/* ── KPI 带(§3.5 原型:一张白卡,指标间细竖线)─────────────────── */
.kpi-band {
  display: flex; flex-wrap: wrap;
  width: 100%;
  background: var(--c-surface); border: 1px solid var(--sl-line); border-radius: 0.625rem;
  box-shadow: 0 1px 2px rgba(16, 21, 28, 0.04);
}
.kpi {
  flex: 1 1 0; min-width: 9.25rem;
  display: flex; flex-direction: column; gap: 0.1875rem;
  padding: 0.875rem 1.125rem 0.75rem;
}
.kpi + .kpi { border-left: 1px solid var(--proof-border); }
.kpi-num {
  font-family: var(--font-mono, monospace); font-size: 1.375rem; font-weight: 700;
  color: var(--sl-ink); line-height: 1.2;
}
.kpi-label { font-size: 0.6875rem; color: var(--proof-muted); }
.kpi-sub { font-size: 0.65625rem; color: var(--proof-muted); }
.kpi-warn .kpi-num { color: var(--sl-bad); }
/* 通过率微条:绿(done)/底红(failed)两段,量纲 = 运行次数 */
.kpi-pass-bar {
  margin-top: 0.25rem; height: 0.3125rem; border-radius: 62.4375rem;
  background: var(--sl-bad); overflow: hidden;
}
.kpi-pass-bar i { display: block; height: 100%; background: var(--sl-ok); }
.kpi-tip { display: flex; align-items: center; padding: 0 0.75rem; }

/* ── 筛选行 ─────────────────────────────────────────────────────── */
.filter-row {
  display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;
  width: 100%;
  margin-top: 0.375rem;
}
.filter-search {
  width: 13.125rem; padding: 0.3125rem 0.625rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface);
}
.filter-search:focus { outline: none; border-color: var(--sl-accent); }
.filter-select {
  padding: 0.3125rem 0.5rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface);
}
.filter-spacer { flex: 1; }
.filter-count { font-size: 0.71875rem; color: var(--proof-muted); }
.filter-count strong { color: var(--sl-bad); font-weight: 700; }
.batch-banner {
  display: flex;
  flex-wrap: wrap;
  gap: 0.375rem 0.875rem;
  align-items: center;
  padding: 0.625rem 0.875rem;
  font-size: 0.8125rem;
  color: var(--color-text-secondary);
  background: var(--c-surface);
  border: 0.5px solid var(--color-border-tertiary);
  border-radius: 0.5rem;
}

.batch-banner-title {
  font-weight: 600;
  color: var(--color-text-primary);
}

.batch-count {
  padding: 0.0625rem 0.5rem;
  font-size: 0.75rem;
  font-weight: 600;
  border-radius: 0.25rem;
}

.batch-span {
  margin-left: auto;
  color: var(--color-text-tertiary);
}

.batch-chip {
  display: inline-flex; align-items: center; gap: 0.25rem;
  padding: 0.1875rem 0.625rem; border-radius: 62.4375rem;
  font-size: 0.6875rem; font-weight: 600;
  font-family: var(--font-mono, monospace);
  background: var(--soft-accent-bg); color: var(--sl-accent);
}
.batch-clear {
  border: none; background: transparent; cursor: pointer;
  color: inherit; font-size: 0.75rem; line-height: 1; padding: 0 0.125rem;
}
/* 分析组数据范围徽章(原范围条,2026-12-03 两轮精简):只读 pill,挂在
   页头标题行右侧(ListPage #actions),不承载回全局动作(范围由
   URL 承载,侧栏入口 / 深链即回全局)。 */
.scope-badge {
  display: inline-flex; align-items: center;
  padding: 0.1875rem 0.5625rem;
  border: 1px solid var(--sl-line);
  border-radius: 999px;
  background: var(--soft-neutral-bg);
  color: var(--sl-ink-3);
  font-size: 0.6875rem;
  font-weight: 600;
  line-height: 1.4;
}

/* ── 单元格:场景 / 方案 / 开始 ─────────────────────────────────── */
.scenario-cell { display: flex; flex-direction: column; gap: 0.125rem; min-width: 0; }
.scenario-name {
  font-size: 0.78125rem; font-weight: 600; color: var(--sl-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.scenario-sid {
  font-size: 0.65625rem; color: var(--proof-muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
/* Suite 运行标记 + 链接(重构:suite_graph 执行显示 Suite 名) */
.suite-tag {
  font-size: 0.65625rem; font-weight: 600; padding: 0.0625rem 0.4375rem; margin-right: 0.375rem;
  border-radius: 62.4375rem; color: var(--proof-blocked);
  background: rgb(var(--proof-rgb-blocked) / 10%); border: 1px solid rgb(var(--proof-rgb-blocked) / 40%);
  vertical-align: 0.0625rem;
}
.suite-link { color: var(--proof-primary); text-decoration: none; }
.suite-link:hover { text-decoration: underline; }
.scheme-cell {
  font-size: 0.75rem; color: var(--proof-muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: block;
}
.when-cell { display: flex; flex-direction: column; gap: 0.125rem; }
.when-main { font-size: 0.71875rem; color: var(--sl-ink); }
.when-dur { font-size: 0.65625rem; color: var(--proof-muted); }
.exec-id { font-size: 0.75rem; font-weight: 600; color: var(--sl-ink); }

/* ── 信号列(§3.2)──────────────────────────────────────────────── */
.signals-cell { display: flex; flex-wrap: wrap; gap: 0.25rem; align-items: center; }
.sig {
  display: inline-flex; align-items: center; gap: 0.1875rem;
  padding: 0.125rem 0.5rem; border-radius: 0.25rem;
  font-size: 0.6875rem; font-weight: 500; white-space: nowrap;
}
.sig-batch {
  background: var(--soft-accent-bg); color: var(--sl-accent);
  cursor: pointer;
}
/* 连续失败 = 待办琥珀(§附录);认证快速失败 = 告警红 */
.sig-warn { background: var(--proof-warning-bg); color: var(--sl-warn); }
.sig-fail { background: var(--proof-failed-bg); color: var(--sl-bad); }

/* ── 展开行(§3.3 三件套)──────────────────────────────────────── */
.expand-row { background: var(--proof-subtle); }
.expand-row:hover { background: var(--proof-subtle) !important; }
.expand-grid {
  display: grid; grid-template-columns: minmax(0, 3fr) minmax(16.25rem, 2fr); gap: 1.25rem;
  padding: 0.375rem 0.25rem;
}
.expand-block { min-width: 0; display: flex; flex-direction: column; gap: 0.375rem; }
.expand-label {
  font-size: 0.6875rem; font-weight: 700; letter-spacing: .06em;
  color: var(--proof-text);
}
.expand-line { font-size: 0.75rem; color: var(--sl-ink); line-height: 1.9; }
.auth-chip {
  display: inline-block; margin: 0 0.25rem 0.125rem 0; padding: 0.0625rem 0.375rem; border-radius: 0.25rem;
  font-size: 0.6875rem; background: var(--soft-accent-bg); color: var(--sl-accent);
}
.expand-actions { display: flex; flex-wrap: wrap; gap: 0.375rem; }
.expand-note { margin: 0; font-size: 0.6875rem; color: var(--proof-muted); }

.status-tag {
  display: inline-flex;
  padding: 0.125rem 0.5rem;
  border-radius: 0.25rem;
}

/* 失败数字:红 + 可点(原型修订 v2.2) */
.fail-link {
  padding: 0;
  border: none;
  background: none;
  color: var(--sl-bad);
  font: inherit;
  font-weight: 700;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 0.125rem;
}

.mono { font-family: var(--font-mono, monospace); }
.dim { color: var(--proof-muted); }

</style>

<style src="@/styles/status-colors.css"></style>
