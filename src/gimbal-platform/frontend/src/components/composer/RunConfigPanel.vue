<!--
  RunConfigPanel.vue — 运行配置面板(执行设计 §1.5:RunDialog 剥壳产物)。

  纯内容组件:方案 chip 两路径(自建只读概要 / 默认可配)+ 声明∪引用并集
  绑定行 + 基础设置 + 另存为方案 + 失效横幅 + footer(摘要 chips + 确认)。
  弹层壳(RunDialog)与执行器页右栏(Runner.vue)共用本面板;右栏内嵌时
  `footer=false`(队列级「发起执行」取代单条确认),宽度自适应容器,不读
  固定弹窗宽。

  两种宿主下的状态归属:
  - 弹层壳:面板自己持有状态,点「发起运行」才 emit confirm(经闸)。
  - 右栏内嵌(footer=false):队列条持有运行配置,面板只是它的编辑器 ——
    挂载时从 initialSchemeId / initialOpts 取这条已存的配置,之后任何
    输入变化都 emit change(与 confirm 同构的载荷,不过闸),宿主存回队列
    条;生效预览、预检、发起消费的是同一份。(2026-12-15 评审 P1-01:此前
    内嵌态没有确认键,面板里的方案 chip / 绑定 / 凭证来源 / 参数只进面板
    自己的生效预览,预检与发起用的是队列卡片上的方案与方案原值。)

  显式绑定 / 降级 / 总量闸 / 失效判定等纯函数来自 utils/run-bindings.ts
  (单源,§1.5);死集输入 = 宿主传入的 deadEntryIds(useInjectableSurface
  的唯一派生,本组件不复算)。

  第三步第二片(台账 §3.141;两个可选能力,弹层壳开、右栏内嵌不开):
  - execPicker:面板里带执行配置选择器(components/runs/ExecConfigPicker),
    选择进 confirm 载荷(RunConfirmOpts.execConfigId / execConfigMode)、预检
    与生效预览 —— 三处同一个值。右栏内嵌时整批共用的配置由执行器启动条
    持有(execConfigId prop 只透传给预览),与此前一致。
  - precheck:确认前先预检(utils/run-precheck 拼入参,与发起同源),结论条
    三态 —— 通过 → 运行键可用;未过 → 逐行原因 + 去处 + 「重新检查」;没
    完成 → 「重新检查」。按入参指纹去重(改次数、并发不重算),检查期间运行
    键禁用,晚到的旧结论不盖掉新选择(序号)。预检、预览与执行器同一套
    文字(views/runner/precheckLines)。

  第三步第三片(台账 §3.152;Q05「仅本次使用」,两个可选能力,弹层壳开):
  - participantDecls:场景声明的参与者 —— 传了才出「参与者」一节:生效预览
    的参与者行(被哪几步用到 / 身份条目 / 实际账户 / 由谁定);缺口可就地
    补齐、已匹配的可临时调整(components/runs/ParticipantAdjustDrawer)。调整
    只存在本面板里:随发起或取消清除,不改执行配置;进 confirm 载荷
    (RunConfirmOpts.participantOverrides)、预检、生效预览 —— 三处同一份,
    后端并进参与者映射后与执行配置的映射走同一道门。执行器右栏不传声明
    (队列条不带调整),这一节不出、载荷不带键,与此前一致。
-->
<template>
  <div class="rc-panel">
    <!-- 方案栏 v2(spec §7):两类 chip,无临时/上次 -->
    <div class="rd-scheme-chips" role="tablist">
      <button
        v-for="s in schemes" :key="s.schemeId"
        type="button"
        class="rd-chip"
        :class="{ active: s.schemeId === selected?.schemeId }"
        :data-testid="`scheme-chip-${s.schemeId}`"
        @click="selectScheme(s.schemeId)"
      >
        <span v-if="s.isDefault" class="rd-chip-tag">默认</span>
        {{ s.name }}
        <span v-if="!s.isDefault && schemeInvalid(s)" class="rd-chip-warn">· 失效</span>
      </button>
      <!-- S7.3 生效预览入口(弹层/右栏两宿主共见):按当前方案+绑定解析
           逐值带来源(环境随身份标签链,不含明文) -->
      <button
        v-if="previewScenarioId" type="button" class="ghost-btn rd-preview-btn"
        data-testid="run-preview-open" @click="previewOpen = true"
      >生效预览</button>
    </div>

    <!-- ═══ 路径②:默认方案 — 可配区(仅绑定 + 参数),数据/注入锁基线 ═══ -->
    <template v-if="selected?.isDefault">
      <div class="rd-baseline-note" data-testid="baseline-note">
        基线执行 — 不选数据集与注入条目;如需带数据/注入的方案,请在<a class="rd-link"
          @click="goWorkbench()">方案工作台</a>配置。
      </div>

      <!-- 用户与服务绑定(平铺不折叠,spec §6 ③;authz M2a S6 后一行一个
           别名选择:服务键 → 用哪个别名;地址由执行环境的部署地址给出) -->
      <section class="run-section">
        <label class="run-label">用户与服务 <span class="muted small">(声明 ∪ 引用并集;此处只选别名)</span></label>
        <div v-for="row in serviceRows" :key="row.service"
          class="rd-bind-row"
          :class="{ 'is-degraded': degraded(row.service) }">
          <span class="rd-bind-svc">{{ row.service }}</span>
          <select v-if="candidatesOf(row.service).length || degraded(row.service)"
            class="rd-bind-user" data-testid="binding-alias"
            v-model="bindings[row.service].alias">
            <option value="">— 用服务键本身 —</option>
            <option v-for="c in candidatesOf(row.service)" :key="c.aliasName" :value="c.aliasName">
              {{ c.slot ? `${c.aliasName}(条目 ${c.slot})` : c.aliasName }}
            </option>
            <!-- 已删别名(M2a S6):disabled option 显示原别名 — 值不丢
                 (可见可存),不可再选,用户重选即恢复 -->
            <option v-if="degraded(row.service)" :value="bindings[row.service].alias" disabled>
              {{ bindings[row.service].alias }}(已删)
            </option>
          </select>
          <span v-else class="rd-bind-none">该服务暂无同基别名 — 用服务键本身</span>
          <span v-if="degraded(row.service)" class="rd-bind-warn">别名已删,该服务退回服务键本身</span>
        </div>
        <p v-if="!serviceRows.length" class="rd-empty">场景未声明且未引用任何 service</p>
      </section>

      <!-- 基础设置(stepTo / nRuns × parallel;凭证策略·前缀·预设不进方案,ADR-0003 #25) -->
      <section class="run-section">
        <label class="run-label">基础设置 <span class="muted small">(步进调试 / 批量执行)</span></label>
        <div class="adv-grid">
          <div class="adv-field">
            <span class="adv-name">停止于步骤</span>
            <select v-model.number="stepTo" class="adv-select" data-testid="step-to" :disabled="stepCount === 0">
              <option :value="null" :disabled="stepCount === 0">运行全部步骤</option>
              <option v-for="i in stepCount" :key="i" :value="i - 1">
                第 {{ i }} 步后停止{{ stepName(i - 1) }}
              </option>
            </select>
          </div>
          <div class="adv-field">
            <span class="adv-name">执行次数 / 并发度</span>
            <div class="num-row">
              <input type="number" v-model.number="nRuns" class="adv-input" data-testid="n-runs" min="1" max="64" @blur="clampCounts" />
              <span class="num-sep">次 ×</span>
              <input type="number" v-model.number="parallel" class="adv-input" data-testid="parallel" min="1" max="64" @blur="clampCounts" />
              <span class="num-sep">并发</span>
            </div>
          </div>
        </div>
        <div v-if="stepCount === 0" class="muted small">场景暂无步骤,停止于步骤不可用</div>
      </section>

      <!-- C6(P3-04):调试执行 — 单 case 基线专用 -->
      <section class="run-section">
        <label class="run-label">调试执行 <span class="muted small">(单 case · 调试台逐步交互)</span></label>
        <div class="adv-grid">
          <div class="adv-field">
            <span class="adv-name">模式</span>
            <select v-model="debugPause" class="adv-select" data-testid="debug-pause"
              :disabled="!debugEnabled">
              <option value="on_failure">失败时暂停</option>
              <option value="every_step">每步暂停</option>
              <option value="none">不暂停(仅断点)</option>
            </select>
          </div>
          <div class="adv-field">
            <span class="adv-name">断点地址</span>
            <input v-model="debugBreakpoints" class="adv-input" data-testid="debug-breakpoints"
              :disabled="!debugEnabled"
              placeholder="step-000:call_before, 逗号分隔" />
          </div>
        </div>
        <label class="rd-debug-toggle">
          <input type="checkbox" v-model="debugEnabled" data-testid="debug-enabled"
            :disabled="nRuns !== 1" />
          以调试模式发起(发起后进入调试台;要求执行次数 = 1)
        </label>
        <div v-if="debugEnabled && nRuns !== 1" class="muted small">调试要求执行次数为 1</div>
      </section>

      <!-- 另存为方案(D3:默认方案自由配置可另存) -->
      <section v-if="footer" class="run-section rd-save-as">
        <label class="run-label">另存为方案 <span class="muted small">(当前绑定与参数存为自建方案)</span></label>
        <div class="rd-save-row">
          <input class="rd-scheme-name" data-testid="scheme-name-input"
            v-model="saveAsName" placeholder="方案名" maxlength="64" />
          <button class="ghost-btn" data-testid="save-as-scheme" type="button" @click="onSaveAsScheme">另存为方案</button>
        </div>
      </section>
    </template>

    <!-- ═══ 路径①:自建方案 — 只读概要,失效禁跑 ═══ -->
    <template v-else-if="selected">
      <section class="run-section rd-summary" data-testid="scheme-summary">
        <div class="rd-sum-row">
          <span class="rd-sum-label">数据</span>
          <span class="rd-sum-value">
            <template v-if="selected.dataSetSelection.length">
              {{ sumRows(selected) }} 行 / {{ selected.dataSetSelection.length }} 数据集
              <span class="muted small">({{ selected.dataSetSelection.map(dsLabel).join('、') }})</span>
            </template>
            <template v-else>基线(无数据集)</template>
          </span>
        </div>
        <div class="rd-sum-row">
          <span class="rd-sum-label">断言注入</span>
          <span class="rd-sum-value">
            {{ selected.injectionEntryIds.length ? `${selected.injectionEntryIds.length} 条目` : '无' }}
          </span>
        </div>
        <div class="rd-sum-row">
          <span class="rd-sum-label">绑定</span>
          <span class="rd-sum-value">
            <template v-if="Object.keys(selected.serviceBindings).length">
              <span v-for="(b, svc) in selected.serviceBindings" :key="svc" class="rd-sum-bind"
                :class="{ 'is-degraded': degradedAliasOf(b.alias) }">
                {{ svc }}{{ b.alias ? ` → ${b.alias}` : '' }}
                <span v-if="degradedAliasOf(b.alias)" class="rd-sum-warn">别名已删,去工作台重选</span>
              </span>
            </template>
            <template v-else>无显式绑定</template>
          </span>
        </div>
        <div class="rd-sum-row">
          <span class="rd-sum-label">参数</span>
          <span class="rd-sum-value">
            {{ selected.options.step_to == null ? '全量步骤' : `停于第 ${selected.options.step_to + 1} 步` }} ·
            {{ selected.options.n_runs }} 次 × {{ selected.options.parallel }} 并发
          </span>
        </div>
      </section>

      <!-- 失效横幅(spec §9):引用数据集已删 / 注入条目悬空 → 禁跑 + 去工作台修复 -->
      <div v-if="schemeInvalid(selected)" class="run-error" data-testid="scheme-invalid">
        <div>
          <div class="err-title">配置已失效 — 不可运行</div>
          <div class="err-msg">{{ invalidReason(selected) }}</div>
          <button class="ghost-btn rd-fix-btn" data-testid="fix-in-workbench" type="button"
            @click="goWorkbench(selected.schemeId)">去工作台修复</button>
        </div>
      </div>
    </template>

    <!-- 凭证来源(authz M2a S8:项目区场景可选项目凭证;缺省个人)。它是这次
         执行级的选择,与方案无关 —— 两条方案路径都要能切(此前只放在默认
         方案的分支里,自建方案下切不了项目凭证)。
         §8.2 后无「执行环境」显式位 —— 环境随身份标签链解析
         (身份 > 项目默认 > 平台默认),预检缺项会以 409 指路 -->
    <section v-if="selected && projectId != null" class="run-section">
      <label class="run-label">凭证来源 <span class="muted small">(手动执行默认个人凭证,可切换项目凭证)</span></label>
      <select v-model="credentialSource" class="env-select" data-testid="credential-source">
        <option value="personal">个人凭证(我的账户池)</option>
        <option value="project">项目凭证(项目管理员维护)</option>
      </select>
    </section>

    <!-- 执行配置(第三步第二片):这次执行用哪一套 —— 跟随(方案固定了用固定
         的那一行,否则项目默认)/ 明确跟随项目默认 / 显式选项目配置或我的
         配置。与凭证来源同样是执行级的选择,两条方案路径都带 -->
    <section v-if="execPicker && selected" class="run-section">
      <label class="run-label" for="run-exec-config">执行配置 <span class="muted small">(换用、圈定与 carry 覆盖都来自选定的那一套)</span></label>
      <!-- 改选先过 useExecSwitchGuard(改造计划 S09 评审项;收敛稿 §2.3):有临时调整就
           按新的选择试算一次,会失效的先点名、确认才切并清掉;取消保持原值 —— 选择器
           的值在确认之后才变 -->
      <ExecConfigPicker
        id="run-exec-config"
        :model-value="execChoice"
        testid="run-exec-config"
        :personal="personalConfigs"
        :project="projectConfigs"
        :pinned="pinned"
        @update:model-value="requestExecChoice"
      />
      <p class="muted small rd-exec-note">
        「跟随」= 方案固定了执行配置就用它的,没有固定就跟项目默认;选一套 = 那一套的换用、圈定与 carry 覆盖都生效。
      </p>
    </section>

    <!-- 参与者(第三步第三片,Q05):场景声明的「参与者 × 服务」这一次用哪个身份
         条目 —— 生效预览的参与者行(被哪几步用到 / 身份条目 / 实际账户 / 由谁
         定)。缺口可就地补齐、已匹配的可临时调整:仅本次使用,随发起或取消
         清除、不改执行配置;并进参与者映射后与执行配置的映射走同一道门,
         预检 / 预览 / 发起带同一份。宿主传了声明才出这一节 -->
    <section v-if="showParticipants && selected" class="run-section" data-testid="run-participants">
      <div class="rd-part-head">
        <label class="run-label rd-part-title">参与者 <span class="muted small">(场景声明 × 服务:这次用哪个身份条目)</span></label>
        <span v-if="participantOverrides.length" class="rd-part-adjust" data-testid="run-participant-adjust-count">
          临时调整 {{ participantOverrides.length }} 项 · 仅这次提交
          <button type="button" class="ghost-btn rd-recheck" data-testid="run-participant-restore-all" @click="restoreAllOverrides()">全部恢复</button>
        </span>
      </div>
      <!-- 带入项(改造计划 S09;收敛稿 §2.3「进入运行窗口明确列出带入项」):从画布
           调试条件带进来的调整逐条列出 —— 带进来的是一份副本,这里的增删 / 恢复不回写
           画布那一份,关掉窗口也不改它 -->
      <p v-if="carriedOverrides.length" class="muted small rd-part-note" data-testid="run-participant-carried">
        从画布调试条件带入 {{ carriedOverrides.length }} 项:{{ carriedOverridesText(carriedOverrides) }} —— 这里的调整与恢复只用于本次提交,不改画布里的那一份。
      </p>
      <p v-if="participantsLoading" class="muted small rd-part-note" data-testid="run-participants-loading">解析参与者…</p>
      <p v-else-if="participantsError" class="rd-precheck-line rd-part-note" data-testid="run-participants-error">
        参与者解析失败:{{ participantsError }} — 不是「没有参与者」。
        <button type="button" class="ghost-btn rd-recheck" data-testid="run-participants-retry" @click="loadParticipants()">重试</button>
      </p>
      <table v-else-if="participantRows.length" class="rd-part-table" data-testid="run-participant-table">
        <thead>
          <tr><th>参与者</th><th>服务</th><th>用于</th><th>身份条目</th><th>账户</th><th>来源</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr
            v-for="p in participantRows" :key="p.label"
            class="rd-part-row" :class="{ gap: !p.identity, over: p.source === 'request_override' }"
            :data-testid="`run-participant-${p.label}`"
          >
            <td>{{ p.display }}<span class="muted"> · {{ p.key }}</span></td>
            <td>{{ p.service }}</td>
            <td>{{ participantUsedBy(p) || '—' }}</td>
            <td>
              <span v-if="p.identity" class="mono">{{ p.identity }}</span>
              <span v-else class="gap-mark">未匹配</span>
            </td>
            <td>
              <template v-if="p.account">
                {{ p.account.username }}
                <AccountLoginCheck :account-id="p.account.id"
                  :allowed="credentialSource === 'personal' || probeIds.has(p.account.id)" :pool="credentialSource" :project-id="projectId"
                  :saved="loginChecks.get(`${credentialSource}:${p.account.id}`)"
                  @update:status="loginChecks.set(`${credentialSource}:${p.account.id}`, $event)" />
              </template>
              <span v-else class="muted">{{ p.identity ? '取不到账户' : '—' }}</span>
            </td>
            <td>
              <span v-if="p.source === 'request_override'" class="rd-part-src is-override" data-testid="run-participant-source">本次临时<span v-if="p.originalIdentity"> · 原 {{ p.originalIdentity }}</span><span v-else-if="'originalIdentity' in p"> · 原为缺口</span></span>
              <span v-else-if="p.source === 'exec_config'" class="rd-part-src" data-testid="run-participant-source">执行配置</span>
              <span v-else class="muted">—</span>
            </td>
            <td class="rd-part-ops">
              <button
                v-if="!p.identity" type="button" class="ghost-btn rd-recheck"
                :data-testid="`run-participant-fill-${p.label}`" @click="openAdjust(p)"
              >补齐</button>
              <template v-else>
                <button
                  type="button" class="ghost-btn rd-recheck"
                  :data-testid="`run-participant-adjust-${p.label}`" @click="openAdjust(p)"
                >{{ p.source === 'request_override' ? '换一个' : '临时调整' }}</button>
                <button
                  v-if="p.source === 'request_override'" type="button" class="ghost-btn rd-recheck"
                  :data-testid="`run-participant-restore-${p.label}`" @click="restoreOverride(p)"
                >恢复</button>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted small rd-part-note" data-testid="run-participants-none">没有步骤引用场景声明的参与者。</p>

      <ParticipantAdjustDrawer
        new-tab
        :open="adjustTarget !== null"
        :scenario-id="previewScenarioId"
        :scenario-name="scenario?.meta?.name"
        :participant="adjustTarget"
        :credential-source="credentialSource"
        :project-id="projectId"
        :current="adjustCurrent"
        :env-names="previewEnvNames"
        :can-save-as="saveAsBase !== null"
        :exec-choice="{ execConfigId: execReq.execConfigId, execConfigMode: execReq.execConfigMode }"
        :scheme-id="selected?.schemeId"
        @update:open="(o) => { if (!o) adjustTarget = null }"
        @apply="onParticipantApply"
        @save-as="onParticipantSaveAs"
        @restore="onParticipantRestore"
      />

      <!-- 另存为个人执行配置(2026-12-25 小件):当前这套条件固化成个人配置;
           存好了重取个人清单,顶部选择器里当场选得到 -->
      <ExecConfigSaveAsDialog ref="saveAsDlg" @saved="onSavedAs" />
    </section>

    <!-- 错误显示 -->
    <div v-if="lastRunError" class="run-error">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
      </svg>
      <div>
        <div class="err-title">运行失败</div>
        <div class="err-msg">{{ lastRunError }}</div>
        <!-- 行级冲突属于发起被拒那一刻的方案:之后换了方案 chip,链接仍指向
             那个方案的数据行(此前跟着当前所选走,换过方案就指到别的方案) -->
        <template v-if="conflictSchemeId && previewScenarioId">
          <a v-for="(row, i) in conflicts" :key="i" class="rd-link block"
             :href="conflictUrl(previewScenarioId, conflictSchemeId, row)" target="_blank" rel="noopener">
            定位到 {{ row.datasetId }} 行 {{ row.rowIndex }} · @slot.{{ row.slot }} ↗
          </a>
        </template>
        <!-- 第三步第三片(Q05 冲突规则):临时调整与数据行的账号列指到不同的
             身份 —— 后端的话里有两处来源与行位;页内给「恢复」,去掉这次调整
             (或去数据集里改那一行的账号列) -->
        <button
          v-if="lastRunErrorCode === 'participant_override_conflict' && participantOverrides.length"
          type="button" class="ghost-btn rd-fix-btn" data-testid="run-conflict-restore"
          @click="restoreAllOverrides()"
        >恢复全部临时调整</button>
      </div>
    </div>

    <!-- 成功显示 -->
    <div v-if="lastRunId && !lastRunError" class="run-success">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
      </svg>
      <div>
        <div class="success-title">运行已发起</div>
        <div class="success-msg">runId: <code>{{ lastRunId }}</code></div>
      </div>
    </div>

    <!-- 预检结论条(precheck 开):与执行器卡片同一套文字。通过 = 发起会被
         放行;未过 = 逐行原因 + 去处;没完成 = 没有结论(预检服务没应答、
         部署地址查表失败),重新检查即可。要修的多在别的页面,修完回来结论
         不会自己变 —— 「重新检查」按当前入参重算 -->
    <section v-if="precheck && selected" class="run-section rd-precheck" data-testid="run-precheck">
      <div class="rd-precheck-head">
        <span class="rd-precheck-title" :class="`is-${precheckState}`" data-testid="run-precheck-state">
          <template v-if="precheckState === 'checking'">检查中…</template>
          <template v-else-if="precheckState === 'pass'">检查通过 · 结构完整，预检未实际验证登录</template>
          <template v-else-if="precheckState === 'blocked'">检查未过 — 发起会被拦</template>
          <template v-else>检查没完成 — 没有结论,不会发起</template>
        </span>
        <span v-if="precheckResult" class="muted small rd-precheck-config" data-testid="run-precheck-config">
          执行配置:{{ effectiveLabel }}
        </span>
        <!-- 动线评审高#1:实际环境上屏(precheck.envContext 回包已有、修前
             只在混拼报错时可见)—— 发起前「按谁执行」的环境一腿可见 -->
        <span v-if="precheckResult?.envContext" class="muted small rd-precheck-env"
          data-testid="run-precheck-env"
          title="本次预检实际解析到的执行环境(§8.5 标签快照)">
          实际环境:#{{ precheckResult.envContext.environmentId }}({{ precheckResult.envContext.environmentSource }})
        </span>
        <button
          v-if="precheckState !== 'checking'" type="button" class="ghost-btn rd-recheck"
          data-testid="run-precheck-retry" @click="runPrecheck(true); loadParticipants()"
        >重新检查</button>
        <button
          v-if="schemesStale" type="button" class="ghost-btn rd-recheck"
          data-testid="run-precheck-refresh-schemes" @click="emit('refreshSchemes')"
        >刷新方案</button>
      </div>
      <p v-if="inputChanged" class="rd-precheck-line" data-testid="run-input-changed">
        预检之后输入有变化(场景 / 方案 / 配置选择 / 凭证池 / 临时调整)—— 没有发起,已按最新内容重新检查;通过后再确认一次。
      </p>
      <p
        v-if="precheckState === 'incomplete' && precheckResult?.checkError"
        class="rd-precheck-line"
        data-testid="run-check-error"
      >{{ precheckResult.checkError.message ?? '预检没有完成' }} — 不是配置问题,稍后重新检查。</p>
      <ul v-if="precheckState === 'blocked' && lineItem" class="rd-precheck-lines">
        <template v-if="precheckResult?.contextError">
          <li class="rd-precheck-line" data-testid="run-context-error">
            {{ contextErrorText(lineItem) }}
            <a v-if="contextErrorFixHref(lineItem)" class="rd-link" @click="go(contextErrorFixHref(lineItem)!)">{{ contextErrorFixLabel(lineItem) }}</a>
            <a
              v-if="contextErrorRestoresOverrides(lineItem) && participantOverrides.length"
              class="rd-link" data-testid="run-overrides-restore"
              @click="restoreAllOverrides()"
            >恢复全部临时调整 ↗</a>
          </li>
        </template>
        <template v-else-if="precheckResult?.execConfigError">
          <li class="rd-precheck-line" data-testid="run-exec-config-error">{{ execConfigErrorText(lineItem) }}</li>
        </template>
        <template v-else>
          <li
            v-for="line in blockingLines" :key="line.key" class="rd-precheck-line"
            :data-testid="line.testid"
          >{{ line.text }}<a v-if="line.action === 'fill-participants'" class="rd-link" data-testid="run-gap-fill" @click="openFirstGap()">就地补齐 ↗</a><a v-if="line.href" class="rd-link" @click="go(line.href)">{{ line.link ?? '去处理 ↗' }}</a></li>
          <li v-if="blockingLines.length === 0" class="rd-precheck-line">
            这个方案跑不了,换一个方案就能跑。
            <a class="rd-link" @click="goWorkbench()">去方案工作台修复 ↗</a>
          </li>
          <li v-if="precheckResult?.schemeFound === false" class="rd-precheck-line">
            点「刷新方案」重取方案表,再选一个方案。
          </li>
        </template>
      </ul>
      <p
        v-if="precheckResult?.builtinAuthShadowed?.length" class="rd-precheck-line is-warn"
        data-testid="run-precheck-shadowed"
      >此场景依赖属主的内置凭证({{ precheckResult.builtinAuthShadowed.join('、') }}),你的凭证里没有同名别名 — 执行会在认证阶段失败;<a class="rd-link" href="/profile/credentials" target="_blank" rel="noopener" @click="markRepairOut()">去「我的凭证」补齐 ↗</a></p>
      <p
        v-for="(w, wi) in precheckResult?.envWarnings ?? []" :key="wi"
        class="rd-precheck-line is-warn"
      >{{ w }}</p>
    </section>

    <!-- footer(摘要 + 确认/取消):仅弹层壳渲染;右栏内嵌时面板的任何改动
         经 change 事件即时交给宿主(执行器存回它自己的队列条),由宿主发起 -->
    <footer v-if="footer" class="run-footer">
      <div class="run-summary">
        <span v-if="selected?.isDefault" class="summary-chip">基线 ×{{ nRuns || 1 }}</span>
        <template v-else-if="selected">
          <span v-if="selected.dataSetSelection.length" class="summary-chip">
            {{ selected.dataSetSelection.length }} 数据集
          </span>
          <span v-if="selected.injectionEntryIds.length" class="summary-chip">
            {{ selected.injectionEntryIds.length }} 注入条目
          </span>
        </template>
        <span
          class="summary-chip total"
          :class="{ over: totalRuns > MAX_TOTAL_RUNS }"
          :title="totalRuns > MAX_TOTAL_RUNS ? `超过平台上限 ${MAX_TOTAL_RUNS},无法发起` : undefined"
        >
          {{ totalRuns }} 次运行
        </span>
        <span v-if="parallel > 1" class="summary-chip">
          并发 {{ parallel }}
        </span>
      </div>
      <div class="run-actions">
        <button class="ghost-btn" @click="$emit('cancel')">取消</button>
        <button
          class="primary-btn"
          data-testid="run-confirm"
          :disabled="running || (selected !== null && !selected.isDefault && schemeInvalid(selected)) || runGated"
          @click="onConfirm"
        >
          <svg v-if="!running" width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>
          <svg v-else class="spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg>
          {{ running ? '运行中…' : '发起运行' }}
        </button>
      </div>
    </footer>

    <!-- S7.3 生效预览(弹层/右栏共见;固定场景 = 当前场景)。
         默认方案也带 schemeId(2026-12-16 第四份评审 P1-02):后端允许默认
         方案绑账户组合,预检与派发按 schemeId 读方案、取组合,预览此前收
         不到默认方案的 schemeId,同一个方案三个入口给出不同的身份。绑定
         随载荷那一份送出(清空的行不送),后端只认请求 —— 不会把方案原值
         合并回来。
         方案版本随请求带出(2026-12-16 第五份评审):方案表里的那个方案是
         第几版就带几,后端与库里的当前版本比,不一致 409 —— 此前面板手里的
         方案表可以是入队时的旧版本,预览却按新版本解析 -->
    <EffectivePreviewDialog
      :open="previewOpen"
      :scenario-id="previewScenarioId || undefined"
      :scheme-id="selected?.schemeId"
      :service-bindings="previewBindings"
      :env-names="previewEnvNames"
      :credential-source="projectId != null ? credentialSource : undefined"
      :exec-config-id="execReq.execConfigId ?? undefined"
      :exec-config-mode="execReq.execConfigMode ?? undefined"
      :exec-config-contract="execReq.execConfigContract ?? undefined"
      :expected-revision="selected?.revision"
      :expected-scheme-uid="selected?.schemeUid"
      :participant-overrides="participantOverrides"
      @close="previewOpen = false"
      @scheme-conflict="emit('previewConflict')"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { toast } from '@/utils/toast'
import EffectivePreviewDialog from '@/components/runs/EffectivePreviewDialog.vue'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import { listProjectCredentials } from '@/api/project_credentials'
import AccountLoginCheck from '@/components/runs/AccountLoginCheck.vue'
import ParticipantAdjustDrawer from '@/components/runs/ParticipantAdjustDrawer.vue'
import ExecConfigSaveAsDialog from '@/components/runs/ExecConfigSaveAsDialog.vue'
import {
  carriedOverridesText, saveAsBaseOf, saveAsPlanOf, withoutOverride as withoutOverrideCell,
} from '@/utils/participant-adjust'
import {
  previewEffectiveConfig,
  type ParticipantOverride, type PreviewParticipant, type PreviewRequest,
} from '@/api/runs'
import { listAllAliases, type ServiceAliasRow } from '@/api/service-aliases'
import { listExecConfigs, listProjectExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import type {
  DataSetSelection, PrecheckItem, PrecheckResult, ServiceBinding, SchemeV2,
} from '@/api/scenario-composer'
import { EMPTY_RUN_OPTIONS, precheckRun } from '@/api/scenario-composer'
import {
  EXEC_CHOICE_FOLLOW, buildPrecheckItem, effectiveConfigLabel, execChoiceName, execChoiceToRequest,
  schemeKeepsOwnConfig, selectedVersion, withExecChoice,
  isRunnableResult, schemeSig, type ExecChoice, type ExecConfigSource,
} from '@/utils/run-precheck'
import { evidenceFields } from '@/utils/exec-contract'
import { useExecEntries } from '@/composables/useExecEntries'
import { participantUsedBy } from '@/utils/participants'
import {
  buildBlockingLines, contextErrorFixHref, contextErrorFixLabel, contextErrorText,
  contextErrorRestoresOverrides, execConfigErrorText, type PrecheckLineItem,
  type RunnerLineCtx,
} from '@/views/runner/precheckLines'
import type { RunConfirmOpts } from '@/composables/useRunAssembly'
import { useExecSwitchGuard } from '@/composables/useExecSwitchGuard'
import { conflictUrl } from '@/utils/run-conflicts'
import { markRepairOut } from '@/utils/repair-out'
import { scenarioSchemesUrl } from '@/utils/links'
import type { Scenario, DataSetSummary } from '@/types/scenario-composer'
import type { AssertionEntry, LegacyAssertionEntry } from '@/types/assertion-registry'
import type { ScenarioParticipant } from '@/types/plate'
import {
  MAX_TOTAL_RUNS, aliasCandidates, assembleExplicitBindings, datasetLabel,
  degradedAlias, isSchemeInvalid, liveEntryIdSet, schemeInvalidReason,
  schemeRowsTotal, type ServiceRow,
} from '@/utils/run-bindings'

const props = withDefaults(defineProps<{
  /** 弹层壳 = true(footer 摘要 + 确认/取消);执行器右栏内嵌 = false */
  footer?: boolean
  scenario?: Scenario | null
  /** 数据集清单:自建方案失效判定/概要行数与数据集名展示用 */
  dataSets?: DataSetSummary[]
  running?: boolean
  lastRunId?: string | null
  conflicts?: import('@/utils/run-conflicts').ConflictRow[]
  lastRunError?: string | null
  /** 运行方案(default 置顶由宿主保证) */
  schemes: SchemeV2[]
  /** 方案的初值:弹层壳 = 深链预选(工作台「▶ 运行此方案」);右栏内嵌 =
   *  队列条当前的方案,宿主换方案(卡片上的下拉)时 chip 跟随。
   *  null / 不在列表 = 默认方案 */
  initialSchemeId?: string | null
  stagedScheme?: Pick<import('@/utils/run-once').RunOnce, 'schemeId' | 'schemeUid' | 'revision'> | null
  /** 绑定行 = 声明 ∪ 引用并集(D3);declaredUrl null = 未声明引用行 */
  serviceRows: ServiceRow[]
  /** 平台编排展示名(orchestration.steps[i].name,与 steps 同序) */
  stepOrchestrationNames?: string[]
  /** 断言注册表条目:自建方案注入条目失效判定面 */
  assertionEntries?: Array<AssertionEntry | LegacyAssertionEntry>
  /** 死条目(门控后)id — useInjectableSurface.deadIds,宿主传入 */
  deadEntryIds?: string[]
  /** authz M2a S8:场景所属普通项目(项目区运行入口传入;非空 = 显示
   *  凭证来源切换,可选项目凭证) */
  projectId?: number | null
  /** 宿主整批选定的执行配置(执行配置分层②,执行器启动条下拉)—— 只
   *  透传给生效预览:预览与预检、发起按同一套配置算;null = 不带 */
  execConfigId?: number | null
  /** 右栏内嵌:这条队列项已存的配置(宿主每次换选中条重新挂载本面板并
   *  传入)—— 凭证来源 / 绑定 / 参数 / 调试按键从它取初值,没有的键留在
   *  方案原值;null = 方案原值 */
  refreshEpoch?: number
  initialOpts?: RunConfirmOpts | null
  /** 第三步第二片:面板里带执行配置选择器(弹层壳开;右栏内嵌不开 —— 整批
   *  共用的配置由执行器启动条持有,经 execConfigId prop 只透传给预览) */
  execPicker?: boolean
  /** 第三步第二片:确认前先预检,结论条三态,运行键只在「通过」时可用
   *  (弹层壳开;右栏内嵌不开 —— 执行器的队列自己做预检) */
  precheck?: boolean
  /** 深链预选凭证来源(第三步第二片:方案卡快捷运行选了项目凭证、转弹窗后
   *  仍用它,不静默换回个人凭证);null = 缺省个人凭证。只在挂载时取一次 */
  initialCredentialSource?: 'personal' | 'project' | null
  /** 最近一次发起被拒的错误码(宿主给;弹层壳才有发起)。是「方案对不上」的
   *  三码(版本冲突 / 方案已不在 / 待修复)时旧的预检结论作废,按当前入参重算
   *  —— 结论条显示真实原因与去处(「刷新方案」键随之出现),运行键随之禁用 */
  lastRunErrorCode?: string | null
  /** 第三步第三片:场景声明的参与者(config.participants)。传了才出「参与者」
   *  一节(明细表 + 就地补齐 / 临时调整);执行器右栏不传 */
  participantDecls?: ScenarioParticipant[]
  /** 第三步第三片 · 画布:编排页顶部的调试条件当「仅这次提交」的初值(执行
   *  配置的选择 / 调试期的临时调整;复制一份,恢复、换一个都不回写画布)。
   *  null = 不继承。只在挂载时取一次 */
  initialExecChoice?: ExecChoice | null
  initialParticipantOverrides?: ParticipantOverride[] | null
}>(), {
  projectId: null,
  initialExecChoice: null,
  initialParticipantOverrides: null,
  execConfigId: null,
  initialOpts: null,
  execPicker: false,
  precheck: false,
  initialCredentialSource: null,
  lastRunErrorCode: null,
  participantDecls: () => [] as ScenarioParticipant[],
  footer: true,
  scenario: null,
  dataSets: () => [] as DataSetSummary[],
  running: false,
  lastRunId: null,
  lastRunError: null,
  initialSchemeId: null,
  stepOrchestrationNames: () => [] as string[],
  assertionEntries: () => [] as AssertionEntry[],
  deadEntryIds: () => [] as string[],
})

/** 场景所属项目的新入口开放状态(改造计划 S15):宿主 provide(composables/
 *  useExecEntries,值来自 stores/project 的 entriesOf)—— 本项目 v2 开着,预检 /
 *  生效预览 / 发起才带契约标记与证据;没 provide(用例直接挂)= null → 兜底 */
const entries = useExecEntries()

/** authz M2a S6:别名注册表(候选/降级判定面)。本组件自取 — 绑定语义
 *  收敛为「服务键 → 别名」后,选项 = 与服务键同基的别名(地址由部署表
 *  给出,不再需要宿主供 credential 选项);不可达 → 候选空、降级不误报。 */
const aliasRows = ref<ServiceAliasRow[]>([])
const aliasNames = computed(() => aliasRows.value.map((a) => a.aliasName))
/** 环境名映射源(§8.2 后无运行时环境选择,仅供预览 envNames 透传);
 *  列表不可达 → 预览环境名降级为「环境 #id」 */
const envRows = ref<Array<{ id: number; name: string }>>([])
/** authz M2a S8:凭证来源(项目区场景;缺省个人凭证,可切项目凭证)。深链
 *  带了 runCred=project(方案卡快捷运行转弹窗)起初就是项目凭证 */
const credentialSource = ref<'personal' | 'project'>(
  props.initialCredentialSource === 'project' ? 'project' : 'personal')
/** 参与者的临时调整(第三步第三片,Q05「仅本次使用」):[{key, service,
 *  identity}],按「键 × 服务」一条;只存在本面板里,随发起或取消清除。声明
 *  排在预检与右栏内嵌的 watch 之前 —— 它们 immediate 的那次同步求值要读它 */
const participantOverrides = ref<ParticipantOverride[]>(
  [...(props.initialParticipantOverrides ?? props.initialOpts?.participantOverrides ?? [])])

// ── 执行配置(第三步第二片):清单、方案固定、选择器 ──────────────────
// 清单只在需要名字时取(选择器 / 结论条):个人面 + 场景所属项目的项目配置。
// 任一份读不到 → 那一组为空,不阻塞运行(显式选定靠 id,名字只是展示)。
const personalConfigs = ref<ExecConfigRow[]>([])
const projectConfigs = ref<ExecConfigRow[]>([])
const allConfigs = computed<ExecConfigRow[]>(() =>
  [...projectConfigs.value, ...personalConfigs.value])
async function loadExecConfigs(): Promise<void> {
  personalConfigs.value = []
  projectConfigs.value = []
  try { personalConfigs.value = await listExecConfigs() } catch { /* 个人面不可达 → 该组为空 */ }
  if (props.projectId != null) {
    try { projectConfigs.value = await listProjectExecConfigs(props.projectId) } catch { /* 非成员 / 不可达 → 该组为空 */ }
  }
}
watch(() => props.projectId, () => {
  if (props.execPicker || props.precheck) void loadExecConfigs()
})
/** 选择器的值:'' = 跟随(方案固定了用固定的,否则项目默认)。是执行级的
 *  选择,换方案 chip 不重置(与凭证来源同语义) */
const execChoice = ref<ExecChoice>(props.initialExecChoice ?? EXEC_CHOICE_FOLLOW)
/** 所选方案固定的执行配置(Q04);名字在两份清单里找,找不到按 id 点名 */
const pinned = computed<{ id: number; name: string } | null>(() => {
  const id = selected.value?.execConfigId
  if (id == null) return null
  return { id, name: allConfigs.value.find((c) => c.id === id)?.name ?? `配置 #${id}` }
})
/** 进请求的两个键:开了选择器 = 选择器的值;没开(右栏内嵌)= 宿主经 prop
 *  给的整批共用配置(只给预览) */
const execReq = computed<Pick<RunConfirmOpts, 'execConfigId' | 'execConfigMode' | 'execConfigContract'>>(
  () => props.execPicker
    // 本项目 v2 开着时 execChoiceToRequest 一并给出契约标记:预检入参、生效预览、发起同一份
    ? execChoiceToRequest(execChoice.value, entries.value)
    : (props.execConfigId != null ? { execConfigId: props.execConfigId } : {}))
/** 切换执行配置前先看哪些临时调整会失效(改造计划 S09 评审项;收敛稿 §2.3):有调整
 *  就按新的选择试算一次(发起的那一份载荷只换配置的两个键),圈外的先点名、确认才切
 *  并清掉;取消保持原值。切了之后预检 / 预览按新的入参重发(复检) */
const execGuard = useExecSwitchGuard({
  overrides: () => participantOverrides.value,
  probe: (next) => {
    if (!props.scenario || !selected.value) return null
    const p = currentPayload()
    if (!p) return null
    return withExecChoice(buildPrecheckItem({
      scenarioId: props.scenario.meta.scenarioId, schemeId: selected.value.schemeId,
      opts: p.opts, scheme: selected.value, entries: entries.value,
    }), next, entries.value)
  },
  nameOf: (next) => execChoiceName(next, allConfigs.value),
  apply: (next, drop) => {
    execChoice.value = next
    for (const o of drop) {
      participantOverrides.value = withoutOverrideCell(participantOverrides.value, o.key, o.service)
    }
  },
})
function requestExecChoice(next: ExecChoice): void { void execGuard.request(next) }
onMounted(() => {
  import('@/api/environments').then(({ listEnvironments }) =>
    listEnvironments()).then((rows) => {
    envRows.value = rows.map((e) => ({ id: e.id, name: e.name }))
  }).catch(() => { /* 环境不可达 → 预览环境名降级 */ })
  // 同步抛兜底(http 层在无适配器/被 mock 环境可能同步炸,.catch 挂不上):
  // 注册表不可达只是候选为空,不阻塞运行。
  try {
    listAllAliases()
      .then((rows) => { aliasRows.value = rows })
      .catch(() => { /* 别名表不可达 → 候选空,不阻塞运行 */ })
  } catch { /* 同上:同步抛同样静默 */ }
  if (props.execPicker || props.precheck) void loadExecConfigs()
})

const emit = defineEmits<{
  /** footer 的取消键(仅弹层壳消费;内嵌态无 footer 不发) */
  cancel: []
  confirm: [
    dataSetSelection: DataSetSelection[],
    opts: {
      /** 溯源:本次执行按哪个方案发起(两态都带) */
      schemeId: string
      schemeName: string
      /** 0-based 含端点(引擎 halt_at);null = 运行全部步骤;缺省同义 */
      stepTo?: number | null
      /** 每行数据的重复执行次数(执行器内展开,台账计 attempts 列) */
      nRuns?: number
      /** fan-out 并发度(1–200) */
      parallel?: number
      /** service → {alias}(M2a S6);别名条目为空的行不落,全空时是空对象 */
      serviceBindings?: Record<string, ServiceBinding>
      /** 断言注入条目 id:与数据集行**交叉**成 case;空选不随 confirm 下送 */
      injectionEntryIds?: string[]
      /** authz M2a S8:'project' = 用场景所属项目的项目凭证 */
      credentialSource?: 'personal' | 'project'
      /** Q04:显式选定的执行配置 / 明确「跟随项目默认」(互斥;都不给 = 方案
       *  固定 > 项目默认) */
      execConfigId?: number
      execConfigMode?: 'project_default'
      /** 方案版本对(开了预检才带;与预检入参是同一个值) */
      expectedRevision?: number
      expectedSchemeUid?: string
      expectedResourceVersion?: string
      /** 新版交互契约(改造计划 S05 / S08):标记随选择器的值来,证据两样取自预检
       *  回包(utils/exec-contract 的 evidenceFields)—— 与 expectedResourceVersion
       *  同一条链;开关关着时三样都不出现 */
      execConfigContract?: 'v2'
      expectedScenarioRevision?: number
      inputCredential?: string
      /** 请求级的临时调整(第三步第三片):与预检、生效预览同一份 */
      participantOverrides?: ParticipantOverride[]
    },
  ]
  /** 右栏内嵌(footer=false):任何输入变化即发出,载荷与 confirm 同构但
   *  不经过 confirm 的闸(总量闸在后端 dispatch 侧另有权威实现)。宿主
   *  据此把右栏的配置存回它的队列条 —— 预检、发起、生效预览同一份 */
  change: [
    dataSetSelection: DataSetSelection[],
    opts: RunConfirmOpts,
  ]
  /** 另存为方案(仅默认方案态):当前绑定与参数存为自建方案 */
  saveAsScheme: [body: Omit<SchemeV2, 'schemeId' | 'isDefault'>]
  /** 生效预览被判方案版本不一致(2026-12-16 第五份评审):面板手里的
   *  方案与库里的当前版本不同。预览弹层自己显示后端的话;宿主可据此重取
   *  方案并给出「刷新」入口(执行器) */
  previewConflict: []
  /** 预检判面板手里的方案表旧了(第三步第二片):方案版本与库里的不一致
   *  (scheme_revision_conflict)/ 方案已被删。宿主重取方案表回填 schemes,
   *  面板按新表重选并重算预检(方案指纹进了去重键,回填即重发) */
  refreshSchemes: []
}>()

// ── 方案选择(spec §7 两路径)──────────────────────────────────
const selectedId = ref<string | null>(null)
const selected = computed<SchemeV2 | null>(() =>
  props.schemes.find((s) => s.schemeId === selectedId.value)
  ?? props.schemes.find((s) => s.isDefault)
  ?? props.schemes[0] ?? null)

function selectScheme(id: string) { selectedId.value = id }
watch(selectedId, (id, old) => {
  if (old && id !== old && (!props.footer || props.stagedScheme)) {
    participantOverrides.value = []
    if (props.stagedScheme) execChoice.value = EXEC_CHOICE_FOLLOW
  }
}, { flush: 'sync' })

// 旧兼容方案(带固定配置 / 组合 / 绑定)默认保持自己的条件(改造计划 S08;收敛稿 §3 第 3
// 条):宿主给的初值(编排页调试条的值 = 项目工作选择 / 临时改选)不套到它上面 —— 还
// 没被用户动过的那一套收回到「跟随」(方案固定了就用它自己的);用户在弹窗里改选仍是
// 明确的动作,不动。展示差异与确认在 S11
watch(selected, (s) => {
  if (schemeKeepsOwnConfig(s) && execChoice.value !== EXEC_CHOICE_FOLLOW
      && execChoice.value === props.initialExecChoice) {
    execChoice.value = EXEC_CHOICE_FOLLOW
  }
}, { immediate: true, flush: 'sync' })

// 深链预选(工作台「▶ 运行此方案」):initialSchemeId 在列表中 → 预选;
// 选中项被删(宿主整表回填收缩)→ 回默认方案。
watch(() => props.schemes, (list) => {
  const staged = props.stagedScheme
  if (list.length && staged && !list.some(s => s.schemeId === staged.schemeId
    && s.schemeUid === staged.schemeUid && s.revision === staged.revision)) {
    participantOverrides.value = []
    execChoice.value = EXEC_CHOICE_FOLLOW
    toast.warning('工作台方案已变化，已清除临时选择，请重新确认')
  }
  if (selectedId.value && list.some((s) => s.schemeId === selectedId.value)) return
  const initial = list.find((s) => s.schemeId === props.initialSchemeId)
  selectedId.value = initial?.schemeId ?? list.find((s) => s.isDefault)?.schemeId ?? null
}, { immediate: true })

// ── 用户与服务绑定(spec D3:声明 ∪ 引用并集固定行;M2a S6 后每行一个
//    别名选择)──────────────────────────────────────────────────
// 绑定态:service → {alias?}。默认方案态的初始预填来自默认方案存量;
// 自建方案态绑定只读(概要行展示)。
const bindings = ref<Record<string, ServiceBinding>>({})

// serviceRows 变化(异步补齐/场景变更)→ 补行、清孤儿;行内 v-model 直写
// bindings[svc].alias,必须保证每个 svc 有落点对象。
// 依赖含 selected:深链自建方案挂载时本 watch guard return 过一次,切回
// 默认方案必须重算填充 — 否则 bindings 恒空,绑定行 v-model 对 undefined
// 求值直接渲染崩溃。切换即重置(与参数 watch(selected) 同语义)。
// 默认方案对象、服务行、选中方案都没换 —— 只是列表里别的方案增删改 ——
// 右栏的临时换绑不动(2026-12-16 第五份评审 P1-01:执行器静默更新可选列表
// 时所选方案沿用原对象;此前列表一变就按方案原值重置,用户调好的换绑没了)。
// 默认方案「换没换」按内容判、不按引用(第三步第二片收尾):重取方案表(另存
// 为方案之后、预检判版本冲突后的「刷新方案」)整表换新引用,默认方案的绑定
// 没变时,用户叠在它上面的临时换绑要留着;绑定真变了才按新原值重置。
watch([() => props.schemes, () => props.serviceRows, selected],
  ([schemes, rows, sel], [prevSchemes, prevRows, prevSel]) => {
  if (!selected.value?.isDefault) return
  const d = schemes.find((s) => s.isDefault)
  // 「选中的还是同一个默认方案」也按编号判:整表换新引用后 sel 与 prevSel 必然
  // 不是同一个对象,按引用比就等于每次回填都重置
  const sameSelection = !!prevSel?.isDefault && prevSel.schemeId === sel?.schemeId
  if (d !== undefined && sameDefaultBindings(d, prevSchemes?.find((s) => s.isDefault))
      && rows === prevRows && sameSelection) return
  const next: Record<string, ServiceBinding> = {}
  for (const r of rows) {
    const b = d?.serviceBindings?.[r.service]
    next[r.service] = { ...(b?.alias ? { alias: b.alias } : {}) }
  }
  bindings.value = next
}, { immediate: true })

/** 两份方案表里的默认方案,对「默认方案态的绑定」而言是不是同一个:同一个方案
 *  (编号相同)且它的绑定内容相同。修订、次数这些与绑定无关的变化不算 */
function sameDefaultBindings(a: SchemeV2, b: SchemeV2 | undefined): boolean {
  if (!b) return false
  if (a === b) return true
  return a.schemeId === b.schemeId
    && JSON.stringify(a.serviceBindings ?? {}) === JSON.stringify(b.serviceBindings ?? {})
}

/** 绑定候选(M2a S6):与服务键同基的别名(见 utils/run-bindings.aliasCandidates) */
function candidatesOf(svc: string): ServiceAliasRow[] {
  return aliasCandidates(svc, aliasRows.value)
}

/** 默认方案态绑定行降级(读编辑中的 bindings):选中别名已从注册表删除 */
function degraded(svc: string): boolean {
  return degradedAlias(bindings.value[svc]?.alias, aliasNames.value)
}
/** 概要态降级(读方案存量绑定) */
function degradedAliasOf(alias: string | undefined): boolean {
  return degradedAlias(alias, aliasNames.value)
}

// ── 自建方案失效判定(活集 = registry 全集 − 宿主门控死集)─────────
const liveEntries = computed(() =>
  liveEntryIdSet(props.assertionEntries, props.deadEntryIds))

/** 模板/confirm 共用的本组件判定入口(死集由宿主 surface 派生,这里只组装) */
function schemeInvalid(s: SchemeV2): boolean {
  return isSchemeInvalid(s, props.dataSets, liveEntries.value)
}

function invalidReason(s: SchemeV2): string {
  return schemeInvalidReason(s, props.dataSets)
}

const sumRows = (s: SchemeV2) => schemeRowsTotal(s, props.dataSets)
const dsLabel = (x: { datasetId: string }) => datasetLabel(x, props.dataSets)

// ── 基础设置(stepTo 0-based 含端点,nRuns × parallel)────────────
const stepTo = ref<number | null>(null)
const nRuns = ref(1)
const parallel = ref(1)
// C6(P3-04):调试执行装载(仅默认方案基线单 case;nRuns 必须为 1)
const debugEnabled = ref(false)
const debugPause = ref<'on_failure' | 'every_step' | 'none'>('on_failure')
const debugBreakpoints = ref('')
const saveAsName = ref('')

const stepCount = computed(() => props.scenario?.stepCount ?? 0)

/** 下拉里附上步骤名,便于定位。展示名在 orchestration(plate Step 无
 * name/id 字段);长度不齐或缺名时降级 Step N,不再恒空。 */
function stepName(i: number): string {
  const n = props.stepOrchestrationNames?.[i]
  return n ? ` · ${n}` : ` · Step ${i + 1}`
}

// 选中切换 → 参数/另存名重置:默认方案态 ← default 方案存量值;
// 自建方案态 ← 方案值(只读展示,confirm 取方案值不取 ref 篡改值)。
watch(selected, (s) => {
  stepTo.value = s?.options.step_to ?? null
  nRuns.value = s?.options.n_runs ?? 1
  parallel.value = s?.options.parallel ?? 1
  saveAsName.value = ''
}, { immediate: true })

// ── 右栏内嵌:从宿主回填这条队列项已存的配置 ─────────────────────
// 上面两个 immediate 的 watch 先铺方案原值,这里再覆盖右栏改过的项。
// credentialSource 不跟方案走(执行级的选择),不在那两个 watch 里。
// 按键回填(2026-12-16 第三轮评审 P1-01):存了哪个键就用哪个键的值,
// 值是「空 / 1 / 全部步骤」照样用 —— 默认方案自带配置时,清空后的状态
// 也是配置;没有的键才是「宿主没存这一项」,留在方案原值。此前按「非空
// 才回填」,清空后的值被方案原值顶回:右栏显示方案原值,发起用的却是
// 清空后的值;再改任何一项,顶回来的值就随 change 写回宿主。
{
  const init = props.initialOpts
  if (init) {
    if (init.credentialSource === 'project') credentialSource.value = 'project'
    if ('stepTo' in init) stepTo.value = init.stepTo ?? null
    if ('nRuns' in init) nRuns.value = init.nRuns ?? 1
    if ('parallel' in init) parallel.value = init.parallel ?? 1
    if (init.debug) {
      debugEnabled.value = true
      debugPause.value = init.debug.pause ?? 'on_failure'
      debugBreakpoints.value = (init.debug.breakpoints ?? []).join(', ')
    }
    if ('serviceBindings' in init) {
      // 整份替换:存下的绑定里没有的服务键 = 用服务键本身
      const saved = init.serviceBindings ?? {}
      for (const svc of Object.keys(bindings.value)) {
        const alias = saved[svc]?.alias
        bindings.value[svc] = alias ? { alias } : {}
      }
    }
  }
}

// 宿主驱动的方案切换(执行器队列卡片上的方案下拉):宿主把队列条的方案
// 传回来,chip 跟着走。面板里点 chip 是反方向(chip → change → 宿主存回),
// 传回来的是同一个值,这里不重复触发。
watch(() => props.initialSchemeId, (id) => {
  if (!id || id === selectedId.value) return
  if (props.schemes.some((s) => s.schemeId === id)) selectedId.value = id
})

// ── 另存为方案(仅默认方案态)──────────────────────────────────
function onSaveAsScheme() {
  const name = saveAsName.value.trim()
  if (!name) { toast.warning('请填写方案名'); return }
  if (name === '默认方案') { toast.warning('「默认方案」为保留名'); return }
  emit('saveAsScheme', {
    name, dataSetSelection: [], injectionEntryIds: [],
    serviceBindings: assembleExplicitBindings(bindings.value, props.serviceRows),
    options: { ...EMPTY_RUN_OPTIONS,
               step_to: stepTo.value, n_runs: nRuns.value,
               parallel: parallel.value },
  })
}

// ── 工作台跳转(基线提示/失效横幅)──────────────────────────────
function goWorkbench(schemeId?: string) {
  if (!props.scenario) return
  go(scenarioSchemesUrl(props.scenario.meta.scenarioId, schemeId))
}

// ── 预检(第三步第二片;precheck 开)────────────────────────────────
// 入参 = 发起请求的同一份生效上下文(utils/run-precheck,与执行器同形):
// 方案、绑定、凭证来源、执行配置的选择、方案版本对。按指纹去重:指纹 =
// 入参 + 所选方案的内容指纹 —— 改次数、并发不进预检,不重算;方案在别处
// 改了(组合、数据集、修复状态)入参不变结论却要重算。序号:晚到的旧结论
// 不盖掉新选择(换方案 / 换配置 / 改绑定之后)。
const precheckResult = ref<PrecheckResult | null>(null)
const prechecking = ref(false)
let precheckSeq = 0
let precheckKey = ''
const precheckItem = computed<PrecheckItem | null>(() => {
  if (!props.precheck || !props.scenario || !selected.value) return null
  const p = currentPayload()
  if (!p) return null
  return buildPrecheckItem({
    scenarioId: props.scenario.meta.scenarioId, schemeId: selected.value.schemeId,
    opts: p.opts, scheme: selected.value, entries: entries.value,
  })
})
const precheckSig = computed(() => JSON.stringify([
  precheckItem.value, selected.value ? schemeSig(selected.value) : null,
]))

async function runPrecheck(force = false): Promise<void> {
  if (!props.precheck) return
  const item = precheckItem.value
  if (!item) {
    precheckResult.value = null
    precheckKey = ''
    return
  }
  const sig = precheckSig.value
  if (!force && sig === precheckKey && (precheckResult.value || prechecking.value)) return
  precheckKey = sig
  precheckResult.value = null
  prechecking.value = true
  const my = ++precheckSeq
  try {
    const [res] = await precheckRun([item])
    if (my !== precheckSeq) return
    precheckResult.value = res ?? null
  } catch {
    if (my === precheckSeq) precheckResult.value = null   // 没应答:留「没完成」与重检键
  } finally {
    if (my === precheckSeq) prechecking.value = false
  }
}
/** 发起被后端判「方案对不上」的三码(与执行器同一组):面板手里的方案与库里
 *  的不一致。旧的「通过」就此作废 —— 按当前入参重跑预检,后端给出真实结论
 *  (版本冲突 / 方案已不在 / 待修复),结论条与「刷新方案」键跟着出来 */
const SCHEME_MISMATCH_CODES = new Set([
  'run_resources_changed', 'scheme_revision_conflict', 'scheme_not_owned', 'scheme_repair_required',
  // 新版交互契约(改造计划 S05 / S08):预检之后输入有变化 —— 后端在副作用之前拒的,
  // 按最新内容重跑预检、留在弹窗(与执行器队列同一套处置)
  'precheck_input_changed',
])
/** 发起被判「预检之后输入有变化」(409 precheck_input_changed):结论条单说一句,
 *  重新检查通过、再次确认才发起;下一次点确认时收起 */
const inputChanged = ref(false)
/** 行级冲突(participant_override_conflict)属于发起被拒那一刻所选的方案:
 *  定位链接按它拼,之后换了方案 chip 不改指到别的方案 */
const conflictSchemeId = ref<string | null>(null)
watch(() => props.lastRunErrorCode, (code, prev) => {
  conflictSchemeId.value = code === 'participant_override_conflict'
    ? selected.value?.schemeId ?? null : null
  inputChanged.value = code === 'precheck_input_changed'
  // 挂载那一次(immediate)只认状态、不强制重检 —— 挂载本身就会按当前入参预检;
  // 之后错误码一到才重算(面板被重挂时结论条也还在)
  if (code && prev !== undefined && SCHEME_MISMATCH_CODES.has(code)) {
    void runPrecheck(true)
    void loadParticipants()
  }
}, { immediate: true })
watch(precheckSig, () => { void runPrecheck() }, { immediate: true })

type PrecheckState = 'checking' | 'pass' | 'blocked' | 'incomplete'
/** 三态:检查中 / 通过(发起会被放行)/ 未过(发起会被拦)/ 没完成(没有结论) */
const precheckState = computed<PrecheckState>(() => {
  if (prechecking.value) return 'checking'
  const p = precheckResult.value
  if (!p || p.checkError) return 'incomplete'
  return isRunnableResult(p, credentialSource.value) ? 'pass' : 'blocked'
})
/** 运行键的闸:开了预检就只在「通过」时可用 */
const runGated = computed(() => props.precheck && precheckState.value !== 'pass')
/** 手里的方案表旧了:预检判版本不一致 / 方案已不在 → 出「刷新方案」键
 *  (结论行里也写着「点刷新方案」,没有键就是空话) */
const schemesStale = computed(() => {
  const p = precheckResult.value
  return !!p && (p.contextError?.code === 'scheme_revision_conflict' || p.schemeFound === false)
})
const effectiveLabel = computed(() => effectiveConfigLabel(
  precheckResult.value?.execConfigSource, precheckResult.value?.execConfigId,
  allConfigs.value))

/** 结论行的输入:按面板状态现拼(与执行器队列条同形);payload 非空 =
 *  绑定是面板里可改的(默认方案态),空 = 方案自带的 */
const lineItem = computed<PrecheckLineItem | null>(() => {
  const s = selected.value
  if (!s || !props.scenario) return null
  const p = currentPayload()
  return {
    scenarioId: props.scenario.meta.scenarioId, schemeId: s.schemeId,
    schemes: props.schemes, precheck: precheckResult.value,
    precheckCfgId: execReq.value.execConfigId != null ? String(execReq.value.execConfigId) : '',
    credentialSource: credentialSource.value,
    payload: s.isDefault && p ? { selection: p.selection, opts: p.opts } : null,
  }
})
const lineCtx = computed<RunnerLineCtx>(() => ({
  isSelected: () => true,
  runProjectId: () => props.projectId ?? null,
  execConfigs: () => allConfigs.value,
  // 带了参与者明细表:缺口的去处先给页内的「就地补齐」(第三步第三片)
  canAdjustParticipants: () => showParticipants.value,
}))
const blockingLines = computed(() =>
  (lineItem.value ? buildBlockingLines(lineItem.value, lineCtx.value) : []))

/** 结论行里的去处一律另开标签页:运行弹窗、它带着的一次性交接与临时调整、
 *  执行器的整队都只在当前页保留,同页跳走就随组件卸载丢了。执行器据此在
 *  切回本页时重检一次。 */
function go(href: string) {
  markRepairOut()
  window.open(href, '_blank', 'noopener')
}

// ── 参与者的临时调整(第三步第三片,Q05「仅本次使用」)───────────
const adjustTarget = ref<PreviewParticipant | null>(null)
/** 抽屉针对的那一格现在的身份(由谁定、调整前的原条目)+ 实际取到的账户
 *  (改造计划 S09:差异块按它说账户 / 环境变没变) */
const adjustCurrent = computed(() => adjustTarget.value
  ? {
      identity: adjustTarget.value.identity,
      source: adjustTarget.value.source ?? null,
      originalIdentity: adjustTarget.value.originalIdentity,
      account: adjustTarget.value.account
        ? { username: adjustTarget.value.account.username, envId: adjustTarget.value.account.envId }
        : null,
    }
  : null)
/** 从画布调试条件带入的调整(进窗口那一刻的一份;改造计划 S09) */
const carriedOverrides = computed(() => props.initialParticipantOverrides
  ?? props.initialOpts?.participantOverrides ?? [])
function openAdjust(p: PreviewParticipant): void { adjustTarget.value = p }
/** 结论条缺口行的「就地补齐」:打开第一个缺口的抽屉 */
function openFirstGap(): void {
  const gap = participantRows.value.find((p) => !p.identity)
  if (gap) openAdjust(gap)
}
function withoutOverride(p: Pick<PreviewParticipant, 'key' | 'service'>): ParticipantOverride[] {
  return withoutOverrideCell(participantOverrides.value, p.key, p.service)
}
function onParticipantApply(identity: string): void {
  const p = adjustTarget.value
  if (!p) return
  participantOverrides.value = [
    ...withoutOverride(p), { key: p.key, service: p.service, identity }]
  adjustTarget.value = null
}
function onParticipantRestore(): void {
  const p = adjustTarget.value
  if (!p) return
  participantOverrides.value = withoutOverride(p)
  adjustTarget.value = null
}

// ── 另存为个人执行配置(2026-12-25 小件)────────────────────────────
/** 当前生效的那套配置(另存的底):解析出来的最可靠(参与者预览 / 预检都
 *  带着 execConfigId);都没跑过按选择链推 —— 显式选的(选择器或宿主 prop)
 *  > 方案固定 > 项目默认,与后端 load_choice 同一条优先链。算不出 = null
 *  (抽屉不出另存键)。 */
const saveAsBase = computed(() => saveAsBaseOf({
  // 解析出来的最可靠:预检回包 > 生效预览回包(各自带「由谁定」)
  resolved: [
    precheckResult.value?.execConfigId != null
      ? { id: precheckResult.value.execConfigId, source: precheckResult.value.execConfigSource }
      : null,
    previewExecConfigId.value != null
      ? { id: previewExecConfigId.value, source: previewExecConfigSource.value }
      : null,
  ],
  explicitId: props.execPicker ? execChoiceToRequest(execChoice.value).execConfigId : props.execConfigId,
  pinnedId: pinned.value?.id,
  defaultId: projectConfigs.value.find((c) => c.isDefault)?.id,
  configs: allConfigs.value,
}))
const saveAsDlg = ref<InstanceType<typeof ExecConfigSaveAsDialog> | null>(null)
/** 抽屉点了另存:这一格并进临时调整清单(其余照旧),底与清单交给配套弹窗;
 *  这次执行的选择不被改变 —— 新配置建好了也要自己切过去。 */
function onParticipantSaveAs(identity: string): void {
  const p = adjustTarget.value
  const base = saveAsBase.value
  if (!p || !base) return
  saveAsDlg.value?.open(saveAsPlanOf(
    base, participantOverrides.value, { key: p.key, service: p.service, identity },
    props.projectId ?? null))
}
/** 另存成功:按回包行的 scope 重取对应清单 —— 选择器里当场选得到
 *  (此前要关掉重开面板才出现;项目档另存后项目清单也要跟上,P05 切片一) */
function onSavedAs(row?: ExecConfigRow): void {
  if (row?.scope === 'project' && props.projectId != null) {
    listProjectExecConfigs(props.projectId)
      .then((rows) => { projectConfigs.value = rows })
      .catch(() => { /* 读不到清单不阻塞:下次打开面板再取 */ })
    return
  }
  listExecConfigs()
    .then((rows) => { personalConfigs.value = rows })
    .catch(() => { /* 读不到清单不阻塞:下次打开面板再取 */ })
}
function restoreOverride(p: PreviewParticipant): void {
  participantOverrides.value = withoutOverride(p)
  if (adjustTarget.value?.label === p.label) adjustTarget.value = null
}
function restoreAllOverrides(): void {
  participantOverrides.value = []
  adjustTarget.value = null
}

// ── confirm(两路径,spec §7):溯源恒带 ────────────────────────
const totalRuns = computed(() => {
  // P2-05 乘法下沉:总运行次数 = 单元口径(行 × 注入族;nRuns 在执行器
  // 内展开,计入台账 attempts 列,不再乘进 total —— 与后端闸同口径)
  if (!selected.value) return 0
  if (selected.value.isDefault) return 1
  return sumRows(selected.value) * Math.max(selected.value.injectionEntryIds.length, 1)
})

/** 当前配置 → 载荷(confirm 与 change 同构):默认方案 = 右栏的绑定与参数,
 *  自建方案原样展平(不允许运行时篡改,D3);溯源两键恒带;凭证来源是
 *  执行级的选择,两条路径都带。输入按后端 schema 上限钳位(防 422)。
 *  默认方案态的载荷是**完整的编辑状态**(2026-12-16 第三轮评审 P1-01):
 *  绑定、停止步骤、次数、并发恒带 —— 空绑定、全部步骤、1 次、1 并发也是
 *  取值。默认方案自带配置时,「清空」只有靠它们才存得下来;此前按「与
 *  缺省不同才带」拼,清空后的载荷与「没动过」没有区别。省略缺省字段挪到
 *  拼 API 请求的那一步(useRunAssembly.buildRunRequest),请求形状不变。 */
/** 次数 / 并发度的钳位(与后端 schema 上限一致,防 422):空、0、非数 → 1,
 *  小数向下取整,上限 64。v-model.number 在输入框清空时给的是 ''。 */
function clampCount(v: unknown): number {
  return Math.min(64, Math.max(1, Math.floor(Number(v) || 1)))
}

/** 失焦时把钳位值写回输入框 —— 载荷一直按钳位算,但此前只有弹层壳的确认键
 *  会把值写回:内嵌态填 65,输入框显示 65、发出去的是 64,同一屏的卡片摘要
 *  却写「64 次」;切走再切回输入框自己变成 64(台账 §3.103 ②)。两种模式都写回。 */
function clampCounts(): void {
  nRuns.value = clampCount(nRuns.value)
  parallel.value = clampCount(parallel.value)
}

function currentPayload(): { selection: DataSetSelection[]; opts: RunConfirmOpts } | null {
  const s = selected.value
  if (!s) return null
  const nr = clampCount(nRuns.value)
  const par = clampCount(parallel.value)
  const credential = props.projectId != null && credentialSource.value === 'project'
    ? { credentialSource: 'project' as const } : {}
  // 执行配置的两个键只在开了选择器时进载荷(右栏内嵌由宿主在发起时加)
  const execPick = props.execPicker ? execChoiceToRequest(execChoice.value, entries.value) : {}
  // 方案版本对只在开了预检时进载荷:预检按它判「方案在别处改过」,发起带同一
  // 对才会被同一个核对拒绝(右栏内嵌由执行器自己带)
  const version = props.precheck ? selectedVersion(s) : {}
  // 请求级的临时调整(第三步第三片):两条方案路径都带;没有 = 不带键
  const overrides = participantOverrides.value.length
    ? { participantOverrides: participantOverrides.value.map((o) => ({ ...o })) } : {}
  const common = { schemeId: s.schemeId, schemeName: s.name }
  if (s.isDefault) {
    const serviceBindings = assembleExplicitBindings(bindings.value, props.serviceRows)
    // C6:调试装载(仅默认方案基线单 case;引擎约束 nRuns=1)
    const debugSpec = (debugEnabled.value && nr === 1)
      ? {
          pause: debugPause.value,
          ...(debugBreakpoints.value.trim()
            ? { breakpoints: debugBreakpoints.value.split(/[,，]/)
                .map((x) => x.trim()).filter(Boolean) }
            : {}),
        }
      : undefined
    return {
      selection: [],
      opts: {
        ...common,
        serviceBindings,
        stepTo: stepTo.value ?? null,
        nRuns: nr,
        parallel: par,
        ...(debugSpec ? { debug: debugSpec } : {}),
        ...credential,
        ...execPick,
        ...version,
        ...overrides,
      },
    }
  }
  return {
    selection: s.dataSetSelection.map((x) => ({ ...x })),
    opts: {
      ...common,
      ...(s.options.step_to != null ? { stepTo: s.options.step_to } : {}),
      ...(s.options.n_runs !== 1 ? { nRuns: s.options.n_runs } : {}),
      ...(s.options.parallel !== 1 ? { parallel: s.options.parallel } : {}),
      ...(Object.keys(s.serviceBindings).length ? { serviceBindings: { ...s.serviceBindings } } : {}),
      ...(s.injectionEntryIds.length ? { injectionEntryIds: [...s.injectionEntryIds] } : {}),
      ...credential,
      ...execPick,
      ...version,
      ...overrides,
    },
  }
}

function onConfirm() {
  const s = selected.value
  if (!s) return
  // 输入钳位写回(摘要 chips 与载荷同值;失焦时已写回过一次,这里兜底 ——
  // 比如填完没失焦直接点了确认)
  clampCounts()
  // 总量闸前置:dispatch 侧 rows × nRuns > 200 整单 409 too_many_runs,
  // 同闸提前拦(后端权威定义:app/core/config.py MAX_RUNS_PER_EXECUTION)。
  // 文案分态:自建方案参数只读 → 指去工作台;默认方案态参数就地可调。
  if (totalRuns.value > MAX_TOTAL_RUNS) {
    const hint = s.isDefault ? '请调整方案参数' : '请到方案工作台调整方案参数'
    toast.warning(`总运行次数 ${totalRuns.value} 超过平台上限 ${MAX_TOTAL_RUNS} — ${hint}`)
    return
  }
  if (!s.isDefault && schemeInvalid(s)) return   // 失效禁跑(按钮也禁,双保险)
  if (runGated.value) return                        // 预检没过 / 没完成(按钮也禁)
  const p = currentPayload()
  inputChanged.value = false
  if (p && precheckResult.value?.resourceVersion) {
    p.opts.expectedResourceVersion = precheckResult.value.resourceVersion
  }
  // 新版交互契约的证据两样(场景版本 + 输入凭据):与资源版本同出预检回包、同一条链;
  // 本项目没开 / 回包没有凭据 = 不带
  if (p) Object.assign(p.opts, evidenceFields(precheckResult.value, entries.value))
  if (p) emit('confirm', p.selection, p.opts)
}

// 右栏内嵌(footer=false):输入一变就把当前配置交给宿主。弹层壳不发 ——
// 它只在确认时拿。不在挂载时发:没动过右栏的条目没有「已存配置」,
// 宿主按方案原值发起,与这里未改动时的载荷取值一致。
watch(
  [selectedId, bindings, stepTo, nRuns, parallel,
   debugEnabled, debugPause, debugBreakpoints, credentialSource, execChoice,
   participantOverrides],
  () => {
    if (props.footer) return
    const p = currentPayload()
    if (p) emit('change', p.selection, p.opts)
  },
  { deep: true },
)

// ── S7.3 生效预览:当前方案 + 绑定 + 环境的逐值解析(同 preview 接口)──
const previewOpen = ref(false)
const previewScenarioId = computed(() => props.scenario?.meta?.scenarioId ?? '')
/** 预览透传的绑定 = 会随发起下发的那一份:显式条目(同 confirm 口径
 *  assembleExplicitBindings;自建方案按 D3 原样透传方案绑定),alias 空条目
 *  不送 —— 派发请求也是这样,后端对两个入口同一条规则:带了就只认请求 */
const previewBindings = computed<Record<string, { alias: string }>>(() => {
  const src = (selected.value && !selected.value.isDefault)
    ? selected.value.serviceBindings
    : assembleExplicitBindings(bindings.value, props.serviceRows)
  const out: Record<string, { alias: string }> = {}
  for (const [svc, b] of Object.entries(src)) {
    if (b?.alias) out[svc] = { alias: b.alias }
  }
  return out
})
const previewEnvNames = computed<Record<number, string>>(() =>
  Object.fromEntries(envRows.value.map((e) => [e.id, e.name])))

// ── 参与者(第三步第三片,Q05「仅本次使用」)────────────────────────
/** 宿主传了声明才出这一节 */
const showParticipants = computed(() => props.participantDecls.length > 0)
/** 生效预览的入参(预览弹层与这里的参与者明细取数同一份):当前方案、会随
 *  发起下发的绑定、凭证来源、执行配置的选择、方案版本对、临时调整 */
const previewBody = computed<PreviewRequest | null>(() => {
  const s = selected.value
  const sid = previewScenarioId.value
  if (!s || !sid) return null
  const v = selectedVersion(s)
  return {
    scenarioId: sid,
    schemeId: s.schemeId,
    serviceBindings: previewBindings.value,
    ...(props.projectId != null ? { credentialSource: credentialSource.value } : {}),
    ...(execReq.value.execConfigId != null ? { execConfigId: execReq.value.execConfigId } : {}),
    ...(execReq.value.execConfigMode ? { execConfigMode: execReq.value.execConfigMode } : {}),
    ...(v.expectedRevision != null && v.expectedSchemeUid ? v : {}),
    ...(participantOverrides.value.length
      ? { participantOverrides: participantOverrides.value.map((o) => ({ ...o })) } : {}),
  }
})
const participantRows = ref<PreviewParticipant[]>([])
const probeIds = ref(new Set<number>())
// 项目池拨测按凭证行能力位，一份清单供当前面板所有参与者共用。按「凭证来源 ×
// 项目」取一次就留着:参与者明细每次重取都先清空(旧结论立刻作废),此前清单
// 跟着「有没有账户」落再起 —— 每改一次入参(换执行配置、调一格身份)就把项目
// 凭证重拉一遍,按钮也跟着闪回「未实际验证登录」
let probeKey = ''
watch([credentialSource, () => props.projectId, () => participantRows.value.some(p => p.account)],
  async ([pool, pid, hasAccounts], _, onCleanup) => {
    const key = `${pool}:${pid ?? ''}`
    if (key !== probeKey) { probeKey = key; probeIds.value = new Set() }
    if (!hasAccounts || pool !== 'project' || pid == null) return
    if (probeIds.value.size) return
    let active = true
    onCleanup(() => { active = false })
    try {
      const { items } = await listProjectCredentials(pid)
      if (active) probeIds.value = new Set(items.filter(r => r.capabilities?.probe).map(r => r.id))
    } catch { /* 无法确认拨测权限时隐藏入口 */ }
  })
/** 「验证登录」做过的结论,按「凭证来源 × 账户」记在面板里:参与者明细每次
 *  重取都整表重建(旧结论作废),行里的验证组件跟着重挂 —— 账户没换,验证
 *  过的结论不该跟着丢;换了来源或账户,键不同,自然从「未实际验证」开始 */
const loginChecks = reactive(new Map<string, string>())
/** 参与者预览解析出来的执行配置 id 与来源(另存小件):参与者一节看得到就有 ——
 *  预检没开 / 没跑时它是最可靠的「当前生效的那一套」(响应式:另存的底
 *  随预览回来一起算得出) */
const previewExecConfigId = ref<number | null>(null)
const previewExecConfigSource = ref<ExecConfigSource | null>(null)
const participantsLoading = ref(false)
const participantsError = ref('')
let participantsSeq = 0
async function loadParticipants(): Promise<void> {
  const my = ++participantsSeq
  participantRows.value = []
  previewExecConfigId.value = null
  previewExecConfigSource.value = null
  participantsLoading.value = false
  const body = previewBody.value
  if (!body || !showParticipants.value) return
  participantsLoading.value = true
  participantsError.value = ''
  try {
    const cfg = await previewEffectiveConfig(body)
    if (my !== participantsSeq) return
    participantRows.value = cfg.participants ?? []
    previewExecConfigId.value = cfg.execConfigId ?? null
    previewExecConfigSource.value = cfg.execConfigSource ?? null
  } catch (e) {
    if (my !== participantsSeq) return
    // 读失败:明细空着 + 报错,不显示成「没有参与者 / 没有缺口」
    participantRows.value = []
    participantsError.value = e instanceof Error ? e.message : String(e)
  } finally {
    if (my === participantsSeq) participantsLoading.value = false
  }
}
// 入参变了(方案 / 绑定 / 凭证来源 / 执行配置 / 版本 / 临时调整)就重取;排在
// 全部声明之后 —— immediate 的 watch 同步求值,读得到下面声明的调整状态
watch([() => JSON.stringify(previewBody.value), showParticipants, () => props.refreshEpoch], () => {
  void loadParticipants()
}, { immediate: true })
</script>

<style scoped>
.rc-panel { display: flex; flex-direction: column; min-width: 0; }

/* ── 执行配置选择器的说明行 ─────────────────────────────────── */
.rd-exec-note { margin: 0.375rem 0 0; line-height: 1.5; }

/* ── 预检结论条(第三步第二片)────────────────────────────────── */
.rd-precheck {
  padding: 0.75rem 0.875rem;
  border: 1px solid var(--sl-line); border-radius: 0.5rem;
  background: var(--proof-subtle);
}
.rd-precheck-head { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.rd-precheck-title { font-size: 0.8125rem; font-weight: 600; color: var(--proof-muted); }
.rd-precheck-title.is-pass { color: var(--sl-good, var(--sl-accent)); }
.rd-precheck-title.is-blocked { color: var(--sl-bad); }
.rd-precheck-title.is-incomplete { color: var(--sl-bad); }
.rd-precheck-config { flex: 1 1 auto; }
.rd-recheck { font-size: 0.75rem; padding: 0.25rem 0.75rem; }
.rd-precheck-lines { margin: 0.5rem 0 0; padding: 0; list-style: none; }
.rd-precheck-line { margin: 0.25rem 0 0; font-size: 0.75rem; line-height: 1.6; color: var(--sl-ink); }
.rd-precheck-line + .rd-precheck-line { margin-top: 0.375rem; }
.rd-precheck-line.is-warn { color: var(--proof-muted); }

/* ── 参与者明细(第三步第三片)──────────────────────────────── */
.rd-part-head { display: flex; align-items: baseline; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap; }
.rd-part-title { margin-bottom: 0.5rem; }
.rd-part-adjust { font-size: 0.75rem; color: var(--sl-ink); display: inline-flex; align-items: center; gap: 0.5rem; }
.rd-part-note { margin: 0; }
.rd-part-table { width: 100%; border-collapse: collapse; font-size: 0.75rem; }
.rd-part-table th, .rd-part-table td { text-align: left; padding: 0.3rem 0.4rem; border-bottom: 1px solid var(--proof-border); vertical-align: top; }
.rd-part-table th { color: var(--color-text-secondary); font-weight: 500; white-space: nowrap; }
.rd-part-row.gap td { background: rgb(var(--proof-rgb-warning) / 6%); }
.rd-part-row.over td { background: var(--proof-subtle); }
.rd-part-row .mono { font-family: ui-monospace, monospace; font-size: 0.72rem; }
.gap-mark { color: var(--proof-warning); font-weight: 600; }
.rd-part-src { display: inline-block; font-size: 0.6875rem; padding: 0 0.4rem; border-radius: 62.4375rem; background: var(--soft-neutral-bg); border: 1px solid var(--color-border-tertiary); white-space: nowrap; }
.rd-part-src.is-override { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.rd-part-ops { white-space: nowrap; }
.rd-part-ops .rd-recheck + .rd-recheck { margin-left: 0.25rem; }

.run-section { margin-bottom: 1.5rem; }
.run-section:last-child { margin-bottom: 0; }
.run-label {
  display: block; font-size: 0.8125rem; font-weight: 600; color: var(--sl-ink);
  margin-bottom: 0.75rem;
}
.run-label .muted { font-weight: 400; color: var(--proof-muted); }

/* ── 方案栏 v2(spec §7 + 执行设计 1 号原型:选中 = 深色实心 chip)── */
.rd-scheme-chips {
  display: flex; flex-wrap: wrap; gap: 0.5rem;
  margin-bottom: 1.25rem;
}
/* S7.3 生效预览入口:顶到行尾,不与方案 chip 抢位 */
.rd-preview-btn { margin-left: auto; font-size: 0.75rem; padding: 0.25rem 0.75rem; }
.rd-chip {
  display: inline-flex; align-items: center; gap: 0.3125rem;
  padding: 0.375rem 0.875rem;
  border: 1.5px solid var(--sl-line); border-radius: 62.4375rem;
  background: var(--c-surface); font-size: 0.75rem; color: var(--proof-muted);
  cursor: pointer; transition: all 0.15s;
}
.rd-chip:hover { border-color: var(--sl-accent); color: var(--sl-ink); }
.rd-chip.active {
  border-color: var(--sl-ink); color: var(--c-surface); font-weight: 600;
  background: var(--sl-ink);
}
.rd-chip-tag {
  font-size: 0.625rem; font-weight: 600; padding: 0.0625rem 0.375rem;
  border-radius: 62.4375rem; background: var(--soft-accent-bg); color: var(--sl-accent);
}
.rd-chip.active .rd-chip-tag { background: transparent; color: inherit; }
.rd-chip-warn { font-size: 0.6875rem; color: var(--sl-bad); }
.rd-chip.active .rd-chip-warn { color: var(--proof-failed); }

/* ── 默认方案态:基线提示 ──────────────────────────────────── */
.rd-baseline-note {
  padding: 0.625rem 0.75rem; margin-bottom: 1.5rem;
  border: 1.5px dashed rgb(var(--proof-rgb-primary) / .35); border-radius: 0.625rem;
  background: var(--proof-subtle);
  font-size: 0.75rem; color: var(--proof-muted); line-height: 1.6;
}
.rd-link { color: var(--sl-accent); cursor: pointer; }
.rd-link:hover { text-decoration: underline; }

/* ── 绑定行(spec D3;M2a S6 后一行一个别名选择)────────────── */
.rd-bind-row {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.5rem 0.625rem; margin-bottom: 0.5rem;
  border: 1px solid var(--sl-line); border-radius: 0.5rem;
}
.rd-bind-row:last-child { margin-bottom: 0; }
/* 降级(M2a S6):选中的别名已从注册表删除 — 标红不报废,退回服务键本身 */
.rd-bind-row.is-degraded { border-color: rgb(var(--proof-rgb-failed) / 0.4); background: var(--proof-failed-bg); }
.rd-bind-svc {
  min-width: 7.5rem; font-family: var(--font-mono);
  font-size: 0.75rem; font-weight: 600;
}
.rd-bind-user {
  min-width: 8rem; padding: 0.3125rem 0.5rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
  font-size: 0.75rem; background: var(--c-surface);
}
.rd-bind-row.is-degraded .rd-bind-user { border-color: rgb(var(--proof-rgb-failed) / 0.4); }
/* 无同基候选 → 静默说明代替下拉(用服务键本身) */
.rd-bind-none { font-size: 0.6875rem; color: var(--proof-muted); }
.rd-bind-warn { font-size: 0.6875rem; color: var(--proof-failed); white-space: nowrap; }
.rd-empty { margin: 0.25rem 0 0; font-size: 0.75rem; color: var(--proof-muted); }

/* 基础设置(stepTo / nRuns × parallel) */
.adv-grid {
  display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem;
}
@media (max-width: 720px) { .adv-grid { grid-template-columns: 1fr; } }
.adv-field {
  padding: 0.625rem 0.75rem;
  border: 1.5px solid var(--sl-line); border-radius: 0.625rem;
}
.adv-name {
  display: block; font-size: 0.75rem; font-weight: 600; margin-bottom: 0.375rem;
}
.adv-select {
  width: 100%; padding: 0.375rem 0.5rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
  font-size: 0.75rem; background: var(--c-surface);
}
.num-row {
  display: flex; align-items: center; gap: 0.375rem;
}
.adv-input {
  width: 100%; padding: 0.375rem 0.5rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
  font-size: 0.75rem; background: var(--c-surface);
}
.num-row .adv-input { width: 4.5rem; }
.num-sep { font-size: 0.6875rem; color: var(--proof-muted); }

/* ── 另存为方案(默认方案态)───────────────────────────────── */
.rd-save-row { display: flex; align-items: center; gap: 0.5rem; }
.rd-scheme-name {
  flex: 1; min-width: 0; max-width: 20rem; padding: 0.375rem 0.5rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
  font-size: 0.75rem; background: var(--c-surface);
}
.rd-save-row .ghost-btn { padding: 0.375rem 0.75rem; font-size: 0.75rem; white-space: nowrap; }

/* ── 自建方案只读概要(spec §7 路径①)──────────────────────── */
.rd-summary {
  border: 1.5px solid var(--sl-line); border-radius: 0.625rem;
  padding: 0.375rem 0.875rem; background: var(--c-surface);
}
.rd-sum-row {
  display: flex; gap: 0.75rem; align-items: baseline;
  padding: 0.625rem 0;
  border-bottom: 1px dashed var(--proof-border);
  font-size: 0.75rem;
}
.rd-sum-row:last-child { border-bottom: none; }
.rd-sum-label {
  min-width: 4rem; font-size: 0.75rem; font-weight: 600; color: var(--proof-text);
}
.rd-sum-value { flex: 1; min-width: 0; color: var(--proof-text); line-height: 1.8; }
.rd-sum-bind {
  display: inline-block; margin: 0 0.375rem 0.125rem 0;
  font-family: var(--font-mono); font-size: 0.6875rem;
  background: var(--soft-neutral-bg); padding: 0.0625rem 0.375rem; border-radius: 0.25rem;
}
/* 降级(概要态,spec §9):绑定 alias 已删 — 底色微红 + 警示(与默认态 .is-degraded 同口径) */
.rd-sum-bind.is-degraded { background: var(--proof-failed-bg); color: var(--proof-failed); }
.rd-sum-warn { margin-left: 0.25rem; font-family: inherit; }

/* 失效横幅内的修复按钮 */
.rd-fix-btn { margin-top: 0.5rem; padding: 0.3125rem 0.625rem; font-size: 0.75rem; }

.run-error, .run-success {
  display: flex; gap: 0.625rem; align-items: flex-start;
  padding: 0.75rem 0.875rem; border-radius: 0.5rem; margin-bottom: 1rem;
}
.run-error { background: var(--proof-failed-bg); border: 1px solid rgb(var(--proof-rgb-failed) / 0.4); color: var(--proof-failed); }
.run-error svg { flex-shrink: 0; color: var(--proof-failed); margin-top: 0.125rem; }
.err-title { font-weight: 600; font-size: 0.8125rem; }
.err-msg { font-size: 0.75rem; margin-top: 0.125rem; font-family: var(--font-mono); }
.run-success { background: var(--proof-passed-bg); border: 1px solid rgb(var(--proof-rgb-passed) / 0.4); color: var(--proof-passed); }
.run-success svg { flex-shrink: 0; color: var(--proof-passed); margin-top: 0.125rem; }
.success-title { font-weight: 600; font-size: 0.8125rem; }
.success-msg { font-size: 0.75rem; margin-top: 0.125rem; }
.success-msg code { font-family: var(--font-mono); background: var(--proof-passed-bg); padding: 0.0625rem 0.25rem; border-radius: 0.1875rem; }

/* footer */
.run-footer {
  display: flex; align-items: center; justify-content: space-between;
  gap: 0.75rem; flex-wrap: wrap;
  padding: 1rem 0 0; margin-top: 0.5rem;
  border-top: 1px solid var(--sl-line);
}
.run-summary { display: flex; gap: 0.375rem; flex-wrap: wrap; }
.summary-chip {
  display: inline-flex; align-items: center; gap: 0.25rem;
  padding: 0.25rem 0.625rem; border-radius: 62.4375rem;
  font-size: 0.6875rem; font-weight: 500;
  background: var(--soft-accent-bg); color: var(--sl-accent);
}
.summary-chip.total { background: var(--proof-passed-bg); color: var(--sl-ok); }
/* 总量超闸(dispatch 409 too_many_runs)→ 红色警示,confirm 亦被拦 */
.summary-chip.total.over { background: var(--proof-failed-bg); color: var(--sl-bad); }
.run-actions { display: flex; gap: 0.5rem; }

.ghost-btn {
  background: transparent; border: 1px solid var(--sl-line); border-radius: 0.5rem;
  padding: 0.5rem 0.875rem; font-size: 0.8125rem; color: var(--proof-muted);
  cursor: pointer; transition: all 0.15s;
}
.ghost-btn:hover { background: var(--sl-canvas); }

.primary-btn {
  display: inline-flex; align-items: center; gap: 0.375rem;
  background: var(--sl-accent);
  color: var(--proof-on-primary); border: none; border-radius: 0.5rem;
  padding: 0.5rem 1.125rem; font-size: 0.8125rem; font-weight: 600;
  cursor: pointer; transition: all 0.15s;
  box-shadow: 0 1px 2px rgb(var(--proof-rgb-primary) / 0.25);
}
.primary-btn:hover:not(:disabled) { background: var(--proof-light-primary); }
.primary-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.spin { animation: spin 0.8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.small { font-size: 0.6875rem; }
.env-select { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem;
  padding: 0.3rem 0.5rem; background: var(--c-surface); max-width: 16rem; }
</style>
