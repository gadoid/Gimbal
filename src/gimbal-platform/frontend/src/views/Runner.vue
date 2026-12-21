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

          <!-- 发起中整块 inert(指针、键盘都进不去):点击启动那一刻的配置就是发出去的那份 -->
          <div class="queue-list" :class="{ 'is-locked': launching }" data-testid="runner-queue"
            :inert="launching || undefined">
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
                <!-- 方案在别处改过(台账 §3.103 ①):队列条以入队时的方案为准
                     (右栏读的也是它,看到的 = 会发出的);装配体重取到的一份
                     与快照不同就在这里提示,由用户决定要不要刷新 —— 不自动
                     跟随,那会静默盖掉这条上已经做好的临时配置。
                     挂上来的一份有四个来处:选中另一条再切回时装配体重取、
                     预检判版本不一致、发起被后端拒绝、生效预览判版本不一致
                     (2026-12-16 第五份评审:入队快照锁得住随请求下发的绑定与
                     参数,锁不住账户组合 —— 派发时现读;所以预检与发起都带
                     快照的「实体 + 修订」,由后端在读取处核对)。
                     提示不只靠重取到的一份(2026-12-17 第六份评审 P2-01):预检
                     结论本身是「版本冲突 / 方案已不在」时同样出提示;那时还没
                     有可比的一份,键是「重新获取方案」—— 点了现取,取不到报错、
                     键留着,取到后变回「刷新方案」 -->
                <span v-if="isSchemeStale(item)" class="pc-warn" :data-testid="`scheme-stale-${i}`">
                  <template v-if="schemeStaleKind(item) === 'gone'">
                    所选的方案在别处被删了 —— 发起会被拒绝;
                    <a class="pc-fix" :data-testid="`scheme-refresh-${i}`"
                      @click.stop.prevent="refreshSchemes(item)">{{ refreshLabel(item) }}</a>
                    <template v-if="item.freshSchemes">(回落到默认方案)</template>
                  </template>
                  <template v-else-if="schemeStaleKind(item) === 'recreated'">
                    所选的方案被删除后重建了(编号相同,不是入队时的那一个)—— 这条还是入队时的方案,发起时后端会核对版本,不一样就拒绝
                    <a class="pc-fix" :data-testid="`scheme-refresh-${i}`"
                      @click.stop.prevent="refreshSchemes(item)">{{ refreshLabel(item) }}</a>
                  </template>
                  <template v-else>
                    方案在别处改过 —— 这条还是入队时的方案;发起时后端会核对版本,不一样就拒绝
                    <a class="pc-fix" :data-testid="`scheme-refresh-${i}`"
                      @click.stop.prevent="refreshSchemes(item)">{{ refreshLabel(item) }}</a>
                    <template v-if="!item.freshSchemes">(最新的方案还没取到:点它重新取,取到后再点「刷新方案」)</template>
                  </template>
                </span>
                <!-- 预检结果 = 普通文字行,不是状态 pill(§1.4:别发明用例生命周期)。
                     三态(2026-12-16 第五份评审):通过 / 未过 / 没完成。
                     未过 = 发起会被派发硬门拒的那一组,后端 schemeValid=false:
                     地址未落点、标签混拼或不可解析、所选凭证池缺槽 / 歧义 /
                     缺登录口、方案自身的问题(数据集被删、注入悬空、待修复)、
                     生效配置或上下文不可用。此前地址 / 标签 / 缺槽 / 登录口挂在
                     「预检通过」下面当提示,「通过」的条发起却被 409 拒。
                     没完成 = 没有结论:预检服务没应答、部署地址查表失败
                     (checkError)—— 不是配置问题,重新预检即可。
                     未过与没完成的行都带「重新预检」:要修的多在别的页面
                     (部署、账户、登录口、方案工作台),修完回来结论不会自己变 -->
                <div class="precheck-line" :data-testid="`precheck-${i}`">
                  <template v-if="item.prechecking">预检中…</template>
                  <!-- ── 没完成:没有结论 ── -->
                  <template v-else-if="!item.precheck">
                    <!-- 文案如实(第四份评审 P2-02):没有预检结论的条不计入可跑、
                         不会被发起(保守,行为没变);此前写的是「≠ 不可跑,发起不拦」 -->
                    <span class="pc-faint">未预检(预检服务没应答)—— 没有预检结论不会发起;</span>
                    <a class="pc-fix" :data-testid="`precheck-retry-${i}`"
                      @click.stop.prevent="retryPrecheck(item)">重新预检</a>
                  </template>
                  <template v-else-if="item.precheck.checkError">
                    <span class="pc-fatal" data-testid="runner-check-error">预检没完成:{{ item.precheck.checkError.message ?? '部署地址查询失败' }} —— 没有结论,这条不会发起;</span>
                    <a class="pc-fix" :data-testid="`precheck-retry-${i}`"
                      @click.stop.prevent="retryPrecheck(item)">重新预检</a>
                  </template>
                  <!-- ── 通过 ── -->
                  <template v-else-if="isRunnableResult(item)">
                    <span class="pc-ok">预检通过</span>
                    <span
                      v-if="item.precheck.builtinAuthShadowed?.length"
                      class="pc-warn"
                      :data-testid="`precheck-shadowed-${i}`"
                    >
                      此场景依赖属主的内置凭证({{ item.precheck.builtinAuthShadowed.join('、') }}),你的凭证里没有同名别名 — 执行会在认证阶段失败;
                      <a class="pc-fix" @click.stop href="/profile/credentials">去「我的凭证」补齐 ↗</a>
                    </span>
                  </template>
                  <!-- ── 未过:发起会被拒,逐条说清是哪一处、去哪改 ── -->
                  <template v-else>
                    <span class="pc-fatal" data-testid="precheck-blocked">预检未过 —— 这条不会发起;</span>
                    <template v-if="item.precheck.contextError">
                      <!-- 生效上下文不可用(右栏的绑定 / 凭证来源,或方案绑定的
                           组合,或方案版本对不上):派发在同一处以同一码拒绝。
                           要修的在右栏或方案工作台,不是「换一个方案」 -->
                      <span class="pc-fatal" data-testid="runner-context-error">{{ contextErrorText(item) }}</span>
                      <a
                        v-if="contextErrorFixHref(item)"
                        class="pc-fix" @click.stop
                        :href="contextErrorFixHref(item)!"
                      >{{ contextErrorFixLabel(item) }}</a>
                      <!-- 版本对不上(第五份评审):这一行说「刷新方案」,键在卡片
                           上方的「方案在别处改过」提示里(重取到的一份挂到条上就出);
                           不重复给。这一种不给「重新预检」—— 带着旧版本重检还是不一致 -->
                    </template>
                    <template v-else-if="item.precheck.execConfigError">
                      <!-- 配置不可用不是方案的问题:派发面同一配置是 404,要修的
                           是启动条的执行配置下拉,不是方案工作台 -->
                      <span class="pc-fatal" data-testid="runner-exec-config-error">{{ execConfigErrorText(item) }}</span>
                      <a class="pc-fix" data-testid="runner-exec-config-fix" @click.stop.prevent="focusExecConfig">选执行配置 ↗</a>
                    </template>
                    <template v-else>
                      <!-- 地址未落点的去处按方案类型分:自建方案的绑定在右栏是
                           只读摘要,要改得去方案工作台;默认方案才能在右栏选条目。
                           旧文案「现场填 URL 即可」是 S6 之前的话:右栏只能选身份
                           条目,地址由部署表按标签给出。缺槽清单按所选凭证来源
                           点名(2026-12-15 第二轮评审 P1-03):选了项目凭证,个人
                           池缺什么与这次执行无关,反之亦然 -->
                      <span
                        v-for="line in blockingLines(item)"
                        :key="line.key"
                        class="pc-fatal"
                        :data-testid="line.testid"
                      >{{ line.text }}<a v-if="line.href" class="pc-fix" @click.stop :href="line.href">{{ line.link ?? '去处理 ↗' }}</a></span>
                      <span v-if="blockingLines(item).length === 0" class="pc-fatal">
                        这个方案跑不了,换一个方案就能跑。
                        <a class="pc-fix" @click.stop :href="scenarioSchemesUrl(item.scenarioId)">去方案工作台修复 ↗</a>
                      </span>
                    </template>
                    <!-- 版本对不上的那一行靠「刷新方案」;其余未过的都能重检 -->
                    <a
                      v-if="item.precheck.contextError?.code !== 'scheme_revision_conflict'"
                      class="pc-fix" :data-testid="`precheck-retry-${i}`"
                      @click.stop.prevent="retryPrecheck(item)"
                    >重新预检</a>
                  </template>
                  <!-- 跨标签凭证等提示(不拦截):通过与未过两种结论下都可能带 -->
                  <span
                    v-for="(w, wi) in item.precheck?.envWarnings ?? []"
                    :key="`envwarn-${wi}`"
                    class="pc-warn"
                    :data-testid="`runner-env-warning-${i}-${wi}`"
                  >{{ w }}</span>
                </div>
              </div>
              <button class="queue-remove" title="移出队列" @click.stop="removeFromQueue(i)">×</button>
            </div>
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
             change 即时写回。预检、发起、生效预览消费的是同一份。
             外层与队列同款:发起中整块 inert。
             方案表读条上的快照,不读装配体重取的那份(台账 §3.103 ①):
             此前右栏读装配体的,方案在别处改过之后右栏显示新配置、发起的是
             条上的旧配置 -->
        <div v-else class="panel-host" :class="{ 'is-locked': launching }"
          data-testid="runner-panel" :inert="launching || undefined">
          <RunConfigPanel
            :key="`${selectedItem?.scenarioId}:${selectedIdx}:${panelEpoch}`"
            :footer="false"
            :project-id="runProjectId"
            :exec-config-id="execConfigId ? Number(execConfigId) : null"
            :initial-scheme-id="selectedItem?.schemeId"
            :initial-opts="selectedItem ? panelInitialOpts(selectedItem) : null"
            :scenario="assembly.scenario.value"
            :data-sets="assembly.dataSets.value"
            :schemes="selectedItem?.schemes ?? []"
            :service-rows="assembly.serviceRows.value"
            :step-orchestration-names="assembly.stepNames.value"
            :assertion-entries="assembly.registry.value.entries"
            :dead-entry-ids="assembly.surface.deadIds.value"
            @change="onPanelChange"
            @confirm="onPanelChange"
            @preview-conflict="onPreviewConflict"
          />
        </div>

        <!-- 启动条(原型右栏底):启动的是可跑的条,跑不了的留在队列里 -->
        <div class="launch-bar">
          <div class="launch-text">
            <template v-if="queue.length === 0">队列是空的</template>
            <template v-else>
              队列 {{ queue.length }} 条 · <strong>{{ runnableCount }} 条可跑</strong>
              <template v-if="blockedCount"> · {{ blockedCount }} 条预检未过(修复后重新预检,不连坐)</template>
              <template v-if="incompleteCount"> · {{ incompleteCount }} 条预检没完成(重新预检)</template>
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
import { computed, onMounted, ref, toRaw, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useRouter } from 'vue-router'
import ListPage from '@/layouts/ListPage.vue'
import QTip from '@/components/scenario-lib/QTip.vue'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import { Button } from '@/components/ui/button'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { participantGapName } from '@/utils/participants'
import { listScenarioOptions, listRunSchemes, precheckRun, runScenario } from '@/api/scenario-composer'
import { ApiError } from '@/api/http'
import type {
  PrecheckItem, PrecheckResult, RunRequest, SchemeV2, DataSetSelection,
} from '@/api/scenario-composer'
import { listExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import type { ScenarioOptionsItem } from '@/types/scenario-composer'
import { buildRunRequest, useRunAssembly, type RunConfirmOpts } from '@/composables/useRunAssembly'
import {
  composerUrl, executionsBatchUrl, projectCredentialsUrl, scenarioSchemesUrl,
} from '@/utils/links'

const router = useRouter()

/** 页头问号弹层 = 短定位 + 原页尾图例两段(逐页收纳批:页尾说明区不常驻) */
const pageTip = '发起执行的地方:搭一条队列 — 每条选方案 → 补齐绑定 → 一次启动。以前这是编排页里的运行对话框,只能从单条场景进,独立成页之后队列才成立'
  + '\n\n'
  + '设计重心从「单条运行对话框」变回「跑道 + 队列」。对话框是从某一条场景里弹出来的,天然只能跑一条;独立成页的唯一实质增益是「这次回归跑这 3 条」。批的真实含义:队列 = 前端逐条调 runScenario,N 条独立 execution 共用批次号在执行记录里归并;队列不落库,是一次性的挑选 — 要复用的是方案,「哪些场景一起跑」将来归套件。'
  + '\n\n'
  + '预检走服务端(POST /run/precheck,判定复用 preview-plate 装配链):失效判定服务端唯一实现,队列 N 条不必各装配一次。单条执行的总量闸(rows × 注入条目 × nRuns ≤ 200)由后端 dispatch 拦截;队列的跨执行合计待定。'

/** 单条队列项:一次性挑选,不落库(§1.2/§8)。队列条持有这条的运行配置,
 *  分两层存(2026-12-15 第二轮评审 P1-01):
 *  - 方案级:schemeId(卡片上的方案下拉与右栏的方案 chip 写同一个值)+
 *    payload(右栏改动经 change 即时写回的绑定 / 参数)—— 换方案即作废,
 *    payload 为空 = 没动过右栏,按所选方案展平(默认方案 = 基线);
 *  - 执行级:credentialSource —— 这次执行用哪个凭证池,与方案无关,
 *    换方案不动它。预检、发起、右栏回填都经 payloadOf 取同一份。
 *  payload.opts 是完整的编辑状态(2026-12-16 第三轮评审 P1-01):空绑定
 *  (serviceBindings 为空对象)、1 次、1 并发、全部步骤(stepTo 为 null)都
 *  显式存着 —— 默认方案自带配置时它们就是「清空后」的配置;省略缺省字段
 *  只在拼请求那一步(buildRunRequest)。 */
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
  /** 这份预检对应的生效上下文指纹(= 预检入参):方案 / 绑定 / 凭证来源 /
   *  执行配置任一变了指纹才变,syncPrecheck 据此决定要不要重跑 */
  precheckKey: string
  /** 执行级配置:凭证来源不跟方案走 */
  credentialSource: 'personal' | 'project'
  /** 方案级配置(不含凭证来源);null = 没动过右栏 */
  payload: { selection: DataSetSelection[]; opts: RunConfirmOpts } | null
  /** 装配体重取到的这份场景的方案(每次选中另一条再切回都会重取);
   *  与 schemes(入队时的快照)内容不同 = 方案在别处改过,卡片提示并给
   *  「刷新方案」键。null = 还没有可比的一份(台账 §3.103 ①) */
  freshSchemes: SchemeV2[] | null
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
/** 右栏面板的挂载代数(进 :key):「刷新方案」落在选中条上时推进一次 */
const panelEpoch = ref(0)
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
      precheckKey: '',
      credentialSource: 'personal',
      payload: null,
      freshSchemes: null,
    }
    queue.value.push(item)
    // push 后必须取响应式代理再交给预检:闭包里的 item 是原始对象,
    // 改它的字段不触发 computed(启动条的「可跑/预检中」计数会滞留)
    const reactiveItem = queue.value[queue.value.length - 1]!
    selectedIdx.value = queue.value.length - 1
    void syncPrecheck(reactiveItem)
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

/** 换方案 = 换一个「用例 × 方案」判定面(§1.4):已应用的方案级配置作废
 *  (它是绑在被换掉的方案上的);执行级的凭证来源不动。预检由调用方经
 *  syncPrecheck 重跑 —— 右栏改方案时后面还紧跟一次写回,两步合成一次。 */
function resetScheme(item: QueueItem, schemeId: string) {
  item.schemeId = schemeId
  item.payload = null
}

function onItemSchemeChange(item: QueueItem, schemeId: string) {
  resetScheme(item, schemeId)
  void syncPrecheck(item)
}

/** 预检入参 = 发起请求的同一份生效上下文(payloadOf)。2026-12-15 第二轮
 *  评审 P1-03:此前只带 scenarioId / schemeId / execConfigId,右栏的临时
 *  换绑与凭证来源进不了预检,后端按方案原值判 —— 换绑后「预检通过但发起
 *  409」,或方案原值跑不了、右栏修好了预检仍判跑不了(启动键禁用)。
 *  绑定空也显式带 {}:与派发「只认请求」同款;不带(缺省)后端才会按
 *  方案原值预检。整批共用的执行配置同样随预检下发(省略 = 项目默认行)。 */
function precheckBodyOf(item: QueueItem, cfgId: string): PrecheckItem {
  const { opts } = payloadOf(item)
  return {
    scenarioId: item.scenarioId, schemeId: item.schemeId,
    ...(cfgId ? { execConfigId: Number(cfgId) } : {}),
    serviceBindings: opts.serviceBindings ?? {},
    credentialSource: item.credentialSource,
    // 方案版本(2026-12-16 第五份评审):条上的快照是哪一版就带哪一版,后端
    // 与库里的当前版本比 —— 不一致这条判为不可跑(contextError 同码并带
    // 两边的版本号),发起的请求带同一对
    ...selectedVersion(item),
  }
}

/** 条上所选方案的版本 = 实体 + 修订(入队快照里的那个)。两样都有才带:
 *  后端要求成对(只带一样 422)—— 方案编号取最小未用、修订从 1 起,只比
 *  修订拦不住「删除后同号同版重建」(2026-12-17 第六份评审 P1-01)。方案表
 *  里没有它、或读面没带实体(旧后端)= 都不带(后端不校验,旧客户端兼容) */
function selectedVersion(item: QueueItem): Pick<PrecheckItem, 'expectedRevision' | 'expectedSchemeUid'> {
  const s = item.schemes.find((x) => x.schemeId === item.schemeId)
  return typeof s?.revision === 'number' && s.schemeUid
    ? { expectedRevision: s.revision, expectedSchemeUid: s.schemeUid }
    : {}
}

/** 预检的去重指纹 = 预检入参 + 所选方案的内容指纹。入参里没有的东西后端
 *  按 schemeId 自己读:账户组合、数据集选择、注入条目、修复状态 —— 只改
 *  组合时入参不变,结论却要重算(2026-12-16 第四份评审 P1-01:刷新方案后
 *  旧方案的预检结论还留着)。 */
function precheckKeyOf(item: QueueItem, body: PrecheckItem): string {
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  return JSON.stringify([body, scheme ? schemeSig(scheme) : null])
}

/** 生效上下文变了才重跑预检。右栏每次输入都会写回队列条,但只有方案 /
 *  绑定 / 凭证来源 / 执行配置进了预检入参 —— 指纹没变就不重跑(改次数、
 *  并发不触发)。指纹没变且已有结论或在检中:不动;「未预检」(预检服务
 *  没应答)不占指纹,下次上下文同步时再试(卡片上也有「重新预检」键)。 */
function syncPrecheck(item: QueueItem): Promise<void> {
  // 经响应式代理写:发起计划里握着的是脱离响应式的对象,改它不触发更新
  const target = reactiveItemOf(item)
  const cfgId = execConfigId.value
  const body = precheckBodyOf(target, cfgId)
  const key = precheckKeyOf(target, body)
  if (target.precheckKey === key && (target.precheck || target.prechecking)) return Promise.resolve()
  target.precheckKey = key
  target.precheck = null
  target.prechecking = true
  return precheckItem(target, body, cfgId)
}

async function precheckItem(item: QueueItem, body: PrecheckItem, cfgId: string) {
  const seq = ++item.precheckSeq
  try {
    const [res] = await precheckRun([body])
    if (seq !== item.precheckSeq) return   // 晚到:期间已换方案 / 换配置 / 换绑
    item.precheck = res
    item.precheckCfgId = cfgId
    // 后端判方案版本不一致 = 这条的快照已经旧了(装配体没重取过时这里
    // 是唯一的发现处):重取一份挂到条上,卡片出「方案在别处改过」与
    // 「刷新方案」;配置不动,换不换最新由用户决定。取不到也没关系(第六份
    // 评审 P2-01):提示与键依据这份冲突结论照出,键是「重新获取方案」
    if (res.contextError?.code === 'scheme_revision_conflict') void refetchFreshSchemes(item)
  } catch {
    if (seq !== item.precheckSeq) return
    item.precheck = null   // 预检没应答:留「未预检」文字行与重试键;没有结论的条不计入可跑
  } finally {
    if (seq === item.precheckSeq) item.prechecking = false
  }
}

/** 强制重新预检(2026-12-16 第五份评审:阻断与未完成的行都要能重检)。
 *  要修的多在别的页面 —— 部署地址、账户、登录口、方案 —— 修完回来结论
 *  不会自己变,点这里按当前上下文重算。清掉指纹 = 不走去重。 */
/** 强制重新预检并等它落地:发起被拒 / 生效预览判冲突之后旧结论作废用
 *  (2026-12-17 第六份评审 P2-02 —— 不等用户再点一次启动去撞同一个拒绝) */
function retryPrecheck(item: QueueItem): Promise<void> {
  reactiveItemOf(item).precheckKey = ''
  return syncPrecheck(item)
}

/** 条的响应式代理:发起计划里握着的是脱离响应式的对象(toRaw),改它的
 *  字段不触发更新;找不到(已被移出队列)就原样返回 */
function reactiveItemOf(item: QueueItem): QueueItem {
  return queue.value.find((q) => toRaw(q) === toRaw(item)) ?? item
}

/** 重取这条场景的方案,挂到条上等用户决定刷不刷(freshSchemes)。只有
 *  所选方案确实不同才挂:没变就不出提示。预检判版本冲突、发起被拒、生效
 *  预览判冲突三处共用;取不到就算了(提示与恢复入口依据预检的冲突结论照出,
 *  不靠这一份),不另报错。同一条在途的重取共用一次(预检判冲突后自己的那
 *  一次与调用方的那一次不重复发)。 */
const refetching = new WeakMap<QueueItem, Promise<void>>()
function refetchFreshSchemes(item: QueueItem): Promise<void> {
  const key = toRaw(item)
  const running = refetching.get(key)
  if (running) return running
  const p = (async () => {
    const target = reactiveItemOf(item)
    try {
      const fresh = await listRunSchemes(target.scenarioId)
      if (selectedSchemeStale(target, fresh)) target.freshSchemes = fresh
    } catch {
      /* 重取不到:保留条上的快照;卡片上的「重新获取方案」可再试 */
    }
  })().finally(() => { refetching.delete(key) })
  refetching.set(key, p)
  return p
}

/** 生效预览判版本冲突(EffectivePreviewDialog → RunConfigPanel → 这里):
 *  与发起被拒同样处理 —— 旧结论作废、重跑预检,并重取一份方案。 */
function onPreviewConflict(): void {
  const item = selectedItem.value
  if (item) void Promise.all([retryPrecheck(item), refetchFreshSchemes(item)])
}

/** 这条选的是自建方案(右栏对它只给只读摘要:绑定与参数都改不了,
 *  能改的只有凭证来源);默认方案才可在右栏临时换绑 */
function hasReadonlyScheme(item: QueueItem): boolean {
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  return !!scheme && !scheme.isDefault
}

/** 方案判定终态(卡片红调的依据):预检落定且不可跑 —— 未过与没完成
 *  (checkError)都算:两种都不会发起 */
function isFatal(item: QueueItem): boolean {
  return !item.prechecking && item.precheck !== null && !isRunnableResult(item)
}

/** 这条结论算「通过」= 发起会被放行。后端 2026-12-16 起带着硬门会拒的
 *  信号时 schemeValid 就是 false;这里再自己看一遍信号,配着旧后端(软
 *  口径:schemeValid 仍为 true)时也按未过处理 —— 发起本来就会被 409 拒,
 *  「预检通过」是误导。预检没完成(checkError)后端恒置 schemeValid=false,
 *  不另判 */
function isRunnableResult(item: QueueItem): boolean {
  const p = item.precheck
  return !!p && p.schemeValid && !hasGateSignals(p, item.credentialSource)
}

function isRunnable(item: QueueItem): boolean {
  return !item.prechecking && isRunnableResult(item)
}

/** 派发硬门会拒的信号(与后端 run_precheck.blocking_reasons 同一组里的
 *  地址 / 标签 / 凭证池几项;配置、上下文、方案自身的问题各有自己的行)。
 *  缺槽与歧义按所选凭证池判:选了项目凭证,个人池缺什么与这次执行无关 */
function hasGateSignals(p: PrecheckResult, source: 'personal' | 'project'): boolean {
  const missing = source === 'project' ? p.projectMissingAuths : p.missingAuths
  const ambiguous = source === 'project' ? p.projectAmbiguousAuths : p.ambiguousAuths
  return p.unboundServices.length > 0 || !!p.envMixed || !!p.envUnspecified
    || (missing?.length ?? 0) > 0 || (ambiguous?.length ?? 0) > 0
    || (p.loginMissing?.length ?? 0) > 0 || (p.notCircled?.length ?? 0) > 0
}

/** 预检未过时卡片上的一行原因:说清是哪一处、去哪改(href = 去处的链接) */
interface BlockLine { key: string; text: string; testid?: string; href?: string | null; link?: string }

/** 未过原因逐行(上下文 / 配置两类错误另有专门的两行,不在这里)。次序与
 *  后端排查的先后一致:场景与方案本体 → 方案引用 → 地址 → 凭证池 → 标签 */
function blockingLines(item: QueueItem): BlockLine[] {
  const p = item.precheck
  if (!p) return []
  const project = item.credentialSource === 'project'
  const rejected = ' — 发起会被拦(409)'
  const fix = '去方案工作台修复 ↗'
  const out: BlockLine[] = []
  if (!p.found) out.push({ key: 'found', text: '场景不可读或已不存在。' })
  if (!p.schemeFound) out.push({ key: 'scheme-gone', text: '方案已被删除。' })
  if (p.repairBlocked) {
    out.push({
      key: 'repair', text: `方案待修复:${p.repairReason ?? '组合依赖受阻'}${rejected};`,
      href: scenarioSchemesUrl(item.scenarioId, item.schemeId), link: fix,
    })
  }
  if (p.deadDatasetIds.length) {
    out.push({
      key: 'dead-ds', text: `数据集 ${p.deadDatasetIds.join('、')} 已删除;换一个方案就能跑`,
      href: scenarioSchemesUrl(item.scenarioId), link: fix,
    })
  }
  if (p.danglingEntryIds.length) {
    out.push({
      key: 'dangling', text: `${p.danglingEntryIds.length} 条注入条目悬空;换一个方案就能跑`,
      href: scenarioSchemesUrl(item.scenarioId), link: fix,
    })
  }
  if (p.unboundServices.length) {
    // 去处按方案类型分:自建方案的绑定在右栏是只读摘要,要改得去方案
    // 工作台;默认方案才能在右栏选条目。地址由部署表按标签给出
    const readonly = hasReadonlyScheme(item)
    out.push({
      key: 'unbound', testid: 'runner-unbound',
      text: `${p.unboundServices.length} 条服务的地址未落点:${p.unboundServices.join('、')}(没绑身份条目,或该标签没有部署地址)${rejected};`
        + (readonly
          ? '自建方案的绑定只读:去方案工作台给方案绑身份条目,或换回默认方案在右栏绑'
          : '在右栏「用户与服务」给服务选一个身份条目')
        + ',或去服务注册补部署地址',
      href: readonly ? scenarioSchemesUrl(item.scenarioId, item.schemeId) : null,
      link: readonly ? '方案工作台 ↗' : undefined,
    })
  }
  const missing = (project ? p.projectMissingAuths : p.missingAuths) ?? []
  if (missing.length) {
    out.push({
      key: project ? 'project-missing' : 'missing',
      testid: project ? 'runner-project-missing' : 'runner-missing-auths',
      text: (project
        ? `项目凭证池未登记:${missing.join('、')}${rejected};请项目管理员登记,或在右栏把凭证来源改回个人`
        : `凭证条目未装载:${missing.join('、')}${rejected};`
          + (p.projectMissingAuths != null && !p.projectMissingAuths.length
            ? '项目凭证已覆盖 — 在右侧切「项目凭证」即可' : '去「我的凭证」登记账户')
          + (p.envUnspecified ? ';若全数未装载,根因多是标签不可解析(见下)' : '')),
      href: project && item === selectedItem.value && runProjectId.value != null
        ? projectCredentialsUrl(runProjectId.value) : null,
      link: '去项目凭证登记 ↗',
    })
  }
  const ambiguous = (project ? p.projectAmbiguousAuths : p.ambiguousAuths) ?? []
  if (ambiguous.length) {
    out.push({
      key: 'ambiguous', testid: 'runner-ambiguous-auths',
      text: `身份条目命中多候选账户(同引用多行且无同标签唯一命中):${ambiguous.join('、')}${rejected};请调整条目环境标签或清理同名账户;`,
    })
  }
  if (p.loginMissing?.length) {
    out.push({
      key: 'login', testid: 'runner-login-missing',
      text: `账户已装载,但所属「系统 × 标签」的实例未配登录口:${p.loginMissing.map((m) => `${m.alias}(系统 ${m.system} × 标签#${m.envId})`).join('、')}${rejected};去实例配置维护登录地址`,
    })
  }
  if (p.notCircled?.length) {
    out.push({
      key: 'not-circled', testid: 'runner-not-circled',
      text: `身份条目不在执行配置的圈定范围里:${p.notCircled.join('、')}${rejected};换一套执行配置,或去改配置的圈定`,
    })
  }
  if (p.participantGaps?.length) out.push(participantGapLine(item, p, rejected))
  if (p.envMixed) {
    out.push({
      key: 'env-mixed', testid: 'runner-env-mixed',
      text: '身份条目的环境标签不一致(混拼)— 发起会被拦(409);',
      href: '/service-admin', link: '去「服务注册」统一条目标签 ↗',
    })
  }
  if (p.envUnspecified) {
    out.push({
      key: 'env-unspecified', testid: 'runner-env-unspecified',
      text: '执行标签不可解析:条目标签 > 项目默认 > 平台默认 均未命中 — 发起会被拦(409);给身份条目设置标签,或建/设默认环境',
    })
  }
  return out
}

const runnableCount = computed(() => queue.value.filter((q) => isRunnable(q)).length)
const blockedCount = computed(() =>
  queue.value.filter((q) => isFatal(q) && !q.precheck?.checkError).length)
/** 预检没有结论的:服务没应答、部署地址查表失败 —— 重新预检即可 */
const incompleteCount = computed(() =>
  queue.value.filter((q) => !q.prechecking && (!q.precheck || !!q.precheck.checkError)).length)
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
// 选中条的场景变了:装配体里不是这个场景(没装配过,或在途的是别的)才取
// 数;已经是这个场景(切走了又切回来)不取数,但要把在途的那次作废 ——
// 2026-12-16 第三轮评审 P1-02:快速 A → B → A,B 的请求还悬着,此前按「A 已
// 装配过」跳过重载、序号不前进,B 落地照常写状态,选中的是 A、装配体里
// 却是 B。判据直接看装配体当前拿着哪个场景,不另记一份(另记的那份只在
// load 成功时更新,与装配体的现状可以不同步)。
watch(() => [selectedItem.value?.scenarioId, selectedItem.value?.schemeId] as const,
  ([sid]) => {
    if (!sid) return
    const assembled = (assembly.scenario.value as { meta?: { scenarioId?: string } } | null)
      ?.meta?.scenarioId
    if (assembled === sid) { assembly.invalidate(); return }
    void assembly.load()
  }, { immediate: true })

// 装配体落地(场景与方案表同一 tick 落位):把重取到的方案与这条的快照比对。
// 只看选中条 —— 装配体只装配选中条的场景;别的条要到被选中、装配体重取
// 时才比,以及启动前那一次(launchQueue)。
watch(() => [
  (assembly.scenario.value as { meta?: { scenarioId?: string } } | null)?.meta?.scenarioId,
  assembly.schemes.value,
] as const, ([sid, schemes]) => {
  const item = selectedItem.value
  if (!item || item.scenarioId !== sid || !schemes.length) return
  if (selectedSchemeStale(item, schemes)) {
    item.freshSchemes = schemes          // 所选方案变了 / 被删:提示,由用户决定刷不刷
    return
  }
  // 所选方案没变,变的只是别的方案(2026-12-16 第五份评审 P1-01):静默更新
  // 可选列表,这条的临时配置与预检结论都不动。所选方案沿用条上原来那个
  // 对象 —— 右栏面板按对象身份判定「方案换了才重置」,换了对象会把右栏里
  // 调好的临时配置冲掉
  const cur = item.schemes.find((s) => s.schemeId === item.schemeId)!
  item.schemes = schemes.map((s) => (s.schemeId === cur.schemeId ? cur : s))
  item.freshSchemes = null
})

/** 方案的内容指纹。不只比 revision:不能假设每条写路径都推进它(修复
 *  状态、组合重绑各有各的写法);名字这类不影响执行的变化也算「改过」。
 *  repairReason 是读时按请求者投影的,不进指纹。 */
function schemeSig(s: SchemeV2): string {
  return JSON.stringify([
    s.schemeId, s.revision ?? null, s.schemeUid ?? null, s.name, s.isDefault, s.repairStatus ?? null,
    s.accountComboId ?? null, s.serviceBindings, s.dataSetSelection,
    s.injectionEntryIds, s.options,
  ])
}

/** 所选方案在别处改过或被删。执行一致性只看它:这条会发出什么由所选方案
 *  决定,别的方案增删改与它无关。此前比的是整份列表 —— 别人给这个场景
 *  新增一个方案,这条就被拦下,点「刷新方案」还把临时配置冲掉
 *  (2026-12-16 第五份评审 P1-01)。 */
function selectedSchemeStale(item: QueueItem, fresh: SchemeV2[]): boolean {
  const cur = item.schemes.find((s) => s.schemeId === item.schemeId)
  const next = fresh.find((s) => s.schemeId === item.schemeId)
  return !cur || !next || schemeSig(cur) !== schemeSig(next)
}

/** 预检结论属于「条上的快照与库里的方案对不上」:版本冲突(含删除后同号
 *  重建)、方案已不在。出路都是换成最新的方案,不是「重新预检」—— 也不是
 *  非得先重取到一份可比的方案才提示(第六份评审 P2-01:此前重取失败时预检行
 *  写着「点刷新方案」却没有键) */
function hasStalePrecheck(item: QueueItem): boolean {
  const p = item.precheck
  if (!p) return false
  return p.contextError?.code === 'scheme_revision_conflict' || !p.schemeFound
}

/** 方案在别处改过或被删:重取到的一份里所选方案与快照不同,或预检已判
 *  版本冲突 / 方案已不在 */
function isSchemeStale(item: QueueItem): boolean {
  return (item.freshSchemes !== null && selectedSchemeStale(item, item.freshSchemes))
    || hasStalePrecheck(item)
}

/** 所选的方案在别处被删(提示与刷新后的回落都说清) */
function isSelectedSchemeGone(item: QueueItem): boolean {
  return item.freshSchemes !== null
    && !item.freshSchemes.some((s) => s.schemeId === item.schemeId)
}

/** 提示分三种:gone = 所选方案被删(刷新后回落默认);recreated = 删除后在
 *  同一个编号上重建(实体不同,修订可能相同);changed = 改过。重取到的一份
 *  在手就按它判,没有就按预检结论判 */
function schemeStaleKind(item: QueueItem): 'gone' | 'recreated' | 'changed' {
  if (item.freshSchemes !== null) {
    if (isSelectedSchemeGone(item)) return 'gone'
    const cur = item.schemes.find((s) => s.schemeId === item.schemeId)
    const next = item.freshSchemes.find((s) => s.schemeId === item.schemeId)
    return cur?.schemeUid && next?.schemeUid && cur.schemeUid !== next.schemeUid
      ? 'recreated' : 'changed'
  }
  const p = item.precheck
  if (p && !p.schemeFound) return 'gone'
  return p?.contextError?.schemeRecreated ? 'recreated' : 'changed'
}

/** 键的文字:有可比的一份 = 「刷新方案」(点了就换);还没有 = 「重新获取
 *  方案」(点了只取不换) */
function refreshLabel(item: QueueItem): string {
  return item.freshSchemes ? '刷新方案' : '重新获取方案'
}

/** 「刷新方案」:以重取到的那份换掉条上的快照。执行级的凭证来源不动;
 *  方案级配置作废(它绑在被换掉的版本上);所选方案已被删就回落默认;
 *  预检随方案重跑(指纹里带着方案与绑定)。
 *  刷新的是选中条时右栏重新挂载(推进 panelEpoch):面板不重挂的话,只会把
 *  绑定与参数换成新方案的,调试开关这类不跟方案走的本地状态还留着,并且
 *  把这份混合状态再发一次 change 写回条上 —— 「方案级配置作废」就不成立。
 *  刷新的是别的条时右栏挂着的是另一条,不碰。 */
async function refreshSchemes(item: QueueItem): Promise<void> {
  const target = reactiveItemOf(item)
  if (target.freshSchemes === null) {
    // 还没有可比的一份(自动重取没取到):现取(第六份评审 P2-01)。取不到就
    // 报错、键留着可再试 —— 条上的快照与临时配置都不动;取到的与快照一致
    // (别处又改了回去)就没有可换的,结论按现状重算;确实不同就挂到条上,
    // 换不换仍由用户再点一次「刷新方案」(换会清掉这条的临时配置)
    let fresh: SchemeV2[]
    try {
      fresh = await listRunSchemes(target.scenarioId)
    } catch (e) {
      showError('重新获取方案', e)
      return
    }
    if (!selectedSchemeStale(target, fresh)) {
      void retryPrecheck(target)
      return
    }
    target.freshSchemes = fresh
    return
  }
  const fresh = target.freshSchemes
  target.schemes = fresh
  target.freshSchemes = null
  if (!fresh.some((s) => s.schemeId === item.schemeId)) {
    item.schemeId = fresh.find((s) => s.isDefault)?.schemeId ?? fresh[0]?.schemeId ?? ''
  }
  item.payload = null
  // 方案换了结论必须重算,不靠指纹判断(第四份评审 P1-01:只改了账户组合
  // 时入参不变,旧方案的预检结论会留到发起);清掉指纹 = 强制重跑一次
  void retryPrecheck(target)
  if (target === selectedItem.value) panelEpoch.value += 1
}

/** 右栏的任何改动即时写回选中条 —— 队列条持有运行配置,右栏是它的编辑器。
 *  (2026-12-15 评审 P1-01:此前右栏内嵌态没有确认键,面板里的方案 chip /
 *  绑定 / 凭证来源 / 参数到不了这里 —— 用户在生效预览里看到的是自建方案
 *  + 项目凭证,预检与发起用的却是卡片上的方案与方案原值。)
 *  方案变了 = 换判定面,方案级配置作废(同卡片上的方案下拉);绑定 /
 *  凭证来源 / 参数存进这条。写回后同步预检:方案 / 绑定 / 凭证来源都
 *  进了预检入参(第二轮评审 P1-03),指纹变了才重跑。 */
function onPanelChange(selection: DataSetSelection[], opts: RunConfirmOpts) {
  const item = selectedItem.value
  if (!item) return
  // 凭证来源是执行级的选择:单独存在条上,不随 payload 走
  item.credentialSource = opts.credentialSource === 'project' ? 'project' : 'personal'
  // 先换方案(它会清掉上一方案的配置),再存这一份方案级配置
  if (opts.schemeId !== item.schemeId) resetScheme(item, opts.schemeId)
  item.payload = { selection, opts: schemeLevelOpts(opts) }
  void syncPrecheck(item)
}

/** 面板交来的载荷里剥掉凭证来源 —— 它在条上另有落点,payload 只装方案级 */
function schemeLevelOpts(opts: RunConfirmOpts): RunConfirmOpts {
  const rest: RunConfirmOpts = { ...opts }
  delete rest.credentialSource
  return rest
}

/** 把条上的凭证来源合回载荷:选了项目凭证才带键(与 buildRunRequest 同口径) */
function withCredentialSource(opts: RunConfirmOpts, item: QueueItem): RunConfirmOpts {
  return item.credentialSource === 'project'
    ? { ...opts, credentialSource: 'project' } : opts
}

/** 配置的取值指纹:别名绑定(按键排序)/ 停止步骤 / 次数 / 并发 / 调试 ——
 *  空绑定、全部步骤、1 次、1 并发都是取值,缺键与取缺省值同一个指纹 */
function valueKeyOf(opts: RunConfirmOpts): string {
  const bindings: Array<[string, string]> = []
  for (const [svc, b] of Object.entries(opts.serviceBindings ?? {})) {
    if (b?.alias) bindings.push([svc, b.alias])
  }
  bindings.sort((x, y) => x[0].localeCompare(y[0]))
  return JSON.stringify([
    bindings, opts.stepTo ?? null, opts.nRuns ?? 1, opts.parallel ?? 1, opts.debug ?? null,
  ])
}

/** 右栏的配置在取值上不同于方案自身:选了项目凭证,或默认方案带了方案
 *  原值之外的取值;自建方案的参数只读,能改的只有凭证来源。
 *  (2026-12-16 第三轮评审 P1-01:右栏的载荷改存完整的编辑状态后,「带没
 *  带键」不再说明问题 —— 清空默认方案自带的绑定 / 改回 1 次,同样是定制;
 *  改回方案原值则不再算。)*/
function isCustomized(item: QueueItem): boolean {
  if (item.credentialSource === 'project') return true
  if (!item.payload) return false
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  if (scheme && !scheme.isDefault) return false
  return valueKeyOf(item.payload.opts) !== valueKeyOf(schemeLevelOf(item).opts)
}

// ── 发起:前端逐条顺序调 runScenario(§1.2),共享 batchId ──────────
const launching = ref(false)
const launchProgress = ref('')

// 执行配置分层②:整批共用的执行上下文('' = 不显式选,项目默认配置生效)
const execConfigs = ref<ExecConfigRow[]>([])
const execConfigId = ref('')

/** 换执行配置 = 整队的判定面都变了:每条的预检结论是按上一套配置算的
 *  (省略 = 项目默认行,显式 = 选定行),指纹随之全变,逐条同步即整体重跑。
 *  发起中下拉已禁用,到不了这里。 */
watch(execConfigId, () => {
  if (launching.value) return
  for (const item of queue.value) void syncPrecheck(item)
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

/** 参与者待匹配(映射来源第一步起后端就在预检里带 participantGaps;执行器
 *  此前没有专门的行,落进兜底的「换一个方案就能跑」并指去方案工作台 ——
 *  第七份评审 P2-01):逐个点名「参与者 × 服务」,去处是执行配置。说法按
 *  预检所带的配置分两种 —— 显式选定的:在那套里绑;没选 = 项目默认配置在
 *  生效(个人默认不参与后端解析):显式选一套绑好了的,或新建一套并绑定。 */
function participantGapLine(item: QueueItem, p: PrecheckResult, rejected: string): BlockLine {
  const gaps = p.participantGaps ?? []
  const who = gaps.map(participantGapName).join('、')
  const mine = item.precheckCfgId
    ? execConfigs.value.find((c) => String(c.id) === item.precheckCfgId)?.name ?? ''
    : ''
  return {
    key: 'participants', testid: 'runner-participant-gaps',
    text: mine
      ? `${gaps.length} 个参与者在执行配置「${mine}」里还没有匹配身份条目:${who}${rejected};在这套配置里为「参与者 × 服务」指定条目`
      : `${gaps.length} 个参与者还没有匹配身份条目:${who}${rejected};没显式选配置时用的是项目默认配置`
        + ' —— 显式选一套绑好了的执行配置,或新建一套并绑定(项目默认配置要项目管理员改)',
    href: '/profile/exec-configs',
    link: mine ? '去这套配置里绑定 ↗' : '去我的执行配置 ↗',
  }
}

/** 生效上下文不可用(预检 contextError,码同派发面 409):按码说清是哪一处的
 *  选择不成立、去哪改 —— 都不是「方案跑不了」。后端 message 只点名到哪个
 *  别名 / 哪条规则,去处由这里补。绑定分两种:payload 为空 = 绑定是方案
 *  自带的(读方案不洗已删的别名条目,只剥退役字段),右栏临时改绑能发起,
 *  要改方案本身得去方案工作台;payload 非空 = 右栏临时换的,改右栏。 */
function contextErrorText(item: QueueItem): string {
  const err = item.precheck?.contextError
  if (!err) return ''
  const rejected = ' — 发起会被同样拒绝'
  if (err.code === 'binding_alias_unknown' || err.code === 'binding_alias_mismatch') {
    const what = err.message ?? `服务 ${err.service} 的别名 ${err.alias}`
    return item.payload
      ? `右栏的绑定无效:${what}${rejected};在右栏「用户与服务」改绑,或改回「用服务键本身」`
      : `方案里的绑定已失效:${what}${rejected};右栏「用户与服务」临时改绑即可发起,要改方案本身去方案工作台`
  }
  if (err.code === 'identity_combo_missing') {
    return `方案绑定的账户组合已不存在${rejected};去方案工作台重新绑定组合`
  }
  if (err.code === 'credential_source_invalid') {
    return `项目凭证用不了:${err.message ?? '执行人不是场景所属普通项目的成员'}${rejected};在右栏把凭证来源改回「个人凭证」`
  }
  if (err.code === 'participant_label_conflict' || err.code === 'participant_binding_stale') {
    // 后端的话已经说清是哪个标签 / 哪条绑定、该改名还是重新绑定(participants
    // .clash_message / stale_message);这里只补「发起会被同样拒绝」,去处见
    // contextErrorFixHref(绑定失效 → 执行配置;撞名两边都可改,不给链接)
    const fallback = err.code === 'participant_label_conflict'
      ? `参与者标签与登记的身份条目同名:${err.labels?.join('、') ?? ''}`
      : '执行配置里的参与者绑定已失效'
    return `${err.message ?? fallback}${rejected}`
  }
  if (err.code === 'scheme_revision_conflict') {
    if (err.schemeRecreated) {
      return '方案被删除后重建了(编号相同,不是你看到的那个方案)—— 这条还是入队时的方案,发起会被同样拒绝;点「刷新方案」换成重建后的再启动'
    }
    const versions = err.expectedRevision != null && err.currentRevision != null
      ? `(你看到的是第 ${err.expectedRevision} 版,现在是第 ${err.currentRevision} 版)` : ''
    return `方案在别处改过${versions} —— 这条还是入队时的方案,发起会被同样拒绝;点「刷新方案」换成最新的再启动`
  }
  return `生效执行上下文不可用:${err.message ?? err.code}${rejected};检查右栏的绑定与凭证来源`
}

/** 上下文不可用时那条链接的落点与文字(在右栏能改的不给):组合缺失 → 该
 *  场景的方案工作台;方案自带的绑定失效 → 直达这个方案;参与者绑定失效 →
 *  执行配置(个人配置页;项目默认配置的绑定要项目管理员改,那里进不去,
 *  实际的做法是显式选 / 新建一套自己的配置) */
function contextErrorFixHref(item: QueueItem): string | null {
  const err = item.precheck?.contextError
  if (!err) return null
  if (err.code === 'identity_combo_missing') return scenarioSchemesUrl(item.scenarioId)
  if (err.code === 'participant_binding_stale') return '/profile/exec-configs'
  const binding = err.code === 'binding_alias_unknown' || err.code === 'binding_alias_mismatch'
  return binding && !item.payload ? scenarioSchemesUrl(item.scenarioId, item.schemeId) : null
}
function contextErrorFixLabel(item: QueueItem): string {
  const code = item.precheck?.contextError?.code
  if (code === 'identity_combo_missing') return '去方案工作台重新绑定组合 ↗'
  if (code === 'participant_binding_stale') return '去执行配置里重新绑定 ↗'
  return '去方案工作台改方案的绑定 ↗'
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

/** 这条的运行配置(预检、发起、右栏回填的唯一出处):动过右栏用存回的
 *  payload,没动过按所选方案展平;凭证来源从条上合回来。 */
function payloadOf(item: QueueItem): { selection: DataSetSelection[]; opts: RunConfirmOpts } {
  const base = item.payload ?? schemeLevelOf(item)
  return { selection: base.selection, opts: withCredentialSource(base.opts, item) }
}

/** 所选方案自身的配置(方案原值展平,与 RunConfigPanel confirm 同构,不允许
 *  运行时篡改)。默认方案 = 基线:没有数据集 / 注入(写面就剥掉),但它的
 *  绑定与运行参数同样是方案原值 —— 右栏照它回填,预检与发起也得照它。
 *  (2026-12-15 第二轮评审 P1-03 核对时多查出的一处:此前只展平自建方案,
 *  默认方案一律回 { schemeId, schemeName },没动右栏直接发起就按「不绑、
 *  跑 1 次」发出,而右栏显示的是方案原值;绑定的别名已删时照原值带出,
 *  预检与派发在同一处以同一码拒绝,不静默换成服务键本身。) */
function schemeLevelOf(item: QueueItem): { selection: DataSetSelection[]; opts: RunConfirmOpts } {
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  if (!scheme) {
    return { selection: [], opts: { schemeId: item.schemeId, schemeName: '默认方案' } }
  }
  return {
    selection: scheme.isDefault ? [] : scheme.dataSetSelection.map((x) => ({ ...x })),
    opts: {
      schemeId: scheme.schemeId,
      schemeName: scheme.name,
      ...(scheme.options.step_to != null ? { stepTo: scheme.options.step_to } : {}),
      ...(scheme.options.n_runs != null && scheme.options.n_runs !== 1
        ? { nRuns: scheme.options.n_runs } : {}),
      ...(scheme.options.parallel != null && scheme.options.parallel !== 1
        ? { parallel: scheme.options.parallel } : {}),
      ...(Object.keys(scheme.serviceBindings).length
        ? { serviceBindings: { ...scheme.serviceBindings } } : {}),
      ...(!scheme.isDefault && scheme.injectionEntryIds.length
        ? { injectionEntryIds: [...scheme.injectionEntryIds] } : {}),
    },
  }
}

/** 右栏挂载时的回填:动过右栏给存回的 payload,没动过按方案展平;两种
 *  情况都把条上的凭证来源合回去 —— 凭证来源不在 payload 里,面板只认
 *  initialOpts,不合回去就会显示成个人凭证。全默认(没动过 + 个人)给 null */
function panelInitialOpts(item: QueueItem): RunConfirmOpts | null {
  if (!item.payload && item.credentialSource !== 'project') return null
  return withCredentialSource(item.payload?.opts ?? schemeLevelOf(item).opts, item)
}

/** 客户端生成批次键(执行设计 §1.2):b-<base36 时间戳>-<随机>,执行记录
 *  据此把 N 条独立 execution 归并成一个批视图。 */
function genBatchId(): string {
  const rnd = Math.floor(Math.random() * 36 ** 4).toString(36).padStart(4, '0')
  return `b-${Date.now().toString(36)}-${rnd}`
}

/** 启动失败的错误行:M3 §8.5 预检硬门 409 七码(env_mixed /
 *  env_unspecified / identity_missing / account_missing / account_ambiguous
 *  / login_missing / address_missing)带结构化 code + 自含指引文案
 *  (上下文名单在 message 里),标「预检未过」与网络/超闸类失败区分。 */
function fmtLaunchError(e: unknown): string {
  if (e instanceof ApiError && e.status === 409 && typeof e.code === 'string')
    return `预检未过(${e.code}):${e.message}`
  return e instanceof Error ? e.message : String(e)
}

/** 发起被拒的那一条原因是「方案与入队时不同」:版本对不上(409
 *  scheme_revision_conflict)、方案已不在(422 scheme_not_owned)、方案在
 *  别处被标了待修复(409 scheme_repair_required —— 入队时的预检把它判成
 *  不可跑,到发起才报说明条上的快照已经旧了;后端的待修复闸先于版本
 *  核对)。这三种不说成「失败」—— 条目留在队列,重取一份方案挂到条上,
 *  卡片出提示与「刷新方案」(重取到的一份里确实不同才算)。 */
function isStaleSchemeRejection(e: unknown): boolean {
  return e instanceof ApiError
    && (e.code === 'scheme_revision_conflict' || e.code === 'scheme_not_owned'
      || e.code === 'run_scheme_not_found' || e.code === 'scheme_repair_required')
}

/** 定版:脱离响应式的普通对象(深拷贝)。buildRunRequest 的返回值里
 *  dataSetSelection / serviceBindings 等仍是队列条上的响应式引用,握着
 *  它就是握着还会被改的源;JSON 往返之后是纯数据。 */
function freezeRequest(req: RunRequest): RunRequest {
  return JSON.parse(JSON.stringify(req)) as RunRequest
}

/** 启动可跑的条(原型语义):预检未过的不连坐 — 留在队列里等换方案/修复,
 *  末尾汇总告知。全部不可跑时按钮本就禁用。
 *
 *  方案在别处改过或被删由后端在读取处判定(2026-12-16 第五份评审 P2-01:
 *  此前启动前逐条重取比对,N 条就多 N 次串行请求):请求带条上快照的
 *  版本(expectedRevision),对不上就拒绝;被拒的条留在队列、重取一份方案
 *  挂到条上,「刷新方案」由用户点 —— 不自动换成最新的,那会静默盖掉这条
 *  上已经做好的临时配置。 */
async function launchQueue() {
  if (launching.value) return
  const targets = queue.value.filter((q) => isRunnable(q))
  if (targets.length === 0) return
  const batchId = genBatchId()
  // 点击启动这一刻整批定版(2026-12-15 第二轮评审 P1-02):请求体一次拼完
  // 并脱离响应式,循环里只发不读 —— 此前逐条现读,第一条请求未返回时改
  // 第二条,第二条就按改后的配置发出。整批共用的执行配置同样在此取定;
  // 发起期间队列与右栏整块 inert(见模板),这里的定版是不依赖它的兜底。
  const cfgId = execConfigId.value
  const plan = targets.map((item) => {
    const { selection, opts } = payloadOf(item)
    return {
      item: toRaw(item),
      name: item.name,
      request: freezeRequest({
        ...buildRunRequest(item.scenarioId, selection, opts),
        // 分层②:整批共用的执行配置(显式选定才带;'' = 默认链)
        ...(cfgId ? { execConfigId: Number(cfgId) } : {}),
        ...selectedVersion(item),
        batchId,
      }),
    }
  })
  launching.value = true
  const failures: string[] = []
  // 方案与入队时不同、被后端拒绝的条:留在队列(卡片出提示),不计入失败
  const staleItems = new Set<QueueItem>()
  // 只移除**已成功发起**的队列项 —— 此前
  // clearQueue() 无条件清空,发起失败(409 硬门等)的条也被清走,与
  // 「留在队列等修复」的注释/文案矛盾。按对象身份认条,不按
  // scenarioId:schemeId 拼 —— 发起中换方案会让拼出来的键对不上。
  const launched = new Set<QueueItem>()
  let done = 0
  for (const entry of plan) {
    done += 1
    launchProgress.value = `发起中 ${done}/${plan.length}…`
    try {
      await runScenario(entry.request)
      launched.add(entry.item)
    } catch (e) {
      // 方案对不上:留在队列,卡片出提示。旧的「预检通过」当场作废(第六份
      // 评审 P2-02:此前卡片仍写「预检通过」、启动条仍把它算作可跑)—— 按
      // 当前上下文重跑预检,后端给的是版本冲突 / 方案已不在的真实结论,这条
      // 不再可跑;同时重取一份方案挂到条上(确实不同才算)。重取不到也按
      // 「方案与入队时不同」说(键是「重新获取方案」);重取到的一份其实没变、
      // 重跑的预检也通过了,照一般失败报,不吞
      if (isStaleSchemeRejection(e)) {
        await Promise.all([retryPrecheck(entry.item), refetchFreshSchemes(entry.item)])
        if (entry.item.freshSchemes || hasStalePrecheck(entry.item)) {
          staleItems.add(entry.item)
          continue
        }
      }
      // 单条失败不连坐(404 数据集被删 / 409 超闸与预检硬门等)— 记下继续,末尾汇总
      failures.push(`${entry.name}:${fmtLaunchError(e)}`)
    }
  }
  launching.value = false
  // 没发出去的按原因分开说(此前一律说「方案跑不了」:没预检结论的、方案
  // 在别处改过的、还在预检中的都被说成跑不了)
  const attempted = new Set(plan.map((entry) => entry.item))
  const left = queue.value.filter((q) => !attempted.has(toRaw(q)))
  const unchecked = left.filter((q) => !q.prechecking && !q.precheck).length
  const incomplete = left.filter((q) => !q.prechecking && q.precheck?.checkError).length
  const checking = left.filter((q) => q.prechecking).length
  const blocked = left.length - unchecked - incomplete - checking
  const okCount = plan.length - failures.length - staleItems.size
  const parts: string[] = []
  if (failures.length || staleItems.size) {
    const detail: string[] = []
    if (failures.length) detail.push(`${failures.length} 条失败:${failures.join('；')}`)
    if (staleItems.size) detail.push(`${staleItems.size} 条未发起(方案与入队时不同)`)
    parts.push(`${okCount}/${plan.length} 条已发起,${detail.join(',')}`)
  } else {
    parts.push(`已发起 ${plan.length} 条(批次 ${batchId})`)
  }
  if (staleItems.size) {
    parts.push(`${staleItems.size} 条的方案在别处改过或被删,后端核对后拒绝:已留在队列,点卡片上的「刷新方案」换成最新的再启动(刷新会清掉这条的临时配置)`)
    if ([...staleItems].some((q) => q.freshSchemes === null)) {
      parts.push('没取到最新方案的那几条,键是「重新获取方案」:点它重新取,取到后再点「刷新方案」')
    }
  }
  if (unchecked) parts.push(`${unchecked} 条还没预检(预检服务没应答),已留在队列 —— 点卡片上的「重新预检」`)
  if (incomplete) parts.push(`${incomplete} 条预检没完成,已留在队列 —— 点卡片上的「重新预检」`)
  if (checking) parts.push(`${checking} 条还在预检中,已留在队列`)
  if (blocked > 0) parts.push(`${blocked} 条预检未过,已留在队列`)
  if (failures.length) parts.push(`${failures.length} 条已留在队列,可修复后重发`)
  queue.value = queue.value.filter((q) => !launched.has(toRaw(q)))
  if (selectedIdx.value >= queue.value.length) selectedIdx.value = 0
  // 队列里还有没发出去的(发起失败的 / 没通过预检的)就留在执行器:队列在
  // 内存里,一跳走就随组件卸载没了,「已留在队列,可修复后重发」得是真话
  // (2026-12-15 真实走查多查出的一处:此前无条件跳批次页,留下的那条随跳转
  // 丢失,全部被拒时还跳去一个空批次页)。留下时吐司点名批次号,已发起的
  // 去「执行记录」看;全部发出去了才照旧跳批次页。
  const staying = queue.value.length > 0
  if (staying && (failures.length || staleItems.size) && okCount > 0) {
    parts.push(`已发起的在批次 ${batchId},右上「执行记录」可查`)
  }
  if (failures.length || staying) toast.warning({ message: parts.join('；'), duration: 8000 })
  else toast.success(parts.join('；'))
  if (!staying) router.push(executionsBatchUrl(batchId))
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
/* 队列条与右栏的锁定壳(发起中):条目间距沿用卡片原值;inert 连同淡化
   一起生效 —— 指针、键盘都进不去 */
.queue-list { display: flex; flex-direction: column; gap: 0.625rem; }
.panel-host { min-width: 0; transition: opacity .15s; }
.is-locked { opacity: 0.6; }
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
