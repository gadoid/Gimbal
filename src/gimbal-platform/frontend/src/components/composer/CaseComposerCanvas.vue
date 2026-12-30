<!--
  CaseComposerCanvas.vue — ④ 步骤编辑 (现代化设计)
  3 栏布局 + 嵌入式接口目录 (子流程)
-->
<template>
  <div class="canvas-shell">
    <!-- 子流程:覆盖右两栏 -->
    <CaseComposerCatalog
      v-if="subView === 'catalog'"
      :next-step-idx="local.length + 1"
      :adding="adding"
      :plate-ref-of="props.plateRefOf"
      @add="onAddEndpoint"
      @back="subView = null"
    />

    <Dialog :open="!!pendingService" @update:open="(v) => { if (!v) pendingService = null }">
      <DialogContent class="max-w-[28rem]">
        <DialogHeader><DialogTitle>确认接口的基础服务</DialogTitle></DialogHeader>
        <!-- 两种来由话不一样:推不出来(定义里没带、目录行也没标)不是「不唯一」 -->
        <p v-if="pendingService?.reason === 'unknown'" data-testid="endpoint-service-unknown">
          没能确定接口 {{ pendingService.step.endpoint }} 的基础服务(接口定义里没带、目录行也没标)。
          请在下面选一个已登记的服务;它还没登记的话,先去服务注册登记,再回来加入步骤。
        </p>
        <p v-else>接口 {{ pendingService?.step.endpoint }} 的服务信息不唯一(定义与目录标注不一致)，请选择后再加入步骤。</p>
        <Button v-for="svc in pendingService?.options" :key="svc" variant="outline"
                data-testid="endpoint-service-choice" @click="confirmService(svc)">{{ svc }}</Button>
      </DialogContent>
    </Dialog>

    <!-- 注册表降级/截断横幅(FE-02;2c):读取失败 ≠ 无已登记条目 -->
    <div v-if="registryDegraded" class="registry-banner" data-testid="registry-degraded">
      ⚠ 身份条目注册表读取失败 ——「已登记」标记与 ⓘ 选择器不可用,不代表没有已登记条目。
      <button type="button" class="registry-retry" data-testid="registry-retry" @click="reloadRegistry">重试</button>
    </div>
    <div v-else-if="registryTruncated" class="registry-banner" data-testid="registry-truncated">
      注册表超过 200 条未全量载入 —— 可到「服务注册」页管理
    </div>

    <!-- 主页:3 栏 -->
    <div v-if="subView !== 'catalog'" class="three-col">
      <!-- ① 步骤流 -->
      <aside class="col col-steps">
        <div class="col-head">
          <div>
            <h3>步骤流</h3>
            <p class="muted">{{ local.length }} 个 step · 按顺序执行</p>
          </div>
          <button class="add-step" @click="subView = 'catalog'">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            添加接口
          </button>
        </div>
        <div class="step-list" ref="stepListRef">
          <!-- vuedraggable 上下拖拽重排(#5):纵向手柄拖,不做 DAG。
               item-key 用 WeakMap 侧挂的稳定 key(step 数据本体不能加字段 —
               草稿原样进 /convert);local 已被 draggable 重排,onStepReordered
               同步 orch.steps 并让选中项跟随 -->
          <draggable
            :list="local"
            :item-key="stepKey"
            handle=".step-handle"
            :animation="150"
            tag="div"
            class="step-drag-area"
            @end="onStepReordered"
          >
            <template #item="{ element: s, index: i }">
              <div class="step-row"
                   :class="{ active: i === activeStepIdx, disabled: !orch.steps[i]?.enabled }"
                   @click="activeStepIdx = i">
                <!-- 四区卡片:左列全高拖拽把手(加大命中面积)+
                     右侧内容列 — ①名称行(序号+名+开关) ②meta 行(method/
                     service/carry 同行定高) ③path 独占行 ④功能控制行(复制/删除) -->
                <span class="step-handle" title="拖拽调整顺序">⠿</span>
                <div class="step-body">
                  <div class="step-main">
                    <div class="step-idx">{{ i + 1 }}</div>
                    <div class="step-name">{{ orch.steps[i]?.name || stepPath(s) || 'step' }}</div>
                    <Switch v-if="orch.steps[i]" v-model="orch.steps[i].enabled" class="scale-75" @click.stop />
                  </div>
                  <div class="step-meta">
                    <span v-if="stepMethod(s)" class="method-badge" :class="`m-${stepMethod(s).toLowerCase()}`">{{ stepMethod(s) }}</span>
                    <span v-if="stepService(s)" class="svc-tag">{{ stepService(s) }}</span>
                    <!-- W11 三态徽标:该步的版本态(锚定=钉修订/当前规格;
                         无锚=外部别名·legacy(ext: 已退役)/未接入;见 stepVersionBadge) -->
                    <span v-if="stepVersionBadge(s)" class="ver-badge" :class="stepVersionBadge(s)!.cls">{{ stepVersionBadge(s)!.text }}</span>
                    <!-- carry 只读提示:字段面∩值表非空才出现;悬停列键来源(服务绑定/全局默认);
                         与 method/service 同行定高(免抖:预拉 /full 后点击不再补显) -->
                    <TooltipProvider :delay-duration="200">
                      <Tooltip v-if="carryInjectable(s).size">
                        <TooltipTrigger as-child>
                          <span class="carry-badge">carry {{ carryInjectable(s).size }}</span>
                        </TooltipTrigger>
                        <TooltipContent class="max-w-[16.25rem]">
                          <div v-for="[p, src] of carryInjectable(s)" :key="p">
                            {{ p }} ← {{ src }}
                          </div>
                        </TooltipContent>
                      </Tooltip>
                    </TooltipProvider>
                    <!-- 调试条件下的缺项标识(第三步第三片 · 画布):这一步的身份 / 账户 /
                         环境 / 地址有缺项或不对时亮「!」,悬停列出是哪几项;没有调试
                         条件(未保存)或还不知道时不亮 —— 不把「还不知道」画成缺项 -->
                    <span
                      v-if="stepIssue(s, i)"
                      class="step-issue"
                      :class="stepIssue(s, i)!.tone"
                      :title="stepIssue(s, i)!.items.filter((x) => x.tone === 'gap' || x.tone === 'bad').map((x) => x.text).join('\n')"
                      :data-testid="`step-issue-${i}`"
                    >!</span>
                  </div>
                  <div v-if="stepPath(s)" class="ep-path">{{ stepPath(s) }}</div>
                  <div class="step-actions">
                    <button class="step-act step-copy" @click.stop="copyStep(i)" title="复制此步骤(插入到紧随其后)">
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>
                      复制
                    </button>
                    <button class="step-act step-del" @click.stop="removeStep(i)" title="删除">
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6"/></svg>
                      删除
                    </button>
                  </div>
                </div>
              </div>
            </template>
          </draggable>
          <div v-if="!local.length" class="step-empty">
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
              <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/>
            </svg>
            <p>还没有 step</p>
            <button class="empty-cta" @click="subView = 'catalog'">+ 从接口目录选</button>
          </div>
        </div>
      </aside>

      <!-- ② 字段编辑器 -->
      <main class="col col-fields">
        <div v-if="currentStep" class="fields-shell">
          <div class="fields-head">
            <div class="fields-head-row">
              <div class="fields-title">
                <span class="title-num">{{ activeStepIdx + 1 }}</span>
                <input
                  class="title-input"
                  :value="currentOrch?.name ?? ''"
                  @input="(e: any) => { if (currentOrch) currentOrch.name = e.target.value }"
                  placeholder="step 名称"
                />
              </div>
              <span class="step-kind">{{ inferProtocol(currentStep) }}</span>
            </div>
            <!-- 接口事实只读缩略: method/service/path 来自接口目录 (plate), 是选定接口的属性,
                 不是用例配置项。要换接口 → 删 step 从目录重选。 -->
            <div class="api-summary">
              <span v-if="projMethod" class="method-badge" :class="`m-${projMethod.toLowerCase()}`">{{ projMethod }}</span>
              <span v-if="stepService(currentStep)" class="svc-tag">{{ stepService(currentStep) }}</span>
              <span v-if="projPath" class="ep-path">{{ projPath }}</span>
            </div>
            <!-- RS2/R5b:路径参数(场景自有字段)——模板占位符逐一取值,
                 模板本身经投影只读展示(binding 派生,不落库)。 -->
            <div v-if="pathParamNames.length" class="pp-row" data-testid="path-params-editor">
              <span class="pp-label">路径参数</span>
              <div v-for="n in pathParamNames" :key="n" class="pp-item">
                <span class="pp-name mono" v-text="'{' + n + '}'" />
                <input
                  class="pp-input"
                  :value="(currentStep.call?.path_params as Record<string, string> | undefined)?.[n] ?? ''"
                  :placeholder="'{' + n + '}'"
                  @input="(e: any) => setPathParam(n, e.target.value)"
                />
              </div>
            </div>

            <!-- 运行引用(别名消费点,spec §1.4 双显):目录事实只读,引用可切。
                 F4:来源三态 tag(系统/配置/已登记;声明+登记 = 覆盖)。 -->
            <div class="svc-ref">
              <span class="svc-ref-label">服务</span>
              <span
                v-if="svcSource"
                class="svc-src-tag"
                :class="`src-${svcSource.tone}`"
                :data-testid="`svc-source-${svcSource.tone}`"
              >{{ svcSource.text }}</span>
              <select
                class="svc-ref-select"
                :value="stepService(currentStep)"
                @change="onServiceRefChange(currentStep, ($event.target as HTMLSelectElement).value)"
              >
                <option
                  v-if="stepService(currentStep) && !serviceOptions.some(o => o.value === stepService(currentStep))"
                  :value="stepService(currentStep)"
                >{{ stepService(currentStep) }}{{ effectiveServiceScope.length ? '(当前值·未入范围)' : '(未挂目录)' }}</option>
                <option v-for="o in serviceOptions" :key="o.value" :value="o.value" :class="{ dim: o.dim }">{{ o.label }}</option>
              </select>
              <span v-if="refWarning" class="svc-ref-warn" :class="refWarning.level">{{ refWarning.text }}</span>
              <div class="svc-ref-url" data-testid="svc-ref-url">URL: {{ svcUrlHint }}</div>
            </div>

            <!-- 执行人(映射来源第二步第二片):这一步以谁的身份发请求。参与者 = 场景
                 声明的业务角色,选中即在请求头写 ${auth.<标签>.token};标签落到哪个
                 身份条目在执行配置里定。「直接身份」= 用已登记的身份条目(步骤里
                 已有的,或在上方「服务」里选;原有做法,不变);没有可用的直接身份时
                 不改数据,提示去「服务」里选。 -->
            <div class="svc-ref exec-ref" data-testid="exec-ref">
              <span class="svc-ref-label">执行人</span>
              <select
                ref="execSelectEl"
                v-model="executorModel"
                class="svc-ref-select exec-select"
                data-testid="exec-select"
                :disabled="!stepService(currentStep)"
              >
                <option value="">{{ executorLiteral ? '自带凭证(请求头里手写的,不在这里管)' : allowsAnonymous ? '无需认证' : '未指定(不带身份)' }}</option>
                <option v-if="executor.kind === 'conflict'" :value="EXEC_CONFLICT" data-testid="exec-opt-conflict">
                  两处身份对不上 —— 重新选择
                </option>
                <option v-if="executorStale" :value="`p:${executor.key}`" data-testid="exec-opt-stale">
                  {{ executorDisplay }} · 参与者(不在本步骤的服务上)
                </option>
                <option v-if="executorRebind" :value="`p:${executor.key}${EXEC_REBIND}`" data-testid="exec-opt-rebind">
                  {{ executorDisplay }} · 参与者(引用的是它在服务 {{ executorMismatch?.service }} 上的标签)
                </option>
                <!-- 分组(改造计划 S07;收敛稿 §2.2 第 2 条):本场景已声明 / 当前配置可用;
                     同一键只显示一次 —— 已在本服务上声明的只在上一组 -->
                <optgroup v-if="executorParticipants.length" label="本场景已声明">
                  <option v-for="p in executorParticipants" :key="p.key" :value="`p:${p.key}`"
                          :data-testid="`exec-opt-${p.key}`">{{ p.display || p.key }} · 参与者</option>
                </optgroup>
                <optgroup v-if="configCands.candidates.length" label="当前配置可用(选中即写入声明)">
                  <option v-for="c in configCands.candidates" :key="`c:${c.key}`" :value="`${EXEC_CANDIDATE}${c.key}`"
                          :disabled="!c.keyOk" :data-testid="`exec-cand-${c.key}`"
                  >{{ c.key }}{{ c.declaredElsewhere ? '(已在场景里声明过,复用同一个人)' : '' }} · 配置里是 {{ c.identity }}{{ c.keyOk ? '' : '(键不合规,不能声明)' }}</option>
                </optgroup>
                <option value="__direct__">直接身份 —— 在上方「服务」里选已登记的条目</option>
                <option v-if="stepService(currentStep)" value="__new__">+ 新增参与者…</option>
              </select>
              <span v-if="executorWarn" class="svc-ref-warn warn" data-testid="exec-warn">{{ executorWarn }}</span>
              <span v-if="configCands.unavailable" class="svc-ref-warn" data-testid="exec-cand-unavailable">
                当前配置在这个服务上引用的参与者组合读不到,列不出可用的参与者;保存场景后按调试条件检查。
              </span>
              <span v-if="executorExtraNote" class="svc-ref-warn" data-testid="exec-extra">{{ executorExtraNote }}</span>
              <span v-if="executorDirectHint" class="svc-ref-warn" data-testid="exec-direct-hint">{{ executorDirectHint }}</span>
            </div>
            <!-- 账户行 + 「检查此步」(第三步第三片 · 画布):按顶部的调试条件说清这一步
                 用谁的身份、取得到哪个账户;执行人是参与者时可就地补齐 / 临时调整 -->
            <StepDebugPanel
              v-if="debug"
              :debug="debug"
              :step="currentStep"
              :step-index="activeStepIdx"
              :identity="queryIdentityOf(currentStep)"
              :participant="currentParticipant"
              :scenario-id="scenarioId ?? null"
              :scenario-name="scenarioName"
            />
          </div>
          <!-- 契约降级提示:失败态**可见** + 可点重试入口(SurfaceNotice,与判定面
               同一份呈现)。两种降级形态共用一条 —— 无可用面(下方回落 JSON 编辑)
               与**续用旧面**(树照旧渲染,但契约本次没刷新);后者同样要标出来,
               否则用户把陈旧声明面当成当前的。 -->
          <SurfaceNotice
            v-if="currentFullState === 'failed' && hasEndpointRef(currentStep)"
            kind="degraded"
            :busy="fullRetrying"
            :text="currentFull
              ? '契约刷新失败 — 正显示上次取回的声明面(可能过时)'
              : 'plate 不可达,字段表单暂不可用 — 已降级为 JSON 编辑'"
            @retry="retryCurrentFull"
          />
          <div class="c-form">
            <!-- description 事实源是 plate /full(选定接口的契约描述,拉到即显);
                 step.description 是加入时落草稿的快照(老草稿可能存的是 name 兜底)——
                 展示链 plate 优先,老草稿显示侧自愈 — 只读展示 -->
            <div class="cf-item"><span class="cf-label">description</span>
              <p class="desc-readonly">{{ currentFull?.description || currentStep.description || '—' }}</p>
            </div>

            <!-- IO 重叠页签(Chrome 造型):选中签与下方 io-card 面板连体;
                 内容按 activeIoTab 切,值在 request.body / strategy 数组,
                 切换只切视图不切数据 -->
            <div class="io-tabs" role="tablist">
              <button
                type="button"
                :class="['io-tab', 'req', { active: activeIoTab === 'request' }]"
                role="tab"
                :aria-selected="activeIoTab === 'request'"
                @click="activeIoTab = 'request'"
              >
                Request
                <span v-if="fieldBindings(currentStep).length" class="count">{{ fieldBindings(currentStep).length }}</span>
              </button>
              <button
                type="button"
                :class="['io-tab', 'res', { active: activeIoTab === 'response' }]"
                role="tab"
                :aria-selected="activeIoTab === 'response'"
                @click="activeIoTab = 'response'"
              >
                Response
                <span v-if="currentRespSpecs.length" class="count">{{ currentRespSpecs.length }}</span>
              </button>
            </div>
            <div class="io-card">
            <!-- headers: KV 行编辑。value 支持 ${auth.<alias>.<field>} 模板 —
                 点 ⓘ 从认证列表选(草稿只存引用,token 明文永不进前端),
                 引用徽章提示悬空(alias 不在 /api/auths) -->
            <div v-if="activeIoTab === 'request'" class="cf-item"><span class="cf-label">headers (点 ⓘ 注入 ${auth.&lt;alias&gt;.&lt;field&gt;})</span>
              <div class="hdr-rows">
                <div v-for="(value, key) in stepHeaders(currentStep)" :key="String(key)" class="hdr-row">
                  <!-- key: 常用预设下拉 + allow-create 手输(规范大小写由预设带出) -->
                  <Input
                    :model-value="String(key)"
                    list="canvas-header-keys"
                    placeholder="选择或输入 header"
                    class="hdr-key h-8"
                    @update:model-value="(v) => updateHeaderKey(currentStep, String(key), String(v))"
                  />
                  <datalist id="canvas-header-keys">
                    <option v-for="k in COMMON_HEADER_KEYS" :key="k" :value="k" />
                  </datalist>
                  <Input
                    :model-value="String(value)"
                    placeholder="value (如 ${auth.qa1.token})"
                    class="hdr-val h-8"
                    @update:model-value="(v) => updateHeaderValue(currentStep, String(key), String(v))"
                  />
                  <button type="button" class="c-kv-del hdr-pick" title="选择认证" @click="openAuthPicker(String(key), String(value))">ⓘ</button>
                  <button type="button" class="c-kv-del hdr-pick hdr-var" title="选择变量" @click="openVarPicker(String(key), String(value))">Ⓥ</button>
                  <button type="button" class="c-kv-del" title="删除" @click="removeHeader(currentStep, String(key))">×</button>
                  <div v-for="r in hdrRefs(String(value))" :key="r.raw" class="ref-chip" :class="hdrRefStatus(r)">
                    <span class="ref-chip-dot" />{{ r.raw }}
                    <span v-if="hdrRefStatus(r) === 'dangling'" class="ref-chip-note">
                      {{ r.domain === 'var' ? `变量 ${r.alias} 未注册` : `认证 ${r.alias} 不存在` }}
                    </span>
                  </div>
                </div>
                <button type="button" class="c-add" @click="addHeader(currentStep)">+ 新增 header</button>
              </div>
            </div>
            <!-- 字段状态找回(2026-09-07 §2.2):独立于渲染树挂载 ——
                 全 carry 树空时也须可达(找回入口恰在最需要时不得消失) -->
            <div v-if="activeIoTab === 'request' && fieldSearchCorpus.length" class="cf-item"><span class="cf-label">字段管理</span>
              <FieldStateSearch
                :corpus="fieldSearchCorpus"
                @select="onSearchFieldState"
                @reset="onSearchFieldReset"
              />
            </div>
            <!-- body: 由 plate /full 目录实时驱动渲染树(会话级现拉,非持久快照;
                 §5 值×结构合并:行数跟 body、结构跟目录,carry 不进树) -->
            <div v-if="activeIoTab === 'request' && requestNodes.length" class="cf-item"><span class="cf-label">请求体 (由字段状态目录驱动)</span>
              <div class="field-form-wrap">
                <FieldForm
                  :nodes="requestNodes"
                  :body="currentStep.request?.body || {}"
                  :field-actions="true"
                  :var-choices="referenceVarChoices"
                  :inject-choices="injectVarChoices"
                  :strategy-tags="requestStrategyTags"
                  :injected="requestInjected"
                  :extracted="requestExtracted"
                  :state-control="true"
                  :overlay="fsOf(currentStep)"
                  :query-badges="vsBadges"
                  :query-hint="queryHint"
                  @strategy-jump="onStrategyJump"
                  @update:body="(v: unknown) => { if (currentStep.request) (currentStep.request as Record<string, unknown>).body = v }"
                  @field-extract="(f) => onFieldExtract(f, 'request')"
                  @field-assign="(f, name) => onFieldAssign(f, name)"
                  @field-assert="(f) => onFieldAssert(f, 'request')"
                  @var-insert="onVarInsert"
                  @var-promote="onVarPromote"
                  @field-state="onFieldState"
                  @field-query="onFieldQuery"
                  @registry-mark="onRegistryMark"
                />
                <p class="field-form-hint">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
                  来自 plate <code>/api/endpoint/.../full</code> 的字段状态目录
                  · {{ requestNodes.length }} 个顶层节点 · 行尾下拉切换 form/collapse/carry
                </p>
              </div>
            </div>
            <div v-else-if="activeIoTab === 'request' && currentFullState === 'loading' && hasEndpointRef(currentStep)" class="cf-item"><span class="cf-label">请求体</span>
              <p class="resp-spec-empty">正在从 plate 拉取接口字段契约…</p>
            </div>
            <div v-else-if="activeIoTab === 'request'" class="cf-item">
              <!-- C 组:GET/HEAD 的 body 引擎按 query 参数发,
                   标签随方法切换,不再让用户以为在写请求体 -->
              <!-- D9(登记册,2026-11-23):标签随 projMethod(契约投影优先,
                   步骤自带 method 兜底)响应 —— 契约加载后 GET 标签不再
                   瞬时回落 body 字样误导 -->
              <span class="cf-label">{{ ['GET', 'HEAD'].includes(projMethod || '') ? 'query 参数 (JSON)' : 'body (JSON)' }}</span>
              <textarea
                :value="JSON.stringify(currentStep.request?.body || {}, null, 2)"
                rows="5"
                class="code-input"
                @input="(e) => { if (currentStep.request) currentStep.request.body = parseJson((e.target as HTMLTextAreaElement).value, {}) }"
              ></textarea>
              <!-- 取数失败那一格由上方 SurfaceNotice 统一说明(含重试入口),
                   这里不再复述,免得同一页出现两处同义提示 -->
              <span v-if="currentFullState !== 'failed'" class="hint">提示: 该接口未声明请求字段契约,或 plate 拉取中</span>
            </div>
            <!-- Response 页:/full responses 全状态码契约,只读参考(设计 §3.1)。
                 ☰ 菜单**三项**:提取/断言/加入断言管理(值写入三项仍按域门控
                 不出现 —— 响应侧无从写请求体的值)。三项都域感知 — 响应侧路径
                 一律经 respPathOf → toScratchPath,请求侧见各自 handler 域分流 -->
            <template v-if="activeIoTab === 'response'">
              <div v-if="currentRespSpecs.length" class="resp-specs">
                <div v-for="spec in currentRespSpecs" :key="spec.status" class="resp-spec">
                  <div class="resp-spec-head">
                    <span class="resp-status-badge" :class="spec.status < 400 ? 'ok' : 'err'">{{ spec.status }}</span>
                    <span class="resp-spec-desc">{{ spec.description || '—' }}</span>
                  </div>
                  <!-- P7 渲染一致性:响应契约走树模式(contractTree 模板树,
                       与请求侧同构 — 嵌套容器/容器头角标/☰ 菜单齐平);
                       body=null → 叶值回落 binding.example 只读展示 -->
                  <FieldForm
                    v-if="spec.fields.length"
                    :nodes="spec.nodes"
                    :body="null"
                    :readonly="true"
                    :domain="'response'"
                    :field-actions="true"
                    :assertable="spec.assertable"
                    :strategy-tags="responseStrategyTags"
                    @strategy-jump="onStrategyJump"
                    @field-extract="(f) => onFieldExtract(f, 'response')"
                    @field-assert="(f) => onFieldAssert(f, 'response')"
                    @registry-mark="onRegistryMarkResp"
                  />
                  <p v-else class="resp-spec-empty">该状态码未声明字段契约</p>
                </div>
              </div>
              <p v-else class="resp-spec-empty">该接口未声明响应契约(或拉取中)</p>
              <!-- Type C 查看入口(响应侧,200 契约 schema 差集) -->
              <details v-if="respTypeC.length" class="typec-block">
                <summary>Schema 未绑定字段 ({{ respTypeC.length }})</summary>
                <div v-for="tf in respTypeC" :key="tf.name" class="typec-line">
                  <code>{{ tf.name }}</code>
                  <span class="resp-field-kind">{{ tf.type }}</span>
                  <span class="typec-path">{{ tf.path }}</span>
                </div>
              </details>
            </template>
            </div><!-- /io-card -->

            <!-- 策略区: plate 策略语法 dim 驱动;request/response 共用同一列表
                 (执行序即数组序,不按签页过滤 — 添加即见);失败降级 extract 专用 UI -->
            <div class="cf-item" v-if="strategyKinds.length" label="策略 (request · response 共用)">
              <div class="strategy-area">
                <!-- B1 响应样本:端点无 assertable 时路径只能猜(数组丢 [0] 段)
                     → 粘真实样本解析候选,数组下标天然正确 -->
                <div class="sample-bar">
                  <button type="button" class="sample-toggle" @click="sampleOpen = !sampleOpen">
                    {{ sampleOpen ? '▾' : '▸' }} 响应样本(选填 — 解析路径候选)
                  </button>
                  <div v-if="sampleOpen" class="sample-body">
                    <textarea
                      v-model="sampleText"
                      class="sample-input"
                      rows="4"
                      placeholder='粘贴该步骤的真实响应 JSON,如 {"code":0,"data":{"data":[{"order_id":"BL1"}]}}'
                    />
                    <div class="sample-actions">
                      <button type="button" class="sample-parse" @click="onParseSample">解析路径</button>
                      <span v-if="sampleError" class="sample-error">{{ sampleError }}</span>
                      <span v-else-if="samplePaths.length" class="sample-ok">
                        已解析 {{ samplePaths.length }} 条候选 → 策略路径字段的 ▾ 可选
                      </span>
                    </div>
                  </div>
                </div>
                <StrategyForm
                  v-for="(s, idx) in currentStep.strategy"
                  :key="`${activeStepIdx}-${idx}`"
                  :id="`strategy-card-${idx}`"
                  :strategy="s"
                  :detail="strategyDetail(s)"
                  :start-expanded="idx === justAddedStrategyIdx"
                  :candidates="strategyCandidates(s)"
                  :tag-label="currentTagLabels[idx]"
                  :expand-when="jumpSeq > 0 && idx === jumpTargetIdx"
                  @remove="removeStrategy(currentStep, s)"
                />
                <DropdownMenu>
                  <!-- type="button": 页面有原生 form,无 type 的按钮是 submit -->
                  <DropdownMenuTrigger as-child>
                    <button type="button" class="c-add add-strategy">
                      + 添加策略 ▾
                    </button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="start">
                    <DropdownMenuItem
                      v-for="k in strategyKinds"
                      :key="k.kind"
                      @click="addStrategy(currentStep, k.kind)"
                    >
                      {{ strategyLabelOf(k.kind, k.label) }}<span class="strat-kind-tag">{{ k.kind }}</span>
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </div>
            <div class="cf-item" v-else label="extract (从响应提取变量 → strategy)">
              <div v-for="(ex, j) in extractStrategies(currentStep)" :key="j" class="extract-row c-kv-row">
                <Input
                  :model-value="ex.target"
                  @update:model-value="(v) => (ex.target = String(v))"
                  placeholder="变量名 (target)"
                  class="h-8 w-[8.125rem]"
                />
                <span class="c-kv-sep">←</span>
                <Input
                  :model-value="ex.expression"
                  @update:model-value="(v) => (ex.expression = String(v))"
                  placeholder="$.data.orderId"
                  class="ex-path h-8"
                />
                <button type="button" class="c-kv-del" @click="removeExtract(currentStep, ex)">×</button>
              </div>
              <button type="button" class="c-add add-extract" @click="addExtract(currentStep)">
                + 添加 extract
              </button>
            </div>
          </div>
        </div>
        <div v-else class="fields-empty">
          <svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <polyline points="14 2 14 8 20 8"/><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
          </svg>
          <p>选一个 step 编辑</p>
          <p class="muted">或在左侧添加新 step</p>
        </div>
      </main>

      <!-- ③ 信息面板(拆分为独立卡堆: step 信息 / 变量注册表 / 常量池,
           间隔 12px 对齐 .three-col 功能块节奏) -->
      <aside class="col-info col-stack">
        <div class="col info-card">
          <div class="col-head">
            <h3>step 信息</h3>
          </div>
          <div v-if="currentStep" class="info-body">
            <!-- C 组去重:HTTP(method/path)与 service 已由
                 中栏步骤头承载,右栏复述只会两处不同步(锚点步骤 path 已
                 剥离,右栏显示"—"造成"中栏有右栏无"的矛盾)—— 删除。 -->
            <div class="info-block">
              <div class="info-k">kind</div>
              <div class="info-v"><span class="badge">{{ inferProtocol(currentStep) }}</span></div>
            </div>
            <div class="info-block">
              <div class="info-k">enabled</div>
              <div class="info-v">
                <span :class="['status-pill', currentOrch?.enabled ? 'on' : 'off']">
                  {{ currentOrch?.enabled ? '✓ 启用' : '✗ 禁用' }}
                </span>
              </div>
            </div>
            <!-- 右栏按签页分流(设计 §3.4):Request 页请求侧统计;
                 Response 页响应契约(全状态码,含 ✓ 标)。
                 需求1:extracts 信息块已删 — 策略信息迁到字段行角标 -->
            <template v-if="activeIoTab === 'request'">
              <div class="info-block">
                <div class="info-k">请求侧</div>
                <div class="info-v">
                  <span class="badge">{{ fieldBindings(currentStep).length }} 字段</span>
                  <span class="badge">{{ Object.keys(stepHeaders(currentStep) || {}).length }} headers</span>
                </div>
              </div>
            </template>
            <template v-else>
              <!-- 响应契约:全状态码(升级自旧"响应字段 (200)"块) -->
              <div v-if="currentRespSpecs.length" class="info-block">
                <div class="info-k">响应契约 (全状态码)</div>
                <div class="info-v">
                  <div v-for="spec in currentRespSpecs" :key="spec.status" class="resp-contract-group">
                    <span class="resp-status-badge" :class="spec.status < 400 ? 'ok' : 'err'">{{ spec.status }}</span>
                    <div class="resp-contract-fields">
                      <div v-for="rf in spec.fields" :key="rf.name" class="resp-field-line">
                        <code>{{ rf.name }}</code>
                        <span v-if="spec.assertable.includes(rf.path)" class="assertable-mark" title="可断言字段">✓</span>
                        <span class="resp-field-kind">{{ rf.ui_kind }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </template>
          </div>
          <div v-else class="info-empty muted">无选中 step</div>
        </div>

        <!-- 变量注册表(#1 变量工作台):从 ③ 配置步迁入 — 变量的生产与
             消费都发生在本页,就近总览;草稿级数据,无选中 step 也常驻 -->
        <VariableRegistryPanel
          :steps="local"
          :config-vars="(draftStore.draft?.definition?.config?.vars as Record<string, unknown> | undefined)"
        />

        <!-- 常量池(编排页常驻;必须保持 aside 最后一个子元素,F12) -->
        <ConstantPoolPanel
          :entries="constantsStore.entries"
          @seed-var="(n: string, s: Record<string, unknown>) => emit('seedVar', n, s)"
        />
      </aside>
    </div>

    <!-- 认证选择器(headers value 注入 ${auth.<alias>.<field>})。
         步骤服务有身份条目时预填该条目凭证(配套方案 §1.1;registry
         起别名携带条目名 slot 兼容键,账户在凭证管理按条目装载) -->
    <AuthSelectorModal
      v-if="authPickerOpen"
      v-model="authPickerOpen"
      :auths="auths"
      :preselect-alias="authPickerPreselect"
      :origin-note="authPickerBound ? `${authPickerBound.aliasName} 的条目 ${authPickerBound.slot}(可改选)` : null"
      @select="onAuthPicked"
    />
    <!-- 变量选择器(headers value 注入 ${var.<name>},#3) -->
    <VarSelectorModal
      v-if="varPickerOpen"
      v-model="varPickerOpen"
      :entries="varRegistryEntries"
      @select="onVarPicked"
    />
    <!-- 动态取数源选择器(§7 一查多填):行集/列序/降级态/参数面由 Canvas 拉取后
         传入,选择器只做呈现与本地过滤。一次取数操作的全过程(点按钮 → 等视图
         索引 → 参数面 → 拉行集 → 选行前核对归属)的时序在 useValueSourceQuery 里 -->
    <ValueSourcePicker
      v-if="vsQuery.state.open"
      :model-value="vsQuery.state.open"
      :view="vsQuery.state.group?.view ?? ''"
      :label="vsQuery.state.label"
      :columns="vsQuery.state.columns"
      :rows="vsQuery.state.rows"
      :truncated="vsQuery.state.truncated"
      :fetched-at="vsQuery.state.fetchedAt"
      :stale="vsQuery.state.stale"
      :loading="vsQuery.state.loading"
      :error="vsQuery.state.error"
      :param-fields="vsQuery.state.paramFields"
      :param-prefill="vsQuery.state.paramPrefill"
      @update:model-value="onVsToggle"
      @select="onVsSelect"
      @refresh="vsQuery.refresh()"
      @query="vsQuery.query"
      @back-params="vsQuery.clearError()"
    />

    <!-- 就地新增参与者:只填键与显示名;服务 = 当前步骤的服务,标签按规则生成并预览。
         声明经 update:participants 交给父级写进 config.participants -->
    <Dialog :open="execOpen" @update:open="execOpen = $event">
      <DialogContent class="max-w-[28rem]">
        <DialogHeader>
          <DialogTitle data-testid="exec-dlg">新增参与者 · 服务 {{ execService || '(未选)' }}</DialogTitle>
        </DialogHeader>
        <p class="exec-dlg-hint">
          参与者是场景里的业务角色(如制单人、审核人)。这个参与者在服务
          <b>{{ execService }}</b> 上的认证标签按「p-键-服务」生成,选中后这一步的请求头引用它;
          它绑定到哪个身份条目在执行配置里定 —— 绑定之前这一步跑不了。
        </p>
        <div class="exec-dlg-form">
          <div class="exec-dlg-row">
            <span>键</span>
            <Input v-model="execForm.key" class="h-8" placeholder="如 creator(字母开头,不含连字符)"
                   data-testid="exec-dlg-key" @update:model-value="execError = ''" />
          </div>
          <div class="exec-dlg-row">
            <span>显示名</span>
            <Input v-model="execForm.display" class="h-8" placeholder="如 制单人(空 = 用键)"
                   data-testid="exec-dlg-display" />
          </div>
          <p v-if="execKeyOk && execService" class="exec-dlg-preview" data-testid="exec-dlg-preview">
            认证标签:{{ execLabel }}
          </p>
          <p v-if="execError" class="exec-dlg-err" data-testid="exec-dlg-err">{{ execError }}</p>
        </div>
        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" data-testid="exec-dlg-cancel" @click="execOpen = false">取消</Button>
          <Button type="button" data-testid="exec-dlg-ok" @click="submitExecDialog">新增并选中</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- 从当前配置选人(改造计划 S07;收敛稿 §2.2 第 3 条):确认参与者键、可起显示名。
         确定只把「这一位参与者 × 本服务」写进场景声明,映射留在配置里;取消不写。 -->
    <Dialog :open="pickOpen" @update:open="pickOpen = $event">
      <DialogContent class="max-w-[28rem]">
        <DialogHeader>
          <DialogTitle data-testid="exec-pick">从配置选人 · 服务 {{ execService || '(未选)' }}</DialogTitle>
        </DialogHeader>
        <p class="exec-dlg-hint">
          配置 <b>{{ currentConfigName }}</b> 里,参与者 <b>{{ pickForm.key }}</b> 在这个服务上指向身份条目
          <b>{{ pickForm.identity }}</b>。确定后场景只声明「这位参与者 × 这个服务」—— 映射留在配置里,
          不复制进场景;步骤的请求头引用标签 <b>{{ pickLabel }}</b>。实际用哪个账户、能否登录,要保存场景后才能检查。
        </p>
        <div class="exec-dlg-form">
          <div class="exec-dlg-row">
            <span>键</span>
            <span class="exec-pick-key" data-testid="exec-pick-key">{{ pickForm.key }}</span>
          </div>
          <div class="exec-dlg-row">
            <span>显示名</span>
            <Input v-model="pickForm.display" class="h-8" placeholder="如 制单人(空 = 用键)"
                   data-testid="exec-pick-display" @update:model-value="pickError = ''" />
          </div>
          <p class="exec-dlg-preview" data-testid="exec-pick-preview">认证标签:{{ pickLabel }}</p>
          <p v-if="pickError" class="exec-dlg-err" data-testid="exec-pick-err">{{ pickError }}</p>
        </div>
        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" data-testid="exec-pick-cancel" @click="pickOpen = false">取消</Button>
          <Button type="button" data-testid="exec-pick-ok" @click="submitPickDialog">声明并选中</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { toast } from '@/utils/toast'
import type { ConfigCandidate } from '@/utils/config-candidates'
import draggable from 'vuedraggable'
import CaseComposerCatalog from './CaseComposerCatalog.vue'
import SurfaceNotice from './SurfaceNotice.vue'
import FieldForm from './FieldForm.vue'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import FieldStateSearch from './FieldStateSearch.vue'
import StrategyForm from './StrategyForm.vue'
import VariableRegistryPanel from './VariableRegistryPanel.vue'
import ConstantPoolPanel from './ConstantPoolPanel.vue'
import AuthSelectorModal from '../AuthSelectorModal.vue'
import VarSelectorModal from './VarSelectorModal.vue'
import ValueSourcePicker from './ValueSourcePicker.vue'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { useScenarioComposerStore } from '@/stores/scenario-composer'
import { useConstantsStore } from '@/stores/constants'
import { deriveVarRegistry } from '@/utils/var-registry'
import {
  listStrategyKinds, getStrategyKindFull, resolveResponsePaths,
  validateEndpointFieldStates,
} from '@/api/scenario-composer'
import { listAliases, listAllAliases, type ServiceAliasRow } from '@/api/service-aliases'
import type { AuthDraftView } from '@/types/scenario-composer'
import { getBindings as getCarryBindings, getDefaults as getCarryDefaults } from '@/api/carry'
import { fetchQueryViewIndex, fetchQueryViewRows } from '@/api/query-views'
import type { QueryViewIndexEntry } from '@/api/query-views'
import { parseTplRefs, refStatus } from '@/utils/tpl-refs'
import type { TplRef } from '@/utils/tpl-refs'
import { AUTH_REF_WHERE_LABEL, wholeAuthName } from '@/utils/auth-refs'
import { sameRefs, useValueSourceQuery } from '@/composables/useValueSourceQuery'
import {
  danglingDirectOf, describeSite, directIdentityOf, executorStampOf, isExecutorSite,
  participantServiceMismatch, setStepExecutor, stepExecutorOf, wrongServiceRefs,
  type DirectStatus, type StepExecutor,
} from '@/utils/step-executor'
import {
  PARTICIPANT_KEY_RE, participantsOnService, participantAddError, labelOwners,
  participantLabelFor, withParticipantService,
} from '@/utils/participants'
import type { ScenarioParticipant } from '@/types/plate'
import { deepDefaults, setByPath } from '@/utils/jsonpath'
import { toScratchPath } from '@/utils/scratch-path'
import { strategyLabelOf } from '@/utils/strategy-labels'
import {
  assertablePaths, buildTree, carryPaths, cascadeIncrements, containerSurface,
  contractTree, extraSurfaceBindings, formBindings,
  groupValueSources, iterFlat, leafSurface, prefillBindings, responseBindings,
  searchCorpus, toTemplatePath,
} from '@/utils/declarations'
import type { FieldTreeNode, ValueSourceGroup } from '@/utils/declarations'
import { deriveBase } from '@/utils/service-alias'
import { loadCatalogServiceNames, loadCatalogSystemByService } from '@/utils/catalog-services'
import { listAll } from '@/api/auth_sessions'
import { pickAccountLikeBackend } from '@/utils/identityResolve'
import {
  endpointFullState, ensureEndpointFull, getEndpointFull,
} from '@/composables/useEndpointFull'
import { carryHint } from '@/utils/carry-hint'
import type { CarrySource, CarryValues } from '@/utils/carry-hint'
import type {
  StepView, IOFieldBinding, EndpointFullView,
  StrategyView, StrategyKindView, StrategyKindDetailView, FieldState,
  ServiceScopeRef,
} from '@/types/plate'
import type { Extract } from '@/types/m2'
import { stepCall, stepEndpointId, stepHeaders, stepService, stepMethod, stepPath } from '@/types/plate'
import { useEndpointProjection } from '@/composables/useEndpointProjection'
import StepDebugPanel from './StepDebugPanel.vue'
import type { ComposerDebug } from '@/composables/useComposerDebug'
import type { QueryBadge, QueryHint, StepDebugStatus } from '@/utils/composerDebug'
import type { Orchestration, StepOrchestration } from '@/types/scenario-composer'
import type { RegistryMark } from '@/types/assertion-registry'
import { parseJson } from '../../utils/json'

const props = defineProps<{
  steps: StepView[]
  orchestration: Orchestration
  /** 已保存场景的 scenarioId(01-04 查询上下文通道);未保存草稿
   *  /composer/new 传 null —— 不带上下文,后端提示先保存再查。 */
  scenarioId?: string | null
  /** 场景服务声明 dict(config.services)—— 别名下拉/双写消费(spec §1.4) */
  services?: Record<string, string>
  /** 跨路由跳转消费(spec §5.3 期望列头→断言卡):挂载后一次性切步+定位 */
  focusJump?: { stepIdx: number; strategyIdx: number } | null
  /** M4:字段状态增量(payload.ui.fieldStates,按步骤位置索引)——
   *  field_states 已出 step,Canvas 是唯一写入方(§3.1 稀疏增量)。 */
  fieldStates?: Record<string, Record<string, FieldState>>
  /** M1(6.1):系统 → 场景声明的修订(meta.plate)—— 投影/契约按
   *  生效修订读取;缺省 working(未声明/旧场景)。 */
  plateRefOf?: (system: string) => string
  /** W11 三态:系统 → plate | external | unknown(后端 classify 读面,
   *  CaseComposer 按锚定系统集拉取;未拉到/未命中按 plate 展示,
   *  不让读面故障变成整列红)。 */
  serviceKinds?: Record<string, 'plate' | 'external' | 'unknown'>
  /** 身份草稿名(将登记):悬空判定已知集 = 注册表 ∪ 待保存草稿名 */
  authDrafts?: AuthDraftView[]
  /** 服务范围(config.service_scope):实例引用 {service, envId}
   *  (envId 必填,服务级引用已退役);步骤下拉的收敛域 = 范围实例下
   *  的身份条目 ∪ 服务级键 ∪ 步骤引用键。 */
  serviceScope?: ServiceScopeRef[]
  /** 参与者声明(config.participants):步骤「执行人」下拉的候选;标签也进
   *  悬空判定的已知集(声明的标签不是悬空引用)。 */
  participants?: ScenarioParticipant[]
  /** 画布顶部的调试条件(第三步第三片 · 画布,台账 §3.154):取数请求带它、
   *  逐步的缺项标识 / 账户行 / 取数旁「将用谁」都从它读。宿主没给(或未保存
   *  场景)= 没有调试条件,取数与此前一致 */
  debug?: ComposerDebug | null
  /** 场景名(抽屉里可复制的问题摘要用;可选) */
  scenarioName?: string
}>()
const emit = defineEmits<{
  'update:steps': [StepView[]]
  'update:orchestration': [Orchestration]
  'update:fieldStates': [Record<string, Record<string, FieldState>>]
  /** 内联创建别名双写的声明面(config.services 整表替换) */
  'update:services': [Record<string, string>]
  /** 就地新增参与者(config.participants 整表替换;父级落 config) */
  'update:participants': [ScenarioParticipant[]]
  'varPromote': [name: string, value: unknown]
  'seedVar': [name: string, spec: Record<string, unknown>],
  /** 加入断言管理标记(spec v3 §5):FieldForm registryMark → **按域**组装
   *  上抛(请求侧落注入地址,响应侧落断言目标),CaseComposer 落
   *  registry.entries(registry 住在编排器层) */
  'registryAdd': [mark: RegistryMark]
  /** 三级收敛:下拉「管理服务范围…」→ 父级切配置页(scope 收敛面) */
  'manageScope': []
}>()

const local = reactive<StepView[]>([...(props.steps || [])])
// M4:字段状态增量本地镜像(payload.ui.fieldStates,键 = 步骤位置字符串)
const fsMap = reactive<Record<string, Record<string, FieldState>>>(
  { ...(props.fieldStates || {}) })

function _syncFs(): void {
  emit('update:fieldStates', { ...fsMap })
}

/** fsMap 整表替换 + 上抛(remove/copy/reorder 的
 *  位置重映射与外部回流共用;reactive 对象不能整体换引用,原地清灌)。 */
function _replaceFs(next: Record<string, Record<string, FieldState>>): void {
  for (const k of Object.keys(fsMap)) delete fsMap[k]
  Object.assign(fsMap, next)
  _syncFs()
}

// 外部 fieldStates 回流(fsMap 此前 init-only 单向镜像):父级保存后
// 水化(同请求顺带 ui.fieldStates)等外部写入灌回本地镜像;回环抑制
// = 本组件 _syncFs 上抛后父级原样回传(内容相等)不再灌回。deep:
// 父级若**原地改同一对象**(不换引用)也要触发 —— 浅层 watch 只盯
// 引用是潜伏漏配。
watch(() => props.fieldStates, (incoming) => {
  const inc = (incoming || {}) as Record<string, Record<string, FieldState>>
  const keys = new Set([...Object.keys(fsMap), ...Object.keys(inc)])
  let changed = false
  for (const k of keys) {
    if (JSON.stringify(fsMap[k] ?? null) !== JSON.stringify(inc[k] ?? null)) {
      changed = true
      break
    }
  }
  if (changed) _replaceFs({ ...inc })
}, { deep: true })

/** W11 三态徽标(与 W5/W7 判定链同口径):
 *  锚定步骤(有 endpoint)→ 系统受管:meta.plate[sys] 有值 = 「钉修订
 *  <ref>」;无/working = 「当前规格」(预览执行,不计入库标准)。
 *  无锚步骤 → 按 call.service 三态:external = 「外部别名·legacy(ext: 已退役)」(独立
 *  分桶,不计入库分母);unknown = 「未接入」(保存另有告警);plate
 *  (受管服务裸用)/无调用 → 不出徽标。 */
function stepVersionBadge(step: StepView): { cls: string; text: string } | null {
  const eid = stepEndpointId(step)
  if (eid) {
    const sys = eid.split('.')[0]
    if (!sys) return null
    const ref = props.plateRefOf?.(sys) || 'working'
    if (ref === 'working' || !ref) {
      return { cls: 'v-working', text: '当前规格' }
    }
    return { cls: 'v-pinned', text: `钉修订 ${ref}` }
  }
  const svc = stepService(step)
  if (!svc) return null
  const kind = props.serviceKinds?.[svc]
  if (kind === 'external') return { cls: 'v-external', text: '外部别名·legacy(ext: 已退役)' }
  if (kind === 'unknown') return { cls: 'v-unknown', text: '未接入' }
  return null
}

/** step → 该步的字段状态增量(按 local 里的位置索引)。 */
function fsOf(step: StepView | undefined): Record<string, FieldState> {
  if (!step) return {}
  const i = local.indexOf(step)
  return i >= 0 ? (fsMap[String(i)] || {}) : {}
}
const orch = reactive<Orchestration>(
  props.orchestration || { steps: [], resourceMeta: {} }
)
const activeStepIdx = ref(0)
const subView = ref<null | 'catalog'>(null)
const adding = ref(false)
/**
 * IO 双签卡片当前签页(request=请求体编辑 / response=响应契约参考)。
 * 切 step 重置回 request(设计 §3.1);值都在 request.body/strategy 数组,
 * 切换只切视图不切数据。
 */
const activeIoTab = ref<'request' | 'response'>('request')

const currentStep = computed(() => local[activeStepIdx.value])
const currentOrch = computed<StepOrchestration | undefined>(() => orch.steps[activeStepIdx.value])

/** plate Step 无顶层协议 kind;从 call 形状推断展示标签 (http/...) */
function inferProtocol(step: StepView | undefined): string {
  if (stepMethod(step)) return (stepCall(step) as any)?.protocol ?? 'http'
  return 'step'
}

/** 当前 step 的请求目录(**纯缓存读**:目录按 endpoint_id 由本文件的预拉
 *  取回,不读持久化快照;step.request?.fields_meta 不作数据源 — 退场记录见
 *  docs/adr/0003)。读缓存(getEndpointFull)即建立响应依赖:回填后树
 *  自动重算。 */
function stepDecls(step: StepView | undefined) {
  const eid = stepEndpointId(step)
  if (!eid) return undefined
  return getEndpointFull(eid, refOfStep(step))?.request?.declarations
}

/** 请求表单面平铺投影(解析态 != carry,先序)— reqTypeC 差集/描述
 *  索引消费;渲染树走 requestNodes(buildTree 值×结构合并,§5)。 */
function fieldBindings(step: StepView | undefined): IOFieldBinding[] {
  return formBindings(stepDecls(step), fsOf(step))
}

/** 请求体渲染树(§5.1 三输入:目录 + 意图 field_states + 值 body)。
 *  行数跟 body、结构跟目录;carry 不进树(值表整包注入零感知)。 */
const requestNodes = computed<FieldTreeNode[]>(() => {
  const step = currentStep.value
  return buildTree(stepDecls(step), fsOf(step), step?.request?.body)
})

/** 字段找回搜索语料(2026-09-07 §2.1):全量目录含 carry(carry 正是
 *  搜索语料,09-05 §5.4);仅请求签挂载(响应面 state 无视)。 */
const fieldSearchCorpus = computed(() =>
  searchCorpus(stepDecls(currentStep.value), fsOf(currentStep.value)))

// M4/4.8:binding 只读展示(method/path 模板)经投影查询 —— call 不存
// 派生字段;存量步的 call.method/path 仅作拉取失败时的显示兜底。
/** 步骤所属系统的声明修订(M1)。 */
function refOfStep(step: StepView | undefined): string | undefined {
  const eid = stepEndpointId(step)
  if (!eid) return undefined
  return props.plateRefOf?.(eid.split('.')[0])
}
const { proj: currentProj, refresh: refreshProj } = useEndpointProjection(
  () => stepEndpointId(currentStep.value),
  () => refOfStep(currentStep.value))
watch(() => stepEndpointId(currentStep.value), () => { void refreshProj() }, { immediate: true })
const projMethod = computed(() =>
  currentProj.value?.method || stepMethod(currentStep.value))
const projPath = computed(() =>
  currentProj.value?.path || stepPath(currentStep.value))

/** 投影 path 模板里的占位符名(如 /order/{orderId} → orderId)。 */
const pathParamNames = computed<string[]>(() => {
  const tpl = currentProj.value?.path || stepPath(currentStep.value) || ''
  return [...tpl.matchAll(/\{([A-Za-z0-9_]+)\}/g)].map((m) => m[1])
})

function setPathParam(name: string, value: string): void {
  const step = currentStep.value
  const call = stepCall(step)
  if (!call) return
  const params = { ...(call.path_params ?? {}) } as Record<string, string>
  if (value) params[name] = value
  else delete params[name]
  if (Object.keys(params).length) call.path_params = params
  else delete call.path_params
}

/** step 是否携带接口身份引用(决定 loading/failed 占位是否适用) */
function hasEndpointRef(step: StepView | undefined): boolean {
  return !!stepEndpointId(step)
}

/** strategy 里提取 extract 变体 */
function extractStrategies(step: StepView | undefined): Extract[] {
  if (!step?.strategy) return []
  return step.strategy.filter((s): s is Extract => s.kind === 'extract')
}
function addExtract(step: StepView) {
  step.strategy.push({
    kind: 'extract', expression: '', target: '',
    // scope=step 只写本 step scratch(step 结束清),跨步消费必死;
    // 手动入口默认 scenario promote(#8)
    scope: 'scenario', required: true,
  })
}
function removeExtract(step: StepView, ex: Extract) {
  const idx = step.strategy.indexOf(ex)
  if (idx >= 0) step.strategy.splice(idx, 1)
}

// ── 策略区(plate 语法 dim 驱动) ─────────────────────────────────
// kinds 加载失败 → strategyKinds 留空 → 模板降级到上方 extract 专用 UI。

const strategyKinds = ref<StrategyKindView[]>([])
/** detail 按 kind 懒加载 + 会话级缓存(语法全局不变)。ref 包对象 → 命中后模板自动重渲染 */
const strategyDetailCache = ref<Record<string, StrategyKindDetailView>>({})
/** 刚通过"添加策略"下拉新建的实例下标(渲染为展开引导填写);-1 = 无 */
const justAddedStrategyIdx = ref(-1)
// 切 step 时清"刚添加"标记(下标在新 step 语境无意义,防误展开);签页回 request
watch(activeStepIdx, () => { justAddedStrategyIdx.value = -1; jumpTargetIdx.value = -1; activeIoTab.value = 'request' })

/** 步骤流视口跟随(6 卡滚动视口):选中/增删后选中卡滚入可视区
 *  (nearest — 已可见则不动,新增末卡/删除收紧时兜住选中项)。
 *  jsdom 无 scrollIntoView → 可选调用,挂载级测试零桩也稳。 */
const stepListRef = ref<HTMLElement | null>(null)
watch([activeStepIdx, () => local.length], ([idx]) => {
  void nextTick(() => {
    stepListRef.value?.querySelectorAll('.step-row')[idx]
      ?.scrollIntoView?.({ block: 'nearest' })
  })
})

async function loadStrategyKinds() {
  try {
    strategyKinds.value = await listStrategyKinds()
  } catch {
    // 降级:模板 v-if 落到 extract 专用 UI,不阻塞编排
  }
}
async function ensureStrategyDetail(kind: string): Promise<StrategyKindDetailView | undefined> {
  if (strategyDetailCache.value[kind]) return strategyDetailCache.value[kind]
  try {
    const d = await getStrategyKindFull(kind)
    strategyDetailCache.value = { ...strategyDetailCache.value, [kind]: d }
    return d
  } catch {
    return undefined
  }
}
/** 渲染期同步取 detail(缓存未命中返回 placeholder 并触发懒加载,完成后响应式刷新) */
function strategyDetail(s: StrategyView): StrategyKindDetailView {
  const hit = strategyDetailCache.value[s.kind!]
  if (hit) return hit
  void ensureStrategyDetail(s.kind!)
  return { kind: s.kind!, label: s.kind!, phase: 'verifying', fields: [], base_fields: [] }
}

async function addStrategy(step: StepView, kind: string) {
  const d = await ensureStrategyDetail(kind)
  if (!d) {
    toast.error(`拉取策略 ${kind} 结构失败, 请重试`)
    return
  }
  // 骨架 = {kind 判别字段 + 按 detail.fields 的 default 展开}
  const inst: Record<string, unknown> = { kind }
  for (const f of d.fields) {
    if (f.default !== null && f.default !== undefined) inst[f.name] = f.default
  }
  step.strategy.push(inst as unknown as StrategyView)
  // 新实例引导填写 → 展开(仅最新的;预填/加载的保持折叠降噪)
  justAddedStrategyIdx.value = step.strategy.length - 1
}

function removeStrategy(step: StepView, s: StrategyView) {
  const idx = step.strategy.indexOf(s)
  if (idx >= 0) step.strategy.splice(idx, 1)
}

// ── headers KV 行 + 认证引用(模式照搬 EditableStepCard 成熟实现) ────
// headers 本就是 Record<string, string>;KV 行只是编辑形态,草稿/导出形状不变。

/** key 预设:标准头 + 内网网关/链路追踪高频头。下拉即选(规范大小写),
 *  自定义 key 走 el-select filterable+allow-create 手输,不锁死清单。 */
const COMMON_HEADER_KEYS = [
  'Authorization', 'Content-Type', 'Accept', 'Accept-Encoding', 'Accept-Language',
  'User-Agent', 'Cache-Control', 'Connection', 'Host', 'Origin', 'Referer', 'Cookie',
  'X-Request-ID', 'traceparent', 'X-Forwarded-For', 'X-Real-IP', 'X-API-Key', 'X-Trace-Id',
]

/** 条目表单份:ⓘ 选择器/悬空徽章共用(与 registeredAliases 同源,
 *  拉取只在 registeredAliases 一处)。 */
const auths = computed(() => registeredAliases.value)
const authPickerOpen = ref(false)
const authPickerKey = ref<string | null>(null)
const authPickerVal = ref<string | null>(null)
const authPickerStep = ref<StepView | null>(null)
/** 打开选择器时定格的步骤服务绑定(配套方案 §1.1 预填源)。 */
const authPickerBound = ref<BoundCredential | null>(null)

/** 预填身份条目(registry:绑定携带的条目名即 ${auth.X} 的 X 域;
 *  条目表里存在才预填,找不到 → null,选择器无预填,不阻塞手工选)。 */
const authPickerPreselect = computed(() => {
  const b = authPickerBound.value
  if (!b) return null
  return auths.value.some((a) => a.aliasName === b.slot) ? b.slot : null
})

function addHeader(step: StepView) {
  const h = (stepCall(step) as any).headers = stepHeaders(step)
  let k = 'X-Header'
  while (k in h) k += '1'
  h[k] = ''
}
function removeHeader(step: StepView, key: string) {
  delete (stepCall(step) as any)?.headers?.[key]
}
function updateHeaderKey(step: StepView, oldKey: string, newKey: string) {
  const _hdrs = stepHeaders(step); if (oldKey === newKey || !_hdrs) return
  const v = _hdrs[oldKey]
  delete _hdrs[oldKey]
  _hdrs[newKey] = v ?? ''
}
function updateHeaderValue(step: StepView, key: string, value: string) {
  const _h2 = stepHeaders(step); if (_h2) _h2[key] = value
}

/**
 * 打开选择器时记 key + 当时 value。key 在弹窗期间可能被改名
 * (rename 是 delete+set,弹窗里拿不到新 key),所以落注入时:
 * key 仍在 → 注入该 key;key 没了 → 找 value 等于当时 value 的唯一行。
 */
function openAuthPicker(key: string, value: string) {
  authPickerStep.value = currentStep.value ?? null
  if (!authPickerStep.value) return
  authPickerKey.value = key
  authPickerVal.value = value
  authPickerBound.value = boundCredentialFor(authPickerStep.value)
  authPickerOpen.value = true
}
/** 头部注入共用:按 key(或唯一 value 定位)写入模板串。 */
function injectHeaderTpl(
  headers: Record<string, string> | undefined,
  key: string | null,
  val: string | null,
  tpl: string,
): void {
  if (!headers) return
  if (key && key in headers) {
    headers[key] = tpl
  } else {
    // key 被改:按当时 value 定位(唯一匹配才注入,防误写)
    const hits = Object.entries(headers).filter(([, v]) => v === val)
    if (hits.length === 1) headers[hits[0][0]] = tpl
  }
}

function onAuthPicked(tpl: string) {
  injectHeaderTpl(stepHeaders(authPickerStep.value), authPickerKey.value, authPickerVal.value, tpl)
  authPickerKey.value = null
  authPickerVal.value = null
  authPickerStep.value = null
}

/** header value 的引用徽章数据(auth + var 两域;var 为 #3 增) */
function hdrRefs(value: string): TplRef[] {
  return parseTplRefs(value).filter((r) => r.domain === 'auth' || r.domain === 'var')
}

/** 徽章悬空判定:auth 对 /api/auths 列表,var 对注册表(数据集列运行期
 *  注入,不在编辑期注册表 — 悬空提示核对拼写,不硬阻断) */
function hdrRefStatus(ref: TplRef): 'ok' | 'dangling' {
  if (ref.domain === 'var') {
    return varRegistryEntries.value.some((e) => e.name === ref.alias) ? 'ok' : 'dangling'
  }
  return refStatus(ref, authAliases.value)
}

// ── 变量选择器(#3):Ⓥ 从注册表选 ${var.<name>},不手打 ─────────────
// 注册表 = 共享 vars(config) + 全部 step 的 extract;config 来自共享
// draft store(CaseComposer watch 同步,含本页未编辑的最新值)。
const draftStore = useScenarioDraftStore()
const composerStore = useScenarioComposerStore()
const constantsStore = useConstantsStore()
const varPickerOpen = ref(false)
const varPickerKey = ref<string | null>(null)
const varPickerVal = ref<string | null>(null)

const varRegistryEntries = computed(() =>
  deriveVarRegistry(local, (draftStore.draft?.definition?.config?.vars as Record<string, unknown> | undefined)).entries)

// ── 字段动作菜单(#4/#5 变量工作台):子列表分流 + 快捷策略骨架 ──────

/** 引用子列表:仅 config/数据集出身(${var.x} 静态展开的合法来源) */
const referenceVarChoices = computed(() =>
  varRegistryEntries.value.filter((e) => e.origin === 'config'))

/**
 * 注入子列表:仅 extract 出身($.name 运行期语域的唯一入口是 assign)。
 * 时序门控:产出步 ≥ 当前步 → disabled(after_request 产出 vs
 * before_request 消费,同 step 不可用)。
 */
const injectVarChoices = computed(() => {
  const cur = activeStepIdx.value
  return varRegistryEntries.value
    .filter((e) => e.origin === 'extract')
    .map((e) => ({ ...e, disabled: (e.stepIdx ?? 0) >= cur }))
})

/**
 * 响应侧字段 → scratch 域路径(提取/断言共用):响应树与绑定面同源
 * (模板路径),字段自带的就是确定地址;运行时样本(resolve-paths,
 * 数组天然带 [idx])按字段名结尾命中时优先 — 比模板路径更贴近运行期
 * 真实形态。数组容器取整容器引用(元素级下标编排期不可知,模板态是
 * 接受的设计)。
 */
function respPathOf(f: IOFieldBinding): string {
  const sampleHit = samplePaths.value.find((p) => pathEndsWithField(p, f.name))
  return toScratchPath(sampleHit ?? f.path)
}

/**
 * 请求侧字段 → 响应断言位(仅断言用;请求侧提取走 requestBodyTargetOf
 * 取发出的请求体)。请求字段自身路径是请求域的,只能按字段名找响应
 * 断言位,且只信 plate 解析,不猜:
 * ① 运行时样本按字段名结尾 ② 字段路径恰好 ∈ assertable(同名同位)
 * ③ 惯例形状 $.data.<名>/$.<名> ④ 无命中 ''(宁空勿错 — B1c)
 */
function respPathByName(f: IOFieldBinding): string {
  const sampleHit = samplePaths.value.find((p) => pathEndsWithField(p, f.name))
  if (sampleHit) return toScratchPath(sampleHit)
  if (currentAssertable.value.includes(f.path)) return toScratchPath(f.path)
  const assertableHit = currentAssertable.value.find(
    (p) => p === `$.data.${f.name}` || p === `$.${f.name}`
  )
  if (assertableHit) return toScratchPath(assertableHit)
  return ''
}

/** plate 域路径是否以字段名结尾:$.a.b / $.a['b'] / $.a[0]['b'] */
function pathEndsWithField(p: string, fieldName: string): boolean {
  const escaped = fieldName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(?:\\.|\\[')${escaped}(?:'\\])?$`).test(p)
}

/**
 * 菜单"提取该字段"(域感知):request 侧提取**本步发出的请求体字段**
 * (EXTRACTING 时 scratch 已有 call.request.body — 整容器提出/下一步注入
 * 复用的既定工作流),表达式确定 = requestBodyTargetOf(与 assign target
 * 同源);response 侧走 respPathOf。target=字段名,scope=scenario。
 */
function onFieldExtract(f: IOFieldBinding, domain: 'request' | 'response') {
  if (!currentStep.value) return
  currentStep.value.strategy.push({
    kind: 'extract',
    target: f.name,
    expression: domain === 'request' ? requestBodyTargetOf(f.path) : respPathOf(f),
    scope: 'scenario',
    required: true,
  })
  justAddedStrategyIdx.value = currentStep.value.strategy.length - 1
}

/**
 * assign target 派生(单一真源,修轮 R1):`$.call.request.body` + 字段 rel 路径。
 * 根 list(Task 10)`$[0].sku` 剥后 rel 以 `[` 开头 → 前缀直拼无点
 * (`$.call.request.body[0].sku`);平铺/深层 `$.a[0].b` →
 * `$.call.request.body.a[0].b`(行为不变)。onFieldAssign 落 target 与
 * strategyMatchesField 匹配同走此处,双侧同式不漂移。
 * (api→call 清理:请求侧直产 call 域,不再依赖 plate convert 重写。)
 */
function requestBodyTargetOf(path: string): string {
  const rel = path.replace(/^\$\.?/, '')
  return `$.call.request.body${rel.startsWith('[') ? '' : '.'}${rel}`
}

/** 菜单"向该字段动态注入"(P7 更名,原"注入响应变量"):assign 骨架(source=$.<name>,target=request_body.<path>) */
function onFieldAssign(f: IOFieldBinding, name: string) {
  if (!currentStep.value) return
  currentStep.value.strategy.push({
    kind: 'assign',
    source: `$.${name}`,
    target: requestBodyTargetOf(f.path),
    scope: 'scenario',
    required: true,
  })
  justAddedStrategyIdx.value = currentStep.value.strategy.length - 1
}

/** 菜单"断言该字段"(域感知):response 侧直取自身路径;request 侧按名
 *  找响应断言位。assertion 骨架(exists 起步,策略卡改 operator) */
function onFieldAssert(f: IOFieldBinding, domain: 'request' | 'response') {
  if (!currentStep.value) return
  currentStep.value.strategy.push({
    kind: 'assertion',
    target: domain === 'request' ? respPathByName(f) : respPathOf(f),
    operator: 'exists',
    expected: undefined,
    message: '',
    soft: false,
  })
  justAddedStrategyIdx.value = currentStep.value.strategy.length - 1
}

/** 菜单"引用共享变量":值写入(先清空再写入 ${var.x})已由 FieldForm
 *  完成,此处给引导提示 */
function onVarInsert(_f: IOFieldBinding, name: string) {
  toast.success(`已插入 \${var.${name}}(启动前展开,查不到将拒启)`)
  warnMultiViewVar(name)
}

/** 菜单"设为变量":FieldForm 已完成值替换与命名,默认值上报 CaseComposer 登记 config.vars */
function onVarPromote(_f: IOFieldBinding, name: string, value: unknown) {
  emit('varPromote', name, value)
  toast.success(`已设为变量 ${name} — 默认值登记到 ③ 共享变量,保存草稿后生效`)
  warnMultiViewVar(name)
}

/**
 * 菜单"加入断言管理" —— 请求侧(spec v3 §5):FieldForm registryMark —
 * stepIndex 由本层补(FieldForm 无步骤上下文),jsonpath = 字段实例路径;
 * value = 字段当前字面量(条目 value 预填,编辑器可改)。v1 请求体标记只产
 * source='body'(headers = 协议位,spec v3 §1 裁定 9)。
 */
function onRegistryMark(p: { field: IOFieldBinding; value: unknown }) {
  emit('registryAdd', {
    kind: 'inject',
    stepIndex: activeStepIdx.value,
    source: 'body',
    jsonpath: p.field.path,
    value: p.value,
  })
}

/**
 * 菜单"加入断言管理" —— 响应侧(spec v3 §5):字段自身路径即**断言目标**
 * (`respPathOf` 归一 scratch 域,与「断言该字段」同源)。该条目没有注入面 ——
 * 注入地址由 CaseComposer 留空,待用户到断言管理补齐(补齐前整条判悬空、
 * 运行期 skip)。**value 由 FieldForm 按域给空串**,本层不取字段值:响应字段
 * 只读,其 example 不是用户想注入的东西。
 */
function onRegistryMarkResp(p: { field: IOFieldBinding }) {
  emit('registryAdd', {
    kind: 'assert',
    stepIndex: activeStepIdx.value,
    target: respPathOf(p.field),
  })
}

/** §5.1 多视图前移提示:引用该 var 的字段,其端点声明 value_source 视图 >1
 *  → 软提示(§8.4 查钮将退化手输)。声明面复用 vs 查钮的既有分组查找
 *  (valueSourceGroups,onFieldQuery 同源 — 模板路径键控,剥 [i] 匹配)。 */
function warnMultiViewVar(name: string) {
  const step = currentStep.value
  if (!step) return
  const views = new Set<string>()
  const visit = (v: unknown, fullPath: string): void => {
    if (typeof v === 'string') {
      if (v === `\${var.${name}}`) {
        const tmpl = toTemplatePath(`$.${fullPath}`)
        const g = valueSourceGroups.value.find((x) => x.fields.some((f) => f.path === tmpl))
        if (g) views.add(g.view)
      }
    } else if (Array.isArray(v)) v.forEach((item, i) => visit(item, `${fullPath}[${i}]`))
    else if (v && typeof v === 'object') {
      for (const [k, child] of Object.entries(v)) visit(child, fullPath ? `${fullPath}.${k}` : k)
    }
  }
  visit(step.request?.body, '')
  if (views.size > 1) {
    toast.warning(`同 var 多视图(${[...views].join('、')})— 数据集查钮将退化手输(§8.4);统一视图绑定或拆 var 名可解除`)
  }
}

// ── 字段状态控制(§5.4 + 2026-09-07 §2.3/§2.4)───────────────────────
//    行尾下拉与搜索框共用级联批量通路:状态意图落 step 顶层键,
//    与值回写两通路分离,不碰 request.body。

/**
 * 级联批量落地(§2.4,单事务):increments 键 → 目标态,null = 清除
 * 该条增量(↺ 重置,仅自身)。合并后空 → 整键删除(§3.1 空 step
 * 零存储)。写后即调 §3.5 校验(整批一次):errors 非空 = 拒,
 * **整批回滚**;warnings 仅提示;plate 不可达不阻塞编辑(保存链路兜底)。
 */
async function applyFieldStates(increments: Record<string, FieldState | null>) {
  const step = currentStep.value
  if (!step || !Object.keys(increments).length) return
  const idx = String(activeStepIdx.value)
  const before = fsMap[idx] ? { ...fsMap[idx] } : undefined
  const next: Record<string, FieldState> = { ...(fsMap[idx] ?? {}) }
  for (const [p, s] of Object.entries(increments)) {
    if (s === null) delete next[p]
    else next[p] = s
  }
  if (Object.keys(next).length) fsMap[idx] = next
  else delete fsMap[idx]
  _syncFs()
  const eid = stepEndpointId(step)
  if (!eid) return
  try {
    const verdict = await validateEndpointFieldStates(eid, { ...next })
    if (verdict.errors.length) {
      if (before) fsMap[idx] = before
      else delete fsMap[idx]
      _syncFs()
      toast.error(`字段状态被拒:${verdict.errors[0].message}`)
      return
    }
    if (verdict.warnings.length) {
      toast.warning(verdict.warnings.map((w) => w.message).join(';\n'))
    }
  } catch {
    // 校验服务不可达 → 不阻塞编辑(§3.5 门禁在保存链路兜底)
  }
}

/**
 * 行尾下拉(§5.4):级联增量(§2.3 —— surface 拉起 carry 祖先落
 * collapse / sink 压平非 carry 子孙,行尾 carry 容器由此一次成功);
 * state = null = ↺ 重置(仅清该条增量)。
 */
async function onFieldState(path: string, state: FieldState | null) {
  const step = currentStep.value
  if (!step) return
  if (state === null) {
    await applyFieldStates({ [path]: null })
    return
  }
  await applyFieldStates(
    cascadeIncrements(stepDecls(step), fsOf(step), path, state))
}

/** 搜索框(§2.2):命中行 select/reset —— 与行尾同通路,级联归此。 */
async function onSearchFieldState(path: string, target: FieldState) {
  await onFieldState(path, target)
}
async function onSearchFieldReset(path: string) {
  await onFieldState(path, null)
}

/** 同 openAuthPicker:key 在弹窗期间可能被改,落注入时按 key 或唯一 value 定位 */
function openVarPicker(key: string, value: string) {
  if (!currentStep.value) return
  varPickerKey.value = key
  varPickerVal.value = value
  varPickerOpen.value = true
}
function onVarPicked(tpl: string) {
  injectHeaderTpl(stepHeaders(currentStep.value), varPickerKey.value, varPickerVal.value, tpl)
  varPickerKey.value = null
  varPickerVal.value = null
}

// ── 动态取数源(2026-09-07 spec §7):一查多填选择器 ──────────────────

/** 取数最终会用的身份:执行人的名字;没有执行人 → 请求头里第一个身份引用;都没有
 *  → 按步骤的服务回退到本服务的登记条目(那一条不在这里:服务单独记 —— 见
 *  queryWatchKey 与取数操作的快照)。它是「这一次取数」的归属之一 —— 变了,在途
 *  的操作与手里的候选就不算数 */
function queryIdentityOf(step: StepView | null | undefined): string {
  if (!step) return ''
  return stepExecutorOf(step, props.participants).name ?? firstHeaderAuthTagOf(step) ?? ''
}
/** 作废的触发键 = 步骤的服务 + 取数身份 + 闸的结果 + 调试条件:
 *  · 服务:没有执行人、请求头里也没有身份引用时,取数最终用的身份按服务回退到本
 *    服务的登记条目 —— 两个服务算出来的身份名字都是空,只比名字看不出换了服务
 *    (第二十二轮评审 P2-01);
 *  · 闸:执行人从明确变成「对不上」、引用与本步骤的服务对不上,取数身份的名字
 *    可能没变(回退到请求头里的引用),但「现在可不可取」变了 —— 只比名字会被蒙
 *    过去(第十九轮评审 P1-01、第二十轮评审 P2-03);
 *  · 调试条件(第三步第三片 · 画布):画布顶部那一组变了,取数会用别的身份或别的
 *    环境 —— 条件一变先作废(在途的、手里的候选都不算数),不拿旧条件取回的候选
 *    去配新的。没有再往 useValueSourceQuery 的归属核对里加一项:宿主每次条件变了
 *    都先作废、点选发生在作废之后,那一道核对没有可观察的区别(变异跑出来存活) */
const queryWatchKey = computed(() =>
  `${stepService(currentStep.value)}|${queryIdentityOf(currentStep.value)}|${queryBlockOf(currentStep.value)?.code ?? ''}`
  + `|${debugKey.value}`)

/** 调试条件的指纹(画布顶部那一组);没有调试条件、或有未保存的改动 = '' */
const debugKey = computed(() => props.debug?.ready.value ? props.debug.conditionsKey.value : '')
/** 这一步在调试条件下的结论(没有调试条件、或有未保存的改动 = null:不出标识 ——
 *  结论还是保存那一刻的) */
function stepStatusOf(step: StepView, index: number): StepDebugStatus | null {
  const d = props.debug
  if (!d?.ready.value || d.stale.value) return null
  return d.stepStatus(step, index, queryIdentityOf(step))
}
/** 步骤流里的缺项标识:只在有缺项 / 不对时出 */
function stepIssue(step: StepView, index: number): StepDebugStatus | null {
  const st = stepStatusOf(step, index)
  return st && (st.tone === 'gap' || st.tone === 'bad') ? st : null
}
/** 取数旁的小字:将用的环境与参与者(页面稿 P08)。还不知道、或没有调试条件时
 *  不出字 —— 不写一个可能错的上去 */
const queryHint = computed<QueryHint | null>(() => {
  const d = props.debug
  const st = stepStatusOf(currentStep.value, activeStepIdx.value)
  return d && st ? d.queryHint(st) : null
})

/** 取数锚点沿实例路径经过的每一层数组:此刻的长度、那一行(拍平成一个列表,按
 *  位置比对)。行被删除、前面插入或重排之后,同一个下标指向的就是另一行 —— 为 A
 *  查的候选不能写进顶上来的 B(第二十一轮评审 P1-01)。长度也进列表:原始值数组
 *  没有行对象可比(按值比,值相同的两行分不开),后面的增删也按保守做法处理。只比
 *  长度与那一行、不比数组本身:数组换了一份浅拷贝、那一行还是同一个对象时,写进去
 *  的就是它。非数组锚点 = 空列表 */
function anchorListOf(step: StepView | null | undefined, anchorPath: string): unknown[] {
  const out: unknown[] = []
  let node: unknown = step?.request?.body
  for (const m of anchorPath.replace(/^\$\.?/, '').matchAll(/[^.[\]]+|\[(\d+)\]/g)) {
    if (node === null || typeof node !== 'object') {
      node = undefined
      continue
    }
    if (m[1] !== undefined) {
      const arr = node as unknown[]
      const row = arr[Number(m[1])]
      out.push(arr.length, row)
      node = row
    } else {
      node = (node as Record<string, unknown>)[m[0]]
    }
  }
  return out
}

/** 字段现在的值(与 anchorListOf 同一套实例路径解析;取不到 = undefined) */
function valueAtPath(step: StepView | null | undefined, path: string): unknown {
  let node: unknown = step?.request?.body
  for (const m of path.replace(/^\$\.?/, '').matchAll(/[^.[\]]+|\[(\d+)\]/g)) {
    if (node === null || typeof node !== 'object') return undefined
    node = (node as Record<string, unknown>)[m[1] ?? m[0]]
  }
  return node
}

/** 取数写进来的值与字段现在的值还是同一个吗(来源徽标用,第二十三轮评审 P3-01):
 *  原始值按字面比 —— 查询写进的数字、布尔在表单里过一遍就成了字符串,42 与 '42' 算
 *  同一个;对象 / 数组按内容比。空值只与自己相等。改成了别的值 = 用户手改过,这一格
 *  不再来自那次查询 */
function sameCell(a: unknown, b: unknown): boolean {
  if (a === b) return true
  if (a === null || b === null || a === undefined || b === undefined) return false
  if (typeof a === 'object' || typeof b === 'object') {
    return typeof a === 'object' && typeof b === 'object' && JSON.stringify(a) === JSON.stringify(b)
  }
  return String(a) === String(b)
}

/** 一次取数操作的全过程(点按钮 → 等视图索引 → 参数面 → 拉行集 → 选行前核对
 *  归属)在 useValueSourceQuery 里;这里只说怎么取 */
const vsQuery = useValueSourceQuery({
  current: () => currentStep.value
    ? { step: currentStep.value, stepIndex: activeStepIdx.value } : null,
  identity: queryIdentityOf,
  service: (step) => stepService(step),
  anchor: anchorListOf,
  block: queryBlockOf,
  // 参数面:等视图索引,按快照里的步骤算预填;取不到索引 = 无参(与此前一致)
  paramFace: async (spec, step) => {
    let entry: QueryViewIndexEntry | undefined
    try {
      entry = (await fetchQueryViewIndex()).find((v) => v.name === spec.view)
    } catch {
      entry = undefined
    }
    const fields = entry?.query_params ?? []
    const prefill: Record<string, string> = {}
    for (const p of fields) {
      const v = (step.request?.body as Record<string, unknown> | undefined)?.[p]
      prefill[p] = typeof v === 'string'
        ? (v && !v.includes('${') ? v : '')
        : (typeof v === 'number' || typeof v === 'boolean') && v !== null ? String(v) : ''
    }
    return { params: fields, prefill }
  },
  prepare: ensureMyAccounts,
  context: (op) => resolveQueryContext(op.step, op.stepIndex),
  fetch: (ctx, view, refresh, params) => fetchQueryViewRows(view, {
    refresh, ...ctx,
    ...(params && Object.keys(params).length ? { params } : {}),
  }),
  present: (res, fields) => {
    const label = firstRowKeyLabel(res.rows[0] ?? {})
    const cols = new Set<string>([label])
    for (const f of fields) if (f.column) cols.add(f.column)
    return { label, columns: [...cols] }
  },
})
// 一次取数操作只属于「这一步、这个服务、这个身份」:换步骤、换了服务、取数身份
// 变了(含执行人变得不明确、引用与本步骤的服务对不上)→ 作废(第十九轮评审 P1-01;
// 第二十轮评审 P1-01、P2-01、P2-03;第二十二轮评审 P2-01)
watch(currentStep, () => { vsQuery.invalidate() })
watch(queryWatchKey, () => { vsQuery.invalidate() })
// 也只属于「那一行」:锚点所在的数组行变了(这一行被删除、前面插入或重排 —— 候选
// 还在时外部回写也算)→ 作废(第二十一轮评审 P1-01)。只盯同一次操作:另点了一次
// 取数按钮路径会变,那是新操作,不作废
watch(
  () => ({ path: vsQuery.state.anchorPath, anchor: anchorListOf(currentStep.value, vsQuery.state.anchorPath) }),
  (cur, prev) => {
    if (cur.path === prev.path && !sameRefs(cur.anchor, prev.anchor)) vsQuery.invalidate()
  },
)
/** 弹窗自己要关(关闭钮 / 点遮罩):这次操作作废 */
function onVsToggle(open: boolean): void {
  if (!open) vsQuery.close()
}

/** 已查字段来源徽标(§7.5):按**步骤**记 path → view + 取数时间 + 落值那一刻锚点
 *  所在的数组行(会话级线索,重查覆写;钉 view 不钉 group — 拆组是渲染层视角)。
 *  按步骤记、渲染时再核锚点所在的行与字段的值。此前是全局按路径记的:删掉已取数的 A 行,顶上来的
 *  B 行继承 A 的徽标;切到别的步骤,同路径的字段显示上一步的徽标(第二十二轮
 *  评审 P3-01)。 */
type VsBadge = {
  view: string
  fetchedAt?: string
  /** 取数那一刻「将用谁」的小字(环境 · 账户)与调试条件的指纹(第三步第三片 ·
   *  画布):之后顶部换了条件,徽标注明原来源、并提示条件已变 —— 旧查询结果不覆盖、
   *  不重放(页面稿 P07) */
  source?: string
  cond?: string
  /** 落值那一刻锚点所在的数组行(每一层的长度与那一行) */
  anchor: unknown[]
  /** 取数写进来的值:字段现在的值还是它,徽标才作数(第二十三轮评审 P3-01:
 *  此前用户手改了这一格,徽标还留着) */
  value: unknown
}
const vsBadgeBook = reactive(new Map<StepView, Record<string, VsBadge>>())
const vsBadges = computed<Record<string, QueryBadge>>(() => {
  const step = currentStep.value
  const book = step ? vsBadgeBook.get(step) : undefined
  const out: Record<string, QueryBadge> = {}
  if (!step || !book) return out
  for (const [path, b] of Object.entries(book)) {
    // 行被删除、前面插入或重排之后,同一个下标指向的就是另一行 —— 徽标不跟过去;
    // 字段的值已经不是当时写进来的那一个(用户手改过)—— 徽标也不再代表它
    if (!sameRefs(b.anchor, anchorListOf(step, path))) continue
    if (!sameCell(b.value, valueAtPath(step, path))) continue
    out[path] = {
      view: b.view, fetchedAt: b.fetchedAt, source: b.source,
      changed: b.cond !== undefined && b.cond !== debugKey.value,
    }
  }
  return out
})
/** 步骤没了(删掉、或父组件整批换过),它名下的徽标一并丢掉 */
function pruneBadgeBook(): void {
  for (const s of [...vsBadgeBook.keys()]) if (!local.includes(s)) vsBadgeBook.delete(s)
}

/** 当前 step 的 value_source 绑定分组(§7.3:group = vs.group || vs.view;
 *  两组同 view 各自打开选择器,前端不复用结果、不跨组覆写)。 */
const valueSourceGroups = computed<ValueSourceGroup[]>(() =>
  groupValueSources(stepDecls(currentStep.value)))

/**
 * 查询上下文(§7.2/§6.1;2c 换源;01-04 地址解析移交后端):
 * 地址不走 authored config.services 内嵌声明(ADR-0003 #13:地址面退役,
 * 新场景恒空 ⇒ 恒 service_url_required)—— 已保存场景带
 * scenarioId + stepIndex,由后端按执行链同款解析(步骤服务 → 生效
 * 身份 → 标签链 → 部署表);未保存草稿无稳定 scenarioId,不带上下文,
 * 后端 query_context_required 的文案即「先保存再查」提示。
 * 查询别名 = headers auth 引用首命中(修订 11)▸ 注册表条目 × 个人池
 * 装载(§3.6)。后端凭证闸把 alias=None 视作「无凭证」(bearer 视图
 * 422 query_credential_required)。
 */
function resolveQueryContext(step: StepView, stepIndex: number): {
  scenarioId?: string
  stepIndex: number
  service?: string
  queryAlias: string | null
} {
  const svc = stepService(step)
  return {
    ...(props.scenarioId ? { scenarioId: props.scenarioId } : {}),
    stepIndex,                // 取数一开始固定下来的下标(不读「当前」下标:等的期间可能换了步骤)
    ...(svc ? { service: svc } : {}),
    // 调试条件(第三步第三片 · 画布):与预览、预检同一份 —— 后端按与发起同一个
    // 解析入口折身份、定环境与凭证池。未保存(没有稳定 id)= 不带,与此前一致
    ...(props.debug?.ready.value ? props.debug.queryParams.value : {}),
    // 取数用的身份 = 执行人(utils/step-executor 的读规则;第十七份评审 P1-01:
    // 此前先读 call.user、再取请求头里第一个身份引用,与执行人下拉、执行各说各的)
    queryAlias: (() => {
      // 执行人不明确(受管的几处对不上 / 参与者引用的不是本步骤服务上的标签)时
      // 走不到这里:取数在算这个上下文之前先过 queryBlockOf 那道闸(闸由
      // useValueSourceQuery 调)—— 不猜,也不落到域内首键(那是静默换身份)
      const ex = stepExecutorOf(step, props.participants)
      return ex.name ?? firstHeaderAuthTagOf(step) ?? queryAliasOf(svc)
    })(),
  }
}

/** 没有执行人时的兜底(§6.1 修订 11 的原行为):请求头里不归执行人管的
 *  `${auth.<tag>.…}` 引用首命中 → 该 tag 即查询别名(headers 引用就是该步
 *  执行身份的声明,查询视角 = 执行视角;构造消解恢复至每凭证粒度:为 B 的
 *  列查到的候选就是 B 能用的)。解析复用 utils/tpl-refs(悬空徽章同源);不
 *  校验域/存在性:悬空照发,后端诚实 422「未找到查询凭证」(悬空另有徽章
 *  显形,不回退猜测)。无引用 → null → 域内首键 fallback(修订 10 行为,
 *  单用户场景零变化)。call.user 不在这里 —— 它归执行人管,上面已经算过。 */
function firstHeaderAuthTagOf(step: StepView): string | null {
  for (const v of Object.values(stepHeaders(step))) {
    const ref = parseTplRefs(String(v ?? '')).find(r => r.domain === 'auth' && r.alias)
    if (ref?.alias) return ref.alias
  }
  return null
}

/** 查询别名(凭证治理 §3.6 换源,2c):候选 = 步骤服务的注册表条目 ——
 *  步骤服务本身是已登记条目时优先自身(执行视角 = 查询视角,修订 11
 *  延伸),否则同基条目(aliasCandidates 同口径)。「装载」判定 =
 *  pickAccountLikeBackend(镜像后端 run_prepare._pick_account_
 *  deterministic 单源更名;§8.3 引用
 *  不校验标签)× 本人池 —— 与查询视图 loader「按 alias 从本人池取,
 *  不吃快照」同池同序,选中的候选执行时必查得到。无装载条目 → null
 *  诚实 422(不再回退 authored users 旧值:那是治理要清的陈旧凭证)。
 *  目录映射/池拉取失败 → 退首条目候选(服务侧诚实报,不本地猜)。 */
function queryAliasOf(svc: string): string | null {
  const base = deriveBase(svc, catalogNames.value) ?? svc
  const self = registeredAliases.value.find((a) => a.aliasName === svc)
  const candidates = self
    ? [self]
    : registeredAliases.value.filter((a) => a.baseService === base)
  if (!candidates.length) return null
  const system = systemByService.value.get(self ? self.baseService : base)
  if (!system || myAccountsFailed) return candidates[0]!.aliasName
  const loaded = candidates.filter(
    (a) => !!pickAccountLikeBackend(myAccounts.value, system, a))
  return loaded[0]?.aliasName ?? null
}

/** 行集首键 = label 列(后端投影列序:label 恒行首;空行集不进选择态)。 */
function firstRowKeyLabel(row: Record<string, unknown>): string {
  return Object.keys(row)[0] ?? ''
}

/** 数组容器模板面(目录 type=array 条目 path)— 扇出写值的数组语境判据。 */
function arrayContainerTemplates(step: StepView | undefined): Set<string> {
  return new Set(
    iterFlat(stepDecls(step)).filter((e) => e.type === 'array' && !!e.path).map((e) => e.path))
}

/** 模板边界前缀($.a 是 $.a.b 的容器前缀;$.ab 不算 $.a 的)。 */
function underTmpl(t: string, prefix: string): boolean {
  return t === prefix || t.startsWith(prefix + '.')
}

/**
 * 点击行实例的数组语境:实例路径每个 [i] 段截出的容器实例前缀 →
 * 其模板前缀(buildNode 只在数组分支插 [i],故 [i] 即数组容器标记)。
 */
function arrayContextOf(instancePath: string): Map<string, string> {
  const ctx = new Map<string, string>()
  const re = /\[\d+\]/g
  for (let m = re.exec(instancePath); m; m = re.exec(instancePath)) {
    const inst = instancePath.slice(0, m.index + m[0].length)
    ctx.set(toTemplatePath(inst), inst)
  }
  return ctx
}

/**
 * 组字段写值路径(数组语境锚定):无数组祖先 → 模板即写值路径;最深
 * 数组祖先在点击行语境内 → 替换为点击行实例前缀(嵌套数组的浅层下标
 * 已含于实例前缀,最深一处替换即完备);在异数组容器下(无可导出
 * 实例)→ null = 跳过(同缺列,值保留)— 杜绝模板路径把数组物化成 dict。
 */
function anchorWritePath(
  tmpl: string, ctx: Map<string, string>, arrTmpls: Set<string>,
): string | null {
  const deepest = [...arrTmpls]
    .filter((c) => underTmpl(tmpl, c))
    .sort((a, b) => b.length - a.length)[0]
  if (!deepest) return tmpl
  const inst = ctx.get(deepest)
  return inst ? inst + tmpl.slice(deepest.length) : null
}

/** 查钮(§7.3):叶子绑定携带实例路径(数组行内含 [i]),分组键是
 *  模板路径 — 剥下标后匹配。命中 → 一次取数操作从这一下开始:快照(步骤、
 *  下标、取数身份)→ 等视图索引定参数面(§13.5)→ 开选择器(锚定实例路径);
 *  无参视图直拉行集。时序(操作序号、作废、选行前核对归属)都在
 *  useValueSourceQuery 里 —— 等索引期间又点了别的取数按钮、换了步骤或身份,
 *  这一下不再开弹窗(第十九轮评审 P1-01、第二十轮评审 P1-01)。参数面按快照
 *  那一步算预填:同名约定预填 body 顶层字面量(模板串/空 → 留空手输 §13.6);
 *  索引不可达按无参处理(rows 侧降级)。 */
function onFieldQuery(field: IOFieldBinding): Promise<void> {
  const tmpl = toTemplatePath(field.path)
  const g = valueSourceGroups.value.find((x) => x.fields.some((f) => f.path === tmpl))
  if (!g) return Promise.resolve()
  return vsQuery.open({ view: g.view, fields: g.fields }, field.path)
}

/**
 * 选行扇出(§7.3):组内字段逐列落值(column 空 = label 列 = 行首键);
 * 缺列跳过保留原值;组外/未绑定字段恒不被写;数组嵌套字段锚定点击行
 * 实例(异数组容器无实例可导 → 跳过同缺列)。徽标随落值字段同步亮起。
 */
function onVsSelect(row: Record<string, unknown>) {
  const g = vsQuery.state.group
  const step = currentStep.value
  if (!g || !step) return
  // 手里的候选还是这一次操作、这一步、这个身份的吗(第十九轮评审 P1-01、第二十轮
  // 评审 P2-03:旧身份 / 已不明确的身份取回的候选,不能写进请求)
  if (!vsQuery.owns()) { vsQuery.drop(); return }
  const ctx = arrayContextOf(vsQuery.state.anchorPath)
  const arrTmpls = arrayContainerTemplates(step)
  const body = JSON.parse(JSON.stringify(step.request?.body ?? {}))
  const filled: Array<{ path: string; value: unknown }> = []
  for (const f of g.fields) {
    const col = f.column || firstRowKeyLabel(row)      // column 空 = label 列(= 行首键)
    if (row[col] === undefined || row[col] === null) continue   // 缺列跳过(§7.3)
    const writePath = anchorWritePath(f.path, ctx, arrTmpls)
    if (!writePath) continue                                    // 异数组不可锚 → 跳过
    setByPath(body, writePath.replace(/^\$\.?/, ''), row[col])
    // 徽标键 = 落值写路径(数组嵌套叶即实例路径 $.fees[0].cost_id)—
    // FieldForm 叶子行按实例路径查 queryBadges,与写值同径才亮(修轮 2)
    filled.push({ path: writePath, value: row[col] })
  }
  // 这一步名下还作数的徽标(那一行还在):换 body 之前先认一遍
  const kept = Object.entries(vsBadgeBook.get(step) ?? {})
    .filter(([path, b]) => sameRefs(b.anchor, anchorListOf(step, path)))
  if (step.request) step.request.body = body
  // 徽标记在这一步名下;锚点在换上新 body **之后**取(行对象是刚才那一份克隆 —— 同构,
  // 同一个路径就是同一行:已有的徽标跟着重新锚定,不然第二次取数会让第一次的徽标消失)。
  // 换 body 之前就已经不在了的行(被删掉、顶替),它的徽标不跟着回来
  const book: Record<string, VsBadge> = {}
  for (const [path, b] of kept) book[path] = { ...b, anchor: anchorListOf(step, path) }
  for (const { path, value } of filled) {
    book[path] = {
      view: g.view, fetchedAt: vsQuery.state.fetchedAt, anchor: anchorListOf(step, path), value,
      ...(queryHint.value ? { source: queryHint.value.text, cond: debugKey.value } : {}),
    }
  }
  vsBadgeBook.set(step, book)
  vsQuery.close()
}

// ── 策略角标(需求1):字段行尾显示已挂策略,点击跳转下方策略卡 ──────

/** 同 kind ≥2 → 按数组序编号 extract_1/extract_2;单条裸 kind。
 *  角标与策略卡头(Task 3 tagLabel)共用 → 对应关系可见。 */
function strategyTagLabels(strategies: StrategyView[]): string[] {
  const count = new Map<string, number>()
  for (const s of strategies) count.set(s.kind!, (count.get(s.kind!) ?? 0) + 1)
  const seq = new Map<string, number>()
  return strategies.map((s) => {
    const k = s.kind!
    const n = (seq.get(k) ?? 0) + 1
    seq.set(k, n)
    return (count.get(k) ?? 0) > 1 ? `${k}_${n}` : k
  })
}

/** 策略 ↔ 字段匹配(双形态:scratch 域 + plate 域旧格式,老草稿兼容) */
function strategyMatchesField(s: StrategyView, domain: 'request' | 'response', f: IOFieldBinding): boolean {
  const sv = s as any
  if (domain === 'request') {
    if (sv.kind === 'assign') return sv.target === requestBodyTargetOf(f.path)
    // 请求侧提取(取发出的请求体)角标:expression 命中 $.call.request.body<path>
    if (sv.kind === 'extract') return sv.expression === requestBodyTargetOf(f.path)
    return false
  }
  const scratch = toScratchPath(f.path)
  if (sv.kind === 'extract') return sv.expression === scratch || sv.expression === f.path
  if (sv.kind === 'assertion') return sv.target === scratch || sv.target === f.path
  return false
}

/** 请求字段匹配面(§5 值×结构合并树继任 D9):树叶子 + 容器节点
 *  (实例路径,含数组行 [i];容器面 = 注入粒度 P6,整容器 assign 与
 *  叶子同式命中)+ 目录外残留合成行(extraSurfaceBindings 隐形管线,
 *  「其他字段」编辑区已撤销但注入/assign 匹配面仍需覆盖 body 残留键)—
 *  注入只读态/请求侧策略角标按 path 匹配全部复用,防键漂移。 */
function requestFieldSurface(step: StepView | undefined): IOFieldBinding[] {
  const decls = stepDecls(step)
  if (!decls) return []
  const fs = fsOf(step)
  const tree = buildTree(decls, fs, step?.request?.body)
  return [
    ...leafSurface(tree),
    ...containerSurface(tree),
    ...extraSurfaceBindings(step?.request?.body, decls, fs),
  ]
}

/** 字段 path → 角标数组(key = 实例地址:数组行各得其所,name 行间共享
 *  会整列误挂);响应侧字段取全状态码契约(path 天然唯一)。 */
function fieldStrategyTags(domain: 'request' | 'response'): Record<string, Array<{ label: string; idx: number }>> {
  const step = currentStep.value
  if (!step?.strategy.length) return {}
  const labels = strategyTagLabels(step.strategy)
  const fields = domain === 'request'
    ? requestFieldSurface(step)
    : currentRespSpecs.value.flatMap((spec) => spec.fields)
  const tags: Record<string, Array<{ label: string; idx: number }>> = {}
  for (const f of fields) {
    step.strategy.forEach((s, idx) => {
      if (strategyMatchesField(s, domain, f)) {
        ;(tags[f.path] ||= []).push({ label: labels[idx], idx })
      }
    })
  }
  return tags
}

const requestStrategyTags = computed(() => fieldStrategyTags('request'))
const responseStrategyTags = computed(() => fieldStrategyTags('response'))

/** 请求体字段动态注入态(已注入 → FieldForm 值控件换只读提示条):
 *  仅 assign(写入才覆盖 — extract 只读取不锁值控件,提示另见
 *  requestExtracted)。与 fieldStrategyTags 同源同匹配(assign target
 *  精确命中 $.call.request.body<path> — 平铺/深层加点($.call.request.body.a.b),
 *  根 list 直拼无点($.call.request.body[0].sku,见 requestBodyTargetOf)),
 *  key = path(实例地址唯一;name 在数组行间共享会整列误标),携带
 *  source/target 供提示条悬停展示。响应侧无此概念(assign 不写响应)。 */
const requestInjected = computed<Record<string, Array<{ source: string; target: string }>>>(() => {
  const step = currentStep.value
  const out: Record<string, Array<{ source: string; target: string }>> = {}
  if (!step?.strategy.length) return out
  for (const f of requestFieldSurface(step)) {
    const hits = step.strategy.filter(
      (s) => s.kind === 'assign' && strategyMatchesField(s, 'request', f)
    ) as Array<{ source?: unknown; target?: unknown }>
    if (hits.length) {
      out[f.path] = hits.map((h) => ({ source: String(h.source ?? ''), target: String(h.target ?? '') }))
    }
  }
  return out
})

/** 请求体字段提取态(域感知提取):expression 命中
 *  $.call.request.body<path> 的 extract → 携带 varName/expression 供提示
 *  悬停。提取运行时只读取不覆盖 — FieldForm 值控件保持可编辑,仅显
 *  「已提取」提示(与 assign 注入态的只读化分面,key 同为 path)。 */
const requestExtracted = computed<Record<string, Array<{ varName: string; expression: string }>>>(() => {
  const step = currentStep.value
  const out: Record<string, Array<{ varName: string; expression: string }>> = {}
  if (!step?.strategy.length) return out
  for (const f of requestFieldSurface(step)) {
    const hits = step.strategy.filter(
      (s) => s.kind === 'extract' && strategyMatchesField(s, 'request', f)
    ) as Array<{ target?: unknown; expression?: unknown }>
    if (hits.length) {
      out[f.path] = hits.map((h) => ({ varName: String(h.target ?? ''), expression: String(h.expression ?? '') }))
    }
  }
  return out
})

/** 角标跳转目标 + 脉冲序号(同 idx 重复点击靠 flash 重放感知,展开幂等) */
const jumpTargetIdx = ref(-1)
const jumpSeq = ref(0)
const currentTagLabels = computed(() => strategyTagLabels(currentStep.value?.strategy ?? []))

/** 角标点击:定位下方策略卡 — 滚动 + 展开(expandWhen 沿) + flash 重放 */
function onStrategyJump(idx: number) {
  jumpTargetIdx.value = idx
  jumpSeq.value++
  void nextTick(() => {
    const el = document.getElementById(`strategy-card-${idx}`)
    if (!el) return // 降级模式(kinds 拉取失败)无策略卡 → no-op
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el.classList.remove('sf-flash')
    void (el as HTMLElement).offsetWidth // 重启动画
    el.classList.add('sf-flash')
  })
}

/** focusJump 一次性消费(spec §5.3):跨路由到达后切步 + 定位策略卡
 *  (sf-flash/展开复用 B4 角标跳转通路)。focusApplied 防重放 — 后续
 *  props 更新(父级 query 再变)不再触发,跳转语义是"到达即定位"。
 *  空步栅栏(修轮1):steps 未到位(场景加载竞态)不消费不烧 —
 *  steps 长度入 watch 源,有步可跳时才落;父级亦在加载后才置跳转,
 *  双保险。 */
let focusApplied = false
watch([() => props.focusJump, () => props.steps?.length], ([j]) => {
  if (!j || focusApplied) return
  if (!props.steps?.length) return   // 空步:hold 住跳转(场景尚未加载)
  focusApplied = true
  const maxIdx = Math.max(0, props.steps!.length - 1)
  activeStepIdx.value = Math.min(Math.max(0, j.stepIdx), maxIdx)
  nextTick(() => onStrategyJump(Math.max(0, j.strategyIdx)))
}, { immediate: true })

/** 模板里 refStatus 的第二参:已知 alias 集合(凭证治理 2c 起)= 注册表
 *  ∪ 待保存手配名 —— users 键域退场(设计 §4.1:纯注册表恰是决策 1
 *  「引用即登记」口径;存量 users 键不再豁免悬空标记,红 chip 即清账信号)。
 *  场景声明的参与者标签也在内:它们不是登记条目,但运行时由执行配置的参与者
 *  绑定解析(映射来源第二步第二片)。 */
const authAliases = computed(() => {
  const pending = (props.authDrafts ?? []).map((d) => d.name)
  const labels = (props.participants ?? []).flatMap((p) => Object.values(p.services ?? {}))
  return [...new Set([...auths.value.map((a) => a.aliasName), ...pending, ...labels])]
})

onMounted(() => {
  // 首次进入策略区前预热:策略 kinds + 各 kind 的 detail(一次性)。
  // (onMounted 每实例只跑一次,无需 once-guard。)
  void loadStrategyKinds().then(() => {
    for (const k of strategyKinds.value) void ensureStrategyDetail(k.kind)
  })
  // 认证列表(ⓘ 选择器 + 悬空徽章判定)与已登记条目同源 —— 见下方
  // registeredAliases 的拉取(同一次 listAllAliases,不再各打一次)
  // 常量池条目(CaseComposer rail 之外的第二拉取点;store 内 in-flight/
  // 已有数据短路保证只发一次)
  void constantsStore.ensureEntries().catch(() => {})
})

watch(() => props.steps, (v) => {
  // 父组件回写的是 emit 出去的同一份内容(引用不同)。deep-equal 时跳过,
  // 避免与下方 emit watch 互触形成递归更新环(Maximum recursive updates)。
  if (sameSteps(v, local)) return
  local.splice(0, local.length, ...(v || []))
  pruneBadgeBook()
}, { deep: true })

watch(() => props.orchestration, (v) => {
  if (v && v.steps.length === orch.steps.length && sameSteps(v.steps, orch.steps)
    && JSON.stringify(v.resourceMeta) === JSON.stringify(orch.resourceMeta)) return
  orch.steps.splice(0, orch.steps.length, ...(v?.steps || []))
  orch.resourceMeta = v?.resourceMeta || {}
}, { deep: true })

watch([local, orch], () => {
  emit('update:steps', [...local])
  emit('update:orchestration', { steps: [...orch.steps], resourceMeta: { ...orch.resourceMeta } })
}, { deep: true })

/** 两份 step 数组内容是否一致(浅比较 + 关键字段;step 对象在同步链上会被克隆,不能比引用)。
 *  参数是结构无关的 — steps watch 传 StepView[],orchestration watch 传 StepOrchestration[]。 */
function sameSteps(a: readonly unknown[] | undefined, b: readonly unknown[]): boolean {
  if (!a) return false
  if (a.length !== b.length) return false
  return a.every((s, i) => {
    const t = b[i]
    return s === t || JSON.stringify(s) === JSON.stringify(t)
  })
}

/**
 * 预填的 code 断言 target 探测顺序 —— 仅当断言面(view_only 通道
 * assertable=True 条目的 path 集)命中其一才追加业务码断言,避免给
 * 没有 code 语义的接口塞无效断言。
 */
const CODE_TARGET_CANDIDATES = ['$.code', '$.data.code'] as const

// ── /full 结构契约:会话缓存(容器原则) ─────────────────────────────
// endpoint_id → plate /full 响应整包。所有结构渲染(请求字段表单/断言
// 候选/响应契约/Type C 差集)都是这份缓存的 computed 切片 — 每个 endpoint
// 一次取数(TTL 内不重取)。缓存本体已收编到共享模块 `useEndpointFull`
// (画布 / 断言管理编辑器共用一份),此处只消费。


/** 当前 step 的 /full 拉取状态(scoped):预拉让全部端点并发,
 *  全局单值会跨端点串台(另一步失败盖到当前步头);改按当前端点判 —
 *  失败记录 → failed(**优先**,即便缓存里还留着上一份面)/
 *  缓存命中 → '' / 其余(未回填)→ loading。 */
const currentFullState = computed<'loading' | 'failed' | ''>(() => {
  return endpointFullState(stepEndpointId(currentStep.value),
                           refOfStep(currentStep.value))
})

/** 当前 step 的 /full 结构契约:**有缓存则照旧返回那份**(读口不看 TTL ——
 *  重取在飞与重取失败都仍供旧面),只有从未取回时才是 undefined。
 *  读键与取数同口径(6.1:带修订读修订键 —— 裸键读会与 ensure 的
 *  修订键存错过,画布即退化为 JSON 框)。 */
const currentFull = computed<EndpointFullView | undefined>(() => {
  const eid = stepEndpointId(currentStep.value)
  if (!eid) return undefined
  return getEndpointFull(eid, refOfStep(currentStep.value))
})

/** 失败态的手动重试入口:走与预拉**同一个取数口** —— 渲染期仍零请求,只有这
 *  一次显式点击取数(预拉不因此回到渲染期)。**`force`**:显式动作不受共享缓存的
 *  TTL / 失败负缓存(10s)约束 —— 点了没反应比没有按钮更糟。画布与判定面读同一份
 *  缓存 ⇒ 这一次重试两侧同时恢复。 */
const fullRetrying = ref(false)
async function retryCurrentFull(): Promise<void> {
  const eid = stepEndpointId(currentStep.value)
  if (!eid || fullRetrying.value) return
  fullRetrying.value = true
  try { await ensureEndpointFull(eid, { force: true, ref: refOfStep(currentStep.value) }) } finally { fullRetrying.value = false }
}

/** carry 免抖预拉:进页即拉全部 step 的 /full — 徽标从进页起
 *  即终值,点击卡片不再触发徽标补显(布局抖动根因)。同端点经会话缓存/
 *  in-flight 去重;这些请求原本在逐个点开时也要发,只是提前。 */
const stepEndpointIds = computed(() =>
  local.map((s) => stepEndpointId(s)).filter((v): v is string => !!v))
watch(stepEndpointIds, (ids) => {
  for (const id of ids) void ensureEndpointFull(id, { ref: props.plateRefOf?.(id.split('.')[0]) })
}, { immediate: true })

/** 当前 step 的断言候选列表;未知/拉取中 → 空(不渲染 ▾)
 *  declarations 归一化后:view_only 通道 assertable=True 条目的 paths */
const currentAssertable = computed<string[]>(
  () => assertablePaths(currentFull.value?.responses?.['200']?.declarations)
)

/** /full responses[status] 轻量投影(设计 §2.4);引用数据不进 draft */
interface RespSpecLite {
  status: number
  description: string
  /** 全量条目投影(模板路径,含容器)— 角标/断言候选匹配面(§4 单脸) */
  fields: IOFieldBinding[]
  /** 响应契约树(P7):与请求侧同构的只读模板树(渲染面,state 无视) */
  nodes: FieldTreeNode[]
  /** plate 域路径,渲染 ✓ 标用;写策略时过 toScratchPath */
  assertable: string[]
  /** 200 契约 schema(Type C 差集源);非 200 恒 undefined */
  schema?: Record<string, unknown>
}
/** 当前 step 的全状态码响应契约(状态码字典序)
 *  响应面单脸:fields = 全量条目投影,state 不被读取(§4);
 *  assertable = 断言候选投影 */
const currentRespSpecs = computed<RespSpecLite[]>(() => {
  const full = currentFull.value
  if (!full) return []
  return Object.entries(full.responses || {})
    .map(([status, spec]) => ({
      status: Number(status),
      description: spec.description || '',
      fields: responseBindings(spec.declarations),
      nodes: contractTree(spec.declarations),
      assertable: assertablePaths(spec.declarations),
      schema: status === '200'
        ? spec.schema
        : undefined,
    }))
    .sort((a, b) => a.status - b.status)
})

/** 请求侧契约 schema(Type C 差集源) */

// ── 策略区说明:request/response 共用 step.strategy 单数组(执行序即数组
//    序,plate Step 契约不变);不按签页过滤,避免"Request 页添加的策略
//    只在 Response 侧可见"的割裂。phase 分域仅保留在 detail 数据里。

// ── Type C 查看入口(设计 §3.5):schema 有、binding 无的隐藏字段差集 ───
interface TypeCField { name: string; type: string; path: string; default?: unknown }
/**
 * schema.properties 键集 与 已绑定 fields[].path(掐头 `$.`)求差集。
 * 响应侧纯查看(Schema 未绑定字段折叠块);请求侧差集已随「其他字段」
 * 区撤销退场(2026-09-14)。
 */
function typeCFields(
  schema: Record<string, unknown> | undefined,
  knownPaths: string[]
): TypeCField[] {
  const props = (schema?.properties ?? {}) as Record<string, { type?: string; default?: unknown }>
  const known = new Set(knownPaths.map((p) => p.replace(/^\$\.?/, '')))
  return Object.keys(props)
    .filter((k) => !known.has(k))
    .map((k) => ({
      name: k,
      type: props[k]?.type ?? 'unknown',
      path: `$.${k}`,
      default: props[k]?.default,
    }))
}
/** 响应侧 Type C(200 契约 schema 差集,挂 Response 签页底部) */
const respTypeC = computed<TypeCField[]>(() => {
  const spec200 = currentRespSpecs.value.find((s) => s.status === 200)
  if (!spec200) return []
  return typeCFields(spec200.schema, spec200.fields.map((f) => f.path))
})

// ── 服务引用(别名消费点,spec §1.4 双显)─────────────────────────
// 目录事实(锚点)只读;引用(steps[k].call.service)可切可建别名。
// 目录名集合 = deriveBase 的唯一外部输入;拉取失败静默降级为空集合 →
// 全部裸声明黄警,不阻塞编排(酸性测试)。

/** plate 目录服务名全串集合(会话级,模块缓存由 loader 负责) */
const catalogNames = ref<Set<string>>(new Set())
/** 服务 → 系统(查询换源 2c:装载判定的 scope 键;失败 = 空表 → 退首
 *  条目,后端诚实 422,不本地猜) */
const systemByService = ref<Map<string, string>>(new Map())
onMounted(() => {
  loadCatalogServiceNames()
    .then((ns) => { catalogNames.value = new Set(ns) })
    .catch(() => { /* 目录不可达 → 派生降级裸声明黄警,不阻塞编排 */ })
  loadCatalogSystemByService()
    .then((m) => { systemByService.value = m })
    .catch(() => { /* 同上:查询装载判定退首条目 */ })
})

// ── 查询视图换源(凭证治理 §3.6,2c)────────────────────────────
// queryAlias 候选从 authored config.users 键域切到「注册表条目 × 个人池
// 装载」— 与查询视图 loader(按 alias 从本人池取,不吃快照)同池同序。
/** 本人池(懒加载单飞;失败不缓存 —— 下次取数重试,期间退首条目候选)。 */
const myAccounts = ref<Awaited<ReturnType<typeof listAll>>>([])
let myAccountsOnce: Promise<void> | null = null
let myAccountsFailed = false
function ensureMyAccounts(): Promise<void> {
  myAccountsOnce ??= listAll()
    .then((rows) => {
      myAccounts.value = rows
      myAccountsFailed = false
    })
    .catch(() => {
      myAccountsFailed = true
      myAccountsOnce = null   // 允许下次取数重试
    })
  return myAccountsOnce
}

// ── 步骤服务 → 身份条目(配套方案 §1.1 C3a;registry 条目口径)────
// 步骤服务命中身份条目时,认证选择器预填该条目的凭证
// (模板引用写条目名,执行时按执行者本人池解析)。拉取失败静默 —
// 预填只是辅助,不绑也能手工选。
const aliasSlotMap = ref<Record<string, string>>({})
/** 注册表全量行 —— 下拉「已登记」来源 / headers 模板
 *  注入共用同一次拉取(前端只展示,不做任何派生;M2a S6 起别名不再带
 *  base_url,地址由执行环境的部署地址给出)。 */
const registeredAliases = ref<ServiceAliasRow[]>([])
const registeredByName = computed(
  () => new Map(registeredAliases.value.map((a) => [a.aliasName, a])))
/** FE-02 三态(2c 硬化):拉取失败显式降级(≠空注册表),截断提示 >200。 */
const registryDegraded = ref(false)
const registryTruncated = ref(false)
/** 注册表确认过没有(成功、失败都算确认过;重试期间重新算「没确认」):没确认
 *  之前「没登记」不说明任何事 —— 去处提示据此不下结论(第十九轮评审 P3-01) */
const registryLoaded = ref(false)
async function reloadRegistry() {
  registryDegraded.value = false
  registryLoaded.value = false
  // 上一份注册表上按名确认过的结论不再作数;在途的按名确认是对着上一份注册表问的,
  // 回来也不写进新缓存(前两步交付的阶段评审 P2-01)
  directConfirmState.value = new Map()
  invalidateDirectConfirms()
  try {
    const rows = await listAllAliases()
    registeredAliases.value = rows
    const m: Record<string, string> = {}
    for (const r of rows) if (r.slot) m[r.aliasName] = r.slot
    aliasSlotMap.value = m
    registryTruncated.value = rows.length >= 200
  } catch {
    // 失败 ≠「没有已登记条目」:降级横幅 + 重试;手工选择不受影响
    registryDegraded.value = true
  } finally {
    registryLoaded.value = true
  }
}
onMounted(() => {
  void reloadRegistry()
})
// 手配落池(newAuths)后父级 bump → 重拉:新条目名即刻不再悬空
watch(() => composerStore.registryRev, () => { void reloadRegistry() })

interface BoundCredential { aliasName: string; slot: string }

/** step 服务 → 条目名:精确别名键 → derive_base 到 base(服务级默认行)。
 *  与运行时注入链同构(显式绑定 > 别名表 > 无)。 */
function boundCredentialFor(step: StepView | null): BoundCredential | null {
  const raw = stepService(step)
  if (!raw) return null
  const hit = (k: string): BoundCredential | null => {
    const c = aliasSlotMap.value[k]
    return c ? { aliasName: k, slot: c } : null
  }
  const base = deriveBase(raw, catalogNames.value)
  return hit(raw) ?? (base ? hit(base) : null)
}

/** 本 endpoint 的目录服务锚点:/full 的 service(权威)→ 派生当前引用 → null */
const serviceAnchor = computed<string | null>(() => {
  const fromFull = currentFull.value?.service
  if (fromFull && catalogNames.value.has(fromFull)) return fromFull
  return deriveBase(stepService(currentStep.value), catalogNames.value)
})

// ── carry 只读提示(spec §5)───────────────────────────────────────
// 编排器对 carry 零感知(值由 platform 运行时注入),这里只读提示:
// 字段面 ∩ 值表非空集 → step 卡灰徽标「carry N」,悬停列每个键的来源
// (服务绑定/全局默认)。值表拉取失败静默降级 → 无徽标,不阻塞编排
// (与目录名降级同策略);交集与绑定优先规则在 carryHint 纯函数。
const carryValues = ref<{ defaults: CarryValues; bindings: Record<string, CarryValues> } | null>(null)
onMounted(async () => {
  try {
    const [defaults, bindings] = await Promise.all([getCarryDefaults(), getCarryBindings()])
    carryValues.value = { defaults, bindings }
  } catch { /* 值表不可达 → 无提示,不阻塞编排 */ }
})

/** step → 可注入的 carry 键清单(path → 来源);别名经 deriveBase 归锚点服务 */
function carryInjectable(step: StepView): Map<string, CarrySource> {
  if (!carryValues.value) return new Map()
  const eid = stepEndpointId(step)
  const full = eid ? getEndpointFull(eid, refOfStep(step)) : undefined
  const face = carryPaths(full?.request?.declarations)
  if (!face.length) return new Map()
  const base = deriveBase(stepService(step), catalogNames.value)
  // base=null(未知服务)→ 运行时整步跳过注入(carry_injection derive_base
  // 失败短路),徽标不显示 — 与运行时行为对齐,不过度承诺
  if (!base) return new Map()
  const raw = stepService(step)
  const bound = carryValues.value.bindings[base] ?? {}
  // F5:别名键稀疏覆盖层(运行时 carry_injection 同款:别名行只覆盖
  // 它填的字段,其余继承 base 服务键)
  const aliasBound = raw !== base
    ? (carryValues.value.bindings[raw] ?? undefined)
    : undefined
  return carryHint(face, bound, carryValues.value.defaults, aliasBound)
}

/**
 * 生效域 = 范围实例派生键 ∪ 步骤引用键。
 *
 * * 服务级 ref(envId 缺省)→ 服务键(默认凭证直引);
 * * 实例 ref → 该 (service, env) 下已登记的身份条目名;
 * * 注册表降级时实例 ref 回退为服务键(至少保留服务级入口)。
 * 空 = 未收敛(新场景)→ 下拉保持全量现状。
 */
const effectiveServiceScope = computed(() => {
  const keys = new Set<string>()
  for (const ref of props.serviceScope ?? []) {
    if (ref.envId == null || registryDegraded.value) {
      keys.add(ref.service)
      continue
    }
    for (const a of registeredAliases.value) {
      if (a.baseService === ref.service && a.envId === ref.envId) {
        keys.add(a.aliasName)
      }
    }
  }
  for (const s of local) {
    const k = stepService(s)
    if (k) keys.add(k)
  }
  return [...keys]
})

/**
 * 引用下拉选项 —— 三级收敛口径(目录定服务 → 配置定实例面 → 步骤定凭证):
 *
 * * 生效域(scope ∪ 步骤引用键)非空 → 只列**锚点服务下、域内**的键:
 *   身份面条目(= 凭证面)/ 锚点自身(服务键直引·默认凭证);跨服务与
 *   全量注册表从步骤页退场(本就只是黄警噪声,保存不拦)。当前值域外
 *   由模板兜底 option 保留并标「未入范围」;「管理服务范围…」跳配置卡。
 * * 生效域空(新场景未选范围无步骤)→ 现状全量:锚点居首 → 同基声明/
 *   已登记 → 跨服务置底(dim)。锚点缺失(未挂目录步骤)时列全部目录名
 *   — 否则裸声明步骤无路切回目录服务,与「无法创建别名」互相死锁。
 */
const serviceOptions = computed(() => {
  const anchor = serviceAnchor.value
  const declared = props.services ?? {}
  const effective = effectiveServiceScope.value
  const opts: Array<{ value: string; label: string; dim?: boolean }> = []
  const seen = new Set<string>()
  const push = (value: string, label: string, dim = false) => {
    if (seen.has(value)) return
    seen.add(value)
    opts.push({ value, label, dim })
  }
  if (effective.length) {
    // base 判定:注册条目 baseService;拉取降级/未注册退化为键自身 →
    // 同基过滤会失真 —— 降级期(registryDegraded)整域列出,横幅兜底。
    const baseOf = (k: string) =>
      registeredByName.value.get(k)?.baseService ?? k
    const domain = registryDegraded.value || !anchor
      ? effective
      : effective.filter((k) => baseOf(k) === anchor)
    const list = domain.length ? domain : effective
    for (const k of list) {
      if (k === anchor) push(k, `${k}(服务键直引 · 默认凭证)`)
      else if (registeredByName.value.has(k)) push(k, `${k}(已登记)`)
      else if (catalogNames.value.has(k)) push(k, `${k}(目录服务)`)
      else push(k, k, true)
    }
    push('__create__', '+ 为此服务新建身份面…')
    push('__manage__', '管理服务范围…')
    return opts
  }
  if (anchor) push(anchor, `${anchor}(目录服务)`)
  else for (const n of catalogNames.value) push(n, `${n}(目录服务)`)
  for (const key of Object.keys(declared)) {
    if (!anchor || key === anchor) continue
    if (deriveBase(key, catalogNames.value) === anchor)
      push(key, `${key}(身份面)`)                              // 本服务身份面
  }
  // F4 第三来源:服务注册的身份面注册表(已登记身份面)。本服务的优先展示,
  // 跨服务的与下方 declared 跨服务键一起置底。
  for (const a of registeredAliases.value) {
    if (!anchor || a.baseService === anchor)
      push(a.aliasName, `${a.aliasName}(已登记)`)
  }
  for (const key of Object.keys(declared)) {                   // 其他键置底
    if (anchor && (key === anchor || deriveBase(key, catalogNames.value) === anchor)) continue
    push(key, `${key}(跨服务)`, true)
  }
  for (const a of registeredAliases.value) {                   // 跨服务已登记置底
    if (anchor && a.baseService !== anchor)
      push(a.aliasName, `${a.aliasName}(已登记)`, true)
  }
  push('__create__', '+ 为此服务新建身份面…')
  return opts
})

/** F4:当前引用键的来源三态(展示;判定只在展示层,不进执行链)。 */
const svcSource = computed<
  { text: string; tone: 'sys' | 'cfg' | 'reg' | 'override' } | null
>(() => {
  const cur = stepService(currentStep.value)
  if (!cur) return null
  const isDeclared = cur in (props.services ?? {})
  const isRegistered = registeredByName.value.has(cur)
  if (isDeclared && isRegistered) return { text: '配置 · 已登记别名', tone: 'override' }
  if (isDeclared) return { text: '配置', tone: 'cfg' }
  if (isRegistered) return { text: '已登记', tone: 'reg' }
  if (catalogNames.value.has(cur)) return { text: '系统', tone: 'sys' }
  return null
})

/** 引用告警(§1.5 全表警告级,永不阻断):裸声明黄 / 跨服务黄。
 *  M2a S6:地址不再挂别名/声明兜底(部署表按环境给),「未声明」红警
 *  随 URL 绑定退役一并移除。 */
const refWarning = computed<{ text: string; level: 'warn' | 'error' } | null>(() => {
  const cur = stepService(currentStep.value)
  if (!cur) return null
  const anchor = serviceAnchor.value
  if (!anchor || deriveBase(cur, catalogNames.value) === null)
    return { text: '未挂目录服务(裸声明)', level: 'warn' }
  if (cur !== anchor && deriveBase(cur, catalogNames.value) !== anchor)
    return { text: '跨服务引用', level: 'warn' }
  return null
})

/** 地址提示行(M2a S6):声明值 > 「由执行环境的部署地址给出」。
 *  只展示,不写 payload(写了就成快照,部署表的动态性失效)。
 *  (01-04 后查询地址已不再消费声明值 —— 本提示仅供编辑期参考。) */
const svcUrlHint = computed(() => {
  const cur = stepService(currentStep.value)
  const declared = (props.services ?? {})[cur]
  if (declared) return declared
  return '(地址由执行环境的部署地址给出)'
})

function onServiceRefChange(step: StepView, value: string) {
  if (value === '__create__') {
    emit('manageScope')
    toast.info('在配置页的「服务与参与者」新建实例或调用身份')
    return
  }
  if (value === '__manage__') { emit('manageScope'); return }
  const call = stepCall(step)!       // call 唯一形态;local 直改经既有 watch 传播
  call.service = value
  // F4(registry 口径):选中已登记身份条目 = 直接身份 → headers 直接注入
  // ${auth.<条目名>.*} 模板这一行(选中即写入,换选即刷新;既有大小写
  // Authorization 键先清掉,保证注入后只有一行)。切到未登记服务名时,
  // 上一轮的身份必须一并清掉 —— 留着会让请求带别的身份的 token 发出去;
  // 手写的字面 Authorization 不是注入痕迹,保留。写入口与「执行人」下拉
  // 是同一个(utils/step-executor):受管的 call.user 也随之归一。不写
  // services 声明 —— 地址走部署表(按执行环境解析),写了就成快照。
  setStepExecutor(step, registeredByName.value.has(value) ? value : null)
}

// ── 执行人(映射来源第二步第二片)──────────────────────────────────
// 参与者 = 场景声明的业务角色:选中即在请求头写 ${auth.<标签>.token},标签是
// 「参与者 × 服务」一个(call.service 不动 —— 后端要求步骤服务与标签声明的
// 服务是同一个);标签落到哪个身份条目在执行配置里定。「直接身份」沿用原
// 做法:用已登记的身份条目(步骤里已有的,或在「服务」里选)。
const EXEC_DIRECT = '__direct__'
const EXEC_NEW = '__new__'
/** 「当前配置可用」那一组的选项前缀(改造计划 S07):c:<键> —— 选中先确认,才写声明 */
const EXEC_CANDIDATE = 'c:'
/** 受管的几处身份对不上时的占位项:只为把当前值如实显示出来(选它没有意义) */
const EXEC_CONFLICT = '__conflict__'
/** 占位项的后缀:p:<键>~ = 这个参与者在本步骤的服务上声明了,但步骤引用的是
 *  它在别的服务上的标签(第十八轮评审 P2-01)。当前值用占位项,把 p:<键> 让给
 *  「重新选同一个参与者 = 改用本步骤服务上的标签」 */
const EXEC_REBIND = '~'

/** 当前执行人 —— 读规则只有一份(utils/step-executor):归控件管的两处
 *  (call.user、整条模板的 Authorization)恰好一个名字才是执行人;对不上是
 *  conflict。请求里别处的身份引用不参与(第十七份评审 P2-02:此前按「第一个
 *  命中的身份引用」显示,别的请求头里有参与者标签时选了别人也显示它)。 */
const executor = computed<StepExecutor>(() =>
  stepExecutorOf(currentStep.value, props.participants))
const executorOfKey = (key: string) => props.participants?.find((p) => p.key === key)
const executorDisplay = computed(() => {
  const key = executor.value.key
  if (!key) return ''
  const p = executorOfKey(key)
  return p?.display || p?.key || key
})
/** 在当前步骤的服务上声明了的参与者(候选;保持声明顺序) */
const executorParticipants = computed(() =>
  participantsOnService(props.participants, stepService(currentStep.value)))
/** 这一步的执行人是参与者时它的(键, 服务)—— 按步骤引用的标签在声明里认(与后端
 *  解析同一对);账户行在草稿未保存时按当前配置说这一格的本地结论(改造计划 S08) */
const currentParticipant = computed<{ key: string; service: string } | null>(() => {
  const ex = stepExecutorOf(currentStep.value, props.participants)
  if (ex.kind !== 'participant') return null
  return (ex.name && labelOwners(props.participants).get(ex.name))
    || (ex.key ? { key: ex.key, service: stepService(currentStep.value) } : null)
})
/** 当前配置在这个步骤的服务上的参与者候选(改造计划 S07):宿主的调试条件按
 *  当前配置(跟随 = 项目默认,或显式选的那一套)算出来;没有调试条件 = 没有 */
const configCands = computed<{ candidates: ConfigCandidate[]; unavailable: boolean }>(() =>
  props.debug?.candidatesFor(stepService(currentStep.value)) ?? { candidates: [], unavailable: false })
const currentConfigName = computed(() => props.debug?.currentConfig.value?.name ?? '(清单还没到)')
/** 当前执行人的参与者不在本步骤的服务上(存量手改 / 服务被换过):下拉靠
 *  兜底 option 保留当前值,原因在 executorWarn */
const executorStale = computed(() => executor.value.kind === 'participant'
  && !executorParticipants.value.some((p) => p.key === executor.value.key))
/** 执行人是参与者,但步骤引用的标签不是它在本步骤服务上的那一个(同一个参与者
 *  在别的服务上的标签是另一个名字):黄警点名两个服务、取数不发(第十八轮评审
 *  P2-01:此前只看「它有没有在这个服务上声明」,取数把别的服务上的标签发了出去) */
const executorMismatch = computed(() =>
  participantServiceMismatch(executor.value, props.participants, stepService(currentStep.value)))
/** 上面这种情形里,参与者就声明在本步骤的服务上:下拉当前值用占位项 p:<键>~,
 *  「<显示名> · 参与者」那一项照常在列 —— 选它即改用本步骤服务上的标签 */
const executorRebind = computed(() => !!executorMismatch.value
  && executorParticipants.value.some((p) => p.key === executor.value.key))
/** 请求头里有手写的字面凭证(不是整条身份模板,值也不是空的):执行人选不了
 *  它,首项如实改名。刚加的空行 / 只有空白的值不是凭证,不算 */
const executorLiteral = computed(() => {
  const headers = (stepHeaders(currentStep.value) || {}) as Record<string, unknown>
  return Object.entries(headers).some(([k, v]) => k.toLowerCase() === 'authorization'
    && String(v ?? '').trim() !== '' && wholeAuthName(v) === null)
})
// 只有接口契约明确允许且没有手写或额外身份引用时，才能声称无需认证。
// 注册表读取失败时「这一格的服务没登记」无从判断(登记名为空集)—— 不说
// 「无需认证」,按「未指定」显示,横幅另有兜底。
const allowsAnonymous = computed(() => currentFull.value?.binding?.auth === 'none'
  && !executorLiteral.value && !executor.value.extras.length
  && !registryDegraded.value
  && !registeredByName.value.has(stepService(currentStep.value)))
const executorModel = computed({
  get: () => executor.value.kind === 'participant'
    ? `p:${executor.value.key}${executorRebind.value ? EXEC_REBIND : ''}`
    : executor.value.kind === 'direct' ? EXEC_DIRECT
    : executor.value.kind === 'conflict' ? EXEC_CONFLICT
    : '',
  set: (v: string) => { onExecutorChange(v) },
})
/** 受管的几处对不上时的说明(下拉旁的黄警与取数被拦时的提示同一句) */
function executorConflictText(ex: StepExecutor): string {
  return `这一步有两处身份对不上:${ex.conflict.join('、')}。取数与执行以哪一处为准不明确 —— `
    + '在「执行人」里重新选一个,另一处会随之清掉。'
}
/** 步骤里引用的参与者标签中,不属于本步骤服务的那些 → 说明(下拉旁的黄警与取数
 *  被拦时的提示是同一句);没有 → null。后端保存面查的是步骤的**每一处**身份引用
 *  (participants._check_steps),这里同口径:执行人受管的两处、手写的请求头、请求
 *  体、策略里的引用都算(第十九轮评审 P2-01:此前只看执行人的那一处)。执行人
 *  位置上的那一处可以靠重选改绑;手写位置上的要自己改 */
function wrongServiceText(step: StepView): string | null {
  const svc = stepService(step) ?? ''
  const wrongs = wrongServiceRefs(step, props.participants, svc)
  if (!wrongs.length) return null
  const names = new Map((props.participants ?? []).map((p) => [p.key, p.display || p.key]))
  const nameOf = (key: string) => names.get(key) ?? key
  const managed = (w: ReturnType<typeof wrongServiceRefs>[number]) => isExecutorSite(w.site)
  const where = (w: ReturnType<typeof wrongServiceRefs>[number]) =>
    w.site.where === 'header' && w.site.header ? `请求头 ${w.site.header}` : AUTH_REF_WHERE_LABEL[w.site.where]
  if (!svc) {
    const declared = [...new Set(wrongs.map((w) => w.service))]
    return wrongs.map((w) => `参与者「${nameOf(w.key)}」在步骤里引用的是它在服务 ${w.service} 上的标签 ${w.label}`).join(';')
      + ',而这一步还没有选服务:保存会被拒(participant_service_mismatch)。'
      + `先在上方「服务」里选一个服务${declared.length === 1 ? `(选 ${declared[0]} 即与标签对得上)` : ''}。`
  }
  const sentences = wrongs.map((w) => {
    const here = w.here ? `它在 ${svc} 上的标签是 ${w.here}` : `它没有在 ${svc} 上声明`
    return managed(w)
      ? `参与者「${nameOf(w.key)}」在步骤里引用的是它在服务 ${w.service} 上的标签 ${w.label},`
        + `而这一步跑在服务 ${svc} 上(${here})`
      : `${where(w)}引用了参与者「${nameOf(w.key)}」在服务 ${w.service} 上的标签 ${w.label},`
        + `而这一步跑在服务 ${svc} 上(${here})`
  })
  const actions: string[] = []
  const rebind = wrongs.find((w) => managed(w) && w.here)
  if (rebind) actions.push(`重新选「${nameOf(rebind.key)}」即改用本步骤服务上的标签`)
  if (wrongs.some((w) => !managed(w))) actions.push('手写位置上的标签要自己改成它在当前服务上的那一个')
  actions.push('把服务改回它声明的服务')
  return `${sentences.join(';')}:保存会被拒(participant_service_mismatch)。${actions.join(',或')}。`
}

/** 下拉旁的黄警(取数被拦时也是这句话):受管的几处对不上 / 步骤里有不属于本
 *  步骤服务的参与者标签 / 标签与登记的身份条目同名 */
function executorWarnText(ex: StepExecutor, step: StepView): string | null {
  if (ex.kind === 'conflict') return executorConflictText(ex)
  const wrong = wrongServiceText(step)
  if (wrong) return wrong
  const key = ex.kind === 'participant' ? ex.key : null
  const p = key ? executorOfKey(key) : undefined
  if (!key || !p) return null
  const label = p.services[stepService(step) ?? '']
  if (label && registeredByName.value.has(label)) {
    return `认证标签 ${label} 与登记的身份条目同名:运行时无从判断步骤引用的是哪一个,会被拦。`
      + '改名参与者键,或改身份条目名。'
  }
  return null
}
const executorWarn = computed<string | null>(() => executorWarnText(executor.value, currentStep.value))
/** 取数之前的闸(不发时返回要显示的提示)。看的是**最终实际会用的查询身份**:
 *  执行人的名字;没有执行人 → 请求头里第一个身份引用 —— 手写的请求头里也可能
 *  是别的服务上的标签(第十九轮评审 P2-01:只看执行人,这条回退路径就绕了过去)。
 *  那个身份若是别的服务上的参与者标签 → 不发,提示把这一步所有对不上的引用都
 *  列出来;别的引用对不上、但查询身份没问题的,只给黄警、照发 */
function queryBlockOf(step: StepView): { code: string; message: string } | null {
  const ex = stepExecutorOf(step, props.participants)
  if (ex.kind === 'conflict') return { code: 'executor_conflict', message: executorConflictText(ex) }
  const alias = ex.name ?? firstHeaderAuthTagOf(step)
  const wrongs = wrongServiceRefs(step, props.participants, stepService(step) ?? '')
  if (alias && wrongs.some((w) => w.label === alias)) {
    return { code: 'participant_service_mismatch', message: wrongServiceText(step) ?? '' }
  }
  return null
}
/** 请求里别处的身份引用(请求体 / 策略 / 其他请求头 / 带字面量的 Authorization):
 *  有自己的业务用途,执行人不读也不删 —— 如实列出来,并说清取数用的是什么 */
const executorExtraNote = computed<string | null>(() => {
  const ex = executor.value
  if (!ex.extras.length || ex.kind === 'conflict') return null
  const list = ex.extras.map((s) => describeSite(s, props.participants)).join('、')
  // 引用的标签与本步骤的服务对不上时取数是被拦的(黄警在上面),不说「取数用的是执行人」
  if (ex.name) {
    return `请求里另有 ${ex.extras.length} 处身份引用不归「执行人」管:${list}。`
      + (executorMismatch.value ? '' : '取数用的是执行人。')
  }
  const inHeaders = ex.extras.some((s) => s.where === 'header')
  const found = `请求里有 ${ex.extras.length} 处身份引用,都不在执行人管的位置:${list}。`
  // 回退到的那一个正是别的服务上的标签时取数是被拦的(黄警在上面),不说「取数用…」
  if (queryBlockOf(currentStep.value)) return found
  return found + `没有选执行人时,取数用${inHeaders ? '请求头里第一个' : '服务域里的第一个条目'}。`
})

/** 用户选了「直接身份」却没有可用的那一步(界面态,不入步骤数据):在这一步上
 *  明说去「服务」里选登记条目 —— 换了步骤就收起(回到这一步也不重现:它是当时
 *  那一下选择的反馈),这一步有了直接身份、或用户另选了执行人,也收起 */
const directHintStep = ref<StepView | null>(null)
const execSelectEl = ref<HTMLSelectElement | null>(null)
watch(currentStep, () => { directHintStep.value = null })
/** 一个名字能不能当直接身份用(三种状态见 utils/step-executor 的 DirectStatus):
 *  已登记的身份条目、待保存的身份草稿、注册表被截断时按名精确确认过的 → 可用;
 *  确认没有的 → 悬空;注册表没回来 / 没取到 / 被截断时,不在手里的 → 没法确认
 *  (没在取到的那一页里不等于没有 —— 第十九轮评审 P2-02、第二十轮评审 P2-02) */
const pendingAuthNames = computed(() => new Set((props.authDrafts ?? []).map((d) => d.name)))
/** 注册表被截断时按名精确确认过的结论:名字 → 有 / 没有。一个名字只留最后一次
 *  确认的结论(先确认有、后确认没有,以最后一次为准 —— 分成「有的」「没有的」两个
 *  集合记时「有」永远压过「没有」;前两步交付的阶段评审 P2-01);重拉注册表时清掉 */
const directConfirmState = ref(new Map<string, 'registered' | 'unregistered'>())
function directStatusOf(name: string): DirectStatus {
  if (registeredByName.value.has(name) || pendingAuthNames.value.has(name)) return 'usable'
  const confirmed = directConfirmState.value.get(name)
  if (confirmed === 'registered') return 'usable'
  if (confirmed === 'unregistered') return 'dangling'
  if (!registryLoaded.value || registryDegraded.value || registryTruncated.value) return 'unknown'
  return 'dangling'
}
/** 正在按名精确确认的名字(界面态,不入步骤数据):提示据此说「正在确认」 */
const confirmingDirect = ref<string[]>([])
const executorDirectHint = computed<string | null>(() => {
  if (!directHintStep.value) return null
  if (executor.value.kind === 'direct') return null   // 之后在「服务」里选了已登记条目:有了直接身份
  const step = directHintStep.value
  const svc = stepService(step) ?? ''
  // 说清当时为什么没有落下直接身份 —— 随注册表的状态重算(第十九轮评审 P3-01:
  // 注册表回来之前不能下「不是已登记的条目」的结论,回来之后这句也不能还留着)
  const pick = directIdentityOf(step, props.participants, svc, directStatusOf)
  if (confirmingDirect.value.length) {
    // 这一下选择的确认还在路上:先说这个。名字确认过了、有了可用的,也由当前那一次确认
    // 回来收场 —— 连续两次确认时旧的那次先回来,不能抢在后面那次前面改口成「再选
    // 一次」(第二十三轮评审 P2-01)
    return `正在按名确认 ${confirmingDirect.value.join('、')} 是不是已登记的身份条目…`
  }
  if (pick.kind === 'use') {
    // 注册表回来之后有可用的了:不替用户补做选择(那是 TA 的决定),请 TA 再选一次
    return '现在有可用的直接身份了 —— 再选一次「直接身份」即可。'
  }
  if (pick.kind === 'unknown') {
    if (!registryLoaded.value) return '正在确认已登记的身份条目… 稍后再选一次「直接身份」。'
    if (registryDegraded.value) {
      return '已登记的身份条目没取到(加载失败),没法判断哪个身份可用 —— 点上方注册表横幅里的「重试」,再选「直接身份」。'
    }
    // 被截断、按名也没确认成:没在取到的那一页里不等于没有 —— 不改这一步的执行人
    return `没法确认 ${pick.names.join('、')} 是不是已登记的身份条目(已登记的条目超过 200 条、列表被截断) —— 不改这一步的执行人。`
      + '稍后再选一次「直接身份」,或在上方「服务」里选一个已登记的条目,选中的条目就是执行人。'
  }
  // 悬空的直接身份(确认没登记、也不是待保存的草稿)不沿用 —— 点名它,让用户知道要重新选
  const dangling = danglingDirectOf(step, props.participants, directStatusOf)
  const why = dangling ? `步骤里引用的 ${dangling} 不是已登记的条目,也不是待保存的身份草稿;` : ''
  const where = svc ? `服务 ${svc} 还不是已登记的条目` : '这一步还没有选服务'
  return `直接身份要用已登记的身份条目:${why}${where} —— 在上方「服务」里选一个已登记的条目,选中的条目就是执行人。`
})
/** 不改数据的选择(选「直接身份」却没有可用的):把下拉在页面上的选中项拨回当前值 */
function syncExecSelect(): void {
  if (execSelectEl.value) execSelectEl.value.value = executorModel.value
}

/** 注册表被截断、受管位置上有没法确认的直接身份:按名精确查一次 —— 用注册表读面
 *  的条目名精确过滤(``alias`` 参数),不为了一个名字去拉整个注册表。此前用的是带
 *  ``q`` 的模糊读面(子串匹配、分页):同名条目落在后页时被当成「没有」,真实存在
 *  的身份照样被换掉(第二十一轮评审 P2-03)。这是用户这一下选择的一部分,查完接着
 *  做完(第二十轮评审 P2-02):确认有的照常沿用(它可能正是受管位置上那一个);
 *  确认没有的才算悬空,按既定规则退到服务本身的条目;服务本身也不在取到的那一页
 *  里时,同一下选择里接着按名确认它 —— 此前只重算一次,新冒出来的名字停在「没法
 *  确认」,要用户再选一次才走完(前两步交付的阶段评审 P2-02)。没查成、或后端还
 *  不认这个参数(返回了别的名字 —— 前端先于后端部署时就是这样)的保持「没法确认」、
 *  不动数据。每个名字一次操作里至多问一次:问过还没法确认的不再问。
 *
 *  等查询期间换了步骤、或用户另选了执行人(去处提示随之收起),这一下选择不再
 *  接着做 —— 不能盖掉后来的选择。等待期间留在同一步、但手改了受管的身份
 *  (call.user / Authorization)、或换了服务,同样不接着做:确认回来要写的就是这
 *  几处,盖上去等于删掉用户后来的编辑(第二十二轮评审 P2-02)。
 *
 *  确认的结果进缓存(那是关于条目的事实,与这一步无关),但**只有仍是当前那一次的
 *  才写**:后来又有了一次选择、或注册表重拉,先发出的确认回来时既不写缓存、也不
 *  往下写 —— 写了会压过后来那一次的结论、或把对着上一份注册表问来的结论写进新
 *  缓存(前两步交付的阶段评审 P2-01)。
 *
 *  另有一个**操作序号**(directConfirmSeq):每发起一次确认加一,用户重新选择执行人
 *  (任何一种选择)、注册表重拉也加一。连续两次确认落在同一步上时共用同一份提示
 *  状态 —— 过期的那一次若按自己的结论去收场(收掉「正在按名确认」、清掉去处提示),
 *  等于替用户取消了后来那一下选择,结果取决于两个请求谁先回来(第二十三轮评审
 *  P2-01;与第二十一轮评审 P2-01「旧索引清掉当前操作」是同一类)。序号区分的是
 *  「哪一下选择」,编辑快照保护的是「选择之后用户的修改」,两者各管各的 */
function directConfirmStamp(step: StepView): string {
  return JSON.stringify([stepService(step), executorStampOf(step)])
}
let directConfirmSeq = 0
/** 作废在途的按名确认:之后回来的旧结果不写缓存、不往下写、不替谁收场;「正在
 *  按名确认」随之收起(过期的确认若不收它,提示就一直说在确认) */
function invalidateDirectConfirms(): void {
  directConfirmSeq += 1
  confirmingDirect.value = []
}
/** 按名精确查一次:有 / 没有;没查成、或回的不是精确过滤的结果 → null(没法确认) */
async function confirmDirectByName(name: string): Promise<'registered' | 'unregistered' | null> {
  try {
    const page = await listAliases({ alias: name, page: 1, page_size: 200 })
    if (page.items.some((a) => a.aliasName !== name)) return null
    return page.items.length ? 'registered' : 'unregistered'
  } catch {
    return null
  }
}
async function confirmDirectThenApply(names: string[], step: StepView): Promise<void> {
  const seq = ++directConfirmSeq
  const stamp = directConfirmStamp(step)
  const asked = new Set<string>()
  let pending = names
  try {
    while (pending.length) {
      confirmingDirect.value = pending
      for (const name of pending) {
        asked.add(name)
        const result = await confirmDirectByName(name)
        // 过期:后来又有了一次选择、或注册表重拉 —— 结论不写缓存
        if (seq !== directConfirmSeq) return
        if (result) directConfirmState.value.set(name, result)
        if (currentStep.value !== step || directHintStep.value !== step) return
        if (directConfirmStamp(step) !== stamp) {
          // 等待期间换了服务、或手改了受管的身份:那是后来的选择 —— 不盖掉,去处提示随之收起
          directHintStep.value = null
          return
        }
      }
      const pick = directIdentityOf(step, props.participants, stepService(step) ?? '', directStatusOf)
      if (pick.kind === 'use') {
        setStepExecutor(step, pick.name)
        return
      }
      // 还有没法确认的:退到服务本身的条目时它也不在取到的那一页里 —— 接着确认它;
      // 问过还没法确认的不在待问之列,一个都没剩就停在「没法确认」
      pending = pick.kind === 'unknown' ? pick.names.filter((n) => !asked.has(n)) : []
    }
  } finally {
    // 只有仍是当前那一次的才收「正在按名确认」:过期的这一次不替后来那次收场
    if (seq === directConfirmSeq) confirmingDirect.value = []
  }
}

/** 选执行人 = 受管的几处归一到这一个身份(utils/step-executor;切换时另一处
 *  的旧身份随之清掉 —— 此前只动 Authorization,call.user 留着,取数仍用它)。
 *  选「直接身份」用哪一个由 directIdentityOf 定(第十八轮评审 P1-01:此前把
 *  call.user 一律沿用 —— 它引用参与者标签时等于「选了直接身份、留了参与者」)。 */
function onExecutorChange(value: string): void {
  // 另选了执行人(含就地新增参与者):「直接身份」的去处提示随之收起,在途的按名确认作废
  directHintStep.value = null
  invalidateDirectConfirms()
  if (value === EXEC_NEW) { openExecDialog(); return }
  if (value.startsWith(EXEC_CANDIDATE)) { openPickDialog(value.slice(EXEC_CANDIDATE.length)); return }
  if (value === EXEC_CONFLICT) return
  const step = currentStep.value
  const svc = stepService(step) ?? ''
  if (value.startsWith('p:')) {
    const key = value.slice(2)
    if (key.endsWith(EXEC_REBIND)) return            // 占位项:就是当前值
    setStepExecutor(step, executorOfKey(key)?.services?.[svc] ?? null)
    return
  }
  if (value === EXEC_DIRECT) {
    // 用哪一个由 directIdentityOf 定:受管的几处里**可用的**直接身份(悬空的不算,
    // 第十九轮评审 P2-02;没法确认的不下结论,第二十轮评审 P2-02)→ 服务本身是
    // 可用的身份条目 → 没有可用的
    const pick = directIdentityOf(step, props.participants, svc, directStatusOf)
    if (pick.kind !== 'use') {
      // 没有可用的 / 没法确认:不改数据 —— 既不清掉现在的执行人,也不落到「不带
      // 身份」(选了直接身份却静默换成别的,与第十八轮要修的缺陷是同一类);下拉
      // 弹回原值,明说去处。被截断的先按名精确确认,确认有的接着做完这一下选择
      directHintStep.value = step
      void nextTick(syncExecSelect)
      if (pick.kind === 'unknown' && registryTruncated.value) void confirmDirectThenApply(pick.names, step)
      return
    }
    setStepExecutor(step, pick.name)
    return
  }
  setStepExecutor(step, null)
}

// 就地新增参与者:服务 = 当前步骤的服务;键的形态、数量上限、场景内标签撞名、
// 与登记的身份条目撞名(画布手里有注册表)在这里先拦 —— 保存面由后端把关
const execOpen = ref(false)
const execForm = reactive({ key: '', display: '' })
const execError = ref('')
const execService = computed(() => stepService(currentStep.value) ?? '')
const execKeyOk = computed(() => PARTICIPANT_KEY_RE.test(execForm.key.trim()))
const execLabel = computed(() => participantLabelFor(execForm.key.trim(), execService.value))

function openExecDialog(): void {
  execForm.key = ''
  execForm.display = ''
  execError.value = ''
  execOpen.value = true
}

function submitExecDialog(): void {
  const form = { ...execForm, service: execService.value }
  const clash = execKeyOk.value && registeredByName.value.has(execLabel.value)
    ? `生成的认证标签 ${execLabel.value} 与登记的身份条目同名 —— 保存会被拒;换个键` : ''
  const err = participantAddError(props.participants, form) || clash
  if (err) { execError.value = err; return }
  emit('update:participants', withParticipantService(props.participants, form))
  execOpen.value = false
  setStepExecutor(currentStep.value, execLabel.value)
  toast.info(`已新增参与者「${form.display.trim() || form.key.trim()}」—— `
    + '在执行配置里把它的认证标签绑定到身份条目之后,这一步才能运行')
}

// 从当前配置选人(改造计划 S07):选中先确认 —— 键只读(配置里的键),显示名可填
// (空 = 用键);键在场景的别的服务上声明过时预填它的显示名。确定 = 声明这一位
// 参与者 × 本服务并选中;校验与就地新增同一道(本地形态 + 与登记的身份条目撞名)
const pickOpen = ref(false)
const pickForm = reactive({ key: '', identity: '', display: '' })
const pickError = ref('')
const pickLabel = computed(() => participantLabelFor(pickForm.key, execService.value))

function openPickDialog(key: string): void {
  const c = configCands.value.candidates.find((x) => x.key === key)
  if (!c || !c.keyOk) return
  pickForm.key = c.key
  pickForm.identity = c.identity
  pickForm.display = props.participants?.find((p) => p.key === key)?.display ?? ''
  pickError.value = ''
  pickOpen.value = true
}

function submitPickDialog(): void {
  const form = { key: pickForm.key, display: pickForm.display, service: execService.value }
  const clash = registeredByName.value.has(pickLabel.value)
    ? `生成的认证标签 ${pickLabel.value} 与登记的身份条目同名 —— 保存会被拒;换个键` : ''
  const err = participantAddError(props.participants, form) || clash
  if (err) { pickError.value = err; return }
  emit('update:participants', withParticipantService(props.participants, form))
  pickOpen.value = false
  setStepExecutor(currentStep.value, pickLabel.value)
  toast.info(`已按配置「${currentConfigName.value}」声明参与者「${form.key}」—— `
    + '映射留在配置里;保存场景后复核它在本服务上的匹配')
}

/** 策略表单候选映射(#2):kind 定字段名 — assertion 用 target,extract 用 expression */
function strategyCandidates(s: StrategyView): Record<string, string[]> {
  const fields = s.kind === 'assertion' ? ['target'] : s.kind === 'extract' ? ['expression'] : []
  // B1:候选 = 端点 assertable ∪ 响应样本解析(数组下标天然正确)
  const platePaths = [...currentAssertable.value, ...samplePaths.value]
  if (!fields.length || !platePaths.length) return {}
  // 候选列表 = 运行期真实语义(scratch 域),用户选了即正确
  return Object.fromEntries(
    fields.map((f) => [f, platePaths.map(toScratchPath)])
  )
}

// ── B1 响应样本路径推断 ──
const sampleOpen = ref(false)
const sampleText = ref('')
const sampleError = ref('')
/** plate 域候选路径(resolve-paths 产物);strategyCandidates 统一转 scratch 域 */
const samplePaths = ref<string[]>([])

async function onParseSample() {
  sampleError.value = ''
  let parsed: unknown
  try {
    parsed = JSON.parse(sampleText.value)
  } catch {
    sampleError.value = 'JSON 解析失败 — 请粘贴合法 JSON 响应体'
    return
  }
  try {
    const paths = await resolveResponsePaths(parsed)
    samplePaths.value = paths.map((p) => p.path)
    if (!samplePaths.value.length) {
      sampleError.value = '未解析出路径 — 样本需为 JSON 对象或数组'
    }
  } catch {
    sampleError.value = '解析失败 — plate 服务不可达或返回异常'
  }
}

/** 由 endpoint 契约(/full 原料)构造初始策略,替代硬编码 $.status eq 200 */
function buildInitialStrategies(full: EndpointFullView | undefined): StrategyView[] {
  // 保底第一条: HTTP 层状态断言(与旧行为一致)
  const strategies: StrategyView[] = [
    { kind: 'assertion', target: toScratchPath('$.status'), operator: 'eq', expected: 200, message: '', soft: false },
  ]
  if (!full) return strategies
  const r200 = full.responses?.['200']
  const assertable = assertablePaths(r200?.declarations)
  const successCriteria = full.metadata?.success_criteria || ''
  // 契约驱动追加: success_criteria 非空 且 响应确有 code 断言位
  if (successCriteria) {
    const codeTarget = CODE_TARGET_CANDIDATES.find((c) => assertable.includes(c))
    if (codeTarget) {
      strategies.push({
        kind: 'assertion', target: toScratchPath(codeTarget), operator: 'eq', expected: 0,
        message: successCriteria, soft: false,
      })
    }
  }
  return strategies
}

/**
 * 从接口目录把 endpoint 加入步骤流:拉 /full 组装初始 step(策略/初始 body)。
 * 契约禁令(spec 2026-08-27 §1.6):目录插入只此一次写 call.service(初值
 * = 规范目录名);任何 plate 拉取驱动的回写不得再触碰该字段 — 它是用户
 * 引用键(可为别名全串),step.endpoint 才是目录锚点(M3)。
 */
const pendingService = ref<{
  step: StepView; name: string; options: string[]; reason: 'ambiguous' | 'unknown'
} | null>(null)
function confirmService(service: string) {
  const pending = pendingService.value
  if (!pending || !pending.options.includes(service)) return
  pendingService.value = null
  appendEndpoint(pending.step, pending.name, service)
}
function appendEndpoint(step: StepView, name: string, service: string) {
  stepCall(step)!.service = service
  local.push(step)
  orch.steps.push({ enabled: true, name })
  activeStepIdx.value = local.length - 1
  subView.value = null
  void nextTick(() => execSelectEl.value?.focus())
  toast.success('已加入步骤 ' + name + ' · ' + service)
}

async function onAddEndpoint(ep: Pick<EndpointFullView, 'id' | 'name'> & Partial<EndpointFullView> & { catalogService?: string }) {
  if (!ep || adding.value) return
  adding.value = true
  try {
    // 拉 plate /api/endpoint/{id}/full 取字段契约 + 策略原料
    // (assertable 面 / success_criteria);失败仍以原始信息加入
    // (用户投诉过的"裸 JSON"兜底)。
    const full = await ensureEndpointFull(ep.id, { ref: props.plateRefOf?.(ep.system || ep.id.split('.')[0]) })
    if (!full) toast.warning('拉取完整接口定义失败, 仍以原始信息加入')
    // 预填面:解析态 != carry 的浅层叶子(新步骤零增量 → 读共识默认);
    // 深层/数组子孙不落库(D7:深层默认只展示,防挡 carry 整包注入,
    // 模板路径落数组子孙会物化 dict 顶替 array 的错误形态)
    const fields = prefillBindings(full?.request?.declarations)
    const strategy = buildInitialStrategies(full)
    // 初始 body:只合成浅层 default/example(carry/契约默认移交注入通道)
    const initialBody = deepDefaults(fields)
    // M4/Release 6.2:接口步骤只存场景自有字段 —— step.endpoint(M3
    // 锚点) + call.{service, headers 追加面, path_params 取值};
    // protocol/method/path/timeout/binding headers 等 binding 派生字段
    // 不落库(存储出现即 plate 重投影拒收),展示经投影查询(4.8),
    // 执行由 /convert 重投影(4.5)。
    const pathTpl: string = full?.binding?.path || ep.binding?.path || ep.path || ''
    const pp: Record<string, string> = {}
    for (const m of pathTpl.matchAll(/\{([A-Za-z0-9_]+)\}/g)) {
      pp[m[1]] = pp[m[1]] ?? ''   // 占位符显式占位,编辑器即取即填
    }
    const newStep: StepView = {
      kind: 'step',
      // plate 契约描述优先(/full → 目录行),name 仅最后兜底
      description: full?.description || ep.description || ep.name,
      endpoint: ep.id,
      call: {
        kind: 'call',
        service: full?.service || ep.service || '',
        headers: {},
        ...(Object.keys(pp).length ? { path_params: pp } : {}),
      },
      request: {
        kind: 'request',
        body: initialBody,
      },
      strategy,
    }
    const options = [...new Set([full?.service, ep.service, ep.catalogService].filter((s): s is string => !!s))]
    const inferred = options.length > 0
    if (!inferred) options.push(...catalogNames.value)
    if (!options.length) {
      // 一个候选都没有:目录读取失败过的话,问题多半在目录(横幅上有「重试」),
      // 不是「接口没登记」—— 话要说对
      if (registryDegraded.value) {
        return toast.warning('没能确定接口的基础服务,服务目录又读取失败 —— 请先点横幅上的「重试」重新读取,再加进来')
      }
      return toast.warning('接口没有基础服务，请先在服务注册中登记')
    }
    if (!inferred) {
      pendingService.value = { step: newStep, name: ep.name, options, reason: 'unknown' }
      return
    }
    if (options.length > 1) {
      pendingService.value = { step: newStep, name: ep.name, options, reason: 'ambiguous' }
      return
    }
    appendEndpoint(newStep, ep.name, options[0])
  } finally {
    adding.value = false
  }
}

function removeStep(i: number) {
  // fsMap 位置重映射:删除步后,其后步骤左移
  // 一格 —— 不重映射会把字段状态串到错位的步骤;被删步的状态丢弃。
  const moved: Record<string, Record<string, FieldState>> = {}
  for (const [k, v] of Object.entries(fsMap)) {
    const o = Number(k)
    if (o === i) continue
    moved[String(o < i ? o : o - 1)] = v
  }
  local.splice(i, 1)
  orch.steps.splice(i, 1)  // 保持与 local 同序同长
  pruneBadgeBook()
  _replaceFs(moved)
  if (activeStepIdx.value >= local.length) activeStepIdx.value = Math.max(0, local.length - 1)
}

/**
 * 控制行「复制」:深拷贝 step + orch 元数据,插入紧随其后。
 * step 数据本体不可加字段(草稿原样进 /convert),JSON 深克隆即纯副本;
 * WeakMap 侧挂 key 对新对象按需分配,无需处理。
 */
function copyStep(i: number) {
  // fsMap 位置重映射:副本插入 i+1,其后步骤
  // 右移一格;副本 = 全新步骤,**不继承**原步字段状态。
  const moved: Record<string, Record<string, FieldState>> = {}
  for (const [k, v] of Object.entries(fsMap)) {
    const o = Number(k)
    moved[String(o < i + 1 ? o : o + 1)] = v
  }
  const clone = JSON.parse(JSON.stringify(local[i])) as StepView
  local.splice(i + 1, 0, clone)
  const name = orch.steps[i]?.name || stepPath(local[i]) || 'step'
  orch.steps.splice(i + 1, 0, {
    ...(orch.steps[i] ?? { enabled: true, name: '' }),
    name: `${name}(副本)`,
  })
  _replaceFs(moved)
  activeStepIdx.value = i + 1
  toast.success(`已复制 step ${i + 1}(副本插入其后,可改名单独编排)`)
}

// ── 步骤拖拽重排(#5) ─────────────────────────────────────────────
// item-key 不能写进 step 数据本体(草稿原样进 /convert,不能加字段),
// 用 WeakMap 给对象侧挂稳定 key — key 生命周期与对象引用一致,天然免清理。
const stepKeys = new WeakMap<object, number>()
let stepKeySeq = 0
function stepKey(s: object): number {
  let k = stepKeys.get(s)
  if (k === undefined) {
    k = ++stepKeySeq
    stepKeys.set(s, k)
  }
  return k
}

/**
 * draggable @end:同步 orch.steps(same splice)并让 activeStepIdx 跟随
 * 被拖动的 step。选中项身份从 orch.steps 取 — local 此刻是否已被
 * vuedraggable 重排取决于 sortable 内部事件序,而 orch 只有本函数一处写,
 * 时序自定;且 orch 与重排前的 local 下标对齐,activeStepIdx 正是旧下标。
 */
function onStepReordered(evt: { oldIndex?: number; newIndex?: number }) {
  const { oldIndex, newIndex } = evt
  if (oldIndex == null || newIndex == null || oldIndex === newIndex) return
  // fsMap 位置重映射:拖拽重排后,被移动步与其
  // 途经步骤的位置都变 —— 不重映射同样串数据。
  const moved: Record<string, Record<string, FieldState>> = {}
  for (const [k, v] of Object.entries(fsMap)) {
    const o = Number(k)
    let nw = o
    if (o === oldIndex) nw = newIndex
    else if (oldIndex < newIndex && o > oldIndex && o <= newIndex) nw = o - 1
    else if (newIndex < oldIndex && o >= newIndex && o < oldIndex) nw = o + 1
    moved[String(nw)] = v
  }
  const selected = orch.steps[activeStepIdx.value]
  const spliced = orch.steps.splice(oldIndex, 1)[0]
  orch.steps.splice(newIndex, 0, spliced)
  _replaceFs(moved)
  if (selected) {
    const next = orch.steps.indexOf(selected)
    if (next >= 0) activeStepIdx.value = next
  }
}

</script>

<style scoped>
/* 表单控件统一外观走 composer.css (.c-form) */
.canvas-shell { width: 100%; }

/* 注册表降级/截断横幅(FE-02 口径:失败≠空态,有 data-testid 与重试) */
.registry-banner {
  margin-bottom: 0.75rem;
  padding: 0.5rem 0.75rem;
  font-size: 0.75rem;
  line-height: 1.6;
  color: var(--proof-warning);
  background: var(--proof-warning-bg);
  border: 1px solid rgb(var(--proof-rgb-warning) / 0.4);
  border-radius: 0.375rem;
}
.registry-retry {
  margin-left: 0.375rem;
  padding: 0.125rem 0.5rem;
  font-size: 0.6875rem;
  color: var(--proof-warning);
  background: transparent;
  border: 1px solid rgb(var(--proof-rgb-warning) / 0.4);
  border-radius: 0.25rem;
  cursor: pointer;
}
.registry-retry:hover { background: var(--proof-warning-bg); }

/* 三栏自适应: 宽屏 3 栏, 中屏两栏 (信息面板下移), 窄屏单列
   (gap 16px 对齐 ①-③ 页 .c-page 卡片间隔) */
.three-col {
  display: grid;
  grid-template-columns: minmax(16.25rem, 20rem) minmax(0, 1fr) minmax(15rem, 18.75rem);
  gap: 1rem;
  min-height: 37.5rem;
  align-items: start;
}
@media (max-width: 1280px) {
  .three-col { grid-template-columns: minmax(15rem, 18.75rem) minmax(0, 1fr); }
  .col-info { grid-column: 1 / -1; }
  /* 全宽时三卡自适应并肩(step 信息横贯,VRP+CPP 并排;~640px 下自动单列) */
  .col-stack {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(17.5rem, 1fr));
    gap: 1rem;
    align-items: start;
  }
  .col-stack .info-card { grid-column: 1 / -1; }
}
@media (max-width: 860px) {
  .three-col { grid-template-columns: minmax(0, 1fr); }
}

/* 右栏卡堆: step 信息 / 变量注册表 / 常量池 三张独立卡,块间隔对齐 .c-page */
.col-stack {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  min-width: 0;
}

/* 列卡与 ①-③ 页 .c-card 同款(白卡 20px 24px + col-head 分隔线) */
.col {
  background: var(--c-surface);
  border: 1px solid var(--c-border);
  border-radius: 0.625rem;
  padding: 1.25rem 1.5rem;
  display: flex; flex-direction: column;
}

.col-head {
  margin-bottom: 1rem; padding-bottom: 0.75rem;
  border-bottom: 1px solid var(--c-divider);
  display: flex; justify-content: space-between; align-items: flex-start; gap: 0.5rem;
}
.col-head h3 { margin: 0 0 0.125rem; font-size: 0.875rem; font-weight: 600; }
.col-head .muted { margin: 0; font-size: 0.6875rem; color: var(--c-text-tertiary); }

.add-step {
  display: inline-flex; align-items: center; gap: 0.25rem;
  background: var(--c-accent);
  color: var(--proof-on-primary); border: none; border-radius: 0.375rem;
  padding: 0.375rem 0.75rem; font-size: 0.75rem; font-weight: 600;
  cursor: pointer; transition: background 0.15s;
  white-space: nowrap;
}
.add-step:hover { background: var(--accent-hover, var(--accent-hover)); }

/* step list — 6 卡滚动视口:>6 卡出滚动条,卡定高 90px;
   细滚动条 6px 圆角(进度条观感) */
.step-list {
  display: flex; flex-direction: column; gap: 0.375rem; flex: 1;
  overflow-y: auto; min-height: 0;
  max-height: calc(6 * 5.625rem + 5 * 0.375rem);   /* 570px:6 卡 + 行间隙 */
  scrollbar-width: thin;
}
.step-list::-webkit-scrollbar { width: 0.375rem; }
.step-list::-webkit-scrollbar-track { background: transparent; }
.step-list::-webkit-scrollbar-thumb {
  background: var(--c-border-strong, var(--color-border-secondary)); border-radius: 0.1875rem;
}
.step-list::-webkit-scrollbar-thumb:hover { background: var(--c-text-tertiary); }
/* draggable 容器接管行布局与行间距(行现在挂在这一层,不再直接挂 .step-list) */
.step-drag-area { display: flex; flex-direction: column; gap: 0.375rem; }
/* 拖拽手柄:左列全高把手条(加大命中面积 — 整条左缘 24×74
   皆可发起拖拽),grab 光标;仅手柄列可拖(handle 限定),
   行其余区域仍是点击选中 */
.step-handle {
  flex-shrink: 0;
  width: 1.5rem;
  display: flex; align-items: center; justify-content: center;
  color: var(--c-border-strong, var(--color-border-secondary));
  cursor: grab;
  font-size: 0.875rem;
  line-height: 1;
  user-select: none;
  border-radius: 0.25rem;
  margin-left: -0.125rem;
}
.step-handle:active { cursor: grabbing; }
.step-row:hover .step-handle { color: var(--c-text-tertiary); }

/* W11 三态徽标(与 method/service 同行定高,不推挤布局) */
.ver-badge {
  display: inline-flex; align-items: center; height: 1rem;
  padding: 0 0.375rem; border-radius: 0.1875rem; white-space: nowrap;
  font-size: 0.65625rem; font-weight: 600; line-height: 1;
}
.ver-badge.v-pinned { background: rgb(var(--proof-rgb-primary) / .1); color: var(--proof-hover); }
.ver-badge.v-working { background: rgb(var(--proof-rgb-warning) / 0.12); color: var(--sl-warn); }
.ver-badge.v-external { background: rgb(var(--proof-rgb-muted) / 0.14); color: var(--color-text-strong); }
.ver-badge.v-unknown { background: rgb(var(--proof-rgb-failed) / .1); color: var(--proof-failed); }
.step-row.sortable-ghost { opacity: 0.4; border-style: dashed; }
/* 四区卡片:左把手列 + 右内容列;定高 90px = 8pad + 名称行
   (flex≈20) + 3gap + meta 15 + 3gap + path 13 + 3gap + 控制行 17 + 8pad;
   定高同时是 6 卡视口计量基准与徽标补显免抖兜底 */
.step-row {
  display: flex; align-items: stretch; gap: 0.375rem;
  height: 5.625rem; box-sizing: border-box; overflow: hidden;
  padding: 0.5rem 0.75rem 0.5rem 0.25rem;
  background: var(--c-bg-secondary);
  border: 1px solid transparent;
  border-radius: 0.5rem;
  cursor: pointer;
  transition: all 0.15s;
}
.step-row:hover { background: var(--c-surface); border-color: var(--c-border); }
.step-row.active {
  background: var(--c-accent-soft);
  border-color: var(--c-accent-soft-border);
}
.step-row.disabled { opacity: 0.55; }
/* 内容列:名称/meta/path/控制 四行纵向 */
.step-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.1875rem; }
/* ① 名称行:序号 + 名(ellipsis)+ 开关 */
.step-main { flex: 1; min-width: 0; display: flex; align-items: center; gap: 0.5rem; }
/* 序号圆徽:line-height 1 + border-box 消字体度量偏移(数字视觉居中);
   20px 直径撑足名称行,双位数也不挤 */
.step-idx {
  width: 1.25rem; height: 1.25rem; border-radius: 50%;
  box-sizing: border-box;
  background: var(--c-surface); color: var(--c-text-secondary);
  font-size: 0.6875rem; font-weight: 700; line-height: 1;
  display: flex; align-items: center; justify-content: center;
  border: 1px solid var(--c-border);
  flex-shrink: 0;
}
.step-row.active .step-idx {
  background: var(--c-accent);
  color: var(--proof-on-primary); border-color: transparent;
}
.step-name { flex: 1; min-width: 0; font-size: 0.8125rem; font-weight: 600; color: var(--c-text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.step-row.active .step-name { color: var(--c-accent); }
/* ② meta 行:method/service/carry 同行定高(nowrap) */
.step-meta {
  display: flex; gap: 0.25rem; align-items: center;
  height: 0.9375rem; min-width: 0;
  font-size: 0.625rem; color: var(--c-text-secondary);
  flex-wrap: nowrap;
}
.method-badge, .svc-tag, .carry-badge {
  display: inline-flex; align-items: center;
  height: 0.9375rem; padding: 0 0.3125rem; border-radius: 0.1875rem;
  font-size: 0.5625rem; flex-shrink: 0; line-height: 1;
}
.method-badge { font-family: var(--font-mono); font-weight: 700; background: var(--soft-neutral-bg); color: var(--color-text-strong); }
.method-badge.m-get { background: var(--proof-selected); color: var(--proof-active); }
.method-badge.m-post { background: var(--proof-passed-bg); color: var(--proof-passed); }
.method-badge.m-put { background: var(--proof-warning-bg); color: var(--proof-warning); }
.method-badge.m-delete { background: var(--proof-failed-bg); color: var(--proof-failed); }
.method-badge.m-patch { background: var(--proof-blocked-bg); color: var(--proof-blocked); }
/* carry 只读徽标:灰底中性色(platform 注入,编排器零感知,仅提示) */
.carry-badge {
  font-family: var(--font-mono); font-weight: 700;
  background: var(--color-border-tertiary); color: var(--color-text-secondary); cursor: default;
}
/* 调试条件下的缺项标识(第三步第三片 · 画布):这一步有缺项 / 不对时亮「!」 */
.step-issue {
  display: inline-flex; align-items: center; justify-content: center;
  width: 1rem; height: 1rem; border-radius: 50%;
  font-size: 0.6875rem; font-weight: 700; cursor: help;
}
.step-issue.gap { background: var(--proof-warning-bg); color: var(--proof-warning); }
.step-issue.bad { background: #fde7e5; color: #b3261e; }
.svc-tag {
  background: var(--soft-neutral-bg); color: var(--color-text-strong);
  max-width: 6rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
/* ③ path 独占行:不再与 meta 挤一行,尾部截断;
   api-summary 里同名 span 沿用(行内 13px 定高不破坏其 flex 行) */
.ep-path {
  flex: 0 1 auto; min-width: 0; height: 0.8125rem; line-height: 0.8125rem;
  font-family: var(--font-mono); font-size: 0.625rem; color: var(--c-text-tertiary);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.step-row :deep(.el-switch) { transform: scale(0.8); }
/* ④ 功能控制行:复制/删除,幽灵文字按钮(无边框压进 17px 行高) */
.step-actions { height: 1.0625rem; display: flex; align-items: center; gap: 0.625rem; }
.step-act {
  display: inline-flex; align-items: center; gap: 0.1875rem;
  background: transparent; border: none; padding: 0;
  font-size: 0.625rem; font-family: inherit; line-height: 1;
  color: var(--c-text-tertiary); cursor: pointer;
  transition: color 0.15s;
}
.step-act:hover { color: var(--c-accent); }
.step-act.step-del:hover { color: var(--proof-failed); }

.step-empty {
  display: flex; flex-direction: column; align-items: center; gap: 0.75rem;
  padding: 2.5rem 1rem; text-align: center; color: var(--c-text-tertiary);
}
.step-empty svg { color: var(--c-border-strong); }
.step-empty p { margin: 0; font-size: 0.8125rem; }
.empty-cta {
  display: inline-flex; align-items: center; gap: 0.25rem;
  background: var(--c-accent); color: var(--proof-on-primary); border: none; border-radius: 0.375rem;
  padding: 0.5rem 1rem; font-size: 0.75rem; font-weight: 600;
  cursor: pointer;
}
.empty-cta:hover { background: var(--accent-hover, var(--accent-hover)); }

/* fields editor */
.fields-shell { flex: 1; }
.fields-head {
  padding-bottom: 0.875rem;
  border-bottom: 1px solid var(--c-divider);
  margin-bottom: 1rem;
}
.fields-head-row { display: flex; align-items: center; gap: 0.625rem; }
.api-summary {
  display: flex; align-items: center; gap: 0.375rem; flex-wrap: wrap;
  margin-top: 0.5rem; padding: 0.375rem 0.625rem;
  background: var(--c-bg-secondary);
  border: 1px solid var(--c-border);
  border-radius: 0.375rem;
}
.api-summary .ep-path { font-size: 0.6875rem; }

/* ── 服务引用双显(spec §1.4):目录事实只读缩略之上,引用下拉 + 内联创建 ── */
.svc-ref {
  display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;
  margin-top: 0.375rem; padding: 0.375rem 0.625rem;
  background: var(--c-bg-secondary);
  border: 1px solid var(--c-border);
  border-radius: 0.375rem;
  font-size: 0.6875rem;
}
.svc-ref-label {
  flex-shrink: 0;
  font-size: 0.625rem; font-weight: 600; text-transform: uppercase;
  color: var(--c-text-tertiary);
}
.svc-ref-select {
  border: 1px solid var(--c-border);
  border-radius: 0.3125rem;
  background: var(--c-surface);
  color: var(--c-text);
  font-size: 0.6875rem; font-family: var(--font-mono);
  padding: 0.1875rem 0.375rem;
  max-width: 16.25rem;
  outline: none;
}
.svc-ref-select:focus { border-color: var(--c-accent); }
/* 执行人行(服务引用行的下一行):同一形制,行距收紧 */
.exec-ref { margin-top: 0.25rem; }
.exec-select { max-width: 20rem; }
.exec-select:disabled { opacity: 0.6; cursor: not-allowed; }
/* 就地新增参与者弹层 */
.exec-dlg-hint { margin: 0; font-size: 0.75rem; line-height: 1.6; color: var(--c-text-secondary); }
.exec-dlg-form { display: flex; flex-direction: column; gap: 0.5rem; }
.exec-dlg-row { display: flex; gap: 0.5rem; align-items: center; }
.exec-dlg-row > span { min-width: 3.5rem; font-size: 0.75rem; color: var(--c-text-secondary); }
.exec-dlg-row .h-8 { flex: 1; }
.exec-dlg-preview { margin: 0; font-size: 0.6875rem; color: var(--c-text-secondary); }
.exec-dlg-err { margin: 0; font-size: 0.75rem; color: var(--sl-bad); }
/* 跨服务键置底置灰(可选项,非禁用 — 显示级语义,不阻断选择) */
.svc-ref-select .dim { color: var(--color-text-tertiary); }
/* 引用告警:黄=裸声明/跨服务(可跑但提示),红=未声明(运行前需补 URL) */
.svc-ref-warn { font-size: 0.625rem; font-weight: 600; }
.svc-ref-warn.warn { color: var(--sl-warn); }
.svc-ref-warn.error { color: var(--sl-bad); }
/* F4 来源三态 tag:系统(灰)/ 配置(蓝)/ 已登记(绿)/ 覆盖(紫) */
.svc-src-tag {
  flex-shrink: 0;
  font-size: 0.625rem; font-weight: 600;
  padding: 0.0625rem 0.4375rem; border-radius: 62.4375rem;
  border: 1px solid transparent;
}
.svc-src-tag.src-sys { color: var(--color-text-secondary); background: rgb(var(--proof-rgb-muted) / 10%); border-color: rgb(var(--proof-rgb-muted) / 35%); }
.svc-src-tag.src-cfg { color: var(--proof-hover); background: rgb(var(--proof-rgb-primary) / 10%); border-color: rgb(var(--proof-rgb-primary) / 35%); }
.svc-src-tag.src-reg { color: var(--sl-ok); background: rgb(var(--proof-rgb-passed) / 10%); border-color: rgb(var(--proof-rgb-passed) / 40%); }
.svc-src-tag.src-override { color: var(--proof-blocked); background: rgb(var(--proof-rgb-blocked) / 10%); border-color: rgb(var(--proof-rgb-blocked) / 35%); }
.svc-ref-url {
  width: 100%;
  font-family: var(--font-mono); font-size: 0.625rem;
  color: var(--c-text-tertiary);
  word-break: break-all;
}
.desc-readonly {
  margin: 0;
  font-size: 0.78125rem;
  color: var(--c-text-secondary);
  line-height: 1.7;
}
.fields-title { display: flex; align-items: center; gap: 0.5rem; flex: 1; }
.title-num {
  width: 1.75rem; height: 1.75rem; border-radius: 0.375rem;
  background: var(--c-accent);
  color: var(--proof-on-primary); font-size: 0.8125rem; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
}
.title-input {
  border: none; background: transparent;
  font-size: 1.125rem; font-weight: 700; color: var(--c-text);
  flex: 1; outline: none;
  padding: 0.25rem 0;
  border-bottom: 2px solid transparent;
  min-width: 0;
}
.title-input:focus { border-bottom-color: var(--c-accent); }
.step-kind {
  padding: 0.25rem 0.625rem; border-radius: 62.4375rem;
  background: var(--proof-blocked-bg); color: var(--proof-blocked);
  font-size: 0.6875rem; font-weight: 600;
}

.input-tag {
  display: inline-block; background: var(--c-accent);
  color: var(--proof-on-primary); font-size: 0.625rem; font-weight: 700;
  padding: 0.125rem 0.375rem; border-radius: 0.25rem; margin-right: 0.25rem;
}

.code-input :deep(.el-textarea__inner) {
  font-family: var(--font-mono); font-size: 0.75rem; line-height: 1.5;
  background: #1e1e2e; color: #a6e3a1;
  border-radius: 0.375rem; box-shadow: 0 0 0 1px #313244;
  padding: 0.625rem 0.75rem;
}
.code-input :deep(.el-textarea__inner::placeholder) { color: var(--proof-muted); }

/* 附带字段 (Type C) 折叠区 — 平面化: 去渐变,保留琥珀色语义 */
.extra-fields {
  margin-top: 0.625rem;
  border: 1px solid rgb(var(--proof-rgb-warning) / 0.4); border-radius: 0.5rem;
  background: var(--proof-warning-bg);
}
.extra-head {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.5rem 0.75rem; cursor: pointer;
  font-size: 0.75rem; font-weight: 600; color: var(--proof-warning);
}
.extra-head svg { transition: transform 0.15s; }
.extra-head svg.open { transform: rotate(180deg); }
.extra-hint { margin-left: auto; font-size: 0.6875rem; font-weight: 400; color: var(--sl-warn); }
.extra-body { padding: 0 0.75rem 0.625rem; display: flex; flex-direction: column; gap: 0.25rem; }
.extra-row {
  display: flex; align-items: center; gap: 0.375rem;
  padding: 0.25rem 0.375rem; background: var(--c-surface); border-radius: 0.25rem;
  font-size: 0.6875rem;
}
.extra-key { color: var(--accent); font-weight: 600; }
.extra-arrow { color: var(--c-text-tertiary); }
.extra-val { color: var(--sl-ok); }
.extra-tag {
  margin-left: auto; padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  font-size: 0.5625rem; font-weight: 700; text-transform: uppercase;
}
.t-c { background: var(--proof-warning-bg); color: var(--proof-warning); }

/* 字段栅格自适应 */
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(12.5rem, 1fr)); gap: 0 0.875rem; }
.grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: 0 0.875rem; }

/* extract 行 — 走共享 kv 栅格 */
.extract-row { margin-bottom: 0.25rem; }
.ex-path :deep(.el-input__wrapper) { font-family: var(--font-mono); }
.add-extract { width: 100%; }

/* 策略区(语法 dim 驱动) */
.strategy-area { width: 100%; }

/* B1 响应样本折叠条:折叠态只占一行;展开 textarea + 解析按钮 */
.sample-bar { margin-bottom: 0.375rem; }
.sample-toggle {
  border: none; background: transparent; padding: 0.125rem 0;
  font-size: 0.6875rem; color: var(--color-text-secondary); cursor: pointer;
}
.sample-toggle:hover { color: var(--proof-primary); }
.sample-body { display: flex; flex-direction: column; gap: 0.375rem; margin-top: 0.25rem; }
.sample-input {
  box-sizing: border-box; width: 100%;
  font-family: var(--font-mono); font-size: 0.75rem;
  border: 1.5px solid var(--proof-border); border-radius: 0.5rem;
  padding: 0.5rem 0.625rem; outline: none; resize: vertical;
  background: var(--proof-subtle); color: var(--proof-text);
}
.sample-input:focus { border-color: var(--proof-primary); background: var(--c-surface); }
.sample-actions { display: flex; align-items: center; gap: 0.625rem; }
.sample-parse {
  border: 1px solid var(--proof-control-border); background: var(--surface-raised); border-radius: 0.375rem;
  padding: 0.25rem 0.75rem; font-size: 0.75rem; cursor: pointer;
}
.sample-parse:hover { background: var(--proof-selected); border-color: var(--proof-primary); }
.sample-error { font-size: 0.6875rem; color: var(--sl-bad); }
.sample-ok { font-size: 0.6875rem; color: var(--proof-passed); }
.add-strategy { width: 100%; }
.strat-kind-tag {
  margin-left: 0.5rem;
  font-family: var(--font-mono); font-size: 0.625rem;
  color: var(--color-text-tertiary);
}

/* headers KV 行 — 独立 flex 布局(元素数可变: key/val/ⓘ/×/chips,
   不能用 .c-kv-row 的固定 4 列 grid,多出的子元素会溢出格子叠层) */
.hdr-rows { width: 100%; display: flex; flex-direction: column; gap: 0.375rem; }
.hdr-row {
  display: flex; align-items: center; gap: 0.375rem; flex-wrap: wrap;
  padding: 0.375rem;
  background: var(--c-bg-secondary);
  border-radius: 0.375rem;
}
.hdr-key { width: 10.625rem; flex-shrink: 0; }
.hdr-val { flex: 1; min-width: 12.5rem; }
.hdr-pick { color: var(--proof-primary); flex-shrink: 0; }
.hdr-pick:hover { background: var(--proof-selected); color: var(--accent-hover); }
/* Ⓥ 变量选择器:绿系,与 ⓘ(认证,靛蓝)区分 */
.hdr-var { color: var(--proof-passed); }
.hdr-var:hover { background: var(--proof-passed-bg); color: var(--proof-passed); }
.hdr-row .c-kv-del { flex-shrink: 0; }
.ref-chip { margin-top: 0.125rem; }

/* ${auth.*} 引用徽章:绿=可解析 / 红=悬空 */
.ref-chip {
  display: inline-flex; align-items: center; gap: 0.3125rem;
  font-family: var(--font-mono); font-size: 0.625rem;
  padding: 0.0625rem 0.4375rem; border-radius: 0.1875rem;
  background: var(--proof-passed-bg); color: var(--proof-passed); border: 1px solid rgb(var(--proof-rgb-passed) / 0.4);
}
.ref-chip.dangling { background: var(--proof-failed-bg); color: var(--proof-failed); border-color: rgb(var(--proof-rgb-failed) / 0.4); }
.ref-chip-dot { width: 0.3125rem; height: 0.3125rem; border-radius: 50%; background: currentColor; }
.ref-chip-note { font-family: inherit; opacity: 0.85; }

/* fields empty */
.fields-empty {
  flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 0.5rem; color: var(--c-text-tertiary);
}
.fields-empty svg { color: var(--c-border-strong); }
.fields-empty p { margin: 0; font-size: 0.8125rem; }
.fields-empty .muted { font-size: 0.75rem; }

/* info panel */
.info-body { display: flex; flex-direction: column; gap: 0.75rem; }
.info-block {
  display: flex; gap: 0.5rem; align-items: flex-start;
  padding: 0.625rem 0.75rem; background: var(--c-bg-secondary); border-radius: 0.5rem;
}
.info-k {
  width: 3.125rem; flex-shrink: 0;
  font-size: 0.6875rem; color: var(--c-text-tertiary); text-transform: uppercase; font-weight: 600;
}
.info-v { flex: 1; font-size: 0.75rem; display: flex; flex-wrap: wrap; gap: 0.25rem; align-items: center; }
.info-v code { font-family: var(--font-mono); font-size: 0.6875rem; color: var(--c-accent); background: var(--c-surface); padding: 0.0625rem 0.25rem; border-radius: 0.1875rem; word-break: break-all; }
.badge { background: var(--proof-blocked-bg); color: var(--proof-blocked); padding: 0.125rem 0.5rem; border-radius: 0.25rem; font-size: 0.6875rem; font-weight: 600; }
.status-pill { padding: 0.125rem 0.5rem; border-radius: 0.25rem; font-size: 0.6875rem; font-weight: 600; }
.status-pill.on { background: var(--proof-passed-bg); color: var(--proof-passed); }
.status-pill.off { background: var(--proof-failed-bg); color: var(--proof-failed); }
.extract-line { font-size: 0.625rem; width: 100%; }
/* 响应字段行(#2):字段名 + ui_kind 小标,断言/extract 目标参考 */
.resp-field-line {
  display: flex; align-items: center; gap: 0.375rem;
  font-size: 0.625rem; width: 100%;
}
.resp-field-kind {
  font-family: var(--font-mono); font-size: 0.5625rem;
  color: var(--color-text-tertiary); background: var(--soft-neutral-bg);
  padding: 0 0.25rem; border-radius: 0.1875rem;
}
.info-empty { padding: 2.5rem 0; text-align: center; font-size: 0.75rem; }

/* ── IO 重叠页签(Chrome 造型):选中签与面板连体,相邻签被压在下面 ── */
.io-tabs {
  display: flex;
  align-items: flex-end;
  position: relative;
  margin-bottom: -0.0625rem;               /* 压住面板上缘边框,连体 */
}
.io-tab {
  position: relative;
  box-sizing: border-box;
  display: flex; align-items: center; justify-content: center; gap: 0.5rem;
  flex: none;
  width: calc(50% + 0.5rem);            /* 两签各占 1/2 + 中缝重叠各让 8px,与面板左右缘对齐 */
  height: 2.25rem;
  padding: 0 1.125rem;
  margin-right: -1rem;               /* 重叠量 */
  border-radius: 0.625rem 0.625rem 0 0;
  background: var(--proof-selected);
  border: 1px solid var(--c-border, var(--proof-border));
  border-bottom: none;
  color: var(--proof-muted);
  font-size: 0.78125rem; font-weight: 600; font-family: inherit;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}
.io-tab:hover { background: var(--proof-selected); z-index: 2; }
.io-tab:last-child { margin-right: 0; }
.io-tab:focus-visible { outline: 2px solid var(--proof-primary); outline-offset: -2px; z-index: 8; }
/* 计数徽章:idle 灰;active 域色(request indigo / response emerald) */
.io-tab .count {
  min-width: 1.125rem; height: 1.125rem; padding: 0 0.375rem;
  border-radius: 62.4375rem; display: grid; place-items: center;
  background: rgb(var(--proof-rgb-primary) / 0.16); color: var(--proof-muted);
  font-family: var(--font-mono); font-size: 0.625rem; font-weight: 700;
  transition: background 0.15s, color 0.15s;
}
/* 选中态:浮到最上层,与面板同色连体 */
.io-tab.active {
  background: var(--proof-subtle);
  color: #1f2430;
  z-index: 6;
  box-shadow: 0 1px 0 0 var(--proof-border);     /* 遮住面板上缘边框 */
}
.io-tab.active .count { background: var(--proof-light-primary); color: #fff; }
.io-tab.res.active .count { background: var(--proof-light-passed); }
/* 底部外弧(Chrome 造型),颜色随页签背景走 */
.io-tab::before, .io-tab::after {
  content: ""; position: absolute; bottom: 0;
  width: 0.625rem; height: 0.625rem;
  color: transparent; transition: color 0.15s;
  pointer-events: none;
}
.io-tab.active::before, .io-tab.active::after { color: var(--proof-dark-text); }
.io-tab::before {
  left: -0.625rem;
  background: radial-gradient(circle at 0 0, transparent 10px, currentColor 10.5px);
}
.io-tab::after {
  right: -0.625rem;
  background: radial-gradient(circle at 100% 0, transparent 10px, currentColor 10.5px);
}
/* 内容面板:与选中页签连体 */
.io-card {
  position: relative;
  z-index: 5;
  background: var(--proof-subtle);
  border: 1px solid var(--c-border, var(--proof-border));
  border-radius: 0 0 0.75rem 0.75rem;      /* 上方下圆:上缘由选中页签收口,与签宽天然对齐 */
  padding: 1rem 1.125rem 0.25rem;
  margin-bottom: 1.125rem;
}
/* Response 页状态码分组 */
.resp-specs { display: flex; flex-direction: column; gap: 0.875rem; }
.resp-spec { display: flex; flex-direction: column; gap: 0.5rem; }
.resp-spec-head { display: flex; align-items: center; gap: 0.5rem; }
.resp-status-badge {
  font-family: var(--font-mono); font-size: 0.6875rem; font-weight: 700;
  padding: 0.0625rem 0.5rem; border-radius: 0.25rem;
}
.resp-status-badge.ok { background: var(--proof-passed-bg); color: var(--proof-passed); }
.resp-status-badge.err { background: var(--proof-failed-bg); color: var(--proof-failed); }
.resp-spec-desc { font-size: 0.6875rem; color: var(--color-text-secondary); }
.resp-spec-empty { font-size: 0.71875rem; color: var(--color-text-tertiary); padding: 0.375rem 0; }
/* 右栏响应契约分组 */
.resp-contract-group { display: flex; align-items: flex-start; gap: 0.375rem; width: 100%; margin-bottom: 0.25rem; }
.resp-contract-fields { flex: 1; display: flex; flex-direction: column; gap: 0.125rem; }
/* Type C 折叠块(schema 未绑定字段) */
.typec-block {
  margin-top: 0.625rem; padding: 0.375rem 0.625rem;
  border: 1px dashed var(--color-border-secondary); border-radius: 0.5rem;
  font-size: 0.71875rem; color: var(--color-text-secondary);
}
.typec-block summary { cursor: pointer; font-weight: 600; color: var(--color-text-strong); }
.typec-line { display: flex; align-items: center; gap: 0.375rem; padding: 0.1875rem 0; }
.typec-line code { font-family: var(--font-mono); font-size: 0.6875rem; color: var(--proof-text); }
.typec-path { font-family: var(--font-mono); font-size: 0.625rem; color: var(--color-text-tertiary); }
.cf-item { display: flex; flex-direction: column; gap: 0.375rem; margin-bottom: 0.75rem; }
.cf-label { font-size: 0.6875rem; font-weight: 600; color: var(--color-text-secondary, var(--color-text-secondary)); }
</style>
