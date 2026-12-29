<!-- ExecConfigsView.vue — 执行配置管理页(执行配置分层①/③,/exec-configs)。
     个人面·全员:一套默认 + 若干命名配置。零凭证值零地址值 —— 凭证在
     凭证管理、地址在服务注册,这里只存引用键。
     2026-11-18 注册簿驱动重构 + 表单 v2(级联驱动,手写拼行退场):
     选服务 → 实例过滤(表单态,不进 payload —— §8.2 后配置不固化环境,
     执行时环境随换用身份走)→ 身份条目表(行 = 该服务注册表条目,行内
     显装载坐标/个人池解析账户/「换用为」select —— 选了即成绑定,候选按
     环境分组,跨环境换用即换实例)。存量绑定(声明 ∉ 注册表)落存量节
     保留不断数据。
     2026-11-19 表单 v3(carry 退场,用户决策):carry 值在 条目键/服务键
     + 默认值层已有维护面(运行时 条目 > 实例 > 服务 > 层默认,§8.9),
     "带什么业务参数"内聚在调用身份上 —— 配置级 carryOverrides 写面退场,
     **配置收敛为"选身份"**;存量 carryOverrides 只读保留、保存原样回写
     (执行链照常消费,端点与数据不动)。
     v4 原型改造(stitch_scenario_environment_profile_manager,
     用户拍板:信息架构照原型、.slib 基座):左栏套件列表(.svc-split +
     .svc-rail 两栏基座)替代 chip 行;右工作台节点卡化(逐服务一张
     svc-panel,展开态 = v3 表单原样,收起态摘要行),虚线追加节点大卡,
     sticky 底栏(保存/取消 + Ping All);机制说明升格显式横幅。原型中
     环境切换 Tab/节点级凭证挂载/carry 编辑/账号池与既定口径冲突,不采纳
     (§8.2 / 四层模型 / v3 退场决策)。**Ping All**:配置内全部服务部署行
     地址 ping + 换用绑定条目解析账户登录拨测(串行,ServiceAdmin
     testAllSlots 范式;场景声明条目不在本页知识范围,不测)。
     v4.1 交互加固:保存/删除/复制/设默认成功 toast(原静默
     刷新);脏检查(payload 快照比对,切换配置/新建前 confirmAction 拦截,
     内部刷新走 selectConfig 绕过);移除服务节点在有绑定/carry 时确认;
     Ping All 竞态守卫(运行中切配置 → 本轮结果作废);节点摘要 loading/
     未登记不给假「装载齐」;左栏内部分滚(标题/搜索/新建固定);底栏窄屏
     换行 + 提示省略;徽章横排;装载/拨测徽章列宽放宽。
     v4.2 工作台页签(用户决策):编辑配置(写)/ 服务列表(读)/
     关联与就绪度(诊断)/ 生效预览(验证)四页签 —— 四类任务体验不同,
     平铺互相稀释焦点。编辑页签 = 原节点卡编辑区;服务列表 = 服务装载
     概况读面(+「去编辑」定位节点);就绪度 = 地址矩阵 + 装载就绪 +
     Ping All(自底栏迁入,角标 = 缺口数);预览 = EffectivePreviewDialog
     内嵌模式(inline prop,去遮罩/关闭钮,双宿主默认弹窗行为不变)。
     新建模式隐页签(恒编辑);切配置/新建复位到编辑页签;表单态跨页签保留。
     v5 §8.10 圈定调用身份(用户决策:管理范围语义):身份条目
     表从「注册表全量摊开」改为首列「纳入」勾选 —— aliases = 本配置采用
     的声明条目集合(persist,执行链不消费);取消纳入一并移除换用;
     未勾行灰显。就绪度装载面板/服务列表概况/Ping All 拨测目标全部改
     表单态勾选集口径(取用 = 换用后条目;未换用的所选行也进面板)。
     存量行缺省 aliases → 按 bindings 声明键推导展示,保存固化。
     2026-11-19 v6 交互重构(用户决策):①「服务列表」页签撤下(内容已
     被节点卡头摘要 + 只读态已选列表覆盖;服务子页深链移到卡头);②节点卡
     两态 —— 默认只读(已选身份紧凑列表,零控件),「编辑」进入写面
     (左侧 accent 色条高亮),新加节点默认编辑;③身份选择改为「已选列表 +
     搜索加入」—— 编辑态只列已选明细(调用身份/取用/坐标/装载/换用/移除),
     注册表候选经 搜索词 + 实例过滤 收窄后从下拉按环境分组选择加入,
     不再全量罗列(注册表 >200 未全量载入时提示去服务子页)。
     ③ 关联枢纽(§8):只关联不纳入 —— 地址就绪度(部署×实例并集矩阵,
     补登录口列;Ping All 结果就地渲染)+ 深链服务注册;绑定条目→个人池
     装载就绪(registry C3a 新链:换用条目 → ref → (system, env) 账户)
     + 缺账户深链 /auths 按 (system, envId) 预填直达;服务→逐服务子页深链;
     生效预览 pickable。
     引用参与者组合(第四步第三片,2026-12-27;台账 §3.180):服务条目的参与者
     映射来源二选一 —— 直接配置(行编辑原样)/ 引用项目里的参与者组合(继承
     只读、覆盖、恢复继承、切换前对比、解除引用、提取为组合;写面在
     components/exec-configs/,判定在 utils/exec-config-reference.ts)。引用的
     三个键(mode / comboRef / overrides)是行上的一等状态(ref),不再是只能
     原样回写的 extra。个人配置不能引用。 -->
<template>
  <section class="slib" data-testid="exec-configs">
    <PageHead
      icon="sliders"
      :title="isProject ? '项目执行配置' : '配置'"
      :count="loading ? '' : `${rows.length} 套配置`"
      :subtitle="pageHelp"
    />
    <!-- 共用编辑器 · 项目变体(页面稿 P05,第四步):没有 exec_config.manage → 只读;
         有管理权 → 写明改的是项目共享的那一套 -->
    <p v-if="!canWrite" class="ec-readonly" data-testid="ec-readonly">
      只读:你没有这个项目的执行配置管理权 —— 可以查看配置、就绪度与生效预览,改动请让项目管理员来做。
      <router-link v-if="isProject" :to="modulePath(pid, 'exec-configs')"
                   class="svc-link ec-back" data-testid="ec-back-project">回到项目的执行配置 ↗</router-link>
    </p>
    <p v-else-if="isProject" class="ec-readonly" data-testid="ec-project-scope">
      {{ scopeNote }}
      <router-link :to="modulePath(pid, 'exec-configs')"
                   class="svc-link ec-back" data-testid="ec-back-project">回到项目的执行配置 ↗</router-link>
    </p>

    <div v-if="loading" class="slib-loading">加载中…</div>

    <template v-else>
      <div class="svc-split">
        <!-- ═══ 左栏:套件列表(原型左栏心智,.svc-rail sticky 内滚)═══ -->
        <aside class="svc-rail" data-testid="ec-list">
          <div class="svc-rail-title">
            <span>配置套件</span>
            <span class="n">{{ listQuery ? `${filteredRows.length}/${rows.length}` : `${rows.length}` }}</span>
          </div>
          <input v-model="listQuery" class="rail-search" type="search"
                 placeholder="搜索配置名…" data-testid="ec-list-search" />
          <div class="rail-rows">
            <button v-for="c in filteredRows" :key="c.id" type="button" class="rail-row"
                    :class="{ on: mode === 'edit' && c.id === selectedId }"
                    :data-testid="`ec-list-row-${c.id}`" @click="pick(c.id)">
              <span class="rail-name">
                <span class="rail-name-text">{{ c.name }}</span>
                <span v-if="c.isDefault" class="svc-flag green" :data-testid="`ec-list-default-${c.id}`">默认</span>
                <span v-for="t in (c.tags ?? []).slice(0, 2)" :key="t"
                      class="rail-tag" :data-testid="`ec-list-tag-${c.id}-${t}`">{{ t }}</span>
                <span v-if="(c.tags?.length ?? 0) > 2" class="rail-tag">
                  +{{ (c.tags?.length ?? 0) - 2 }}</span>
              </span>
              <span v-if="c.description" class="rail-desc"
                    :data-testid="`ec-list-desc-${c.id}`">{{ c.description }}</span>
              <span class="rail-sub">{{ rowSummary(c) }}</span>
            </button>
            <p v-if="!filteredRows.length" class="rail-empty">
              {{ rows.length ? '没有匹配的配置' : '暂无执行配置' }}
            </p>
          </div>
          <button v-if="canWrite" type="button" class="rail-new" data-testid="ec-new"
                  @click="openCreate">+ 新建配置</button>
        </aside>

        <!-- ═══ 右工作台:套件头卡 + 节点卡 + 追加节点 + 枢纽 + sticky 底栏 ═══ -->
        <div v-if="!rows.length && !formOpen" class="slib-empty" data-testid="ec-empty">
          <p>{{ emptyHint }}</p>
        </div>

        <div v-else-if="formOpen" class="work" :data-testid="`ec-form-${mode}`">
          <!-- 套件头卡(v7 两态;v8.2 动作归位):只读 = 名称/标签/说明/元信息;
               编辑 = 名称/说明/标签输入 + 「完成」收起;取消/保存统一放卡片
               底部动作行(与 设默认/复制/删除 同处,底部常驻条撤下) -->
          <div class="svc-panel head-card" :class="{ editing: headEditing }">
            <div class="svc-panel-head">
              <span class="svc-panel-title">{{ mode === 'create' ? '新建配置' : '配置信息' }}</span>
              <span class="svc-panel-right">
                <template v-if="mode === 'edit' && selected">
                  <Button v-if="!headEditing && canEditRow" variant="outline" size="sm"
                          data-testid="ec-meta-edit" @click="metaEditing = true">编辑</Button>
                  <Button v-else-if="headEditing" variant="outline" size="sm"
                          data-testid="ec-meta-done" @click="metaEditing = false">完成</Button>
                </template>
              </span>
            </div>

            <!-- 只读态:名称 + 默认/标签 chips + 说明 -->
            <template v-if="!headEditing">
              <div class="meta-name-row">
                <h3 class="meta-name" data-testid="ec-meta-name">{{ selected?.name }}</h3>
                <span v-if="selected?.isDefault" class="svc-flag green"
                      data-testid="ec-is-default">默认配置</span>
                <TagPill v-for="t in selected?.tags ?? []" :key="t" :label="t" tone="accent"
                         :data-testid="`ec-meta-tag-${t}`" />
              </div>
              <p class="meta-desc" :class="{ empty: !selected?.description }"
                 data-testid="ec-meta-desc">
                {{ selected?.description || '暂无说明 —— 点「编辑」补充,便于在列表中快速识别' }}
              </p>
            </template>

            <!-- 编辑态:名称 / 说明 / 标签 -->
            <template v-else>
              <div class="head-row">
                <label class="lb">名称</label>
                <Input v-model="form.name" placeholder="如 商户B视角@UAT" maxlength="64"
                       data-testid="ec-name" />
                <span v-if="mode === 'edit' && selected?.isDefault"
                      class="svc-flag green" data-testid="ec-is-default">默认配置</span>
              </div>
              <div class="head-row">
                <label class="lb">说明</label>
                <Input v-model="form.description" maxlength="2048"
                       placeholder="一句话说明用途,如:商户B端回归主配置"
                       data-testid="ec-desc" />
              </div>
              <div class="head-row">
                <label class="lb">标签</label>
                <TagInput v-model="form.tags" data-testid="ec-tags"
                          placeholder="按 Enter / 逗号 添加,如 UAT、核心" />
              </div>
            </template>

            <!-- 元信息行(§8.10 表单态圈定集口径:N 服务 · M 换用 · K 缺装载) -->
            <p v-if="mode === 'edit' && selected" class="head-meta" data-testid="ec-head-meta">
              {{ formServices.length }} 个服务节点 · {{ totalSwaps }} 条换用 · {{ missLoads }} 条缺装载<span v-if="readFailedLoads" data-testid="ec-head-read-failed"> · {{ readFailedLoads }} 条读取失败</span> · 草稿基线 v{{ draftRevision }}
            </p>
            <!-- 动作行(v8.2 归位):配置级动作(只读态)+ 取消/保存(常驻;
                 替代原底部 sticky 条 —— 保存作用于整张配置,不再分两处) -->
            <div class="head-acts">
              <template v-if="mode === 'edit' && selected && !headEditing">
                <Button v-if="canSetDefault" variant="outline" size="sm"
                        data-testid="ec-set-default" @click="makeDefault">设为默认</Button>
                <!-- 复制 / 删除:项目变体还要过行能力位(缺位即只读);个人行恒可写 -->
                <template v-if="canWrite">
                  <template v-if="!copyArmed">
                    <Button variant="outline" size="sm" data-testid="ec-copy"
                            @click="copyArmed = true">复制为新配置</Button>
                  </template>
                  <template v-else>
                    <Input v-model="copyName" class="w-[11.25rem]" placeholder="新配置名"
                           data-testid="ec-copy-name" />
                    <Button size="sm" data-testid="ec-copy-ok" @click="doCopy">复制</Button>
                    <Button variant="outline" size="sm" @click="copyArmed = false">取消</Button>
                  </template>
                </template>
                <template v-if="canDeleteRow">
                  <template v-if="!delArmed">
                    <Button variant="outline" size="sm" class="text-signal-failed"
                            data-testid="ec-del" @click="delArmed = true">删除</Button>
                  </template>
                  <template v-else>
                    <span class="svc-flag red">确认删除该配置?</span>
                    <Button variant="destructive" size="sm" data-testid="ec-del-ok"
                            @click="del">确认删除</Button>
                    <Button variant="outline" size="sm" @click="delArmed = false">取消</Button>
                  </template>
                </template>
              </template>
              <span class="head-acts-fill" />
              <template v-if="canEditRow">
                <Button variant="outline" size="sm" data-testid="ec-cancel"
                        :disabled="saving" @click="cancel">取消</Button>
                <Button size="sm" data-testid="ec-save" :disabled="saving"
                        @click="save">{{ saving ? '保存中…' : '保存' }}</Button>
              </template>
            </div>
          </div>

          <!-- 头卡两态判定:create 恒编辑;edit 由 metaEditing 控制 -->
          <!-- (计算属性 headEditing 在 script 中定义) -->

          <!-- ═══ 页签:编辑配置 / 矩阵预览 / 关联与就绪度 / 生效预览 ═══
               三类任务:配置(写)/ 矩阵(同一份配置的另一个看法,第四步第四片)/
               就绪度(诊断)/ 预览(验证)。服务清单已并入节点卡(头摘要 + 只读态
               已选列表),不再单列页签。 -->
          <nav v-if="mode === 'edit' && selected" class="tabs" data-testid="ec-tabs">
            <button type="button" class="tab" :class="{ on: activeTab === 'edit' }"
                    data-testid="ec-tab-edit" @click="activeTab = 'edit'">
              编辑配置<span class="cnt">{{ sysRows.length }}</span></button>
            <button type="button" class="tab" :class="{ on: activeTab === 'matrix' }"
                    data-testid="ec-tab-matrix" @click="activeTab = 'matrix'">
              矩阵预览</button>
            <button type="button" class="tab" :class="{ on: activeTab === 'readiness' }"
                    data-testid="ec-tab-readiness" @click="activeTab = 'readiness'">
              关联与就绪度<span v-if="readinessIssues" class="cnt alert"
                :title="`${readinessIssues} 处缺口(缺地址/缺账户)`">{{ readinessIssues }}</span></button>
            <button type="button" class="tab" :class="{ on: activeTab === 'preview' }"
                    data-testid="ec-tab-preview" @click="activeTab = 'preview'">
              生效预览</button>
          </nav>

          <!-- 从矩阵的「补齐」回来(第四步第四片):要补的那一位参与者、哪一条服务 -->
          <p v-if="fixHint && activeTab === 'edit'" class="hub-note ec-fix-hint" data-testid="ec-fix-hint">
            {{ fixHint }}
            <button type="button" class="svc-link" data-testid="ec-fix-hint-close" @click="fixHint = ''">知道了</button>
          </p>

          <!-- ── 页签:编辑配置(写面;机制说明统一收进页头问号帮助)── -->
          <fieldset v-if="activeTab === 'edit'" class="ec-gate" :disabled="!canEditRow"
                    data-testid="ec-edit-gate">
          <!-- ═══ 节点卡 × N(v6):只读/编辑两态 —— 默认只读(已选身份紧凑
               列表,无控件),点「编辑」进入写面;编辑中左侧色条高亮。
               收起态 = 摘要行。 -->
          <div v-for="(s, i) in sysRows" :key="i" class="svc-panel node"
               :class="{ editing: isEditing(i) }" :data-testid="`ec-node-${i}`">
            <div class="node-head">
              <span class="node-idx">{{ i + 1 }}</span>
              <div class="node-main">
                <div class="node-title-row">
                  <!-- ① 服务:主档选择器;主档缺席/为空 → 降级手输;存量值落兜底组 -->
                  <select v-if="svcRows.length" v-model="s.service"
                          class="field-select node-svc" :data-testid="`ec-sys-${i}`"
                          @change="onServiceChange(s)">
                    <option value="">(选择服务…)</option>
                    <option v-for="sv in svcRows" :key="sv.name" :value="sv.name"
                            :title="sv.description || sv.name">{{ svcLabel(sv) }}</option>
                    <optgroup v-if="s.service && !svcInCatalog(s.service)" label="存量(未在主档)">
                      <option :value="s.service">{{ s.service }}</option>
                    </optgroup>
                  </select>
                  <Input v-else v-model="s.service" class="node-svc"
                         placeholder="目录服务名,如 fin-service"
                         :data-testid="`ec-sys-${i}`" @change="onServiceChange(s)" />
                <span v-if="s.service && sysTag(s.service)"
                        class="svc-flag violet mono">{{ sysTag(s.service) }}</span>
                <!-- 引用参与者组合的条目(第四步第三片):徽标点名引用的是哪一份 -->
                <span v-if="isRefEntry(s) && s.ref.comboId > 0" class="svc-flag blue"
                        :data-testid="`ec-node-ref-${i}`"
                        :title="refBadgeTitle(s)">引用「{{ comboNameOf(s.ref.comboId) }}」</span>
                <!-- v8·1:节点状态徽章组统一贴服务选框(未圈选/加载中/未登记/
                     条目·换用·装载同一展示位,不再居右侧) -->
                <span v-if="s.service" class="node-status">
                  <template v-if="nodeLoadState(s) === 'loading'">
                    <span class="svc-flag ink">条目加载中…</span>
                  </template>
                  <template v-else-if="nodeLoadState(s) === 'error'">
                    <span class="svc-flag amber" :data-testid="`ec-node-alias-err-${i}`">条目读取失败</span>
                  </template>
                  <template v-else-if="nodeLoadState(s) === 'empty'">
                    <span class="svc-flag amber">未登记条目</span>
                  </template>
                  <template v-else-if="!nodeSummary(s).entries">
                    <span class="svc-flag ink"
                          :data-testid="`ec-node-unpicked-${i}`">未圈选身份</span>
                  </template>
                  <template v-else>
                    <span class="svc-flag ink">{{ nodeSummary(s).entries }} 条目</span>
                    <span class="svc-flag blue">{{ nodeSummary(s).swaps }} 换用</span>
                    <span class="svc-flag" :class="nodeSummary(s).missing || nodeSummary(s).readFailed ? 'amber' : 'green'">
                      {{ nodeSummary(s).missing ? `${nodeSummary(s).missing} 缺装载`
                        : nodeSummary(s).readFailed ? `${nodeSummary(s).readFailed} 读取失败` : '装载齐' }}
                    </span>
                  </template>
                </span>
              </div>
                <p v-if="s.service" class="node-sub">
                  {{ svcDesc(s.service) || '—' }}
                  <router-link
                    :to="`/service-admin/${encodeURIComponent(s.service)}?tab=faces&target=service`"
                    class="svc-link" :data-testid="`ec-goto-faces-${s.service}`"
                  >服务子页 ↗</router-link>
                </p>
                <!-- 存量服务名带首尾不该有的字符(空白 / BOM / 控制字符;写面闸
                     2026-12-19 起才拦):不可见,必须说出来。只改名称 / 说明 /
                     标签的保存不碰这一条;修正 ≠ 换服务 —— 条目配置保留,由
                     后端重新校验归属(第十六份评审 P2-01) -->
                <p v-if="s.storedName && s.storedName !== s.service"
                   class="hub-note name-junk" :data-testid="`ec-name-junk-${i}`">
                  <template v-if="!s.service">
                    这一条的服务名是空白:运行时不生效。请选择服务,或用「移除」删掉这一条。
                  </template>
                  <template v-else>
                    服务名首尾带有不可见的字符(BOM 或空白):运行时它与任何步骤服务都对不上,这一条的圈定、换用、carry 都不生效。
                    <button v-if="!s.nameFix" type="button" class="svc-link"
                            :data-testid="`ec-name-fix-${i}`"
                            @click="s.nameFix = true">去掉并保留配置</button>
                    <span v-else>已标记修正:保存后服务名为「{{ s.service }}」,条目配置保留,后端会重新校验归属。</span>
                  </template>
                </p>
              </div>
              <!-- 节点操作:只读/编辑切换 + 收起/展开 + 移除。引用参与者组合的条目
                   同样进编辑态:圈定 / 换用 / carry 照常改,参与者映射那一段换成
                   引用块(继承只读、覆盖、切换前对比、解除引用;第四步第三片) -->
              <div class="node-opers">
                <button v-if="s.service" type="button" class="svc-btn"
                        :class="{ primary: !isEditing(i) }"
                        :disabled="!canEditRow"
                        :data-testid="`ec-node-edit-${i}`" @click="toggleEdit(i)">
                  {{ isEditing(i) ? '完成' : '编辑' }}
                </button>
                <button type="button" class="svc-link node-toggle"
                        :data-testid="`ec-node-toggle-${i}`" @click="toggleNode(i)">
                  {{ isExpanded(i) ? '收起' : '展开' }}
                </button>
                <button type="button" class="svc-link danger" :disabled="!canEditRow"
                        :data-testid="`ec-sys-rm-${i}`"
                        @click="removeNode(i)">移除</button>
              </div>
            </div>

            <!-- 展开态:只读(已选列表)/ 编辑(选择器 + 明细 + 存量) -->
            <template v-if="isExpanded(i)">
              <!-- 空节点(刚追加/未选服务)引导 -->
              <p v-if="!s.service" class="hub-note">
                从上方主档选择服务 —— 选择后从注册表挑选调用身份。
              </p>
              <template v-else>
                <!-- ── 只读态:已选调用身份紧凑列表(零控件)── -->
                <div v-if="!isEditing(i)" class="node-view" :data-testid="`ec-node-view-${i}`">
                  <p v-if="isRefEntry(s)" class="hub-note part-view"
                     :data-testid="`ec-node-ref-view-${i}`">
                    参与者映射引用{{ refDescOf(s) }} —— 点上方「编辑」加覆盖或解除引用
                  </p>
                  <p v-else-if="!slotRowsOf(s).length" class="hub-note">
                    未圈选调用身份 —— 点上方「编辑」从注册表选择。
                  </p>
                  <table v-else class="slib-table">
                    <thead>
                      <tr><th>调用身份</th><th>取用条目</th><th>装载坐标</th>
                          <th style="width:7.5rem">装载</th></tr>
                    </thead>
                    <tbody>
                      <tr v-for="r in slotRowsOf(s)" :key="r.alias"
                          :data-testid="`ec-view-slot-${i}-${r.alias}`">
                        <td><span class="mono">{{ r.alias }}</span></td>
                        <td>
                          <span class="mono">{{ r.useName }}</span>
                          <span v-if="r.useName !== r.alias" class="svc-flag blue ml-1">换用</span>
                        </td>
                        <td><span class="mono">{{ r.use ? identCoord(r.use) : '—' }}</span></td>
                        <td>
                          <span v-if="r.loaded" class="svc-flag green">已装载</span>
                          <span v-else-if="!r.use" class="svc-flag red">{{ r.useFailed ? '✕ 读取失败' : '✕ 未登记' }}</span>
                          <span v-else-if="r.undetermined" class="svc-flag ink" :title="UNDETERMINED_TITLE">不判定</span>
                          <span v-else class="svc-flag red">{{ r.loadedFailed ? '账户读取失败' : '缺账户' }}</span>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                  <!-- 参与者绑定(只读列出;编辑态在下方) -->
                  <p v-if="partCountOf(s)" class="hub-note part-view" :data-testid="`ec-part-view-${i}`">
                    参与者绑定:<span v-for="(p, j) in partPairsOf(s)" :key="j" class="mono part-pair">{{ p.key }} → {{ p.target }}<template v-if="j < partPairsOf(s).length - 1">、</template></span>
                  </p>
                </div>

                <!-- ── 编辑态:搜索加入 + 已选明细 + 存量 ── -->
                <template v-else>
                  <!-- ② 实例过滤(表单态):收窄候选集 -->
                  <div v-if="instancesOf(s).length" class="line-row">
                    <label class="lb">实例</label>
                    <select v-model="s.instanceFilter" class="field-select"
                            :data-testid="`ec-inst-${i}`">
                      <option value="">全部环境</option>
                      <option v-for="ins in instancesOf(s)" :key="ins.envId"
                              :value="String(ins.envId)">
                        {{ ins.envName }}<template v-if="ins.tags.length"> · {{ ins.tags.join('/') }}</template>
                      </option>
                    </select>
                    <span class="svc-panel-desc">过滤候选条目 —— 执行时环境随换用身份走</span>
                  </div>

                  <p v-if="aliasLoad[s.service] === 'loading'" class="hub-note">条目加载中…</p>
                  <p v-else-if="!entriesOf(s).length" class="hub-note">
                    该服务暂无登记的身份条目 ——
                    <router-link :to="`/service-admin/${encodeURIComponent(s.service)}?tab=faces&target=service`"
                      class="svc-link">去服务子页登记 ↗</router-link>
                  </p>
                  <template v-else>
                    <!-- 选择行:搜索 + 候选下拉(按环境分组;选中即加入) -->
                    <div class="pick-row">
                      <Input v-model="s.pickQuery" class="pick-q"
                             placeholder="搜索条目名 / ref…"
                             :data-testid="`ec-pick-q-${i}`" />
                      <select class="field-select pick-sel" :data-testid="`ec-pick-${i}`"
                              :disabled="!pickCount(s)" @change="addUseFromPick(s, $event)">
                        <option value="">{{ pickCount(s)
                          ? `+ 选择加入(${pickCount(s)} 个候选)` : '没有可加入的条目' }}</option>
                        <optgroup v-for="g in pickGroups(s)" :key="g.env" :label="g.env">
                          <option v-for="a in g.items" :key="a.aliasName"
                                  :value="a.aliasName" :title="aliasTitle(a)">{{ a.aliasName }}</option>
                        </optgroup>
                      </select>
                      <span v-if="registryTruncated(s)" class="svc-panel-desc">
                        注册表超过 200 条未全量载入 —— 可去服务子页管理
                      </span>
                    </div>

                    <!-- 已选明细表:只列已选身份(行数 = 圈定数) -->
                    <table v-if="slotRowsOf(s).length" class="slib-table"
                           :data-testid="`ec-idents-${i}`">
                      <thead>
                        <tr><th>调用身份</th><th>取用条目</th><th>装载坐标</th>
                            <th style="width:9.375rem">{{ poolLabel }}</th>
                            <th style="width:15rem">换用为</th>
                            <th style="width:4.375rem">操作</th></tr>
                      </thead>
                      <tbody>
                        <tr v-for="r in slotRowsOf(s)" :key="r.alias"
                            :data-testid="`ec-ident-${i}-${r.alias}`">
                          <td><span class="mono">{{ r.alias }}</span></td>
                          <td>
                            <span class="mono">{{ r.useName }}</span>
                            <span v-if="r.useName !== r.alias" class="svc-flag blue ml-1">换用</span>
                          </td>
                          <td><span class="mono">{{ r.use ? identCoord(r.use) : '—' }}</span></td>
                          <td>
                            <span v-if="r.loaded" class="svc-flag green">已装载</span>
                            <span v-else-if="!r.use" class="svc-flag red">{{ r.useFailed ? '✕ 读取失败' : '✕ 未登记' }}</span>
                            <!-- 项目变体 · 账户名不可见(成员视图的池行 username 是
                                 掩码):解析不了就不判 —— 不报缺账户、不出补录链接 -->
                            <span v-else-if="r.undetermined" class="svc-flag ink" :title="UNDETERMINED_TITLE">不判定</span>
                            <template v-else>
                              <span class="svc-flag red">{{ r.loadedFailed ? '账户读取失败' : '缺账户' }}</span>
                              <a v-if="!r.loadedFailed" class="svc-link" :href="authHrefOf(r.use)"
                                 :data-testid="`ec-ident-auth-${r.alias}`">去补 ↗</a>
                            </template>
                          </td>
                          <td>
                            <select class="field-select w-full" :value="swapOf(s, r.alias)"
                                    :data-testid="`ec-swap-${i}-${r.alias}`"
                                    @change="setSwap(s, r.alias, ($event.target as HTMLSelectElement).value)">
                              <option value="">不覆盖(按场景声明)</option>
                              <optgroup v-for="g in swapGroups(s, r.alias)" :key="g.env" :label="g.env">
                                <option v-for="c in g.items" :key="c.aliasName" :value="c.aliasName"
                                        :title="aliasTitle(c)">{{ c.aliasName }}</option>
                              </optgroup>
                              <optgroup v-if="swapLegacyNeeded(s, r.alias)" label="存量(不在该服务条目表)">
                                <option :value="swapOf(s, r.alias)">{{ swapOf(s, r.alias) }}</option>
                              </optgroup>
                            </select>
                          </td>
                          <td>
                            <button type="button" class="svc-link danger"
                                    :data-testid="`ec-unuse-${i}-${r.alias}`"
                                    @click="toggleUse(s, r.alias, false)">移除</button>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                    <p v-else class="hub-note" data-testid="ec-use-hint">
                      还没有选择调用身份 —— 从上方搜索并选择加入。
                    </p>
                  </template>

              <!-- 参与者映射(映射来源第二步第二片):场景「配置 → 参与者」里的键,在这里
                   落到本服务的身份条目 —— 换人只改执行配置,场景不动。条目限本服务
                   已登记的(后端写闸同口径);保存前的本地校验在 save()。
                   第四步第三片:来源二选一(直接配置 / 引用参与者组合)的写面在
                   ParticipantsSourceBlock;直接配置的行编辑原样放在 #direct 插槽 -->
              <ParticipantsSourceBlock
                :node="i" :project-id="isProject ? pid : null" :service="s.service"
                :is-reference="s.ref.on" :combo-id="s.ref.comboId" v-model:overrides="s.ref.overrides"
                :direct-rows="s.prows" :combos="combos" :combos-state="combosState"
                :target-groups="swapGroups(s, '')" :target-known="partTargetKnownOf(s)"
                :can-reference="isProject" :can-extract="canExtract(s)"
                :combo-rev-note="comboRevNoteOf(s)" :pending-note="pendingNoteOf(s)"
                @pick-mode="(m) => onPickMode(s, m)"
                @to-reference="(p) => applyReference(s, p)"
                @to-direct="(rows) => detachReference(s, rows)"
                @refresh-combos="loadCombos"
                @extract="openExtract(s)"
              >
                <template #direct>
                  <div class="carry-head">
                    <button type="button" class="svc-link part-add" :data-testid="`ec-part-add-${i}`"
                            @click="addPartRow(s)">+ 添加绑定</button>
                  </div>
                  <div v-for="(r, j) in s.prows" :key="`pt${j}`" class="line-row"
                       :data-testid="`ec-part-${i}-${j}`">
                    <Input v-model="r.key" class="flex-1" placeholder="参与者键(如 creator)"
                           :data-testid="`ec-part-key-${i}-${j}`" />
                    <span class="lb">→</span>
                    <select class="field-select w-full" v-model="r.target"
                            :data-testid="`ec-part-target-${i}-${j}`">
                      <option value="">{{ entriesOf(s).length ? '选择身份条目' : '该服务还没有登记的身份条目' }}</option>
                      <optgroup v-for="g in swapGroups(s, '')" :key="g.env" :label="g.env">
                        <option v-for="a in g.items" :key="a.aliasName" :value="a.aliasName"
                                :title="aliasTitle(a)">{{ a.aliasName }}</option>
                      </optgroup>
                      <optgroup v-if="r.target && !partTargetKnown(s, r.target)" label="存量(不在该服务条目表)">
                        <option :value="r.target">{{ r.target }}</option>
                      </optgroup>
                    </select>
                    <button type="button" class="svc-link danger" :data-testid="`ec-part-rm-${i}-${j}`"
                            @click="s.prows.splice(j, 1)">移除</button>
                  </div>
                </template>
              </ParticipantsSourceBlock>

              <!-- ③·5 存量绑定:声明条目 ∉ 该服务注册表(未登记/跨服务)——
                   注册簿制下不再手输新增,仅保留存量可改可删 -->
              <div v-if="aliasLoad[s.service] === 'done' && legacyBinds(s).length"
                   class="carry-sys" :data-testid="`ec-legacy-binds-${i}`">
                <p class="carry-head">
                  <b>存量绑定</b>
                  <span class="svc-panel-desc">声明条目不在该服务注册表 —— 保留存量(恒视为已纳入);新换用请在上方行上选</span>
                </p>
                <div v-for="(b, j) in legacyBinds(s)" :key="`lb${j}`" class="line-row">
                  <Input v-model="b.alias" class="flex-1" list="ec-alias-suggestions"
                         placeholder="声明条目名" :data-testid="`ec-bind-${i}-${j}`" />
                  <span class="lb">→</span>
                  <Input v-model="b.slot" class="flex-1"
                         placeholder="换用条目名" :data-testid="`ec-slot-${i}-${j}`" />
                  <button type="button" class="svc-link danger"
                          :data-testid="`ec-bind-rm-${i}-${j}`"
                          @click="s.binds.splice(s.binds.indexOf(b), 1)">移除</button>
                </div>
              </div>

              <!-- ④ 存量 carry 覆盖(只读保留;配置级 carry 写面已退场 ——
                   值维护在 条目/服务/实例 carry 绑定与默认值层,执行链照常
                   消费存量值,保存原样回写) -->
              <div v-if="s.service && s.carries.length" class="carry-sys"
                   :data-testid="`ec-carry-legacy-${i}`">
                <p class="carry-head">
                  <b>存量 carry 覆盖(只读)</b>
                  <span class="svc-panel-desc">配置级 carry 编辑已退场 —— 值随调用身份走(条目/服务/实例绑定与默认值层)</span>
                </p>
                <table class="slib-table">
                  <tbody>
                    <tr v-for="c in s.carries" :key="c.field">
                      <td><span class="mono">{{ c.field }}</span></td>
                      <td><span class="mono">{{ c.isNull ? 'null(显式)' : c.value }}</span></td>
                      <td><span class="svc-panel-desc">执行配置覆盖(存量)</span></td>
                    </tr>
                  </tbody>
                </table>
              </div>
                </template><!-- /编辑态 -->
              </template><!-- /service v-else -->
            </template><!-- /expanded -->

            <!-- 收起态:紧凑摘要行(原型「展开详细编排」的反面) -->
            <div v-else class="node-fold" :data-testid="`ec-node-collapsed-${i}`">
              <template v-if="s.service">
                <template v-if="nodeLoadState(s) === 'loading'">
                  <span>条目加载中…</span>
                </template>
                <template v-else-if="nodeLoadState(s) === 'empty'">
                  <span>未登记条目</span>
                </template>
                <template v-else-if="nodeSummary(s).entries || partCountOf(s) || (s.ref.on && s.ref.comboId > 0)">
                  <span v-if="nodeSummary(s).entries">{{ nodeSummary(s).entries }} 个身份条目</span>
                  <template v-if="nodeSummary(s).entries">
                    <span class="fold-sep">|</span>
                    <span>{{ nodeSummary(s).swaps }} 条换用</span>
                    <span class="fold-sep">|</span>
                    <span :class="nodeSummary(s).missing ? 'miss' : ''">
                      {{ nodeSummary(s).missing ? `${nodeSummary(s).missing} 条缺装载`
                        : nodeSummary(s).readFailed ? `${nodeSummary(s).readFailed} 条读取失败` : '装载齐' }}</span>
                  </template>
                  <template v-if="partCountOf(s)">
                    <span v-if="nodeSummary(s).entries" class="fold-sep">|</span>
                    <span>{{ partCountOf(s) }} 个参与者绑定</span>
                  </template>
                  <template v-if="s.ref.on && s.ref.comboId > 0">
                    <span v-if="nodeSummary(s).entries || partCountOf(s)" class="fold-sep">|</span>
                    <span :data-testid="`ec-node-ref-fold-${i}`">引用「{{ comboNameOf(s.ref.comboId) }}」</span>
                  </template>
                </template>
              </template>
              <span v-else class="svc-panel-desc">未选服务</span>
              <span class="flex-1" />
              <button type="button" class="svc-link" @click="toggleNode(i)">展开详细编排</button>
            </div>
          </div>

          <!-- 追加节点:虚线大卡(原型 Add System Matrix) -->
          <button type="button" class="node-add" data-testid="ec-node-add-card"
                  :disabled="!canEditRow" @click="addNode">
            <span class="node-add-title">+ 追加被测服务节点</span>
            <span class="node-add-sub">从服务主档选择,如 fin-service、pay-core…</span>
          </button>
          </fieldset>

          <!-- 提取为组合(第四步第三片):把这一条直接配好的参与者映射建成项目内
               共享的参与者组合;建好后可把本服务改为引用它 -->
          <ExtractComboDialog
            v-if="isProject"
            :open="extractOpen"
            :project-id="pid"
            :service="extractFor?.service ?? ''"
            :participants="extractFor ? partMapOf(extractFor) : {}"
            :config-name="form.name"
            @done="onExtractDone"
            @close="extractOpen = false"
          />

          <!-- ── 页签:矩阵预览(第四步第四片)—— 参与者 × 系统看这一份配置;映射层取
               当前草稿,场景层验已保存的内容;点格子 / 补齐回上面的编辑页签(onMatrixOpen) ── -->
          <ExecConfigMatrix
            v-if="activeTab === 'matrix' && selected"
            v-model:scenario-id="matrixScenario"
            :source="matrixSource" :system-of="systemOfBase" :catalog-names="catalogNames"
            :scenarios="scenOptions" :scenarios-capped="scenCapped"
            :exec-config-id="selected.id" :dirty="draftDirty" :env-names="envNames"
            :combo-stamp="matrixComboStamp" :can-edit="canEditRow"
            @open="onMatrixOpen" @to-edit="activeTab = 'edit'"
          />

          <!-- ── 页签:关联与就绪度(诊断面 + Ping All)── -->
          <div v-if="activeTab === 'readiness' && selected" class="hub" data-testid="ec-hub">
            <div class="svc-sec">
              <span class="t">关联与就绪度</span>
              <span class="n">只关联不纳入 —— 维护面留在各自页面</span>
              <span class="right">
                <span v-if="pingAllResult" class="svc-flag"
                      :class="pingAllOk ? 'green' : 'red'"
                      data-testid="ec-ping-all-result">{{ pingAllResult }}</span>
                <Button variant="outline" size="sm" data-testid="ec-ping-all"
                        :disabled="pingAllRunning"
                        title="配置内全部服务部署行地址 ping + 换用绑定条目解析账户登录拨测(场景声明条目不在本页知识范围,不测)"
                        @click="pingAll">
                  {{ pingAllRunning ? '逐一检测中…' : '测试全链路联通性 (Ping All)' }}
                </Button>
              </span>
            </div>

            <!-- ① 地址就绪度(部署 × 实例并集矩阵 —— 有实例无地址的环境也
                 出行;登录口列与 InstanceCredentialMatchPanel 行语义对齐;
                 §8.2 配置去 env 后按全环境展示)+ 深链「服务注册」;
                 Ping All 的地址结果就地渲染。§8.10:按当前编辑态(表单态
                 服务集合,保存后生效) -->
            <div class="svc-panel" data-testid="ec-hub-env">
              <div class="svc-panel-head">
                <span class="svc-panel-title">服务注册</span>
                <span class="svc-panel-desc">各服务按环境的地址与登录口就绪度(执行时按身份的环境标签取;按当前编辑态)</span>
                <span class="svc-panel-right">
                  <router-link v-if="auth.can('ops.write')" to="/service-admin"
                    class="svc-link">维护在「服务注册」↗</router-link>
                  <span v-else class="svc-panel-desc">地址由技术运营在「服务注册」维护</span>
                </span>
              </div>
              <p v-if="!formServices.length" class="hub-note">
                本配置还没有服务节点 —— 地址就绪度按服务展示。
              </p>
              <table v-else class="slib-table" data-testid="ec-hub-deps">
                <thead>
                  <tr><th>服务</th><th>环境</th><th>地址</th><th>登录口</th>
                      <th style="width:4.375rem">就绪</th></tr>
                </thead>
                <tbody>
                  <template v-for="service in formServices" :key="`dep-${service}`">
                    <tr v-for="(r, i) in matrixOf(service).rows" :key="`dep-${service}-${r.envId}`"
                        :data-testid="`ec-dep-${service}-${r.envId}`">
                      <td v-if="i === 0" :rowspan="matrixOf(service).rows.length">
                        <span class="mono">{{ service }}</span>
                        <span v-if="sysTag(service)" class="sys-sub mono">({{ sysTag(service) }})</span>
                      </td>
                      <td>{{ envName(r.envId) }}</td>
                      <td>
                        <span class="mono">{{ r.baseUrl || '—' }}</span>
                        <!-- Ping All 地址结果(仅测过的行渲染) -->
                        <span v-if="depPing[depPingKey(service, r.envId)]"
                              class="svc-flag"
                              :class="depPing[depPingKey(service, r.envId)]?.ok ? 'green' : 'red'"
                              :data-testid="`ec-dep-ping-${service}-${r.envId}`">
                          {{ pingText(depPing[depPingKey(service, r.envId)]!) }}
                        </span>
                      </td>
                      <td><span class="mono">{{ r.loginUrl || '—' }}</span></td>
                      <td>
                        <span v-if="r.baseUrl" class="svc-flag green">就绪</span>
                        <span v-else class="svc-flag amber">缺地址</span>
                      </td>
                    </tr>
                    <tr v-if="!matrixOf(service).rows.length"
                        :data-testid="`ec-dep-${service}-none`">
                      <td><span class="mono">{{ service }}</span></td>
                      <td>—</td>
                      <td>—</td>
                      <td>—</td>
                      <td><span class="svc-flag amber">缺地址</span></td>
                    </tr>
                  </template>
                </tbody>
              </table>
            </div>

            <!-- ② 圈定身份 → 取用条目装载就绪(ref→账户新链;C3a)+ 缺失
                 深链 /auths 预填直达;Ping All 拨测结果就地渲染。
                 §8.10:行 = 勾选集(表单态,保存后生效),取用 = 换用后条目 -->
            <div class="svc-panel" data-testid="ec-hub-slots">
              <div class="svc-panel-head">
                <span class="svc-panel-title">身份条目装载就绪</span>
                <span class="svc-panel-desc">{{ hubSlotsDesc }}</span>
              </div>
              <p v-if="!hasBindings" class="hub-note">
                未圈定调用身份 —— 在「编辑配置」页签的节点内搜索加入本配置采用的身份条目。
              </p>
              <table v-else class="slib-table" data-testid="ec-hub-bindings">
                <thead>
                  <tr><th>所选条目</th><th>取用条目</th><th>装载坐标</th>
                      <th style="width:9.375rem">{{ poolLabel }}</th><th style="width:13.125rem">操作</th></tr>
                </thead>
                <tbody>
                  <template v-for="s in sysRows" :key="`slot-${s.service}`">
                    <tr v-for="r in slotRowsOf(s)" :key="`${s.service}:${r.alias}`"
                        :data-testid="`ec-slot-row-${r.alias}`">
                      <td><span class="mono">{{ r.alias }}</span></td>
                      <td>
                        <span class="mono">{{ r.useName }}</span>
                        <span v-if="r.useName !== r.alias" class="svc-flag blue ml-1">换用</span>
                      </td>
                      <td>
                        <span class="mono">{{ r.use ? identCoord(r.use) : '—' }}</span>
                      </td>
                      <td>
                          <span v-if="r.loaded" class="svc-flag green">已装载</span>
                          <span v-else-if="!r.use" class="svc-flag red"
                                :title="r.useFailed ? '条目面读取失败 — 无法判定是否登记' : '取用条目不在注册表 — 取不到 ref 坐标'">{{ r.useFailed ? '✕ 读取失败' : '✕ 未登记' }}</span>
                          <span v-else-if="r.undetermined" class="svc-flag ink" :title="UNDETERMINED_TITLE">不判定</span>
                          <span v-else class="svc-flag red" :data-testid="`ec-slot-miss-${r.useName}`">{{ r.loadedFailed ? '账户读取失败' : '缺账户' }}</span>
                        <!-- Ping All 拨测结果(仅测过的行渲染) -->
                        <span v-if="slotProbe[r.useName]" class="svc-flag"
                              :class="slotProbe[r.useName]?.ok ? 'green' : 'red'"
                              :data-testid="`ec-slot-probe-${r.useName}`">
                          {{ slotProbe[r.useName]?.ok ? '拨测通过' : '拨测失败' }}
                        </span>
                      </td>
                      <td>
                        <!-- 取用条目未登记 → 该服务子页的身份条目注册表(登记
                             的家);缺池账户 → 凭证管理按取用条目 (system,
                             env) 预填直达(项目变体 = 本项目的凭证页签);
                             账户名不可见 → 不判定,没有可信的补录目标 -->
                        <router-link
                          v-if="!r.use"
                          :to="`/service-admin/${encodeURIComponent(s.service)}?tab=faces&target=service`"
                          class="svc-link warn-link"
                          :data-testid="`ec-goto-faces-${r.alias}`"
                          >去登记 ↗</router-link>
                        <a v-else-if="!r.loaded && !r.undetermined" class="svc-link"
                           :data-testid="`ec-goto-auth-${r.useName}`"
                           :href="authHrefOf(r.use)">{{ poolLinkLabel }}</a>
                        <span v-else class="svc-panel-desc">{{ r.undetermined ? '成员视图不判定' : '按条目 ref 解析' }}</span>
                      </td>
                    </tr>
                  </template>
                </tbody>
              </table>
            </div>

          </div>

          <!-- ── 页签:生效预览(内嵌,不弹窗;选场景 → 逐值带来源)── -->
          <div v-if="activeTab === 'preview'" data-testid="ec-hub-preview">
            <EffectivePreviewDialog inline :open="true"
              :scenarios="scenOptions" :exec-config-id="selected?.id"
              :env-names="envNames" />
            <p v-if="scenCapped" class="hint" data-testid="ec-scen-capped">
              场景超过 {{ scenOptions.length }} 条,下拉仅列前 {{ scenOptions.length }} 条 —— 用场景名精确定位或在场景列表发起预览。
            </p>
          </div>

          <!-- 存量绑定声明条目的软建议(各服务已加载条目并集) -->
          <datalist id="ec-alias-suggestions">
            <option v-for="n in aliasSuggestions" :key="n" :value="n" />
          </datalist>
        </div>
      </div>

      <div v-if="error" class="svc-banner bad mt-3.5" data-testid="ec-err">{{ error }}</div>
      <div v-if="bypassDegraded" class="svc-banner warn mt-3.5" data-testid="ec-bypass-degraded">{{ bypassDegraded }}</div>
    </template>
  </section>
</template>

<script setup lang="ts">
/** ExecConfigsView.vue — 执行配置管理页 + ③ 关联枢纽(设计方案 §4/§8)。
 * 列表(左栏 rail)/编辑(整体替换式 PATCH)/默认切换/复制/两步删除;
 * 错误内联。表单 v2(级联驱动):服务 select(主档)→
 * 实例过滤(表单态,§8.2 后配置不固化环境)→ 身份条目表(行 = 注册表
 * 条目,行内「换用为」select 候选按环境分组,选了即 upsert binds);
 * 存量绑定(声明 ∉ 注册表)落存量节。表单 v3(2026-11-19,carry 退场):
 * 配置级 carryOverrides 写面撤下 —— 业务参数随调用身份走;存量值只读
 * 保留、保存原样回写;枢纽④(carry 覆盖 + 漂移)随之退场。
 * v4(原型改造):左栏列表 + 节点卡(展开/收起)+ 虚线追加
 * 节点 + sticky 底栏 + 机制横幅 —— 布局层重构,业务逻辑零改动;新增
 * Ping All(地址 ping + 绑定账户拨测,ServiceAdmin testAllSlots 串行
 * 范式,失败前端合成计入)。
 * 枢纽数据全部来自现有读面:部署表 + 实例表(listDeployments /
 * listInstances 并集矩阵)/个人池账户(listAll,补 id 供拨测)/条目
 * 注册表定向检索(listAliases)/主档(listServices,说明直读)/场景
 * options。 */
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import PageHead from '@/components/scenario-lib/PageHead.vue'
import { matchedRouteKey, onBeforeRouteUpdate } from 'vue-router'
import TagInput from '@/components/TagInput.vue'
import TagPill from '@/components/TagPill.vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import ParticipantsSourceBlock from '@/components/exec-configs/ParticipantsSourceBlock.vue'
import ExtractComboDialog from '@/components/exec-configs/ExtractComboDialog.vue'
import ExecConfigMatrix from '@/components/exec-configs/ExecConfigMatrix.vue'
import { toast } from '@/utils/toast'
import { ApiError } from '@/api/httpError'
import { confirmAction } from '@/utils/confirmAction'
import { useAliasCache } from '@/utils/alias-cache'
import { pickAccountLikeBackend } from '@/utils/identityResolve'
import { serviceKey } from '@/utils/serviceKey'
import { PARTICIPANT_KEY_RE } from '@/utils/participants'
import {
  inheritedOf, referenceEntryError, referenceKeys, type CombosState,
} from '@/utils/exec-config-reference'
import { matrixSourceOf } from '@/utils/exec-config-matrix'
import {
  listAccountCombos, type AccountComboRow, type ParticipantComboRow,
} from '@/api/accountCombos'
import {
  listExecConfigs, createExecConfig, updateExecConfig,
  setDefaultExecConfig, copyExecConfig, deleteExecConfig,
  listProjectExecConfigs, createProjectExecConfig, updateProjectExecConfig,
  setDefaultProjectExecConfig, copyProjectExecConfig, deleteProjectExecConfig,
  type ExecConfigRow, type SystemSubConfig,
 type CarryOverrideEntry } from '@/api/execConfigs'
import { listEnvironments, type EnvironmentRow } from '@/api/environments'
import { listDeployments, pingDeployment, type Deployment, type PingResult } from '@/api/deployments'
import { listAll as listAllAuths, testConnection, type TestResult } from '@/api/auth_sessions'
import { listProjectCredentials, testProjectCredential } from '@/api/project_credentials'
import { listAliases, type ServiceAliasRow } from '@/api/service-aliases'
import { listServices, listInstances, type ServiceRow, type InstanceRow } from '@/api/services'
import { listProjectScenarios, listScenarioOptions } from '@/api/scenario-composer'
import { getProjectContext } from '@/api/projects'
import { modulePath } from '@/router/projectModules'
import EffectivePreviewDialog from '@/components/runs/EffectivePreviewDialog.vue'
import { useAuthStore } from '@/stores/auth'

interface BindRow { alias: string; slot: string }
/** 存量 carry 覆盖行(v3 只读保留):isNull=true 显式 JSON null;fillForm
 *  装载 → payloadOf 原样回写,不提供编辑(写面退场,执行链照常消费) */
interface CarryRow {
  field: string
  value: string
  isNull: boolean
  /** 计划切片 5:union 条目原样(保存回写透传,不经行编辑态再编码) */
  removed: boolean
  raw: unknown
}
interface SysRow {
  service: string
  /** 圈定的调用身份条目名(声明侧,§8.10 管理范围):勾选集,不勾不进
   *  就绪度/拨测/凭证引导;执行链不消费 */
  aliases: string[]
  /** 实例过滤(表单态,不进 payload):'' = 全部环境,否则 String(envId) */
  instanceFilter: string
  /** 候选搜索词(表单态,v6):过滤可加入的注册表行 */
  pickQuery: string
  binds: BindRow[]
  carries: CarryRow[]
  /** 装载时条目里本页不编辑的键(carryRemovals 等):保存时原样回写 —— 后端对
   *  systems 是整体替换,装载后不回写就等于清空(第七份评审 P1-01)。新行没有。
   *  participants 自第二步第二片起进 prows、mode / comboRef / overrides 自第四步
   *  第三片起进 ref,都在本页编辑。 */
  extra: Record<string, unknown>
  /** 这一行上的内容(圈定、换用、carry、extra)是按哪个服务写的:装载时 =
   *  条目的服务,新行 = ''。换服务 = 整条替换(第八份评审 P1-02):行上有
   *  内容先确认,确认后清空并改成新服务;取消恢复原服务。保存前由
   *  reconcileServiceRows 保证「服务名 = 内容所属的服务」(第九份评审
   *  P2-02),payloadOf 据此把 extra 原样回写。 */
  svcOf: string
  /** 装载时库里的服务名原样(新行 = '')。与 ``service`` 不同 = 存量服务名带
   *  首尾不该有的字符(空白 / BOM / 控制字符;写面闸 2026-12-19 起才拦):
   *  页面按去掉之后的名字装载与比较,节点上明说;只改名称 / 说明 / 标签的
   *  保存不碰它(第十六份评审 P2-01)。 */
  storedName: string
  /** 用户点了「去掉并保留配置」:保存时提交这一条 —— 服务名改成去掉之后
   *  的形态,条目内容保留,由后端重新校验归属。修正 ≠ 换服务。 */
  nameFix: boolean
  /** 参与者绑定(映射来源第二步第二片):{参与者键 → 身份条目名} 的行编辑态,
   *  基础服务 = 本条的 service。此前这个键放在 extra 里只能原样回写,场景
   *  声明了参与者也没处绑。 */
  prows: PartRow[]
  /** 引用参与者组合(第四步第三片):on = 来源选了「引用」;comboId = 引用的
   *  组合(0 = 还没选);overrides = 与组合的差异行 {参与者键 → 身份条目}。
   *  mode / comboRef / overrides 三个键原先放在 extra 里只能原样回写、条目
   *  进不了编辑态;现在是行上的一等状态,写面在 ParticipantsSourceBlock。 */
  ref: { on: boolean; comboId: number; overrides: PartRow[] }
}

interface PartRow { key: string; target: string }

/** 引用条目的写面(第四步第三片,2026-12-27):继承的映射 = 组合在本条服务上
 *  的参与者映射,与组合的差异写进 overrides;圈定 / 换用 / carry 照常编辑
 *  (后端允许引用条目带这三样)。判定逻辑在 utils/exec-config-reference.ts。 */
function isRefEntry(s: SysRow): boolean {
  return s.ref.on
}
/** 引用的组合(清单里找得到的那一份;找不到 = 已删 / 别的项目 / 清单没取到) */
function refComboOf(s: SysRow): ParticipantComboRow | undefined {
  return combos.value.find((c) => c.id === s.ref.comboId)
}
function comboNameOf(id: number): string {
  return combos.value.find((c) => c.id === id)?.name ?? `#${id}`
}
/** 引用条目与组合的差异 → {键: 条目名}(两栏都填的;空行不算) */
function overrideMapOf(s: SysRow): Record<string, string> {
  const out: Record<string, string> = {}
  for (const r of s.ref.overrides) {
    const key = r.key.trim()
    const target = r.target.trim()
    if (key && target) out[key] = target
  }
  return out
}
/** 徽标 / 只读说明用的 tooltip:组合的坐标 */
function refBadgeTitle(s: SysRow): string {
  const c = refComboOf(s)
  return c ? `参与者组合 #${c.id} · r${c.revision}` : `参与者组合 #${s.ref.comboId}`
}
/** 只读态的一句:引用的是哪一份、继承几个、本配置覆盖了哪些 */
function refDescOf(s: SysRow): string {
  const c = refComboOf(s)
  if (!c) {
    return `参与者组合 #${s.ref.comboId}(` + (combosState.value === 'ready'
      ? '不可用:已删除或不是本项目的组合)' : '组合清单未取到)')
  }
  const inherited = inheritedOf(c, s.service)
  if (inherited === null) {
    return `组合「${c.name}」(已没有服务 ${s.service} 的参与者映射 —— 这一条运行时全部落缺口)`
  }
  const ov = overrideMapOf(s)
  const diffs = Object.keys(ov).filter((k) => k in inherited)
  return `组合「${c.name}」(继承 ${Object.keys(inherited).length} 个参与者`
    + (diffs.length
      ? `;本配置覆盖:${diffs.map((k) => `${k} → ${ov[k]}`).join('、')})`
      : ')')
}

/** 页面功能说明(v8):原机制横幅/底栏提示/头卡说明统一收进页头问号。
 *  QTip 弹层支持 \n\n 分段(max-w 26.25rem)。 */
// 切片 12 显式归属(聚合入口,冻结设计 §10):本页 = 个人配置面
const PAGE_HELP_PERSONAL = `归属:个人(我的执行配置)。执行配置 = 场景外部支撑的跨场景载体(左侧选套件,右侧编排)。

① 配置 = 圈定调用身份:每个服务节点内搜索并选择本配置采用的调用身份(圈定集);行上「换用为」把场景声明的条目换成取用条目(即绑定)。装载就绪、全链路检测与凭证补录引导都按圈定集走 —— 不圈定 = 本配置不用;存量配置未圈定时按绑定声明键推导展示。

② 业务参数随调用身份走:carry 值维护在 条目/服务/实例 的 carry 默认值层(服务注册页),本页只读回显存量覆盖;凭证在「凭证管理」按条目 ref 解析,地址按身份的环境标签取部署表 —— 本页零凭证值零地址值。

③ 配置不固化环境:执行时环境随换用身份走(§8.2)。

④ 页签:编辑配置(写面)/ 矩阵预览(按「参与者 × 系统」看这一份配置,同一份草稿的另一个看法)/ 关联与就绪度(地址矩阵 + 装载就绪 + 全链路检测)/ 生效预览(选场景 → 逐值带来源,与执行同源)。

⑤ 保存:「配置信息」卡动作行的「保存」为全量保存(名称/说明/标签/节点配置);切换/设默认/复制前有未保存改动会先确认。全链路检测(Ping All)= 全部服务部署行地址 ping + 圈定身份取用条目解析账户的登录拨测(逐条最长约 30s,可能较慢)。

⑥ 参与者绑定:场景「配置 → 参与者」里声明的业务角色(制单人、审核人…),步骤的「执行人」选它之后,运行时按「参与者 × 服务」解析到这里的身份条目。每个服务节点内填「参与者键 → 本服务的身份条目」;同一场景换人只改这里,场景不动。项目默认配置里的绑定同样生效(没有显式选配置时用它)。

⑦ 引用参与者组合(项目配置):服务节点里「参与者映射来源」可以选「引用参与者组合」—— 继承项目里一份共享的映射,只在本配置里对个别参与者加覆盖;组合改了,引用它的配置都跟随新修订(已覆盖的格不变)。切换前先对比会失去和新增的映射;直接配好的映射可以「提取为组合」。个人配置不能引用(组合归属于项目)。

⑧ 矩阵预览:列 = 系统、行 = 参与者,格内一行一个基础服务,标 直接 / 继承 / 覆盖;它只是这份配置的视图,不另存 —— 点格子回到「编辑配置」里那一条服务。「待匹配」与「无需使用」要选了「验证场景」才判:验证走生效预览(与执行同一道解析),验的是已保存的内容,有未保存改动时保存后自动重验;缺口旁的「补齐」直接带你到要改的那一条。`

/** 页面功能说明:个人 / 项目两种归属共用同一份机制说明,项目变体只换首句
 *  (私有空间再换一句:没有「其他成员」,凭证池是属主自己的) */
const pageHelp = computed(() => {
  if (!isProject.value) return PAGE_HELP_PERSONAL
  const head = projectKind.value === 'private'
    ? '归属:私有空间(本空间的执行配置,与个人页共用同一个编辑器)。在本空间的场景里执行时可用;凭证池 = 你的个人凭证。'
    : '归属:项目(项目执行配置,与个人页共用同一个编辑器)。项目成员执行本项目的场景时可用,修改对所有成员同时生效;凭证池 = 项目凭证。'
  return PAGE_HELP_PERSONAL.replace('归属:个人(我的执行配置)。', head)
})
/** 页头横幅:改的是哪一套(项目变体才有) */
const scopeNote = computed(() => projectKind.value === 'private'
  ? '私有空间的执行配置:在本空间的场景里执行时可用;凭证按你的个人池解析。'
  : '项目执行配置:项目成员执行本项目的场景时可用,修改对所有成员同时生效。')

// ── 共用编辑器 · 变体(页面稿 P05,第四步;2026-12-26)──────────────────
// 个人配置页与项目执行配置的深度编辑是同一份代码,按变体参数化的点:
// ① 接口来源(cfgApi)② 凭证池(个人池 = 个人页与私有空间,项目池 = 普通
// 项目;账户名不可见时不判定)③ 能力位(canWrite + 行能力位)④ 深链(补录去处)
// ⑤ 文案(页头 / 空态指路)⑥ 归属切换(同一路由记录下实例被复用:先过未保存
// 确认,再整体重置,按归属代次丢弃在途的旧请求)。编辑逻辑本身一份不改 —— 写面之外的键保真 /
// 换服务整条替换 / 保存前兜底 / 清空 ≠ 删除 / 移除同一份判断(v0.16～v0.20)
// 因复用同一份逻辑而自然守住。
const props = withDefaults(defineProps<{
  /** 项目变体:项目页「执行配置」模块的「深度编辑」带 projectId 过来;
   *  缺省 = 个人配置页 */
  projectId?: number | null
  /** 打开即选中的配置行(模块按行带过来;不在清单里 = 回落首行) */
  configId?: number | null
  /** 打开即落到的页签(P04 影响块的「矩阵预览 ↗」带 tab=matrix;第四步收尾)。
   *  只管「打开时落到哪」「地址栏换行时落到哪」—— 左栏点选、保存收尾照旧回编辑页签 */
  tab?: WorkTab | null
}>(), { projectId: null, configId: null, tab: null })
const isProject = computed(() => props.projectId != null)
const pid = computed(() => props.projectId ?? 0)

/** ① 接口来源:项目变体全走 /projects/{id}/exec-configs(读 = 项目成员,
 *  写 = 项目管理员);个人面照旧 /exec-configs。 */
const cfgApi = computed(() => isProject.value
  ? {
      list: () => listProjectExecConfigs(pid.value),
      create: (input: Parameters<typeof createExecConfig>[0]) =>
        createProjectExecConfig(pid.value, input),
      update: (id: number, input: Parameters<typeof updateExecConfig>[1]) =>
        updateProjectExecConfig(pid.value, id, input),
      setDefault: (id: number) => setDefaultProjectExecConfig(pid.value, id),
      copy: (id: number, name: string) => copyProjectExecConfig(pid.value, id, name),
      remove: (id: number) => deleteProjectExecConfig(pid.value, id),
    }
  : {
      list: listExecConfigs, create: createExecConfig, update: updateExecConfig,
      setDefault: setDefaultExecConfig, copy: copyExecConfig, remove: deleteExecConfig,
    })

/** ③ 能力位:个人面恒可写;项目变体读表 C 的 exec_config.manage(与后端写门
 *  同一个键)。项目变体在 context 回来之前按只读渲染 —— 宁可晚一步出写面,
 *  不先出再收。 */
const canWrite = ref(props.projectId == null)
/** 项目变体的项目种类(context 回来后才有值)。私有空间没有项目凭证池(能力
 *  矩阵 project_credential_pool 仅普通项目开启;后端 can_use_project_credentials
 *  对私有空间为假,执行按属主个人池解析)—— 它的凭证池 / 补录深链 / 列头
 *  文案按个人面走,接口来源与能力位仍走项目路径。 */
const projectKind = ref<string | null>(null)
/** 凭证池按个人面走:个人配置页,或私有空间的项目变体 */
const personalPool = computed(() => !isProject.value || projectKind.value === 'private')
/** ② 凭证池的装载判不判得了:个人池恒可(本人的池带用户名);项目池读表 C 的
 *  credential.manage —— 成员视图的项目凭证行 username 是掩码(空串),拿它
 *  解析 ref 会把每一行都报成「缺账户」。不可判定时装载列写「不判定」、不出
 *  补录链接、不计入缺装载(slotRowsOf 的 undetermined)。context 回来之前同按
 *  不可判定渲染。 */
const poolResolvable = ref(props.projectId == null)
async function loadWritePerm(): Promise<void> {
  const id = props.projectId
  if (id == null) return
  const my = bootSeq
  try {
    const ctx = await getProjectContext(id)
    if (my !== bootSeq) return      // 期间换了归属:这一份不是当前这一页的
    canWrite.value = ctx.effectivePermissions['exec_config.manage'] === true
    projectKind.value = ctx.kind
    poolResolvable.value = ctx.kind === 'private'
      || ctx.effectivePermissions['credential.manage'] === true
  } catch {
    if (my !== bootSeq) return
    canWrite.value = false
    poolResolvable.value = false
  }
}
/** 行能力位:项目行带 capabilities(授权体系切片 2b)。新建没有行,只看项目级
 *  的那一个键;个人行没有能力位键,恒可写;项目行缺位(旧后端回包)按只读,
 *  不默认放行 —— 后端写门仍是真拦截(2026-12-26 评审 P2-06) */
function rowCap(key: 'edit' | 'delete' | 'setDefault'): boolean {
  if (!canWrite.value) return false
  const row = selected.value
  if (!row) return true
  const caps = row.capabilities
  return caps ? caps[key] === true : !isProject.value
}
/** 当前行可编辑 = 项目级管理权 ∧ 行能力位 edit —— 管**整个**写面(节点编辑 /
 *  移除 / 追加 / 保存),不只元信息那一个按钮(评审整改 P2-06:此前 edit=false
 *  只藏了「编辑」头卡,节点与保存仍按项目级的键放行) */
const canEditRow = computed(() => rowCap('edit'))
const canSetDefault = computed(() =>
  selected.value != null && !selected.value.isDefault && rowCap('setDefault'))
const canDeleteRow = computed(() => rowCap('delete'))

const auth = useAuthStore()
const loading = ref(true)
/** 归属代次:bootstrap 每跑一次推进;在途的读写回来发现代次变了,一律不碰
 *  编辑器状态 —— 个人清单的晚回包不能盖掉项目清单,个人页的在途保存不能
 *  改写项目页的选中行(2026-12-26 评审 P1-02) */
let bootSeq = 0
const rows = ref<ExecConfigRow[]>([])
/** 本项目的参与者组合(项目变体;第四步第三片)—— 引用条目的候选、继承映射、
 *  可用性都看它。个人面不取(个人配置不能引用),恒 ready + 空表。 */
const combos = ref<ParticipantComboRow[]>([])
const combosState = ref<CombosState>(isProject.value ? 'loading' : 'ready')
/** 提取为组合后尚未关联的:comboId → 名称(这一份草稿里建的;保存成功或
 *  表单回填后清掉) */
const pendingRef = ref<Record<number, string>>({})
/** 这份表单装载时各组合的修订:之后清单重取,修订越过它的在条目上提示 */
const comboRevSeen = ref<Record<number, number>>({})
const envs = ref<EnvironmentRow[]>([])
const selectedId = ref<number | null>(null)
const mode = ref<'edit' | 'create'>('edit')
/** 表单态(配置级):名称 + 元信息(v7 说明/标签,列表识别用) */
const form = ref({ name: '', description: '', tags: [] as string[] })
/** 头卡只读/编辑两态(v7):编辑态恒假于 create 模式 */
const metaEditing = ref(false)
const sysRows = ref<SysRow[]>([])
const error = ref('')
const delArmed = ref(false)
const copyArmed = ref(false)
const copyName = ref('')

// ── v4 布局态:左栏搜索 + 节点展开/收起(默认全展开)──────────────
const listQuery = ref('')
const expanded = ref<Record<number, boolean>>({})
/** 工作台页签(v4.2):编辑(写)/ 服务列表(读)/ 就绪度(诊断)/ 预览(验证)
 *  —— 四类任务体验不同,平铺会让焦点互相稀释;新建模式隐页签(恒编辑)。 */
type WorkTab = 'edit' | 'matrix' | 'readiness' | 'preview'
const activeTab = ref<WorkTab>('edit')
/** 未保存改动快照(fillForm/selectConfig 时落;切换/新建前比对) */
const snapshot = ref('')

const selected = computed(() =>
  rows.value.find((c) => c.id === selectedId.value) ?? null)
const formOpen = computed(() => mode.value === 'create' || selected.value !== null)
/** 头卡两态:新建恒编辑;编辑态由「编辑」按钮切换 */
const headEditing = computed(() => mode.value === 'create' || metaEditing.value)
const hasBindings = computed(() =>
  sysRows.value.some((s) => slotRowsOf(s).length))
/** 左栏过滤(v7:名称 ∪ 说明 ∪ 标签 —— 帮助按用途快速找配置) */
const filteredRows = computed(() => {
  const q = listQuery.value.trim().toLowerCase()
  if (!q) return rows.value
  return rows.value.filter((c) => {
    const hay = [c.name, c.description ?? '', ...(c.tags ?? [])]
      .join(' ').toLowerCase()
    return hay.includes(q)
  })
})
/** 头卡元信息(§8.10 表单态勾选集口径):换用 = 取用≠声明;缺装载 =
 *  取用条目未登记或凭证池无账户(账户名不可见的「不判定」行不计;读取失败的
 *  行另计一笔,不混进缺装载) */
const totalSwaps = computed(() =>
  sysRows.value.reduce((n, s) =>
    n + slotRowsOf(s).filter((r) => r.useName !== r.alias).length, 0))
const missLoads = computed(() =>
  sysRows.value.reduce((n, s) =>
    n + slotRowsOf(s).filter(isMissing).length, 0))
const readFailedLoads = computed(() =>
  sysRows.value.reduce((n, s) =>
    n + slotRowsOf(s).filter(isReadFailed).length, 0))

// ── ③ 枢纽数据(读面拼装;失败降级为空,不阻塞编辑面)────────────
const deps = ref<Deployment[]>([])
/** 实例行(登录口就绪度 + 表单实例过滤;loginUrl 归 (system, env) 实例) */
const instRows = ref<InstanceRow[]>([])
/** 凭证池账户(C3a 装载就绪链 + 表单身份表行内解析 + Ping All 拨测目标;
 *  账户化形状补 id —— testConnection 需要) */
const authRows = ref<Array<{ id: number; system: string | null; envId: number | null;
                            username?: string; isDefault?: boolean | null }>>([])
const scenOptions = ref<Array<{ id: string; name: string }>>([])
/** ② 凭证池:个人面与私有空间 = 本人个人池;普通项目的变体 = 项目池(解析与
 *  拨测走项目入口,后端按能力位放行)。装载就绪判定、表单身份表行内解析、
 *  Ping All 的拨测目标都读这一份;文案随池走,账户名不可见时不判定(见
 *  poolResolvable)。 */
const poolLabel = computed(() => personalPool.value ? '个人池' : '项目池')
const poolLinkLabel = computed(() => personalPool.value ? '去凭证管理补 ↗' : '去项目凭证补 ↗')
// 个人池 = 个人页与私有空间;项目池 = 普通项目(评审整改 P3-01:两个分支曾写反)
const hubSlotsDesc = computed(() => personalPool.value
  ? '按当前编辑态(保存后生效):圈定身份的取用条目(换用后)按 ref 取个人池账户;缺失点直达凭证管理'
  : '按当前编辑态(保存后生效):圈定身份的取用条目(换用后)按 ref 取项目池账户;缺失点直达本项目的「项目凭证」页签')
const UNDETERMINED_TITLE = '成员视图不显示项目账户名 —— 装载与否这里不判定,项目管理员可见'
/** 空态指路:项目变体多一条真实存在的来路(运行面板的「另存为项目配置」) */
const emptyHint = computed(() => isProject.value
  ? '项目还没有执行配置 —— 项目管理员可在此新建,或在运行场景时把当前配置「另存为项目配置」。'
  : '暂无执行配置 —— 新建一套默认配置(或从凭证管理/服务注册开始)')
function loadAuthRows(): Promise<typeof authRows.value> {
  if (!personalPool.value) {
    return listProjectCredentials(pid.value).then((r) => r.items)
  }
  return listAllAuths()
}
function probeAccount(id: number): Promise<TestResult> {
  return personalPool.value
    ? testConnection(id)
    : testProjectCredential(pid.value, id)
}
/** 翻页上限外还有场景(>1000)时提示 —— 下拉是选择面不是台账,截断可接受 */
const scenCapped = ref(false)
/** 主档(服务选项 + 装载坐标 baseService → system + 说明) */
const svcRows = ref<ServiceRow[]>([])
/** 旁路面失败标记(FE-02):静默降级不再伪装成空数据/未装载 */
const authFailed = ref(false)
const svcRowsFailed = ref(false)
const instRowsFailed = ref(false)
const scenOptionsFailed = ref(false)
/** 旁路降级横幅文案(只列失败面;全部成功 = 空串不渲染) */
const bypassDegraded = computed(() => {
  const faces = [
    authFailed.value && '账户(装载判定)',
    svcRowsFailed.value && '主档(服务选项)',
    instRowsFailed.value && '实例(登录口)',
    scenOptionsFailed.value && '场景(预览下拉)',
  ].filter(Boolean) as string[]
  return faces.length ? `${faces.join(' / ')}读取失败 —— 相关列显示「读取失败」,不代表真实状态` : ''
})

// ── 写面注册簿数据(懒加载,静默降级;单一数据源 = binds)──────────
// 懒加载/缓存/错误态单源化到 useAliasCache
// (与 ServiceAdmin 共享同一镜像);本视图只保留投影。
const { entries: _aliasEntries, ensure: _ensureAliasBase } = useAliasCache()
/** 逐服务身份条目表(listAliases base 过滤;与 listAllAliases 同口径) */
const aliasCache = computed<Record<string, ServiceAliasRow[]>>(() => {
  const out: Record<string, ServiceAliasRow[]> = {}
  for (const [k, v] of Object.entries(_aliasEntries)) out[k] = v.items
  return out
})
/** 逐服务注册表总条数(截断提示:>200 未全量载入) */
const aliasTotal = computed<Record<string, number>>(() => {
  const out: Record<string, number> = {}
  for (const [k, v] of Object.entries(_aliasEntries)) out[k] = v.total
  return out
})
/** 逐服务条目加载状态:loading = 占位;done 后看 cache 决定形态 */
const aliasLoad = computed<Record<string, 'loading' | 'done' | 'error'>>(() => {
  const out: Record<string, 'loading' | 'done' | 'error'> = {}
  for (const [k, v] of Object.entries(_aliasEntries)) {
    if (v.status !== 'idle') out[k] = v.status
  }
  return out
})

// ── Ping All 状态(地址 ping + 换用账户拨测;结果就地渲染)────────
const pingAllRunning = ref(false)
const pingAllResult = ref('')
const pingAllOk = ref(false)
/** 逐部署行 ping 结果:key = `${service}#${envId}` */
const depPing = ref<Record<string, PingResult>>({})
/** 逐换用条目拨测结果:key = 条目名 */
const slotProbe = ref<Record<string, TestResult>>({})

async function ensureAliases(service: string): Promise<void> {
  await _ensureAliasBase(service)
}

// 表单里出现过的服务 → 懒加载该服务条目表(fillForm 与手选都走这)
watch(() => sysRows.value.map((r) => r.service).filter(Boolean).join('\u0001'),
  (joined) => {
    for (const service of new Set(joined.split('\u0001'))) {
      void ensureAliases(service)
    }
  }, { immediate: true })

function svcInCatalog(name: string): boolean {
  return svcRows.value.some((s) => s.name === name)
}
function svcLabel(sv: ServiceRow): string {
  return sv.system && sv.system !== sv.name ? `${sv.name}(${sv.system})` : sv.name
}

// ── v4 派生视图:左栏副行 / 节点摘要 / 展开态 ────────────────────
/** 左栏副行:N 服务 · M 换用 */
function rowSummary(c: ExecConfigRow): string {
  const svcs = c.systems?.length ?? 0
  const swaps = (c.systems ?? []).reduce(
    (n, s) => n + Object.keys(s.bindings ?? {}).length, 0)
  return `${svcs} 服务 · ${swaps} 换用`
}
/** 节点摘要(§8.10 勾选集口径):条目 = 圈定数,换用 = 圈定行上有 bind,
 *  缺装载 = 取用条目未登记或个人池无账户 */
function nodeSummary(s: SysRow): { entries: number; swaps: number; missing: number; readFailed: number } {
  const rows = slotRowsOf(s)
  return {
    entries: rows.length,
    swaps: rows.filter((r) => r.useName !== r.alias).length,
    missing: rows.filter(isMissing).length,
    readFailed: rows.filter(isReadFailed).length,
  }
}
/** 节点注册表加载态:loading = 占位;empty = 该服务未登记条目(不能报
 *  「装载齐」—— 0 条目时「齐」是误导);ok = 正常统计 */
function nodeLoadState(s: SysRow): 'loading' | 'error' | 'empty' | 'ok' {
  if (aliasLoad.value[s.service] === 'loading') return 'loading'
  if (aliasLoad.value[s.service] === 'error') return 'error'
  return entriesOf(s).length ? 'ok' : 'empty'
}
/** 表单态服务集合(去重;地址矩阵 / Ping All 地址目标 / 头卡计数用) */
const formServices = computed(() =>
  [...new Set(sysRows.value.map((s) => serviceKey(s.service)).filter(Boolean))])
/** 节点只读/编辑两态(v6):默认只读;新加节点即编辑;fillForm 复位 */
const editing = ref<Record<number, boolean>>({})
function isEditing(i: number): boolean {
  return editing.value[i] === true
}
function toggleEdit(i: number): void {
  editing.value = { ...editing.value, [i]: !isEditing(i) }
}
/** §8.10 候选(可加入的调用身份):注册表行 − 已选 − 搜索词 − 实例过滤,
 *  按环境分组(选中即加入;不再全量罗列) */
function pickGroups(s: SysRow): Array<{ env: string; items: ServiceAliasRow[] }> {
  const chosen = new Set(chosenAliases(s))
  const q = s.pickQuery.trim().toLowerCase()
  const groups = new Map<string, ServiceAliasRow[]>()
  for (const a of entriesOf(s)) {
    if (chosen.has(a.aliasName)) continue
    if (s.instanceFilter && a.envId !== Number(s.instanceFilter)) continue
    if (q) {
      const hay = [a.aliasName, a.display ?? '', a.refUsername ?? '']
        .join(' ').toLowerCase()
      if (!hay.includes(q)) continue
    }
    const env = a.envId != null ? envName(a.envId) : '无环境'
    const bucket = groups.get(env)
    if (bucket) bucket.push(a)
    else groups.set(env, [a])
  }
  return [...groups.entries()].map(([env, items]) => ({ env, items }))
}
function pickCount(s: SysRow): number {
  return pickGroups(s).reduce((n, g) => n + g.items.length, 0)
}
/** 候选下拉选中即加入(下拉自身复位,保持「+ 选择加入」占位语义) */
function addUseFromPick(s: SysRow, ev: Event): void {
  const sel = ev.target as HTMLSelectElement
  const alias = sel.value
  if (alias) toggleUse(s, alias, true)
  sel.value = ''
}
/** 注册表加载截断(page_size 200):提示去服务子页管理 */
function registryTruncated(s: SysRow): boolean {
  const total = aliasTotal.value[s.service] ?? 0
  return total > entriesOf(s).length
}
/** 就绪度页签角标 = 缺地址行 + 圈定身份缺裂数(§8.10 表单态勾选集口径;
 *  0 不显;该服务注册表加载完成后再计条目缺,避免初载误报) */
const readinessIssues = computed(() => {
  if (mode.value !== 'edit' && !selected.value) return 0
  let n = 0
  for (const s of sysRows.value) {
    if (!s.service) continue
    for (const r of matrixOf(s.service).rows) if (!r.baseUrl) n += 1
    if (aliasLoad.value[s.service] === 'done') {
      n += slotRowsOf(s).filter(isMissing).length
    }
  }
  return n
})
function isExpanded(i: number): boolean {
  return expanded.value[i] !== false
}
function toggleNode(i: number): void {
  expanded.value = { ...expanded.value, [i]: !isExpanded(i) }
}
/** 追加节点(虚线大卡):新行默认展开且直接进入编辑态 */
function addNode(): void {
  sysRows.value.push({ service: '', aliases: [], instanceFilter: '',
                       pickQuery: '', binds: [], carries: [], prows: [],
                       extra: {}, svcOf: '', storedName: '', nameFix: false,
                       ref: { on: false, comboId: 0, overrides: [] } })
  const i = sysRows.value.length - 1
  expanded.value = { ...expanded.value, [i]: true }
  editing.value = { ...editing.value, [i]: true }
}

// ── 表单 v2 派生视图(注册表行 → binds/carries 单一数据源)────────
/** §8.10 圈定集(声明侧):行内勾选 ∪ 存量绑定声明键(存量绑定 ∉ 注册表,
 *  无行可勾,恒视为已纳入 —— payloadOf 同口径并入) */
function chosenAliases(s: SysRow): string[] {
  const inTable = new Set(entriesOf(s).map((a) => a.aliasName))
  const out = [...s.aliases]
  for (const b of s.binds) {
    if (b.alias && !inTable.has(b.alias) && !out.includes(b.alias)) out.push(b.alias)
  }
  return out
}
/** 加入/移除:移除时一并移除该行换用 bind(不用即不换) */
function toggleUse(s: SysRow, alias: string, on: boolean): void {
  const i = s.aliases.indexOf(alias)
  if (on) {
    if (i < 0) s.aliases.push(alias)
    return
  }
  if (i >= 0) s.aliases.splice(i, 1)
  const bi = s.binds.findIndex((b) => b.alias === alias)
  if (bi >= 0) s.binds.splice(bi, 1)
}
/** 所选条目 → 取用行(换用后;无换用 = 自身):row = 该服务注册表行,
 *  跨服务换用/未登记回落 faceMeta 定向检索;loaded = 取用条目 ref 在
 *  个人池解析到账户。就绪度装载面板 / Ping All 拨测 / 摘要统计共用。 */
interface SlotRow {
  alias: string; useName: string
  use: ServiceAliasRow | null
  loaded: boolean
  /** 取用条目解析不到的原因可能是读取失败(FE-02)而非未登记 */
  useFailed: boolean
  /** 账户面读取失败时 loaded=false 不代表缺账户(FE-02) */
  loadedFailed: boolean
  /** 项目变体 · 账户名不可见(成员视图的池行 username 是掩码):取用条目
   *  登记了,但装载与否这里判不了 —— 不算缺装载、不出补录链接 */
  undetermined: boolean
}
/** 「缺装载」的口径(头卡计数 / 节点摘要 / 就绪度角标共用):「不判定」的行不算,
 *  读取失败的行(条目面 / 账户面,FE-02)也不算 —— 读不到不等于没有,它们另计
 *  「读取失败」(2026-12-29 外部评审「缺槽统计」:此前算进缺装载,一次读取失败
 *  就多报几条缺、节点角标跟着变黄) */
function isMissing(r: SlotRow): boolean {
  return !r.loaded && !r.undetermined && !r.useFailed && !r.loadedFailed
}
/** 「读取失败」的行(与 isMissing 互斥;合起来是没装载的全部) */
function isReadFailed(r: SlotRow): boolean {
  return !r.loaded && !r.undetermined && (r.useFailed || r.loadedFailed)
}
function slotRowsOf(s: SysRow): SlotRow[] {
  const blind = !personalPool.value && !poolResolvable.value
  return chosenAliases(s).map((alias) => {
    const useName = swapOf(s, alias) || alias
    const use = entriesOf(s).find((a) => a.aliasName === useName)
      ?? faceMeta.value[useName] ?? null
    const useFailed = !use && (faceError.value[useName] === true
      || aliasLoad.value[s.service] === 'error')
    const hit = use && !blind ? accountRowOf(use) : null
    return {
      alias, useName, use,
      loaded: hit != null,
      useFailed,
      loadedFailed: !!use && !blind && hit == null && authFailed.value,
      undetermined: !!use && blind,
    }
  })
}
/** 该服务的注册表条目(未加载 = 空) */
function entriesOf(s: SysRow): ServiceAliasRow[] {
  return aliasCache.value[s.service] ?? []
}
/** 实例过滤选项:该服务归属 system 的实例行 */
function instancesOf(s: SysRow): InstanceRow[] {
  const sys = systemOfBase(s.service)
  return sys ? instRows.value.filter((r) => r.system === sys) : []
}
/** 存量绑定:声明条目 ∉ 该服务注册表(未登记/跨服务) */
function legacyBinds(s: SysRow): BindRow[] {
  const known = new Set(entriesOf(s).map((a) => a.aliasName))
  return s.binds.filter((b) => b.alias && !known.has(b.alias))
}
/** 行的换用值(派生自 binds;'' = 不覆盖) */
function swapOf(s: SysRow, alias: string): string {
  return s.binds.find((b) => b.alias === alias)?.slot ?? ''
}
/** 行上选「换用为」:''=移除(不覆盖),有值=upsert */
function setSwap(s: SysRow, alias: string, slot: string): void {
  const i = s.binds.findIndex((b) => b.alias === alias)
  if (!slot) {
    if (i >= 0) s.binds.splice(i, 1)
    return
  }
  if (i >= 0) s.binds[i].slot = slot
  else s.binds.push({ alias, slot })
}
/** 换用候选分组:该服务全部条目按环境 optgroup(跨环境换用 = §8.2 后
 *  的换环境机制,不被实例过滤收窄);排除行自身 */
function swapGroups(s: SysRow, self: string): Array<{ env: string; items: ServiceAliasRow[] }> {
  const groups = new Map<string, ServiceAliasRow[]>()
  for (const a of entriesOf(s)) {
    if (a.aliasName === self) continue
    const env = a.envId != null ? envName(a.envId) : '无环境'
    const bucket = groups.get(env)
    if (bucket) bucket.push(a)
    else groups.set(env, [a])
  }
  return [...groups.entries()].map(([env, items]) => ({ env, items }))
}
/** 换用值不在候选集(存量/跨服务)→ 存量兜底 optgroup */
function swapLegacyNeeded(s: SysRow, alias: string): boolean {
  const val = swapOf(s, alias)
  if (!val) return false
  return !entriesOf(s).some((a) => a.aliasName === val)
}
/** 条目装载坐标(建账户的落点) */
function identCoord(a: ServiceAliasRow): string {
  const sys = systemOfBase(a.baseService)
  const env = a.envId != null ? envName(a.envId) : '无环境'
  const ref = a.refMode === 'username' ? `ref ${a.refUsername ?? '?'}` : 'ref 默认'
  return `${sys ?? '?'} × ${env} · ${ref}`
}
/** 条目在个人池解析到的账户行(前端单源 pickAccountLikeBackend,镜像
 *  后端 pick_bindings/_pick_one;§8.3 引用不校验标签,默认账户跨标签
 *  共用正常)—— slotRowsOf(装载判定)/ Ping All 拨测目标共用。 */
function accountRowOf(a: ServiceAliasRow):
    { id: number; username?: string; envId: number | null } | null {
  const sys = systemOfBase(a.baseService)
  if (!sys) return null
  return pickAccountLikeBackend(authRows.value, sys, a) ?? null
}
/** 缺账户 → 凭证页预填直达(坐标 = 条目装载的 (system, envId))。个人面去
 *  /profile/credentials;普通项目的变体去项目页「执行配置」模块里的项目凭证页签
 *  (与概览页「登记凭证」同一个深链形状)。 */
function authHrefOf(a: ServiceAliasRow): string {
  if (!personalPool.value) {
    const pq = new URLSearchParams({ tab: 'credentials' })
    const psys = systemOfBase(a.baseService)
    if (psys) pq.set('system', psys)
    if (a.envId != null) pq.set('env', String(a.envId))
    return `${modulePath(pid.value, 'exec-configs')}?${pq.toString()}`
  }
  const q = new URLSearchParams()
  const sys = systemOfBase(a.baseService)
  if (sys) q.set('system', sys)
  if (a.envId != null) q.set('envId', String(a.envId))
  return `/profile/credentials?${q.toString()}`
}
function aliasTitle(a: ServiceAliasRow): string {
  const ref = a.refMode === 'username' ? `ref ${a.refUsername ?? '?'}` : 'ref 默认'
  return `${a.display || a.aliasName} · ${ref}`
}

// ── 存量绑定声明条目的软建议(各服务已加载条目并集)──────────────
const aliasSuggestions = computed(() => {
  const seen = new Set<string>()
  for (const s of sysRows.value) {
    for (const a of aliasCache.value[s.service] ?? []) seen.add(a.aliasName)
  }
  return [...seen]
})

// 绑定条目名的注册表状态:按名精确检索(规模安全 —— 注册表过 200 后
// 全量拉取截断会误报「未登记」;绑定条目个数有限,每个名字一次 q 检索
// + 精确命中,永不全量)。检索面 = 声明条目 ∪ 换用条目(两者都要坐标)。
const faceMeta = ref<Record<string, ServiceAliasRow | null>>({})
/** faceMeta 定向检索失败标记(FE-02):null ≠ 未登记,可能是查不到 */
const faceError = ref<Record<string, boolean>>({})
const facesLoaded = ref(false)
async function loadFacesFor(c: ExecConfigRow): Promise<void> {
  const names = [...new Set(c.systems.flatMap((s) => [
    ...Object.keys(s.bindings),
    ...Object.values(s.bindings),
  ]))]
  const out: Record<string, ServiceAliasRow | null> = {}
  const errs = { ...faceError.value }
  await Promise.all(names.map(async (name) => {
    try {
      const env = await listAliases({ q: name, page_size: 10 })
      out[name] = env.items.find((a) => a.aliasName === name) ?? null
      delete errs[name]
    } catch {
      out[name] = null
      errs[name] = true
    }
  }))
  faceMeta.value = out
  faceError.value = errs
  facesLoaded.value = true
}

/** 服务说明(自主档直读;拉不到显「—」) */
function svcDesc(service: string): string {
  return svcRows.value.find((s) => s.name === service)?.description ?? ''
}

const envNames = computed<Record<number, string>>(() =>
  Object.fromEntries(envs.value.map((e) => [e.id, e.name])))

function envName(id: number): string {
  return envNames.value[id] ?? `环境 #${id}`
}
/** 条目 → 装载坐标系统归属(自主档 baseService → system) */
function systemOfBase(base: string | undefined | null): string | null {
  if (!base) return null
  return svcRows.value.find((s) => s.name === base)?.system ?? null
}
/** 矩阵分组格的系统标注(与目录服务名不同才显) */
function sysTag(service: string): string {
  const sys = systemOfBase(service)
  return sys && sys !== service ? sys : ''
}
/** 地址就绪度矩阵行 = 该服务的部署环境 ∪ 归属 system 的实例环境
 *  (有实例无地址的环境也出行;登录口按 (system, env) 匹配实例) */
interface MatrixRow { envId: number; baseUrl: string; loginUrl: string }
function matrixOf(service: string): { system: string | null; rows: MatrixRow[] } {
  const system = systemOfBase(service)
  const depsHere = deps.value.filter((d) => d.baseService === service)
  const instHere = system ? instRows.value.filter((r) => r.system === system) : []
  const envIds = new Set<number>([
    ...depsHere.map((d) => d.envId),
    ...instHere.map((r) => r.envId),
  ])
  const rows = [...envIds].sort((a, b) => a - b).map((envId) => ({
    envId,
    baseUrl: depsHere.find((d) => d.envId === envId)?.baseUrl ?? '',
    loginUrl: instHere.find((r) => r.envId === envId)?.loginUrl ?? '',
  }))
  return { system, rows }
}

// ── Ping All:地址 ping(部署行)+ 绑定账户拨测(串行,ServiceAdmin
//    testAllSlots 范式);场景声明条目不在本页知识范围,不测 ─────────
function depPingKey(service: string, envId: number): string {
  return `${service}#${envId}`
}
function pingText(r: PingResult): string {
  return r.ok ? `${r.statusCode ?? '?'} · ${r.latencyMs ?? '?'}ms` : '不可达'
}
async function pingAll(): Promise<void> {
  const c = selected.value
  if (!c || pingAllRunning.value) return
  // 目标(§8.10 表单态勾选集口径):全部圈定服务的部署行(地址)+
  // 圈定身份的取用条目(换用后)解析账户(拨测;未圈定/未登记不计)
  const pingTargets = sysRows.value
    .filter((s) => !!s.service)
    .flatMap((s) => deps.value.filter((d) => d.baseService === s.service))
  const probeTargets: Array<{ slot: string; id: number }> = []
  // 跨标签装载的账户(条目登记在别的标签):拨测打的是账户所在标签那一格的
  // 登录口(2026-12-29 外部评审「跨标签拨测提示」)—— 数出来在结果里写明
  let crossTag = 0
  for (const s of sysRows.value) {
    for (const r of slotRowsOf(s)) {
      // 「不判定」的行没有可信的账户可拨(成员视图的池行 username 是掩码)
      if (!r.use || r.undetermined) continue
      const acc = accountRowOf(r.use)
      if (acc) {
        probeTargets.push({ slot: r.useName, id: acc.id })
        if (r.use.envId != null && acc.envId !== r.use.envId) crossTag += 1
      }
    }
  }
  if (!pingTargets.length && !probeTargets.length) {
    toast.warning('没有可检测的目标 —— 本配置没有服务部署行,也没有已装载的换用条目')
    return
  }
  const startId = c.id
  /** 运行中切换了配置 → 本轮结果作废(不写入新配置的视图) */
  const stale = (): boolean => selectedId.value !== startId
  pingAllRunning.value = true
  pingAllResult.value = ''
  depPing.value = {}
  slotProbe.value = {}
  let ok = 0
  let total = 0
  for (const d of pingTargets) {
    if (stale()) break
    total += 1
    try {
      const r = await pingDeployment(d.id)
      if (!stale()) {
        depPing.value = { ...depPing.value, [depPingKey(d.baseService, d.envId)]: r }
      }
      if (r.ok) ok += 1
    } catch (e) {
      // 拨测/测速失败是结果不是异常(ServiceAdmin 同款前端合成)
      if (!stale()) {
        depPing.value = {
          ...depPing.value,
          [depPingKey(d.baseService, d.envId)]:
            { ok: false, statusCode: null, latencyMs: null, message: msg(e) },
        }
      }
    }
  }
  for (const p of probeTargets) {
    if (stale()) break
    total += 1
    try {
      const r = await probeAccount(p.id)
      if (!stale()) {
        slotProbe.value = { ...slotProbe.value, [p.slot]: r }
      }
      if (r.ok) ok += 1
    } catch (e) {
      if (!stale()) {
        slotProbe.value = {
          ...slotProbe.value,
          [p.slot]: { ok: false, status_code: null, message: msg(e) },
        }
      }
    }
  }
  pingAllRunning.value = false
  if (stale()) return
  pingAllResult.value = `${ok}/${total} 正常`
    + (crossTag ? ` · ${crossTag} 个账户不在条目所在标签(按账户所在标签的登录口拨测)` : '')
  pingAllOk.value = ok === total
  if (pingAllOk.value) toast.success(`全部 ${total} 项连通正常`)
  else toast.warning(`${total - ok} 项检测失败`)
}

async function loadHub(c: ExecConfigRow): Promise<void> {
  const jobs: Promise<void>[] = [
    // 绑定别名的注册表状态(定向检索,永不全量)
    loadFacesFor(c),
    // 部署矩阵(§8.2 配置去 env 后地址就绪度按全环境矩阵展示;实例行
    // 与表单共用,在 onMounted 旁路拉取)
    listDeployments()
      .then((d) => { deps.value = d })
      .catch(() => { deps.value = [] }),
  ]
  await Promise.all(jobs)
}

function msg(e: unknown): string {
  // FE-08e(2026-11-20 审计):e.response.data.detail 分支删除 —— http
  // 拦截器已把一切错误归一为 ApiError(message 含 detail 摘要),原始
  // response 不可达,该分支是永不可达的死代码。
  const m = (e as { message?: unknown })?.message
  if (typeof m === 'string' && m) return m
  return String(e)
}

// ── 未保存改动快照(脏检查):fillForm / 新建落快照;切换与新建前比对,
//    有改动 → confirmAction 拦截(取消则不切换)。save/复制/删除/设默认
//    的内部刷新走 selectConfig 绕过检查(此时改动已落库)。 ──────────
function snapshotOf(): string {
  return JSON.stringify({
    name: form.value.name.trim(),
    description: form.value.description.trim(),
    tags: form.value.tags,
    systems: payloadOf(),
    // 点过「去掉并保留配置」也算改动(载荷不变,但保存时会提交这一条)
    nameFix: sysRows.value.some((s) => s.nameFix),
  })
}
function markClean(): void {
  snapshot.value = snapshotOf()
}
function isDirty(): boolean {
  return snapshot.value !== snapshotOf()
}

/** 0072(验收 8):草稿基线版本 —— 打开/回填表单时的 revision,保存
 *  按它 CAS;409 冲突时保留草稿,展示服务端带回的当前版本供比对。 */
const draftRevision = ref(0)

function fillForm(c: ExecConfigRow): void {
  form.value = {
    name: c.name,
    description: c.description ?? '',
    tags: [...(c.tags ?? [])],
  }
  draftRevision.value = c.revision ?? 0
  metaEditing.value = false
  // 回填 = 以库里的为准:草稿里建的「尚未关联」组合已关联(或已随草稿丢弃);
  // 各组合的修订从这一刻记起,之后重取清单变了才提示
  pendingRef.value = {}
  comboRevSeen.value = Object.fromEntries(combos.value.map((x) => [x.id, x.revision]))
  sysRows.value = (c.systems ?? []).map((s) => {
    // 本页不编辑的键原样留下(carryRemovals 等),保存时原样回写。participants
    // 自第二步第二片起在本页编辑,从 extra 里拿出来进 prows;mode / comboRef /
    // overrides 自第四步第三片起是行上的引用状态(进 ref)。
    const {
      service, aliases, bindings, carryOverrides, participants,
      mode, comboRef, overrides, ...extra
    } = s as SystemSubConfig & Record<string, unknown>
    // 存量服务名可能带首尾不该有的字符(空白 / BOM / 控制字符):按去掉之后
    // 的名字装载 —— 节点据它命中主档、取条目、比「是不是换了服务」;原样
    // 留在 storedName(节点上提示,保存时见 save())。此前原样装载、保存
    // 前又拿 trim 之后的去比:只改说明也会被判成「换了服务」,确认后整条
    // 清空(第十六份评审 P2-01)。
    const rawName = String(service ?? '')
    const name = serviceKey(rawName)
    return {
      service: name,
      // §8.10 圈定集:新行直取;存量行缺省(未圈定)→ 按 bindings 声明键
      // 推导(老配置平滑过渡,保存时固化进 aliases)
      aliases: aliases?.length ? [...aliases] : Object.keys(bindings ?? {}),
      instanceFilter: '',
      pickQuery: '',
      binds: Object.entries(bindings ?? {}).map(([alias, slot]) => ({ alias, slot })),
      // null 三态:null → isNull(修复旧实现 null 被折成 '' 存回的丢真)。
      // 计划切片 5:条目可为 union({"value"}|{"removed"}),保留 raw 原样,
      // 展示解码(entryDisplay 同式)—— 保存原样回写,union 形不破。
      carries: Object.entries(carryOverrides ?? {})
        .map(([field, value]) => ({
          field,
          value: decodeCarryText(value),
          isNull: value === null
            || (typeof value === 'object' && value !== null
              && !('removed' in value) && (value as { value?: unknown }).value === null),
          removed: typeof value === 'object' && value !== null
            && 'removed' in value && (value as { removed?: unknown }).removed === true,
          raw: value,
        })),
      extra,
      prows: Object.entries(participants ?? {}).map(([key, target]) => ({
        key, target: String(target ?? ''),
      })),
      // 引用条目:三个键进 ref(形状不对的存量按「选了引用、还没选组合」处理,
      // 保存时页面会点名);直接条目不带这三个键
      ref: {
        on: mode === 'reference',
        comboId: typeof comboRef === 'number' ? comboRef : 0,
        overrides: Object.entries(overrides ?? {}).map(([key, target]) => ({
          key, target: String(target ?? ''),
        })),
      },
      svcOf: name,
      storedName: rawName,
      nameFix: false,
    }
  })
  // 节点展开态复位(v4:默认全展开);两态复位(v6:默认只读)
  expanded.value = {}
  editing.value = {}
  markClean()
}

/** 选定配置(内部;不做脏检查 —— 保存/复制/删除后的刷新走这里) */
function selectConfig(id: number): void {
  selectedId.value = id
  mode.value = 'edit'
  activeTab.value = 'edit'
  delArmed.value = false
  copyArmed.value = false
  error.value = ''
  // 切换配置即清上一套的 Ping All 结果(目标集合已变)
  depPing.value = {}
  slotProbe.value = {}
  pingAllResult.value = ''
  const c = rows.value.find((r) => r.id === id)
  if (c) {
    fillForm(c)
    void loadHub(c)
  }
}

/** 交互签名(2026-12-26 第三轮评审 P2-02):写操作(保存 / 设默认 / 复制 / 删除)
 *  的收尾要回填表单、改选中、恢复页签 —— 只该落在发起它的那一面上。请求在飞
 *  时用户换了选中、去了新建、切了页签、又改了草稿、动了编辑态,回来照旧收尾
 *  就会把这些盖掉(复制 44 后切到 45 并编辑,清单回来自动跳到副本 46,45 的
 *  草稿丢失)。归属代次(bootSeq)管的是「换了个人 / 项目」;同一归属内的这一段
 *  由它管:发起时记一份,收尾时比对。 */
function interactSignature(): string {
  return JSON.stringify([
    mode.value, selectedId.value, activeTab.value, snapshotOf(),
    metaEditing.value,
    Object.entries(editing.value).filter(([, on]) => on).map(([k]) => k),
    expanded.value,
  ])
}

/** 发起之后用户动过这一面(签名变了)。 */
function interactedSince(sig: string): boolean {
  return interactSignature() !== sig
}

/** 新建成功时用户还在那份草稿上接着填:绑定到刚建的那一行 —— 选中它、切到编辑
 *  模式、记下它的版本;干净基线 = 这次建进去的内容(之后没再改就不算有未保存
 *  改动)。表单不回填,在飞时填的内容留着(2026-12-26 第四轮评审 P2-04:此前
 *  留在新建态,再点保存又建一份)。 */
function bindCreated(created: ExecConfigRow, draftSaved: string): void {
  selectedId.value = created.id
  mode.value = 'edit'
  delArmed.value = false
  copyArmed.value = false
  draftRevision.value = created.revision ?? 0
  snapshot.value = draftSaved
}

/** 左栏点选:有未保存改动 → 先确认(取消则不动) */
async function pick(id: number): Promise<void> {
  if (id === selectedId.value) return
  if (formOpen.value && isDirty()) {
    const ok = await confirmAction(
      '当前配置有未保存的改动,切换后将丢弃。', '未保存的改动',
      { type: 'warning', danger: true, confirmButtonText: '放弃并切换' })
    if (!ok) return
  }
  selectConfig(id)
}

/** 新建前选中的配置 id(取消时回选;openCreate 会置空 selectedId,
 *  cancel 的「回到该配置」分支此前因此恒不可达 → 落空白工作台) */
let createReturnId: number | null = null
/** 新建代次:openCreate 每进一代。新建请求在飞时用户又点了「新建」(表单已重置成
 *  另一份空草稿)的话,回来不能把这一份绑到刚建的那一行上 */
let createSeq = 0

async function openCreate(): Promise<void> {
  if (formOpen.value && isDirty()) {
    const ok = await confirmAction(
      '当前配置有未保存的改动,新建后将丢弃。', '未保存的改动',
      { type: 'warning', danger: true, confirmButtonText: '放弃并新建' })
    if (!ok) return
  }
  createReturnId = selectedId.value
  createSeq += 1
  mode.value = 'create'
  selectedId.value = null
  activeTab.value = 'edit'
  form.value = { name: '', description: '', tags: [] }
  metaEditing.value = true   // 新建即编辑态(无只读切换)
  sysRows.value = []
  delArmed.value = false
  copyArmed.value = false
  error.value = ''
  markClean()
}

/** 有未保存改动时先确认(设默认/复制收尾会整表单回填,静默丢编辑态
 *  是 v4.1 脏检查的漏网路径 —— 与 pick/openCreate 同一守卫) */
async function confirmDiscard(verb: string): Promise<boolean> {
  if (!formOpen.value || !isDirty()) return true
  return confirmAction(
    `当前配置有未保存的改动,${verb}后将丢弃。`, '未保存的改动',
    { type: 'warning', danger: true, confirmButtonText: `放弃并${verb}` })
}

/** 移除服务节点 = 丢弃这一行上的全部内容。行上有内容先确认 —— 范围与
 *  换服务、清空服务名同一份判断(rowContentSummary:圈定 / 换用 / carry /
 *  本页不能编辑的键都算)。此前只看换用与 carry,只有圈定、或只有
 *  participants 的行不经确认直接删,而参与者映射在这一页删了加不回来
 *  (第十一份评审的建议项)。没有内容的行直接移除。 */
async function removeNode(i: number): Promise<void> {
  const s = sysRows.value[i]
  if (!s) return
  const summary = rowContentSummary(s)
  if (summary.length) {
    const name = s.service || `服务 ${i + 1}`
    const ok = await confirmAction(
      `移除「${name}」将同时丢弃其 ${summary.join('、')}(保存后生效${uneditableKeyNote(summary)})。`,
      '移除服务节点', { type: 'warning', danger: true, confirmButtonText: '移除' })
    if (!ok) return
  }
  sysRows.value.splice(i, 1)
  // 索引键控状态跟排(v4/v6:expanded/editing 按节点下标)—— 不重排会让
  // 后继节点原位继承被移除节点的编辑/展开态(未经操作进入写面)。
  const reindex = (m: Record<number, boolean>): Record<number, boolean> => {
    const out: Record<number, boolean> = {}
    for (const k of Object.keys(m)) {
      const idx = Number(k)
      if (idx < i) out[idx] = m[idx]
      else if (idx > i) out[idx - 1] = m[idx]
    }
    return out
  }
  editing.value = reindex(editing.value)
  expanded.value = reindex(expanded.value)
}

function cancel(): void {
  // 取消 = 显式放弃改动,不做脏检查(内部直接回填/回空态)
  if (mode.value === 'create') {
    // 回到新建前选中的配置(openCreate 已置空 selectedId,须凭快照回选;
    // 无选区/已删则回空列表态)
    const back = createReturnId
    if (back != null && rows.value.some((r) => r.id === back)) {
      selectConfig(back)
    } else { mode.value = 'edit'; snapshot.value = '' }
  } else if (selected.value) fillForm(selected.value)
}

function payloadOf(): SystemSubConfig[] {
  return sysRows.value
    .map((s) => ({ s, service: serviceKey(s.service) }))
    .filter(({ service }) => service)
    .map(({ s, service }) => ({
      service,
      // §8.10:圈定集 = 行内勾选 ∪ 存量绑定声明键 ∪ 换用目标值(决策 1
      // 阶段 1:绑定换到的取用条目 b.slot 自动写入圈定 —— 白名单生效时
      // 换用目标必在圈内,否则派发 409 identity_not_circled;注册表未加载
      // 完时 entriesOf 空 → binds 键全并入,与勾选集不冲突)
      aliases: [...new Set([
        ...s.aliases.map((a) => a.trim()).filter(Boolean),
        ...s.binds
          .filter((b) => b.alias && b.slot
            && !entriesOf(s).some((a) => a.aliasName === b.alias.trim()))
          .map((b) => b.alias.trim()),
        ...s.binds
          .filter((b) => b.alias && b.slot)
          .map((b) => b.slot.trim()),
      ])],
      bindings: Object.fromEntries(
        s.binds
          .map((b) => ({ alias: b.alias.trim(), slot: b.slot.trim() }))
          .filter((b) => b.alias && b.slot)
          .map((b) => [b.alias, b.slot]),
      ),
      // v3:存量 carry 覆盖只读原样回写(isNull → null 保真;写面已
      // 退场,执行链照常消费存量值)。计划切片 5:union 条目(含墓碑)
      // raw 原样透传,不得经行编辑态再编码
      carryOverrides: Object.fromEntries(
        s.carries
          .map((c) => ({ field: c.field.trim(), c }))
          .filter(({ field }) => field)
          .map(({ field, c }) => [field, (isUnionEntry(c.raw) ? c.raw
            : c.isNull ? null : c.value) as CarryOverrideEntry | string | null]),
      ),
      // 参与者映射:引用条目 = 三个键(mode / comboRef / 非空的 overrides),不带
      // participants(后端:引用与直接映射互斥);直接条目 = {参与者键: 身份条目名}
      // (两栏都填的行;空则省键,后端对空值不存不回,存量行的形状不变)。没填
      // 完整的直接行由 save() 先在页面上拦
      ...(s.ref.on
        ? referenceKeys(s.ref.comboId, overrideMapOf(s))
        : (Object.keys(partMapOf(s)).length ? { participants: partMapOf(s) } : {})),
      // 本页不编辑的键原样回写(carryRemovals …)。能走到这里的行,save() 已先经
      // reconcileServiceRows 保证「服务名 = 这一行内容所属的服务」(不一致的行
      // 在确认后整行清空、或取消中止保存)—— extra 按当前服务原样回写即可
      // (第九份评审 P2-02 后不再二次判)
      ...s.extra,
    }))
}

/** 行上的参与者绑定 → {键: 条目名}(两栏都填的;空行不算);'' = 没有 */
function partMapOf(s: SysRow): Record<string, string> {
  const out: Record<string, string> = {}
  for (const r of s.prows) {
    const key = r.key.trim()
    const target = r.target.trim()
    if (key && target) out[key] = target
  }
  return out
}

/** 行上有内容的绑定行数(空行不算) */
function partCountOf(s: SysRow): number {
  return partPairsOf(s).length
}

/** 行上的绑定行(去掉首尾空白;两栏都没填的空行不算) */
function partPairsOf(s: SysRow): Array<{ key: string; target: string }> {
  return s.prows
    .map((r) => ({ key: r.key.trim(), target: r.target.trim() }))
    .filter((r) => r.key || r.target)
}

/** 绑定的目标不在该服务条目表(条目被删 / 重指):兜底组保留原值 */
function partTargetKnown(s: SysRow, target: string): boolean {
  return entriesOf(s).some((a) => a.aliasName === target)
}
/** 给引用块用的同一判定(它只拿到目标名) */
function partTargetKnownOf(s: SysRow): (target: string) => boolean {
  return (target) => partTargetKnown(s, target)
}

function addPartRow(s: SysRow): void {
  s.prows.push({ key: '', target: '' })
}

/** 参与者绑定的本地校验(后端写闸同一规则的子集:键的形态;条目限本服务
 *  是选框保证的,存量目标是否还有效由后端拒)→ 提示点名第几个条目;'' = 没问题。
 *  两栏都没填的空行不算。 */
function participantRowsError(): string {
  for (const [i, s] of sysRows.value.entries()) {
    // 选了「引用」的条目:直接行不显示、也不随这一笔提交(中间态先留着的,退回
    // 直接配置时再查;引用条目自己由 referenceRowsError 把关)—— 自评审整改,台账 §3.182
    if (s.ref.on) continue
    const keys: string[] = []
    for (const r of s.prows) {
      const key = r.key.trim()
      if (!key && !r.target.trim()) continue
      if (!key || !r.target.trim()) {
        return `第 ${i + 1} 个服务条目里有没填完整的参与者绑定(参与者键、身份条目都要填);补全,或删掉这一行`
      }
      if (!PARTICIPANT_KEY_RE.test(key)) {
        return `第 ${i + 1} 个服务条目的参与者键「${key}」须以字母开头,只含字母、`
          + '数字、下划线,1～32 位(不含连字符)'
      }
      keys.push(key)
    }
    if (new Set(keys).size !== keys.length) {
      const dup = [...new Set(keys.filter((k, n) => keys.indexOf(k) !== n))]
      return `第 ${i + 1} 个服务条目里参与者键重复(${dup.join('、')})`
    }
  }
  return ''
}

/** 引用条目的本地校验(后端写闸同一规则的子集,判定在
 *  utils/exec-config-reference.ts):选了组合、组合在、组合含本服务、覆盖不是
 *  孤立的。只在要提交 systems 时查 —— 条目没动的保存不经手它们;清单没取到
 *  时不拦(后端是闸)。 */
function referenceRowsError(): string {
  for (const [i, s] of sysRows.value.entries()) {
    if (!s.ref.on) continue
    const err = referenceEntryError(
      { service: serviceKey(s.service), comboRef: s.ref.comboId, overrides: overrideMapOf(s) },
      combos.value, combosState.value, i + 1)
    if (err) return err
  }
  return ''
}

// ── 引用参与者组合:来源切换 / 切换 / 解除(写面在 ParticipantsSourceBlock)──
/** 来源二选一:reference = 选了引用、还没选组合(条目上原有的直接映射先留着,
 *  选了组合、过了对比才决定去留);direct = 还没选组合就退回,直接映射原样 */
function onPickMode(s: SysRow, m: 'direct' | 'reference'): void {
  s.ref.on = m === 'reference'
}
/** 切换为引用(直接 → 引用 / 换组合):条目上原有的直接映射按对比结果处理完
 *  (相同的继承、冲突的成了覆盖、仅本配置的经确认丢弃),这里不再留 */
function applyReference(s: SysRow, p: { comboId: number; overrides: PartRow[] }): void {
  s.ref.on = true
  s.ref.comboId = p.comboId
  s.ref.overrides = p.overrides.map((r) => ({ ...r }))
  s.prows = []
}
/** 解除引用:rows = 转为直接配置的内容(当前生效映射);null = 清空重配 */
function detachReference(s: SysRow, rows: PartRow[] | null): void {
  s.ref.on = false
  s.ref.comboId = 0
  s.ref.overrides = []
  s.prows = rows ? rows.map((r) => ({ ...r })) : []
}
/** 条目上挂的横幅:这一份草稿里提取出来、还没随保存关联上的组合 */
function pendingNoteOf(s: SysRow): string {
  const name = pendingRef.value[s.ref.comboId]
  return name && s.ref.on ? `组合「${name}」已创建,尚未关联 —— 保存本配置后生效` : ''
}
/** 去组合页改了共享组合、回来重取清单:修订越过表单装载时的那一个就提示 */
function comboRevNoteOf(s: SysRow): string {
  const c = refComboOf(s)
  const seen = comboRevSeen.value[s.ref.comboId]
  if (!c || seen === undefined || c.revision <= seen) return ''
  return `组合「${c.name}」已更新(r${seen} → r${c.revision}):继承的映射按新修订显示,本配置的覆盖不变`
}

// ── 参与者组合清单(项目变体)──────────────────────────────────────
/** 取本项目的参与者组合。首取没有清单 → loading;之后的重取(刷新 / 窗口回到
 *  可见 / 提取之后)保留手上的清单不动,取失败才换成 error —— 不让继承行闪没。 */
async function loadCombos(): Promise<void> {
  if (!isProject.value) {
    combos.value = []
    combosState.value = 'ready'
    return
  }
  const my = bootSeq
  const id = pid.value
  if (combosState.value !== 'ready') combosState.value = 'loading'
  try {
    const list = await listAccountCombos(id, 'participant')
    if (my !== bootSeq) return
    combos.value = list
    combosState.value = 'ready'
    // 新出现的组合(表单装载时还没有它):修订从现在记起
    const fresh = list.filter((c) => comboRevSeen.value[c.id] === undefined)
    if (fresh.length) {
      comboRevSeen.value = {
        ...comboRevSeen.value,
        ...Object.fromEntries(fresh.map((c) => [String(c.id), c.revision])),
      }
    }
  } catch {
    if (my === bootSeq) combosState.value = 'error'
  }
}
/** 「修改共享资源:去 P04,返回后检查修订」—— 窗口重新可见时重取组合清单 */
function onVisibility(): void {
  if (document.visibilityState === 'visible' && isProject.value) void loadCombos()
}

// ── 提取为组合(对话框 ExtractComboDialog;提交的纪律与组合管理页同一份)──
const extractFor = ref<SysRow | null>(null)
const extractOpen = ref(false)
/** 直接配置的条目有完整绑定(两栏都填的行 ≥1)、且在项目变体里(组合是项目资源)
 *  才给 —— 只填了一栏的行不算:它能提取的内容是空的,入口出来只会建出一份空映射 */
function canExtract(s: SysRow): boolean {
  return isProject.value && Object.keys(partMapOf(s)).length > 0
}
function openExtract(s: SysRow): void {
  extractFor.value = s
  extractOpen.value = true
}
/** 提取的结果:建了(或复用了)组合。用户选了改为引用 → 这一条切过去、草稿
 *  置脏、挂「已创建,尚未关联」横幅 —— 保存本配置后才关联,保存失败横幅留着
 *  (重试保存,或解除引用 → 转为直接配置即恢复原映射:组合就是按原映射建的)。 */
async function onExtractDone(r: {
  comboId: number; comboName: string; reused: boolean; switchToRef: boolean
  row?: AccountComboRow
}): Promise<void> {
  extractOpen.value = false
  const s = extractFor.value
  extractFor.value = null
  const my = bootSeq
  const row = r.row
  // 先把清单对齐(新建的 / 复用的那一份都要进候选),再把建成的行并进去兜底 ——
  // 重取回来的是旧快照时(竞态)引用块也认得它。顺序不能反:重取会盖掉先并进去的
  await loadCombos()
  if (my !== bootSeq) return
  if (row && !combos.value.some((c) => c.id === row.id)) {
    combos.value = [...combos.value, row as ParticipantComboRow]
  }
  toast.success(r.reused ? `已复用参与者组合「${r.comboName}」` : `已创建参与者组合「${r.comboName}」`)
  if (!r.switchToRef) return
  // 保存正在途:等它落地再切 —— 它的收尾会重装表单,先切上去的被回填抹掉(自评审
  // 整改;台账 §3.182)
  if (saving.value) {
    await new Promise<void>((res) => {
      const stop = watch(saving, (v) => { if (!v) { stop(); res() } })
    })
    if (my !== bootSeq) return
  }
  // 期间这一行被移除了(或换了配置):组合建了就建了,不再往别的行上挂。按服务
  // 重新定位 —— 保存在途时表单重装过,手上那个行对象已经不是表单里的
  const target = sysRows.value.find((x) => x === s || (s != null && x.service === s.service))
  if (!s || !target) {
    toast.info(`这一条服务已经不在表单里,没改成引用;组合「${r.comboName}」已建好,引用时选它`)
    return
  }
  pendingRef.value = { ...pendingRef.value, [r.comboId]: r.comboName }
  target.ref.on = true
  target.ref.comboId = r.comboId
  target.ref.overrides = []
  target.prows = []
}

// ── 矩阵预览(第四步第四片;台账 §3.181):参与者 × 系统看这一份配置 ───
/** 引用到的组合的修订签名(编号@修订,按编号排):组合在别处改过 —— 窗口回到可见
 *  / 手动刷新重取的清单带新修订 —— 矩阵的场景层要重验(映射层本来就是活的;
 *  自评审整改,台账 §3.182) */
const matrixComboStamp = computed(() => sysRows.value
  .filter((x) => x.ref.on && x.ref.comboId > 0)
  .map((x) => `${x.ref.comboId}@${combos.value.find((c) => c.id === x.ref.comboId)?.revision ?? '?'}`)
  .sort().join(','))
/** 映射层 = 当前草稿(含未保存改动):按 sysRows 现算,矩阵即时跟着变 */
const matrixSource = computed(() => matrixSourceOf(
  sysRows.value.map((s) => ({
    service: serviceKey(s.service),
    direct: partMapOf(s),
    ref: { on: s.ref.on, comboId: s.ref.comboId, overrides: overrideMapOf(s) },
  })),
  combos.value, combosState.value))
/** 主档的服务名:验证场景里别名式的服务键折回基础服务用 */
const catalogNames = computed(() => new Set(svcRows.value.map((s) => s.name)))
/** 草稿有未保存改动(给矩阵:场景层验的是已保存的内容,保存后自动重验) */
const draftDirty = computed(() => snapshot.value !== snapshotOf())
/** 矩阵预览选中的验证场景:去编辑器补齐、保存之后回来不用重选;换了一份配置才清 */
const matrixScenario = ref('')
watch(selectedId, (id, was) => { if (id !== was) matrixScenario.value = '' })
/** 从矩阵回到编辑器时留的一句(要补的那一位参与者、哪一条服务) */
const fixHint = ref('')

/** 矩阵的「点格子 / 补齐 / 缺项」:回编辑配置里那一条服务。节点不在就追加并选中
 *  该服务(走与手选同一条 change 路径);补齐再把参与者键预填进一条直接绑定行。
 *  引用条目不预填(覆盖只能针对组合里声明的参与者),留一句提示。 */
async function onMatrixOpen(t: { service: string; key?: string; fix?: boolean }): Promise<void> {
  activeTab.value = 'edit'
  fixHint.value = ''
  let i = sysRows.value.findIndex((s) => serviceKey(s.service) === t.service)
  if (i < 0 && !canEditRow.value) return      // 没有管理权:追加不了节点
  if (i < 0) {
    addNode()
    const added = sysRows.value[sysRows.value.length - 1]
    if (!added) return
    added.service = t.service
    await onServiceChange(added)
    i = sysRows.value.length - 1
  }
  const row = sysRows.value[i]
  if (!row) return
  expanded.value = { ...expanded.value, [i]: true }
  if (canEditRow.value && !isEditing(i)) toggleEdit(i)
  if (t.fix && t.key && canEditRow.value) {
    if (row.ref.on) {
      fixHint.value = `验证场景用到了参与者「${t.key}」(服务 ${t.service}),这一格还没匹配 —— 这一条引用着参与者组合:`
        + '在引用块里给它加覆盖;组合里没有这位参与者时,让组合加回、换一份组合,或解除引用后直接配置'
    } else {
      // 这位参与者还没有行 → 预填一条;已经有了(上一次补齐预填的 / 草稿里刚配的)不重复加
      const existing = row.prows.find((r) => r.key.trim() === t.key)
      if (!existing) row.prows.push({ key: t.key, target: '' })
      fixHint.value = existing?.target
        ? `参与者「${t.key}」在服务 ${t.service} 上草稿里已经配了 —— 保存之后生效`
        : `参与者「${t.key}」在服务 ${t.service} 上还没匹配 —— 已经预填了参与者键,选一个身份条目`
    }
  }
  await nextTick()
  document.querySelector(`[data-testid="ec-node-${i}"]`)
    ?.scrollIntoView?.({ block: 'start', behavior: 'smooth' })
}

// ── 换服务 = 整条服务配置替换(第八份评审 P1-02)─────────────────

/** 非空的 unknown(空对象 / 空数组 / null / '' 都算没有)。 */
function hasContent(v: unknown): boolean {
  if (v === undefined || v === null || v === '') return false
  if (Array.isArray(v)) return v.length > 0
  if (typeof v === 'object') return Object.keys(v as object).length > 0
  return true
}

/** 行上会被换服务清掉的内容,逐类点名(确认提示用;空数组 = 行上没有
 *  内容,换服务不必确认)。 */
function rowContentSummary(s: SysRow): string[] {
  const out: string[] = []
  const circled = s.aliases.map((a) => a.trim()).filter(Boolean).length
  const binds = s.binds.filter((b) => b.alias.trim() && b.slot.trim()).length
  if (circled) out.push(`圈定别名 ${circled} 个`)
  if (binds) out.push(`换用 ${binds} 条`)
  if (s.carries.length) out.push(`carry 覆盖 ${s.carries.length} 条`)
  if (partCountOf(s)) out.push(`参与者绑定 ${partCountOf(s)} 条`)
  if (s.ref.on) {
    if (s.ref.comboId > 0) out.push(`引用参与者组合「${comboNameOf(s.ref.comboId)}」`)
    const n = Object.keys(overrideMapOf(s)).length
    if (n) out.push(`与组合的差异 ${n} 条`)
  }
  const extraKeys = Object.keys(s.extra).filter((k) => hasContent(s.extra[k]))
  if (extraKeys.length) {
    out.push(`本页不能编辑的键 ${extraKeys.length} 个(${extraKeys.join('、')})`)
  }
  return out
}

/** 确认提示里补的那句:行上有本页不能编辑的键(清掉之后这一页加不回来);
 *  没有就不提 */
function uneditableKeyNote(summary: string[]): string {
  return summary.some((x) => x.startsWith('本页不能编辑的键'))
    ? ';其中本页不能编辑的键,保存后需另行重新配置' : ''
}

function clearRowContent(s: SysRow): void {
  s.aliases = []
  s.binds = []
  s.carries = []
  s.prows = []
  s.extra = {}
  s.ref = { on: false, comboId: 0, overrides: [] }
  s.pickQuery = ''
}

/** 换服务的确认(服务框 change 与保存前的兜底共用):行上没有内容直接
 *  换;有内容先确认 —— 提示逐类点名将清空的内容(圈定、换用、carry、参与者
 *  绑定、本页不能编辑的键)。本页不能编辑的键(carryRemovals)清掉之后这一页
 *  没法加回来,提示里说清楚;行上没有这类键时不提。 */
async function confirmServiceSwitch(s: SysRow, next: string): Promise<boolean> {
  const summary = rowContentSummary(s)
  if (!summary.length) return true
  return confirmAction(
    `「${s.svcOf || '原服务'}」上已有 ${summary.join('、')}。切换为「${next}」会清空这些内容`
    + `(它们是按原服务的条目登记的${uneditableKeyNote(summary)})。`,
    '切换服务', { type: 'warning', danger: true, confirmButtonText: '清空并切换' })
}

/** 整行替换:换服务后这一行就属于新服务 —— 装载时的服务名原样(与修正
 *  标记)不再适用。 */
function applyServiceSwitch(s: SysRow, next: string): void {
  clearRowContent(s)
  s.svcOf = next
  s.storedName = ''
  s.nameFix = false
}

/** 服务选框 / 手输框 change:换服务 = 整条替换。行上有内容先确认 —— 这些
 *  内容都是按原服务的条目登记的,跟着走到别的服务上后端写闸会拒(用户
 *  被卡住),碰巧过闸的就是错配置;确认 → 清空并改成新服务,取消 →
 *  恢复原服务。没有内容的新行直接换。选回原服务不算换。
 *  清空服务名不算换服务(第十份评审 P2-02):行上有内容时恢复原服务并
 *  提示 —— 服务名为空的行保存时会被整个滤掉(payloadOf),等于不经确认
 *  删掉这一条;要删用条目上的「移除」(明确的删除动作)。没有内容的行
 *  照常清空。 */
async function onServiceChange(s: SysRow): Promise<void> {
  const next = serviceKey(s.service)
  const prev = s.svcOf
  s.instanceFilter = ''
  if (next === prev) return
  if (!next && rowContentSummary(s).length) {
    s.service = prev
    error.value = '该服务条目还有内容,不能清空服务名;要删除这一条请用条目上的「移除」'
    return
  }
  if (!(await confirmServiceSwitch(s, next))) {
    s.service = prev
    return
  }
  // 确认期间服务又被改过(不再是当时要换成的那个)= 这一次作废
  if (serviceKey(s.service) !== next) return
  applyServiceSwitch(s, next)
}

/** 保存前的整行一致性兜底(第九份评审 P2-02):行上有内容而服务名与它
 *  所属的服务不一致 —— 极端时序:服务名改了、change 还没跑就点了保存,
 *  圈定 / 换用 / carry / 本页不能编辑的键会挂在新的服务名下提交。这里
 *  补走同一次确认;false = 用户取消,保存中止(与 pick/openCreate 的放弃
 *  确认同一交互)。change 已经跑过的行此处看到的是一致的,不会重复确认。
 *  服务名被清空的行同样在这里兜(第十份评审 P2-02):行上有内容而服务名
 *  为空 —— 保存会把这一条整个丢掉(后端对 systems 是整体替换),是用户
 *  没打算做的删除 → 不调接口,提示用「移除」;没有内容的空行照常忽略
 *  (新加的行还没选服务)。 */
async function reconcileServiceRows(): Promise<boolean> {
  for (const [i, s] of sysRows.value.entries()) {
    const service = serviceKey(s.service)
    if (!service) {
      if (!rowContentSummary(s).length) continue
      error.value = `第 ${i + 1} 个服务条目还有内容,服务名不能为空;`
        + '要删除这一条请用条目上的「移除」'
      return false
    }
    if (service === s.svcOf) continue
    if (!(await confirmServiceSwitch(s, service))) return false
    if (serviceKey(s.service) !== service) return false   // 确认期间又被改过:作废
    applyServiceSwitch(s, service)
  }
  return true
}

/** 与键序无关的 JSON 深比较(判断条目回写后与装载时是否一样)。 */
function sameJson(a: unknown, b: unknown): boolean {
  return stableJson(a) === stableJson(b)
}
function stableJson(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(stableJson).join(',')}]`
  if (v !== null && typeof v === 'object') {
    const o = v as Record<string, unknown>
    return `{${Object.keys(o).sort()
      .map((k) => `${JSON.stringify(k)}:${stableJson(o[k])}`).join(',')}}`
  }
  return JSON.stringify(v) ?? 'null'
}

/** 计划切片 5:union 条目识别({"value"} | {"removed"} 两形)。 */
function isUnionEntry(v: unknown): boolean {
  if (v === null || typeof v !== 'object' || Array.isArray(v)) return false
  const o = v as Record<string, unknown>
  return o.removed === true || 'value' in o
}

/** 条目 → 展示文本(墓碑/对象/数组/标量;与 api/carry entryDisplay 同式)。 */
function decodeCarryText(v: unknown): string {
  if (v === null || v === undefined) return ''
  if (typeof v === 'string') return v
  if (typeof v === 'object') {
    const o = v as Record<string, unknown>
    if (o.removed === true) return '(墓碑)'
    if ('value' in o) {
      const inner = (o as { value: unknown }).value
      if (inner === null) return 'null'
      return typeof inner === 'object' ? JSON.stringify(inner) : String(inner)
    }
    return JSON.stringify(v)
  }
  return String(v)
}

/** 写操作成功之后重取清单 —— **独立的同步**:取失败只报错、返回 false,不影响
 *  已经落库的结果。调用方先把身份 / 版本基线落定(建成的配置、这次存进去的那一
 *  版),再调它 —— 清单取不回来时编辑器不能退回写之前的状态(2026-12-26 第五轮
 *  评审 P2-01:新建成功、清单取失败,编辑器留在新建态,再点保存又建一份;保存
 *  成功而清单取失败,版本基线不更新,再保存撞自己刚写的那一版)。 */
async function reloadAfterWrite(my: number): Promise<boolean> {
  try {
    return await reload()
  } catch (e) {
    if (my === bootSeq) error.value = msg(e)
    return false
  }
}

/** 重取的清单里这一行的版本已经越过手里的基线:别的会话在这次保存之后又提交
 *  了 —— 保留草稿、如实提示;下次保存按手里的版本提交,由后端的版本冲突(409)
 *  拦住,不静默盖掉对方的修改。 */
function noteConcurrentSave(id: number): void {
  const now = rows.value.find((r) => r.id === id)?.revision ?? 0
  if (now > draftRevision.value) {
    error.value = `该配置已被其他会话修改(当前版本 v${now}),`
      + '你的草稿已保留 —— 请核对差异后刷新再保存'
  }
}

/** 重取清单。归属代次变了(这一页已经不是发起那次写操作的归属)就不写 ——
 *  返回 false,调用方据此不再走后面的选中与提示。 */
async function reload(): Promise<boolean> {
  const my = bootSeq
  const list = await cfgApi.value.list()
  if (my !== bootSeq) return false
  rows.value = list
  return true
}

/** 保存在飞守卫 —— create 双击发双 POST(后端
 *  名唯一兜底,第二个 409 误显为失败);saving 态 + 按钮禁用。 */
const saving = ref(false)

async function save(): Promise<void> {
  if (saving.value) return
  const my = bootSeq
  const api = cfgApi.value      // 接口来源取点击这一刻的归属(中间可能有确认框的 await)
  error.value = ''
  const name = form.value.name.trim()
  if (!name) { error.value = '配置名不能为空'; return }
  // 参与者绑定的本地校验先于一切(条目没动也查:没填完整的新行不算「动过」,
  // 不在这里拦就会被静默丢掉)
  const partErr = participantRowsError()
  if (partErr) { error.value = partErr; return }
  // 条目没动就不提交 systems(后端缺省 = 保持原样;本页不编辑的键连「原样
  // 回写」都不经手 —— 第七份评审 P1-01)。「没动」= 与装载时逐条相同,比
  // 的时候服务名按去掉首尾不该有的字符之后的形态比:存量行带 BOM / 空白
  // 的,装载时就已按去掉之后的名字显示,只改名称 / 说明 / 标签不算动过它
  // (第十六份评审 P2-01:此前 trim 之后与库里的原样不同,条目被当成动过
  // 提交,保存前又被判成「换了服务」,确认后整条清空)。服务名是纯空白的
  // 存量条目同理不算动过 —— 提交会把它整条丢掉。点过「去掉并保留配置」
  // 的条目算动过。存量行按 bindings 推导的圈定集与装载时不同,照旧提交
  // (保存固化)。条目没动时不查重、不走换服务兜底(它们只对动过的条目
  // 有意义;存量行里的重复、空白服务名不该拦住只改说明的保存)。
  const stored = (selected.value?.systems ?? [])
    .map((e) => ({ ...e, service: serviceKey(String(e.service ?? '')) }))
    .filter((e) => e.service)
  const rowsEdited = mode.value === 'create'
    || sysRows.value.some((s) => s.nameFix)
    || !sameJson(payloadOf(), stored)
  const names = payloadOf().map((s) => s.service)
  if (rowsEdited && new Set(names).size !== names.length) {
    error.value = '子配置里服务名重复'
    return
  }
  // 引用条目的本地校验(选没选组合 / 组合在不在 / 覆盖是不是孤立的):只在要提交
  // systems 时查 —— 条目没动的保存不经手它们(与上面同一条规则)
  if (rowsEdited) {
    const refErr = referenceRowsError()
    if (refErr) { error.value = refErr; return }
  }
  const meta = {
    name,
    // v7 配置级元信息(卡片级保存与底栏保存同一路径:全量写入)
    description: form.value.description.trim(),
    tags: [...new Set(form.value.tags.map((t) => t.trim()).filter(Boolean))],
  }
  // 换服务整行一致性兜底(见 reconcileServiceRows);取消则中止保存
  if (rowsEdited && !(await reconcileServiceRows())) return
  // 提交的条目取兜底之后的结果(确认换服务的行已整条替换)
  const systems = payloadOf()
  saving.value = true
  // selectConfig 会复位到编辑页签 —— 用户停在
  // 就绪度/预览页签保存时不应被跳走;保存后恢复原页签(切配置/新建的
  // 复位语义不变)。
  const tabBefore = activeTab.value
  // 收尾回填的守卫基线(第三轮评审 P2-02):换服务兜底之后、请求发出之前这一面
  const sig = interactSignature()
  const draftSaved = snapshotOf()
  const seqCreate = createSeq
  try {
    if (mode.value === 'create') {
      const created = await api.create({ ...meta, systems })
      toast.success('配置已创建')
      if (my !== bootSeq) return   // 请求已成功;这一页期间换了归属,不再动它
      // 提取出来、随这一笔关联上的组合:「尚未关联」横幅撤掉
      pendingRef.value = {}
      // 建成的行先落进本地清单(不等重取):清单取失败时左栏有它、编辑器也认得
      // 这一行的身份 —— 选中了清单里没有的行,表单会整个收起
      if (!rows.value.some((r) => r.id === created.id)) {
        rows.value = [...rows.value, created]
      }
      // 认下这一行的身份 —— 不等清单重取(2026-12-26 第五轮评审 P2-01):
      // 还停在新建的这份草稿上就绑定到它(在飞时填的内容留着;第四轮评审
      // P2-04),清单取失败编辑器也不会留在新建态。表单重置过(又点了新建)的不绑
      const interactedInFlight = interactedSince(sig)   // 请求在飞时动过(绑定之前比)
      const sameDraft = mode.value === 'create' && seqCreate === createSeq
      if (sameDraft) bindCreated(created, draftSaved)
      // 重取在途这一段的基线:绑定改了选中与模式,绑过的话从绑定之后这一面比
      const sigAfter = sameDraft ? interactSignature() : sig
      if (!(await reloadAfterWrite(my))) return
      if (interactedInFlight || interactedSince(sigAfter)) {
        // 在飞时接着编辑了 / 重取在途时动了这一面:不整表单回填(回填会把在飞
        // 时改的丢掉、跳回编辑页签),只在别的会话紧接着又存了一版时提示并发
        if (sameDraft) noteConcurrentSave(created.id)
        return
      }
      selectConfig(created.id)     // 在飞时什么都没动:照常收尾(回填、编辑态复位)
    } else if (selectedId.value != null) {
      // 0072(验收 8):按打开草稿时的版本 CAS;内容变化由后端触发器
      // 推进 revision,回填即取到新版本
      const id = selectedId.value
      const saved = await api.update(id, {
        ...meta, expectedRevision: draftRevision.value,
        ...(rowsEdited ? { systems } : {}),
      })
      toast.success('配置已保存')
      if (my !== bootSeq) return
      // 提取出来、随这一笔关联上的组合:「尚未关联」横幅撤掉(回填也会清,这里
      // 先落 —— 在飞时动过就不回填了)
      pendingRef.value = {}
      // 基线先落(不等清单重取)。基线 = 这次 UPDATE 实际产生的那一版(回包的
      // revision),不从重取的清单里拿:清单里可能已经是别的会话紧接着提交的
      // 下一版 —— 拿它当基线,下一次保存就带着 v2 去写,越过了自己没见过的那次
      // 修改(2026-12-26 第四轮评审 P1-03)。干净基线 = 这次存进去的内容 ——
      // 之后没再改就不算有未保存改动,改了才算。还停在这份配置上才落;重取在途
      // 时离开又回来的,基线已被回填冲掉,回来再落一次
      const settle = (): boolean => {
        if (mode.value !== 'edit' || selectedId.value !== id) return false
        draftRevision.value = saved.revision ?? draftRevision.value
        snapshot.value = draftSaved
        return true
      }
      settle()
      if (!(await reloadAfterWrite(my))) return
      if (interactedSince(sig)) {
        // 在飞时用户切了页签 / 又改了草稿 / 动了编辑态:不整表单回填 —— 回填
        // 会把在飞时改的丢掉、跳回编辑页签;只在别的会话紧接着又存了一版时提示
        if (settle()) noteConcurrentSave(id)
        return
      }
      selectConfig(id)
    }
    activeTab.value = tabBefore
  } catch (e) {
    if (my !== bootSeq) return     // 旧归属的错不写进这一页
    // 0072(验收 8):409 版本冲突 —— 第二编辑会话保留未保存草稿,
    // 提示服务端当前版本供比对(不自动覆盖、不丢表单态)
    if (e instanceof ApiError
        && e.hasCode('exec_config_revision_conflict')) {
      const cur = (e.detail as { revision?: number } | undefined)?.revision
      error.value = `该配置已被其他会话修改(当前版本 v${cur ?? '?'}),`
        + '你的草稿已保留 —— 请核对差异后刷新再保存'
    } else {
      error.value = msg(e)
    }
  } finally { saving.value = false }
}

async function makeDefault(): Promise<void> {
  if (!selectedId.value) return
  // 收尾 selectConfig 会整表单回填 —— 有未保存改动先确认(v4.1 脏检查
  // 漏网:设默认看似只动默认位,实则丢弃编辑态)
  if (!(await confirmDiscard('设为默认'))) return
  const my = bootSeq
  const api = cfgApi.value
  const id = selectedId.value
  error.value = ''
  const sig = interactSignature()
  try {
    await api.setDefault(id)
    toast.success('已设为默认配置')
    if (my !== bootSeq) return
    if (!(await reload())) return   // 期间换了归属:不选中、不动这一页
    // 在飞时动了这一面:默认位已在左栏,不跳回去
    if (interactedSince(sig)) return
    selectConfig(id)
  } catch (e) {
    if (my !== bootSeq) return
    error.value = msg(e)
  }
}

async function doCopy(): Promise<void> {
  if (!selectedId.value) return
  // 切到副本必然丢弃当前编辑态 —— 有未保存改动先确认(同上)
  if (!(await confirmDiscard('复制'))) return
  error.value = ''
  const name = copyName.value.trim()
  if (!name) { error.value = '新配置名不能为空'; return }
  const my = bootSeq
  const api = cfgApi.value
  const id = selectedId.value
  const sig = interactSignature()
  try {
    const dup = await api.copy(id, name)
    toast.success(`已复制为「${name}」`)
    if (my !== bootSeq) return
    copyArmed.value = false
    copyName.value = ''
    if (!(await reload())) return   // 期间换了归属:不选中、不动这一页
    // 在飞时用户切到了别的配置 / 去了新建 / 又改了草稿:副本已在左栏,不跳过去
    // (第三轮评审 P2-02:此前照旧选中副本,改到一半的草稿被整表单回填盖掉)
    if (interactedSince(sig)) return
    selectConfig(dup.id)
  } catch (e) {
    if (my !== bootSeq) return
    error.value = msg(e)
  }
}

async function del(): Promise<void> {
  if (!selectedId.value) return
  const my = bootSeq
  const api = cfgApi.value
  const id = selectedId.value
  error.value = ''
  const sig = interactSignature()
  try {
    await api.remove(id)
    toast.success('配置已删除')
    if (my !== bootSeq) return
    delArmed.value = false
    if (!(await reload())) return   // 期间换了归属:不选中、不动这一页
    // 在飞时用户已经去了别的配置 / 去了新建:留在那儿。还停在被删的这一份上
    // (哪怕在飞时改过草稿)才落到第一行 / 空态 —— 这一份已经不在了
    const elsewhere = mode.value === 'create'
      || (selectedId.value !== id && selected.value !== null)
    if (interactedSince(sig) && elsewhere) return
    const first = rows.value[0]
    if (first) selectConfig(first.id)
    else resetWorkbench()
  } catch (e) {
    if (my !== bootSeq) return
    error.value = msg(e)
  }
}

/** 预览场景候选:翻页取全(收尾批在 ProjectConfigPanel 修过同一问题,
 *  此前本页只拉单页 50 条,'mine' 场景多于 50 时后排场景选不到);
 *  上限 10 页,超出提示。 */
async function loadScenOptions(): Promise<void> {
  const my = bootSeq
  const out: Array<{ id: string; name: string }> = []
  let total = Infinity
  let page = 1
  while (out.length < total && page <= 10) {
    // 项目变体:只列本项目的场景(项目配置只在本项目的场景上生效)
    let batch: Array<{ id: string; name: string }>
    if (isProject.value) {
      const env = await listProjectScenarios(pid.value, { page, page_size: 100 })
      total = env.total
      batch = env.items.map((s) => ({
        id: s.meta.scenarioId, name: s.meta.name || s.meta.scenarioId }))
    } else {
      const envelope = await listScenarioOptions(
        { page, page_size: 100, scope: 'mine' })
      total = envelope.total
      batch = envelope.items.map((i) => ({
        id: i.scenarioId, name: i.name || i.scenarioId }))
    }
    if (!batch.length) break
    out.push(...batch)
    page += 1
  }
  if (my !== bootSeq) return      // 期间换了归属:这份候选不属于当前这一页
  scenOptions.value = out
  scenCapped.value = total > out.length
}

/** 工作台整体回到空态(归属切换 / 清单为空时):上一份的草稿、选中、页签与
 *  检测结果都不留 —— 个人页没保存的草稿不能跨归属出现在项目编辑器里,那时
 *  保存接口已经是项目的(2026-12-26 评审 P1-02:此前只在清单非空时才回填,
 *  清单为空就原样留着上一份的 mode / form / sysRows;清单本身也清 ——
 *  切了归属而新清单读取失败时,左栏不得留着上一归属的行) */
function resetWorkbench(): void {
  // 清单也清:归属换了就是另一份清单;重取失败时左栏不得留着上一归属
  // 的行(2026-12-26 第二轮评审 P2-04)
  rows.value = []
  mode.value = 'edit'
  selectedId.value = null
  form.value = { name: '', description: '', tags: [] }
  metaEditing.value = false
  sysRows.value = []
  error.value = ''
  delArmed.value = false
  copyArmed.value = false
  copyName.value = ''
  expanded.value = {}
  editing.value = {}
  activeTab.value = 'edit'
  listQuery.value = ''
  depPing.value = {}
  slotProbe.value = {}
  pingAllResult.value = ''
  draftRevision.value = 0
  createReturnId = null
  pendingRef.value = {}
  comboRevSeen.value = {}
  markClean()
}

async function bootstrap(): Promise<void> {
  const my = ++bootSeq
  canWrite.value = !isProject.value
  projectKind.value = null
  poolResolvable.value = !isProject.value
  // 归属换了:凭证池与场景候选跟着换,上一份的先清(晚回的旧请求由代次拦)
  authRows.value = []
  authFailed.value = false
  scenOptions.value = []
  scenOptionsFailed.value = false
  try {
    const [cfgs, envRows] = await Promise.all([
      cfgApi.value.list(), listEnvironments(),
    ])
    if (my !== bootSeq) return      // 期间又换了归属:这一轮作废,loading 由最新那轮收
    rows.value = cfgs
    envs.value = envRows
    const want = props.configId != null
      ? cfgs.find((c) => c.id === props.configId) : undefined
    // 清单为空也整体回空态:不留上一份 / 上一次新建的草稿
    if (cfgs.length) {
      selectConfig(want ? want.id : cfgs[0].id)
      applyLinkTab()
    } else resetWorkbench()
    // 项目变体:写面能力随首屏一起回来
    if (isProject.value) await loadWritePerm()
  } catch (e) {
    if (my === bootSeq) error.value = msg(e)
  } finally {
    if (my === bootSeq) loading.value = false
  }
  // 旁路数据(一次性;失败置降级标记,FE-02 不再静默伪装空数据):凭证池账户
  // (装载判定/表单解析列/Ping All 拨测目标)、主档(服务选项 + 装载坐标 +
  // 说明;拉不到 → 服务列降级手输、坐标显 ?)、实例行(表单实例过滤 +
  // 枢纽①登录口列)、场景 options(预览下拉)。与归属有关的两样(池账户 /
  // 场景候选)回来时核代次
  loadAuthRows()
    .then((list) => { if (my === bootSeq) authRows.value = list })
    .catch(() => { if (my === bootSeq) authFailed.value = true })
  listServices()
    .then((out) => { svcRows.value = out.services })
    .catch(() => { svcRows.value = []; svcRowsFailed.value = true })
  listInstances()
    .then((r) => { instRows.value = r })
    .catch(() => { instRows.value = []; instRowsFailed.value = true })
  loadScenOptions().catch(() => { if (my === bootSeq) scenOptionsFailed.value = true })
  // 参与者组合清单(项目变体):引用条目的候选 / 继承映射 / 可用性看它;
  // 与归属有关,回来时核代次。个人面不取
  void loadCombos()
}

onMounted(() => {
  void bootstrap()
  document.addEventListener('visibilitychange', onVisibility)
})
onBeforeUnmount(() => { document.removeEventListener('visibilitychange', onVisibility) })
// 同一路由记录下从项目变体切回个人面(或反过来)时组件实例被复用:归属变了
// 就整体重置后重取 —— 上一份的草稿不跨归属留下(未保存确认在路由守卫里做过)
watch(() => props.projectId, () => {
  resetWorkbench()
  loading.value = true
  void bootstrap()
})
// 同一归属里换了要打开的那一行(地址栏 / 前进后退带另一个 configId):直接选它
// (守卫里已经确认过放弃草稿,这里不再问第二遍)
watch(() => props.configId, (id) => {
  const c = id == null ? undefined : rows.value.find((r) => r.id === id)
  if (c) {
    selectConfig(c.id)
    applyLinkTab()
  }
})

/** 链接带来的页签:选中那一行之后落过去(selectConfig 自己回编辑页签;没有 = 不动) */
function applyLinkTab(): void {
  if (props.tab) activeTab.value = props.tab
}
// 地址栏 / 前进后退只换了页签(同一行):也落过去 —— 本页不改自己的地址,页签 prop 变了
// 一定是外面带着意图来的。停在新建(没有选中的行)时不落:矩阵 / 就绪度 / 预览
// 三个页签都要有选中的行才渲染,落过去主区就是一片空白(自评审整改;台账 §3.182)
watch(() => props.tab, (t) => {
  if (t && mode.value === 'edit' && selected.value) activeTab.value = t
})
// 换地址之前先过未保存确认(同一路由记录下:个人面 ↔ 项目变体带不带
// projectId):拒绝就留在原地、草稿不动 —— 确认拦在提交之前,比换了再退回干净。
// 直接挂载(不在 RouterView 里)时没有活动路由记录,不注册
if (inject(matchedRouteKey, null) !== null) {
  onBeforeRouteUpdate(async (to) => {
    const qid = (v: unknown) => {
      const n = typeof v === 'string' ? Number(v) : NaN
      return Number.isInteger(n) && n > 0 ? n : null
    }
    if (qid(to.query.projectId) !== props.projectId) return confirmDiscard('切换归属')
    if (qid(to.query.configId) !== props.configId) return confirmDiscard('切换配置')
    return true
  })
}
</script>

<style scoped>
/* 共用编辑器 · 项目变体:编辑页签的置灰门(自身也是纵向 flex,与 .work 同一
   个 gap —— 节点卡之间的间距不因多包一层而变)与归属 / 只读提示 */
.ec-gate {
  display: flex; flex-direction: column; gap: 0.875rem; min-width: 0;
  border: 0; padding: 0; margin: 0;
}
.ec-readonly {
  margin: 0 0 0.75rem; padding: 0.5rem 0.75rem; border-radius: 0.5rem;
  font-size: 0.75rem; line-height: 1.6; color: var(--proof-warn, #8a6116);
  background: rgb(245 158 11 / 10%); border: 1px solid rgb(245 158 11 / 40%);
}
.ec-back { margin-left: 0.75rem; white-space: nowrap; }
/* ── 左栏套件列表(.svc-rail 内的行集;选中态与 .svc-tree-row.on 同读法)──
   内部分滚:标题/搜索固定,行集滚动,新建按钮贴底常驻。
   栏宽 20rem(原型 w-80 口径,24→320px):配置名/副行更从容;
   ≤1180px 仍折单列(与 .svc-split 基座断点一致,见文件末媒体查询)。 */
.svc-split {
  grid-template-columns: 20rem minmax(0, 1fr);
}
.svc-rail {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.rail-search {
  flex: none;
  width: 100%;
  margin: 0.5rem 0 0.25rem;
  padding: 0.3125rem 0.5rem;
  font: inherit;
  font-size: 0.75rem;
  color: var(--sl-ink);
  background: var(--sl-canvas);
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  outline: none;
  appearance: none;
}
.rail-search:focus { border-color: var(--sl-accent); }
.rail-rows {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  margin-top: 0.375rem;
}
.rail-row {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  padding: 0.4375rem 0.5rem;
  font: inherit;
  text-align: left;
  background: none;
  border: 0;
  border-left: 2px solid transparent;
  border-radius: 0.375rem;
  cursor: pointer;
  transition: background 0.12s ease, border-color 0.12s ease;
}
.rail-row:hover { background: var(--sl-canvas); }
.rail-row.on {
  background: var(--sl-accent-soft);
  border-left-color: var(--sl-accent);
}
.rail-name {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-width: 0;
}
.rail-name-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.78125rem;
  font-weight: 600;
  color: var(--sl-ink);
}
.rail-row.on .rail-name-text { color: var(--sl-accent); }
.rail-sub {
  font-size: 0.65625rem;
  color: var(--sl-ink-3);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}
/* v7:左栏标签 chip + 说明副行(帮助快速识别/选择) */
.rail-tag {
  flex: none;
  max-width: 6rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 0 0.3125rem;
  font-size: 0.625rem;
  line-height: 1.1rem;
  color: var(--sl-ink-3);
  background: var(--sl-canvas);
  border: 1px solid var(--sl-line);
  border-radius: 0.25rem;
}
.rail-desc {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 0.65625rem;
  color: var(--sl-ink-3);
}
.rail-empty {
  margin: 0.5rem 0;
  font-size: 0.71875rem;
  color: var(--sl-ink-3);
}
/* 预览场景下拉截断提示(与 ProjectConfigPanel .hint 同款) */
.hint { margin: 0.5rem 0 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.rail-new {
  flex: none;
  margin-top: 0.625rem;
  padding: 0.4375rem 0.5rem;
  font: inherit;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--sl-accent);
  background: none;
  border: 1px dashed var(--sl-accent);
  border-radius: 0.375rem;
  cursor: pointer;
}
.rail-new:hover { background: var(--sl-accent-soft); }

/* ── 右工作台 ─────────────────────────────────────────────────── */
.work { display: flex; flex-direction: column; gap: 0.875rem; min-width: 0; }

/* 工作台页签(与项目详情页 .tabs/.tab/.cnt 同族;alert = 就绪度缺口角标) */
.tabs { display: flex; gap: 0.25rem; border-bottom: 1px solid var(--sl-line); }
.tab {
  border: none;
  background: none;
  padding: 0.45rem 0.9rem;
  cursor: pointer;
  font-size: 0.8125rem;
  color: var(--sl-ink-2);
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}
.tab:hover { color: var(--sl-ink); }
.tab.on { color: var(--sl-accent); border-bottom-color: var(--sl-accent); font-weight: 600; }
.cnt {
  margin-left: 0.375rem;
  font-size: 0.6875rem;
  padding: 0.0625rem 0.4375rem;
  border-radius: 62.4375rem;
  color: var(--sl-ink-3);
  background: var(--soft-neutral-bg);
  border: 1px solid var(--sl-line);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-variant-numeric: tabular-nums;
}
.tab.on .cnt { color: var(--sl-accent); border-color: var(--sl-accent); }
.cnt.alert { color: var(--sl-bad); background: var(--sl-bad-soft); border-color: var(--sv-bad-line, var(--sl-bad)); }

/* ── 套件头卡(v7 两态 + 说明/标签)────────────────────────────── */
.head-card.editing { border-color: var(--sl-accent); }
.head-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  max-width: 45rem;
  margin-bottom: 0.375rem;
}
.head-row .lb { flex: none; min-width: 2.25rem; font-size: 0.71875rem; color: var(--sl-ink-3); }
/* TagInput 是子组件:铺满剩余宽度 */
.head-row :deep(.tag-input) { flex: 1; min-width: 0; }
.meta-name-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}
.meta-name {
  margin: 0;
  font-size: 0.9375rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--sl-ink);
}
.meta-desc {
  margin: 0.375rem 0 0;
  max-width: 60rem;
  font-size: 0.78125rem;
  line-height: 1.5;
  color: var(--sl-ink-2);
}
.meta-desc.empty { color: var(--sl-ink-3); }
.head-meta {
  margin: 0.5rem 0 0;
  font-size: 0.71875rem;
  color: var(--sl-ink-3);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}
.head-meta .miss { color: var(--sl-warn); font-weight: 600; }
.head-acts {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-top: 0.625rem;
  padding-top: 0.625rem;
  border-top: 1px solid var(--sl-divider);
  flex-wrap: wrap;
}
/* 取消/保存右对齐(配置级动作居左) */
.head-acts-fill { flex: 1 1 auto; }

/* 节点卡(v4 原型系统节点卡 .slib 化;v6 两态 + 视觉升级) */
.node {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  border-left: 3px solid var(--sl-line);
  transition: border-color 0.15s ease;
}
/* 编辑中:左侧 accent 色条 + 实边强调 */
.node.editing {
  border-left-color: var(--sl-accent);
  border-color: var(--sl-accent);
  box-shadow: 0 2px 10px var(--sl-accent-soft);
}
.node-head {
  display: flex;
  align-items: flex-start;
  gap: 0.625rem;
}
.node-idx {
  flex: none;
  width: 1.625rem;
  height: 1.625rem;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--sl-accent-soft);
  color: var(--sl-accent);
  border-radius: 9999px;
  font-size: 0.8125rem;
  font-weight: 700;
}
.node-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.25rem; }
.node-title-row { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.node-svc {
  max-width: 25rem;
  font-size: 0.875rem;
  font-weight: 600;
}
.node-toggle { flex: none; }
.node-sub {
  margin: 0;
  font-size: 0.71875rem;
  color: var(--sl-ink-3);
}
.node-opers {
  flex: none;
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
/* 节点状态徽章组:贴服务选框(未圈选 / 条目·换用·装载 同一展示位) */
.node-status {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.25rem;
  min-width: 0;
}
/* 只读态:已选身份紧凑列表(零控件) */
.node-view { display: flex; flex-direction: column; gap: 0.375rem; }
/* 编辑态选择行:搜索 + 候选下拉 */
.pick-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}
.pick-q { max-width: 16rem; }
.pick-sel { min-width: 12rem; max-width: 22.5rem; }
/* 收起态摘要行 */
.node-fold {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.25rem 0;
  font-size: 0.75rem;
  color: var(--sl-ink-2);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}
.node-fold .fold-sep { color: var(--sl-ink-3); }
.node-fold .miss { color: var(--sl-warn); font-weight: 600; }

/* 追加节点虚线大卡(原型 Add System Matrix) */
.node-add {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.25rem;
  padding: 1.125rem;
  font: inherit;
  background: transparent;
  border: 2px dashed var(--sl-line);
  border-radius: 0.625rem;
  cursor: pointer;
  transition: border-color 0.12s ease, background 0.12s ease, color 0.12s ease;
}
.node-add:hover {
  border-color: var(--sl-accent);
  background: var(--sl-canvas);
}
.node-add-title { font-size: 0.78125rem; font-weight: 600; color: var(--sl-ink-2); }
.node-add:hover .node-add-title { color: var(--sl-accent); }
.node-add-sub { font-size: 0.71875rem; color: var(--sl-ink-3); }

/* ── 既有表单形制(v2/v3 原样迁移)────────────────────────────── */
.line-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  max-width: 51.25rem;
}
.line-row .lb { flex: none; min-width: 2.25rem; font-size: 0.71875rem; color: var(--sl-ink-3); }

/* 注册簿选择器(与 Input 同高同框;ProjectConfigPanel .field-select 同族) */
.field-select {
  height: 2.25rem;
  padding: 0 0.5rem;
  font-size: 0.8125rem;
  font-family: inherit;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  outline: none;
  min-width: 0;
}
.field-select:focus { border-color: var(--sl-accent); }
.field-select:disabled { opacity: 0.6; cursor: not-allowed; }

/* 身份条目表(只列已选行,v6:选择经搜索+候选下拉) */
.ident { display: flex; flex-direction: column; gap: 0.375rem; }
.ident-head { margin: 0; font-size: 0.71875rem; font-weight: 700; color: var(--sl-ink-2); }

.hub { display: flex; flex-direction: column; gap: 0.875rem; }
.hub-note {
  margin: 0 0 0.5rem;
  font-size: 0.71875rem;
  color: var(--sl-ink-3);
}
/* 存量服务名带不可见字符 / 空白的提示:不可见的问题要看得见 */
.name-junk { color: var(--sl-warn); font-weight: 600; line-height: 1.5; }
.name-junk .svc-link { font-weight: 600; margin-left: 0.25rem; }
.carry-sys + .carry-sys { margin-top: 0.625rem; }
.carry-head {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin: 0 0 0.375rem;
  font-size: 0.75rem;
}
/* 参与者绑定:只读态一行「键 → 条目」;编辑态「添加绑定」贴右 */
.part-view .part-pair { margin-left: 0.25rem; }
.part-add { margin-left: auto; }
.part-bind .line-row { margin-bottom: 0.375rem; }
.sys-sub { font-size: 0.65625rem; color: var(--sl-ink-3); }

/* ── 右栏随栏宽收窄的自适应 ─────────────────────────────────────── */
/* 长地址/等宽 id 不撑破表格(地址矩阵、服务列表的服务名/描述等) */
.slib-table .mono { word-break: break-all; }
/* 就绪度/节点表在窄右栏下允许横向滚动兜底(不压坏列) */
.hub .svc-panel { overflow-x: auto; }

/* 窄屏(≤1180px)折单列:与 service-area.css 基座断点一致;scoped 覆盖
   的 grid 列定义特异性更高,需在此同步复位,否则基座媒体查询被压掉。 */
@media (max-width: 1180px) {
  .svc-split { grid-template-columns: minmax(0, 1fr); }
  .svc-rail { position: static; max-height: none; }
}
</style>
