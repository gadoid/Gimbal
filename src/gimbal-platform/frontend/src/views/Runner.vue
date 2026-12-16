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
                     提示只说做得到的(第四份评审 P2-01):入队时锁住的是名称、
                     绑定、数据集选择、注入条目与运行参数;账户组合是后端派发
                     时现读的 —— 所以启动前再核对一次方案(launchQueue),
                     不一样就不发起 -->
                <span v-if="isSchemeStale(item)" class="pc-warn" :data-testid="`scheme-stale-${i}`">
                  方案在别处改过 —— 这条还是入队时的方案;启动前会再核对,不一样就不发起
                  <a class="pc-fix" :data-testid="`scheme-refresh-${i}`"
                    @click.stop.prevent="refreshSchemes(item)">刷新方案</a>
                </span>
                <!-- 预检结果 = 普通文字行,不是状态 pill(§1.4:别发明用例生命周期) -->
                <div class="precheck-line" :data-testid="`precheck-${i}`">
                  <template v-if="item.prechecking">预检中…</template>
                  <template v-else-if="!item.precheck">
                    <!-- 文案如实(第四份评审 P2-02):没有预检结论的条不计入可跑、
                         不会被发起(保守,行为没变);此前写的是「≠ 不可跑,发起不拦」 -->
                    <span class="pc-faint">未预检(预检服务没应答)—— 没有预检结论不会发起;</span>
                    <a class="pc-fix" :data-testid="`precheck-retry-${i}`"
                      @click.stop.prevent="syncPrecheck(item)">重新预检</a>
                  </template>
                  <template v-else-if="item.precheck.schemeValid">
                    <span class="pc-ok">预检通过</span>
                    <!-- 地址未落点:预检里是软信号(执行器没有「重新预检」入口,
                         在别处补完部署要能直接发起),派发硬门 409 address_missing
                         —— 文案如实说会拦、怎么修。旧文案「现场填 URL 即可」
                         是 S6 之前的话:右栏只能选身份条目,地址由部署表按标签
                         给出。去处按方案类型分:自建方案的绑定在右栏是只读摘要,
                         要改得去方案工作台;默认方案才能在右栏选条目 -->
                    <span
                      v-if="item.precheck.unboundServices.length"
                      class="pc-warn"
                      data-testid="runner-unbound"
                    >{{ item.precheck.unboundServices.length }} 条服务的地址未落点:{{ item.precheck.unboundServices.join('、') }}(没绑身份条目,或该标签没有部署地址)— 发起会被拦(409);<template v-if="hasReadonlyScheme(item)">自建方案的绑定只读:去方案工作台给方案绑身份条目,或换回默认方案在右栏绑 <a class="pc-fix" @click.stop :href="scenarioSchemesUrl(item.scenarioId, item.schemeId)">方案工作台 ↗</a></template><template v-else>在右栏「用户与服务」给服务选一个身份条目</template>,或去服务注册补部署地址</span>
                    <span
                      v-if="item.precheck.builtinAuthShadowed?.length"
                      class="pc-warn"
                      :data-testid="`precheck-shadowed-${i}`"
                    >
                      此场景依赖属主的内置凭证({{ item.precheck.builtinAuthShadowed.join('、') }}),你的凭证里没有同名别名 — 执行会在认证阶段失败;
                      <a class="pc-fix" @click.stop href="/profile/credentials">去「我的凭证」补齐 ↗</a>
                    </span>
                    <!-- 缺槽清单按所选凭证来源点名(2026-12-15 第二轮评审 P1-03):
                         选了项目凭证,个人池缺什么与这次执行无关,反之亦然 -->
                    <span
                      v-if="item.precheck.missingAuths?.length && item.credentialSource !== 'project'"
                      class="pc-warn"
                      data-testid="runner-missing-auths"
                    >凭证条目未装载:{{ item.precheck.missingAuths.join('、') }}<template v-if="item.precheck.projectMissingAuths != null && !item.precheck.projectMissingAuths.length"> — 项目凭证已覆盖,发起前在右侧切「项目凭证」即可</template><template v-if="item.precheck.envUnspecified"> — 若全数未装载,根因多是标签不可解析(见下)</template>;
                    </span>
                    <span
                      v-if="item.credentialSource === 'project' && item.precheck.projectMissingAuths?.length"
                      class="pc-warn"
                      data-testid="runner-project-missing"
                    >项目凭证池未登记:{{ item.precheck.projectMissingAuths.join('、') }} — 发起会被拦(409);请项目管理员登记,或在右栏把凭证来源改回个人
                      <a v-if="i === selectedIdx && runProjectId != null" class="pc-fix" @click.stop :href="projectCredentialsUrl(runProjectId)">去项目凭证登记 ↗</a>
                    </span>
                    <span
                      v-if="item.precheck.loginMissing?.length"
                      class="pc-warn"
                      data-testid="runner-login-missing"
                    >账户已装载,但所属「系统 × 标签」的实例未配登录口:{{ item.precheck.loginMissing.map((m) => `${m.alias}(系统 ${m.system} × 标签#${m.envId})`).join('、') }} — 发起会被拦(409);去实例配置维护登录地址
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
                  <template v-else-if="item.precheck.contextError">
                    <!-- 生效上下文不可用(右栏的绑定 / 凭证来源,或方案绑定的
                         组合):派发在同一处以同一码拒绝。要修的在右栏或
                         方案工作台,不是「换一个方案」 -->
                    <span class="pc-fatal" data-testid="runner-context-error">{{ contextErrorText(item) }}</span>
                    <a
                      v-if="contextErrorFixHref(item)"
                      class="pc-fix" @click.stop
                      :href="contextErrorFixHref(item)!"
                    >{{ item.precheck.contextError.code === 'identity_combo_missing' ? '去方案工作台重新绑定组合 ↗' : '去方案工作台改方案的绑定 ↗' }}</a>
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
          />
        </div>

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
import { computed, onMounted, ref, toRaw, watch } from 'vue'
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
    syncPrecheck(reactiveItem)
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
  syncPrecheck(item)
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
  }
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
function syncPrecheck(item: QueueItem): void {
  const cfgId = execConfigId.value
  const body = precheckBodyOf(item, cfgId)
  const key = precheckKeyOf(item, body)
  if (item.precheckKey === key && (item.precheck || item.prechecking)) return
  item.precheckKey = key
  item.precheck = null
  item.prechecking = true
  void precheckItem(item, body, cfgId)
}

async function precheckItem(item: QueueItem, body: PrecheckItem, cfgId: string) {
  const seq = ++item.precheckSeq
  try {
    const [res] = await precheckRun([body])
    if (seq !== item.precheckSeq) return   // 晚到:期间已换方案 / 换配置 / 换绑
    item.precheck = res
    item.precheckCfgId = cfgId
  } catch {
    if (seq !== item.precheckSeq) return
    item.precheck = null   // 预检没应答:留「未预检」文字行与重试键;没有结论的条不计入可跑
  } finally {
    if (seq === item.precheckSeq) item.prechecking = false
  }
}

/** 这条选的是自建方案(右栏对它只给只读摘要:绑定与参数都改不了,
 *  能改的只有凭证来源);默认方案才可在右栏临时换绑 */
function hasReadonlyScheme(item: QueueItem): boolean {
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  return !!scheme && !scheme.isDefault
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

// 装配体落地(场景与方案表同一 tick 落位):把重取到的方案记到这条上,
// 供 isSchemeStale 与快照比对。只记选中条的那一份 —— 装配体只装配选中
// 条的场景;别的条要到被选中、装配体重取时才比。
watch(() => [
  (assembly.scenario.value as { meta?: { scenarioId?: string } } | null)?.meta?.scenarioId,
  assembly.schemes.value,
] as const, ([sid, schemes]) => {
  const item = selectedItem.value
  if (!item || item.scenarioId !== sid || !schemes.length) return
  item.freshSchemes = schemes
})

/** 方案的内容指纹。不只比 revision:不能假设每条写路径都推进它(修复
 *  状态、组合重绑各有各的写法);名字这类不影响执行的变化也算「改过」。
 *  repairReason 是读时按请求者投影的,不进指纹。 */
function schemeSig(s: SchemeV2): string {
  return JSON.stringify([
    s.schemeId, s.revision ?? null, s.name, s.isDefault, s.repairStatus ?? null,
    s.accountComboId ?? null, s.serviceBindings, s.dataSetSelection,
    s.injectionEntryIds, s.options,
  ])
}

/** 两份方案表是否不同(与顺序无关;多一条、少一条、哪一条内容变了都算) */
function schemesDiffer(a: SchemeV2[], b: SchemeV2[]): boolean {
  if (a.length !== b.length) return true
  const sa = a.map(schemeSig).sort()
  const sb = b.map(schemeSig).sort()
  return sa.some((x, i) => x !== sb[i])
}

/** 方案在别处改过:装配体重取到的一份与条上的快照不同 */
function isSchemeStale(item: QueueItem): boolean {
  return item.freshSchemes !== null && schemesDiffer(item.schemes, item.freshSchemes)
}

/** 「刷新方案」:以重取到的那份换掉条上的快照。执行级的凭证来源不动;
 *  方案级配置作废(它绑在被换掉的版本上);所选方案已被删就回落默认;
 *  预检随方案重跑(指纹里带着方案与绑定)。
 *  刷新的是选中条时右栏重新挂载(推进 panelEpoch):面板不重挂的话,只会把
 *  绑定与参数换成新方案的,调试开关这类不跟方案走的本地状态还留着,并且
 *  把这份混合状态再发一次 change 写回条上 —— 「方案级配置作废」就不成立。
 *  刷新的是别的条时右栏挂着的是另一条,不碰。 */
function refreshSchemes(item: QueueItem) {
  const fresh = item.freshSchemes
  if (!fresh) return
  item.schemes = fresh
  item.freshSchemes = null
  if (!fresh.some((s) => s.schemeId === item.schemeId)) {
    item.schemeId = fresh.find((s) => s.isDefault)?.schemeId ?? fresh[0]?.schemeId ?? ''
  }
  item.payload = null
  // 方案换了结论必须重算,不靠指纹判断(第四份评审 P1-01:只改了账户组合
  // 时入参不变,旧方案的预检结论会留到发起);清掉指纹 = 强制重跑一次
  item.precheckKey = ''
  syncPrecheck(item)
  if (item === selectedItem.value) panelEpoch.value += 1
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
  syncPrecheck(item)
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
  for (const item of queue.value) syncPrecheck(item)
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
  return `生效执行上下文不可用:${err.message ?? err.code}${rejected};检查右栏的绑定与凭证来源`
}

/** 上下文不可用时方案工作台那条链接的落点(在右栏能改的不给):组合缺失
 *  → 该场景的方案工作台;方案自带的绑定失效 → 直达这个方案 */
function contextErrorFixHref(item: QueueItem): string | null {
  const err = item.precheck?.contextError
  if (!err) return null
  if (err.code === 'identity_combo_missing') return scenarioSchemesUrl(item.scenarioId)
  const binding = err.code === 'binding_alias_unknown' || err.code === 'binding_alias_mismatch'
  return binding && !item.payload ? scenarioSchemesUrl(item.scenarioId, item.schemeId) : null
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
 * env_unspecified / identity_missing / account_missing / account_ambiguous
 * / login_missing / address_missing)带结构化 code + 自含指引文案
 * (上下文名单在 message 里),标「预检未过」与网络/超闸类失败区分。 */
function fmtLaunchError(e: unknown): string {
  if (e instanceof ApiError && e.status === 409 && typeof e.code === 'string')
    return `预检未过(${e.code}):${e.message}`
  return e instanceof Error ? e.message : String(e)
}

/** 定版:脱离响应式的普通对象(深拷贝)。buildRunRequest 的返回值里
 *  dataSetSelection / serviceBindings 等仍是队列条上的响应式引用,握着
 *  它们就是握着还会被改的源;JSON 往返之后是纯数据。 */
function freezeRequest(req: RunRequest): RunRequest {
  return JSON.parse(JSON.stringify(req)) as RunRequest
}

/** 启动可跑的条(原型语义):预检未过的不连坐 — 留在队列里等换方案/修复,
 *  末尾汇总告知。全部不可跑时按钮本就禁用。 */
async function launchQueue() {
  if (launching.value) return
  const targets = queue.value.filter((q) => !q.prechecking && q.precheck?.schemeValid)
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
        batchId,
      }),
    }
  })
  launching.value = true
  // 发起前再核对一次方案(2026-12-16 第四份评审 P2-01):入队时锁住的是随
  // 请求下发的那几样(名称、绑定、数据集选择、注入条目、运行参数);账户
  // 组合是后端派发时按 schemeId 现读的 —— 方案在别处改过而执行器没重取过
  // (队列里只有这一条、或一直停在同一条上),旧的显式绑定就会和新的组合
  // 一起跑。逐条重取比对:变了的那条不发起、留在队列、出提示(与切走再切
  // 回时同一个提示与刷新键);取不到方案 = 核对不了,整批不发起。
  launchProgress.value = '发起前核对方案…'
  const held = new Set<QueueItem>()
  let verifyError: string | null = null
  try {
    for (const item of targets) {
      const fresh = await listRunSchemes(item.scenarioId)
      if (schemesDiffer(item.schemes, fresh)) {
        item.freshSchemes = fresh
        held.add(toRaw(item))
      }
    }
  } catch (e) {
    verifyError = e instanceof Error ? e.message : String(e)
  }
  launchProgress.value = ''
  if (verifyError !== null) {
    launching.value = false
    toast.warning({
      message: `发起前核对方案失败:${verifyError} —— 一条都没发起,条目都在队列里,请稍后重试`,
      duration: 8000,
    })
    return
  }
  if (held.size === targets.length) {
    launching.value = false
    toast.warning({
      message: `${held.size} 条方案在别处改过,未启动:都还在队列里,点「刷新方案」换成最新的再启动`,
      duration: 8000,
    })
    return
  }
  // 核对通过的才发;请求体仍是点击那一刻定版的那一份(上面已拼好)
  const sending = plan.filter((entry) => !held.has(entry.item))
  const failures: string[] = []
  // 只移除**已成功发起**的队列项 —— 此前
  // clearQueue() 无条件清空,发起失败(409 硬门等)的条也被清走,与
  // 「留在队列等修复」的注释/文案矛盾。按对象身份认条,不按
  // scenarioId:schemeId 拼 —— 发起中换方案会让拼出来的键对不上。
  const launched = new Set<QueueItem>()
  let done = 0
  for (const entry of sending) {
    done += 1
    launchProgress.value = `发起中 ${done}/${sending.length}…`
    try {
      await runScenario(entry.request)
      launched.add(entry.item)
    } catch (e) {
      // 单条失败不连坐(404 数据集被删 / 409 超闸与预检硬门等)— 记下继续,末尾汇总
      failures.push(`${entry.name}:${fmtLaunchError(e)}`)
    }
  }
  launching.value = false
  // 没发出去的按原因分开说(此前一律说「方案跑不了」:没预检结论的、方案
  // 在别处改过的、还在预检中的都被说成跑不了)
  const attempted = new Set(sending.map((entry) => entry.item))
  const left = queue.value.filter((q) => !attempted.has(toRaw(q)))
  const unchecked = left.filter((q) => !q.prechecking && !q.precheck).length
  const checking = left.filter((q) => q.prechecking).length
  const blocked = left.length - unchecked - checking - held.size
  const okCount = sending.length - failures.length
  const parts: string[] = []
  if (failures.length) {
    parts.push(`${okCount}/${sending.length} 条已发起,${failures.length} 条失败:${failures.join('；')}`)
  } else {
    parts.push(`已发起 ${sending.length} 条(批次 ${batchId})`)
  }
  if (held.size) parts.push(`${held.size} 条方案在别处改过,未启动:已留在队列,「刷新方案」后再启动`)
  if (unchecked) parts.push(`${unchecked} 条还没预检(预检服务没应答),已留在队列 —— 点卡片上的「重新预检」`)
  if (checking) parts.push(`${checking} 条还在预检中,已留在队列`)
  if (blocked > 0) parts.push(`${blocked} 条方案跑不了,已留在队列`)
  if (failures.length) parts.push(`${failures.length} 条已留在队列,可修复后重发`)
  queue.value = queue.value.filter((q) => !launched.has(toRaw(q)))
  if (selectedIdx.value >= queue.value.length) selectedIdx.value = 0
  // 队列里还有没发出去的(发起失败的 / 没通过预检的)就留在执行器:队列在
  // 内存里,一跳走就随组件卸载没了,「已留在队列,可修复后重发」得是真话
  // (2026-12-15 真实走查多查出的一处:此前无条件跳批次页,留下的那条随跳转
  // 丢失,全部被拒时还跳去一个空批次页)。留下时吐司点名批次号,已发起的
  // 去「执行记录」看;全部发出去了才照旧跳批次页。
  const staying = queue.value.length > 0
  if (staying && failures.length && okCount > 0) {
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
