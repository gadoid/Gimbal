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
                  <!-- 旧兼容方案(改造计划 S11):按方案自己的固定配置 / 组合 / 绑定运行,
                       启动条的执行配置不套到它上面;与新方案混批时分开发起 -->
                  <span v-if="keepsOwnConfig(item)" class="queue-custom queue-compat"
                        :data-testid="`queue-compat-${i}`"
                        title="旧兼容方案:带固定配置 / 账户组合 / 服务绑定,按方案自己的条件运行;启动条的执行配置不套到它上面,与新方案分开发起">旧兼容</span>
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
                <!-- 队列条上的一行事实(页面稿 P12;第五步 5-4):这条实际生效的
                     执行配置、凭证池与阻断它发起的问题数 —— 都是预检结论里已有的,
                     不另发请求。整批共用的执行配置下拉留在启动条,这里回显这一条
                     实际生效的那一行(方案固定 / 显式选定 / 跟随项目默认各按各的);
                     没有结论的两样写「—」,配置不可用如实写「不可用」。
                     原因逐条仍在下面的预检行里,这里只给数 -->
                <div class="queue-meta" :data-testid="`queue-meta-${i}`">
                  <span class="queue-meta-kv" data-testid="queue-meta-config" :title="`这一条实际生效的执行配置:${rowMetas[i]?.config}`">生效配置 {{ rowMetas[i]?.config }}</span>
                  <span class="queue-meta-kv" data-testid="queue-meta-pool">凭证池 {{ rowMetas[i]?.pool }}</span>
                  <span class="queue-meta-kv" :class="{ 'is-bad': (rowMetas[i]?.problems ?? 0) > 0 }"
                    data-testid="queue-meta-problems">问题 {{ rowMetas[i]?.problems == null ? '—' : `${rowMetas[i].problems} 项` }}</span>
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
                     (部署、账户、登录口、方案工作台);这些去处都另开标签页,
                     从那里回到本窗口会自动重检一次 -->
                <div v-for="(row, idx) in item.conflicts" :key="idx" class="pc-fatal">
                  临时身份冲突
                  <a class="pc-fix" target="_blank" rel="noopener" @click.stop="markRepairOut()"
                     :href="conflictUrl(item.scenarioId, item.schemeId, row)">
                    定位到 {{ row.datasetId }} 行 {{ row.rowIndex }} · @slot.{{ row.slot }} ↗
                  </a>
                </div>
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
                    <span class="pc-ok">预检通过</span> · 预检未实际验证登录
                    <span
                      v-if="item.precheck.builtinAuthShadowed?.length"
                      class="pc-warn"
                      :data-testid="`precheck-shadowed-${i}`"
                    >
                      此场景依赖属主的内置凭证({{ item.precheck.builtinAuthShadowed.join('、') }}),你的凭证里没有同名别名 — 执行会在认证阶段失败;
                      <a class="pc-fix" target="_blank" rel="noopener" @click.stop="markRepairOut()" href="/profile/credentials">去「我的凭证」补齐 ↗</a>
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
                      <!-- 也另开标签页(此前同页跳走,整队随组件卸载丢失) -->
                      <a
                        v-if="contextErrorFixHref(item)"
                        class="pc-fix" target="_blank" rel="noopener" @click.stop="markRepairOut()"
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
                      >{{ line.text }}<a v-if="line.href" class="pc-fix" target="_blank" rel="noopener" @click.stop="markRepairOut()" :href="line.href">{{ line.link ?? '去处理 ↗' }}</a></span>
                      <span v-if="blockingLines(item).length === 0" class="pc-fatal">
                        这个方案跑不了,换一个方案就能跑。
                        <a class="pc-fix" target="_blank" rel="noopener" @click.stop="markRepairOut()" :href="scenarioSchemesUrl(item.scenarioId)">去方案工作台修复 ↗</a>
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
            :participant-decls="assembly.draft?.value?.definition?.config?.participants ?? []"
            :refresh-epoch="refreshEpoch"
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
              <template v-if="mixedCompatCount"> · 其中 {{ mixedCompatCount }} 条是旧兼容方案,与新方案分开发起</template>
              · 逐条顺序发起 · 按批次在执行记录里归并
            </template>
          </div>
          <div class="launch-actions">
            <!-- 执行配置分层②:整批共用的执行上下文(以谁/带什么 carry/
                 圈哪些条目)。选择器是共用组件(components/runs/ExecConfigPicker),
                 与编排页运行弹窗同一份;清单补上选中条所属项目的项目配置
                 (页面稿 P07 的口径是两类都列)。不选 =「默认链」,逐条各按
                 自己的:方案固定了执行配置用固定的那一套,否则项目默认配置
                 (只带它的 carry 覆盖与圈定,不自动换用条目)。预检随同一个
                 选择下发,换选择整队重跑 -->
            <label class="exec-cfg-label" for="runner-exec-config">执行配置</label>
            <ExecConfigPicker
              id="runner-exec-config"
              v-model="execConfigId"
              testid="runner-exec-config"
              follow-label="(默认链)"
              :personal="personalConfigs"
              :project="projectConfigs"
              :disabled="!queue.length || launching"
            />
            <!-- 改选过(本批的临时改选):「恢复」回到选中条所属项目的工作选择(改造计划 S06) -->
            <Button v-if="batchOverridden" variant="outline" size="sm"
              data-testid="runner-exec-config-restore" :disabled="launching"
              @click="batchOverride = null">恢复</Button>
            <QTip text="执行配置 = 这批执行共用的一套外部条件:条目换用、carry 覆盖和圈定。显式选定一套 = 它的三样都生效。不选 = 默认链,逐条各按自己的:方案固定了执行配置的,用固定的那一套(与显式选定同样生效);否则用项目的默认配置 —— 只带它的 carry 覆盖和圈定,不自动换用条目(没有默认配置 = 不带配置)。同一批里各条的方案固定可以不同,用的配置也就不同。旧兼容方案(带固定配置 / 账户组合 / 服务绑定的,卡片上标「旧兼容」)始终按方案自己的条件运行,这里选的不套到它上面;队列里新旧方案都有时分开发起:主键发新方案,「单独发起旧兼容方案」另发一批。初值是你在选中条所属项目里的工作配置(项目页顶部切换);这里改选只对本批生效,「恢复」回到工作选择。环境不由配置指定,按生效身份的标签解析(条目标签 > 项目默认 > 平台默认)。预览可自证每个值的来路。" />
            <Button v-if="queue.length" variant="outline" size="sm" :disabled="launching"
              data-testid="runner-clear" @click="clearQueue">清空</Button>
            <!-- 混批(改造计划 S11「旧方案混批先分开处理」;收敛稿 §3 第 3 条「与新方案混批时
                 先拆出旧方案单独确认,首版不混跑」):主键只发新方案,旧兼容方案的留给这个键
                 —— 单独确认、单独一个批次,预检与发起都不带启动条的执行配置 -->
            <Button v-if="mixedCompatCount" variant="outline" size="sm" data-testid="runner-launch-compat"
              :disabled="launching"
              title="旧兼容方案按方案自己的固定配置 / 组合 / 绑定运行,不套启动条的执行配置;与新方案分开发起"
              @click="launchCompatQueue">单独发起旧兼容方案 {{ mixedCompatCount }} 条 ▸</Button>
            <Button size="sm" data-testid="runner-launch"
              :disabled="runnableCount === 0 || launching"
              @click="launchQueue">
              {{ launching ? launchProgress : (mixedCompatCount ? `启动新方案 ${mainLaunchCount} 条 ▸` : `启动可跑的 ${runnableCount} 条 ▸`) }}
            </Button>
          </div>
        </div>
      </div>
    </div>
  </ListPage>
</template>

<script setup lang="ts">
import { conflictUrl } from '@/utils/run-conflicts'
import { markRepairOut, takeRepairOut } from '@/utils/repair-out'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { useRouter } from 'vue-router'
import ListPage from '@/layouts/ListPage.vue'
import QTip from '@/components/scenario-lib/QTip.vue'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import { Button } from '@/components/ui/button'
import { showError } from '@/utils/errorFallback'
import { listScenarioOptions } from '@/api/scenario-composer'
import {
  listExecConfigs, listProjectExecConfigs, type ExecConfigRow,
} from '@/api/execConfigs'
import type { ScenarioOptionsItem } from '@/types/scenario-composer'
import { useRunAssembly } from '@/composables/useRunAssembly'
import { useRunnerQueue, type QueueItem } from '@/composables/useRunnerQueue'
import { provideExecEntries } from '@/composables/useExecEntries'
import {
  buildBlockingLines, contextErrorText, contextErrorFixHref,
  contextErrorFixLabel, execConfigErrorText, queueRowMeta, type RunnerLineCtx,
} from './runner/precheckLines'
import { composerUrl, executionsBatchUrl, scenarioSchemesUrl } from '@/utils/links'

const router = useRouter()

/** 页头问号弹层 = 短定位 + 原页尾图例两段(逐页收纳批:页尾说明区不常驻) */
const pageTip = '发起执行的地方:搭一条队列 — 每条选方案 → 补齐绑定 → 一次启动。以前这是编排页里的运行对话框,只能从单条场景进,独立成页之后队列才成立'
  + '\n\n'
  + '设计重心从「单条运行对话框」变回「跑道 + 队列」。对话框是从某一条场景里弹出来的,天然只能跑一条;独立成页的唯一实质增益是「这次回归跑这 3 条」。批的真实含义:队列 = 前端逐条调 runScenario,N 条独立 execution 共用批次号在执行记录里归并;队列不落库,是一次性的挑选 — 要复用的是方案,「哪些场景一起跑」将来归套件。'
  + '\n\n'
  + '预检走服务端(POST /run/precheck,判定复用 preview-plate 装配链):失效判定服务端唯一实现,队列 N 条不必各装配一次。单条执行的总量闸(rows × 注入条目 × nRuns ≤ 200)由后端 dispatch 拦截;队列的跨执行合计待定。'

// ── 场景库面板(只列能跑的)──────────────────────────────────────
/** options 轻量形态(§4.2):picker 只要 id/name/visibility。 */
const pickerList = ref<ScenarioOptionsItem[]>([])
const pickerOpen = ref(false)
const pickerQuery = ref('')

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

// ── 执行配置(整批共用;'' = 默认链)──────────────────────────────
// 初值 = 选中条所属项目的工作选择(改造计划 S06,2026-12-30:stores/project,按用户 +
// 项目记在本标签页,这里只读它;授权请求由下面装配体落地后的 watch 经 ensureReady
// 发出,授权前读不到 = 跟随)。在启动条里改选是本批的临时改选(不写回),改选过给
// 「恢复」。选中条换到别的项目:本批的改选可能不属于那个项目 → 作废、改按那个
// 项目的工作选择;同一个项目里换选中条不动改选。队列可以跨项目,工作选择跟的是
// 选中条那一条的项目 —— 别的项目的条目带着它预检会被后端拒,恢复或改选即可。
const projectStore = useProjectStore()
/** 选中条所属的项目(任何种类;工作选择不限于普通项目);装配体落地后回填 */
const scenarioProjectId = ref<number | null>(null)
const workingChoice = computed<string>(() => (scenarioProjectId.value == null
  ? '' : projectStore.workingChoiceOf(scenarioProjectId.value)))
/** 本批的临时改选;null = 没改过,按工作选择。选回与工作选择相同的值 = 没改选
 *  (与调试条 / 工作台同一口径);工作选择后来追平了的也不算 —— 「恢复」按下面派生的来 */
const batchOverride = ref<string | null>(null)
const batchOverridden = computed(() =>
  batchOverride.value !== null && batchOverride.value !== workingChoice.value)
const execConfigId = computed<string>({
  get: () => batchOverride.value ?? workingChoice.value,
  set: (v) => { batchOverride.value = v === workingChoice.value ? null : v },
})
/** 本人个人配置(个人面)与选中条所属项目的项目配置 —— 选择器的两组;
 *  预检行的文案(参与者缺口点名当时预检所带的配置)在两份里找 */
const personalConfigs = ref<ExecConfigRow[]>([])
const projectConfigs = ref<ExecConfigRow[]>([])
const execConfigs = computed<ExecConfigRow[]>(() =>
  [...projectConfigs.value, ...personalConfigs.value])

// ── 队列:状态与操作在 useRunnerQueue,这里只接线 ─────────────────
const {
  queue, selectedIdx, panelEpoch, selectedItem, launching, launchProgress,
  runnableCount, blockedCount, incompleteCount, precheckingCount,
  mixedCompatCount, mainLaunchCount,
  inQueue, addToQueue, removeFromQueue, clearQueue,
  onItemSchemeChange, onPanelChange, onPreviewConflict,
  retryPrecheck, refreshSchemes, refreshLabel, selectedSchemeStale,
  isFatal, isRunnableResult, isSchemeStale, schemeStaleKind,
  schemeMeta, isCustomized, panelInitialOpts,
  launchQueue, launchCompatQueue, keepsOwnConfig,
} = useRunnerQueue({
  execConfigId,
  scenarioNameOf: (sid) => pickerList.value.find((s) => s.scenarioId === sid)?.name,
  onAllLaunched: (batchId) => { void router.push(executionsBatchUrl(batchId)) },
  // 这条场景所属项目的新入口开放状态(改造计划 S15):选择器清单带 projectId,先让
  // 那个项目的授权请求落地再答(ensureReadyAsync → entriesOf);没有项目 / 读不到 = null
  entriesOf: async (sid) => {
    const pid = pickerList.value.find((s) => s.scenarioId === sid)?.projectId ?? null
    if (pid == null) return null
    await projectStore.ensureReadyAsync(pid)
    return projectStore.entriesOf(pid) ?? null
  },
})
/** 右栏内嵌的运行面板(预检 / 生效预览)inject 选中条那一份:与这条的预检入参同源 */
provideExecEntries(computed(() => selectedItem.value?.entries ?? null))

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
// 选中条所属项目的项目配置:随选中条换场景重取。读不到(非成员 / 不可达)
// → 该组为空,不阻塞发队列;晚到的旧结果按项目 id 核对,不盖掉新选的
watch(runProjectId, async (pid) => {
  projectConfigs.value = []
  if (pid == null) return
  try {
    const rows = await listProjectExecConfigs(pid)
    if (rows && pid === runProjectId.value) projectConfigs.value = rows
  } catch { /* 非成员 / 不可达 → 该组为空,不阻塞发队列 */ }
}, { immediate: true })
// 选中条所属项目 → 工作选择:落地后把那个项目的授权请求发出去(ensureReady:不动
// 侧栏的项目视角);换到别的项目时本批的改选作废(见上)
watch(() => {
  const pid = (assembly.scenario.value as { projectId?: number | null } | null)?.projectId ?? null
  return pid != null && Number.isInteger(pid) && pid > 0 ? pid : null
}, (pid, prev) => {
  scenarioProjectId.value = pid
  if (pid != null) projectStore.ensureReady(pid)
  if (prev !== undefined && pid !== prev) batchOverride.value = null
}, { immediate: true })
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

// ── 预检结论的展示文字(纯函数在 ./runner/precheckLines)──────────
/** 三个出处是视图侧的:这条是不是选中条、选中条的场景属哪个普通项目、
 *  执行配置行名单 —— 文字与去处跟着这些走 */
const lineCtx: RunnerLineCtx = {
  isSelected: (item) => item === selectedItem.value,
  runProjectId: () => runProjectId.value,
  execConfigs: () => execConfigs.value,
}
const blockingLines = (item: QueueItem) => buildBlockingLines(item, lineCtx)

/** 队列条上的一行事实(生效配置 / 凭证池 / 问题数,页面稿 P12):逐条按它的
 *  预检结论算,与预检行同一份出处 */
const rowMetas = computed(() => queue.value.map((item) => queueRowMeta(item, lineCtx)))

/** 修复入口在启动条的下拉,不跳页:把焦点交过去 */
function focusExecConfig(): void {
  document.getElementById('runner-exec-config')?.focus()
}

// 回到标签页只重做读取,绝不重放登录测试或派发。只在从修复入口另开过标签页
// 之后才做(卡片上的去处、右栏结论行的去处、补齐抽屉里的登记链接都会打标
// 记,取一次清一次):此前窗口一拿到焦点就整队重检 —— 点一下开发工具、从
// 地址栏回来都算,发起被拒时的行级冲突定位链接也被一并清掉。
const refreshEpoch = ref(0)
function refreshOnReturn() {
  if (launching.value || document.hidden) return
  if (!takeRepairOut()) return
  for (const item of queue.value) {
    if (!item.prechecking) void retryPrecheck(item)
  }
  refreshEpoch.value++
}
onBeforeUnmount(() => window.removeEventListener('focus', refreshOnReturn))
onMounted(() => {
  window.addEventListener('focus', refreshOnReturn)
  void loadPicker()
  listExecConfigs().then((rows) => { personalConfigs.value = rows })
    .catch(() => { personalConfigs.value = [] })   // 读不到不阻塞发队列
})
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
/* 旧兼容方案的标识(改造计划 S11):warn 色系,与「待修复」同一族 */
.queue-compat { background: var(--proof-warning-bg); color: var(--sl-warn); }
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
/* 队列条上的一行事实(生效配置 / 凭证池 / 问题数):与方案行同一档小字 */
.queue-meta {
  display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap;
  font-size: 0.6875rem; color: var(--proof-muted);
}
.queue-meta-kv { white-space: nowrap; }
.queue-meta-kv.is-bad { color: var(--sl-bad); font-weight: 600; }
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
  background: var(--sl-canvas); border: 1px solid var(--sl-line);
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

.mono { font-family: var(--font-mono, monospace); }

@media (max-width: 1280px) {
  .runner-grid { grid-template-columns: 1fr; }
}
</style>
