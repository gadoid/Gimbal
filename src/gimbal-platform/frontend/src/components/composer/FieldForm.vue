<!--
  FieldForm.vue —— 字段状态目录的渲染器(2026-09-05 spec §5 值×结构合并树)

  两种模式(互斥,由 props 决定):
  - 树模式(nodes):Canvas 请求体场景。buildTree(declarations.ts)产出
    四种节点,本组件递归渲染 ——
      叶子:目录叶子 × 实例路径(数组行内含 [i]),ui_kind 选控件
      对象:折叠面板(标题 = name,展开递归;collapse 态默认收起)
      数组:动态行组(行数跟 body、结构跟目录;加行 = 模板实例化空壳,
            行尾删除;支持 list 套 list)—— 同款区块折叠,头部行数常显
      开放字典:object 无 children(additionalProperties)→ KV 编辑器
            (区块折叠同款;三类区块 collapse 态默认收起,点击展开,
             加行/添键自动展开 —— 嵌套过长目录盖 collapse 治噪)
    三类容器区块头均带五项策略菜单(P3 起;恢复值写入项):
    提取/注入/断言作用于整容器值(目录化前整容器叶子的快捷入口);
    引用共享变量/设为变量把整容器值整串替换为 ${var.x} → 容器模板态
    (单行模板输入替行组/KV 编辑,清空恢复结构编辑)
    collapse 的两副面孔:容器(对象/数组/字典)原地折叠面板;叶子
    不占直接渲染面,收进「已折叠字段」区(§5.4 折叠区 — 顶部汇总,
    展开编辑,行尾状态下拉可翻回 form;合成标量行随容器折叠,不收)。
    carry 不进树(值表整包注入,编排面零感知);目录外 body 键不设
    编辑面(「其他字段」区已撤销,2026-09-14 设计否决)。
  - 平铺模式(bindings):StrategyForm / 响应契约参考。IOFieldBinding[]
    直渲染叶子行,无树。

  值回写走 body(setValue + D8 深层清空剪枝);状态回写走 step.field_states
  (fieldState 事件上抛,§5.4 两通路分离)。行尾状态下拉 = 字段状态控制
  (form/collapse/carry;× 重置 = 清除该条增量,回落目录共识默认)。

  path 字段是 JSONPath(如 "$.customer_id" / "$.supplier[0].sku")—
  表单值通过 path 写入 body;typed 字段(number/boolean/select)的模板
  值支持:值为 ${var.x} 串时控件降级为 text 输入(浏览器 number input
  拒显非数字、checkbox/select 无法承载串值;运行期引擎对整串模板按
  变量原类型解析,前端只需可见可编辑)。
-->
<template>
  <div class="field-form">
    <template v-for="item in renderItems" :key="item.n ? item.n.path : item.f.path">

      <!-- ── 对象节点:折叠面板(§5.3)────────────────────────── -->
      <div v-if="item.n && item.n.kind === 'object'" class="obj-node">
        <div class="node-head">
          <button type="button" class="obj-toggle" @click="toggleSection(item.n)">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" :class="{ open: isOpen(item.n) }"><polyline points="9 6 15 12 9 18"/></svg>
          </button>
          <span class="label-text">{{ item.n.entry.name }}</span>
          <span class="path-badge" :title="item.n.path">{{ item.n.path }}</span>
          <span v-if="item.n.entry.type" class="ui-tag k-json">{{ item.n.entry.type }}</span>
          <!-- P6:整容器策略角标/注入徽标 — 与叶子行同式(path 键控,
               assign target 命中 $.call.request.body<容器实例路径>) -->
          <button
            v-for="t in strategyTags?.[item.n.path] ?? []"
            :key="t.idx"
            type="button"
            class="strategy-tag"
            :title="`跳转到下方策略 ${t.label}`"
            @click.stop="emit('strategyJump', t.idx)"
          >{{ t.label }}</button>
          <span v-if="nodeInjected(item.n)" class="node-injected" :title="injectedTitle(nodeBinding(item.n))">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
            <span>已注入 · 运行时覆盖整个区块</span>
          </span>
          <span v-if="nodeExtracted(item.n)" class="node-extracted" :title="extractedTitle(nodeBinding(item.n))">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            <span>已提取 · 运行时读取整个区块</span>
          </span>
          <span v-if="nodeTpl(item.n)" class="node-tpl-badge" title="整容器引用变量模板 — 展开可编辑,清空恢复结构编辑">引用变量</span>
          <FieldStateSelect
            v-if="stateControl"
            :state="item.n.state"
            :overlay="hasOverlay(item)"
            @change="(s) => emit('fieldState', templatePathOf(item), s)"
            @reset="() => emit('fieldState', templatePathOf(item), null)"
          />
          <!-- 容器级策略菜单(P3):提取/注入/断言作用于整容器值,
               恢复目录化前整容器叶子的快捷入口 -->
          <span v-if="fieldActions && item.n.path !== '$'" class="node-fa">
            <FieldActionMenu
              :field="nodeBinding(item.n)"
              :value="String(getValue(nodeBinding(item.n)) ?? '')"
              :var-choices="varChoices ?? []"
              :inject-choices="injectChoices ?? []"
              :domain="domain"
              :injected="nodeInjected(item.n)"
              :open="menuField === nodeBinding(item.n).name"
              @toggle="toggleMenu(nodeBinding(item.n))"
              @close="menuField = null"
              @var-insert="(name: string) => onMenuVarInsert(nodeBinding(item.n), name)"
              @field-extract="(field: IOFieldBinding) => emit('fieldExtract', field)"
              @field-assign="(field: IOFieldBinding, name: string) => emit('fieldAssign', field, name)"
              @field-promote="(field: IOFieldBinding) => onFieldPromote(field)"
              @field-assert="(field: IOFieldBinding) => emit('fieldAssert', field)"
              @field-registry="onRegistryMenu"
            />
          </span>
        </div>
        <div v-show="isOpen(item.n)" class="obj-body" :class="{ 'body-locked': nodeInjected(item.n) }">
          <div v-if="nodeStr(item.n) !== null" class="node-tpl-ctl">
            <input
              type="text"
              class="ctl tpl"
              :value="nodeStr(item.n) ?? ''"
              placeholder="${var.name} — 清空恢复结构编辑"
              :disabled="readonly"
              @input="e => setValue(nodeBinding(item.n), (e.target as HTMLInputElement).value)"
            >
            <p class="node-tpl-hint">整容器字符串值(${var.x} 运行时按变量原类型解析发送)· 清空输入恢复结构编辑</p>
          </div>
          <FieldForm
            v-else
            nested
            :nodes="item.n.children"
            :body="body"
            :field-actions="fieldActions"
            :var-choices="varChoices"
            :inject-choices="injectChoices"
            :candidates="candidates"
            :readonly="readonly"
            :domain="domain"
            :assertable="assertable"
            :strategy-tags="strategyTags"
            :injected="injected"
            :extracted="extracted"
            :state-control="stateControl"
            :overlay="overlay"
            :query-badges="queryBadges"
            :query-hint="queryHint"
            @update:body="(v: any) => emit('update:body', v)"
            @strategy-jump="(i: number) => emit('strategyJump', i)"
            @field-extract="(f: IOFieldBinding) => emit('fieldExtract', f)"
            @field-assign="(f: IOFieldBinding, n: string) => emit('fieldAssign', f, n)"
            @field-assert="(f: IOFieldBinding) => emit('fieldAssert', f)"
            @var-insert="(f: IOFieldBinding, n: string) => emit('varInsert', f, n)"
            @var-promote="(f: IOFieldBinding, n: string, v: unknown) => emit('varPromote', f, n, v)"
            @field-state="(p: string, s: FieldState | null) => emit('fieldState', p, s)"
            @field-query="(f: IOFieldBinding) => emit('fieldQuery', f)"
            @registry-mark="(p) => emit('registryMark', p)"
          />
        </div>
      </div>

      <!-- ── 数组节点:动态行组(§5.3;行数跟 body、结构跟目录;──────
           区块级折叠:与对象节点同机制,collapse 态默认收起,头部行数
           可见,点击展开;加行自动展开(P2)) -->
      <div v-else-if="item.n && item.n.kind === 'array'" class="arr-node">
        <div class="node-head">
          <button type="button" class="obj-toggle" @click="toggleSection(item.n)">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" :class="{ open: isOpen(item.n) }"><polyline points="9 6 15 12 9 18"/></svg>
          </button>
          <span class="label-text">{{ item.n.entry.name }}</span>
          <span class="path-badge" :title="item.n.path">{{ item.n.path }}</span>
          <span class="ui-tag k-json">array</span>
          <span v-if="nodeStr(item.n) === null" class="arr-count">{{ item.n.rows.length }} 行</span>
          <!-- P6:整容器策略角标/注入徽标(同对象节点) -->
          <button
            v-for="t in strategyTags?.[item.n.path] ?? []"
            :key="t.idx"
            type="button"
            class="strategy-tag"
            :title="`跳转到下方策略 ${t.label}`"
            @click.stop="emit('strategyJump', t.idx)"
          >{{ t.label }}</button>
          <span v-if="nodeInjected(item.n)" class="node-injected" :title="injectedTitle(nodeBinding(item.n))">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
            <span>已注入 · 运行时覆盖整个区块</span>
          </span>
          <span v-if="nodeExtracted(item.n)" class="node-extracted" :title="extractedTitle(nodeBinding(item.n))">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            <span>已提取 · 运行时读取整个区块</span>
          </span>
          <span v-if="nodeTpl(item.n)" class="node-tpl-badge" title="整容器引用变量模板 — 展开可编辑,清空恢复结构编辑">引用变量</span>
          <FieldStateSelect
            v-if="stateControl"
            :state="item.n.state"
            :overlay="hasOverlay(item)"
            @change="(s) => emit('fieldState', templatePathOf(item), s)"
            @reset="() => emit('fieldState', templatePathOf(item), null)"
          />
          <!-- 容器级策略菜单(P3):整容器快捷策略入口(如 $.container
               整体提取/注入/断言),行组编辑不动 — 目录化前整容器叶子同款 -->
          <span v-if="fieldActions && item.n.path !== '$'" class="node-fa">
            <FieldActionMenu
              :field="nodeBinding(item.n)"
              :value="String(getValue(nodeBinding(item.n)) ?? '')"
              :var-choices="varChoices ?? []"
              :inject-choices="injectChoices ?? []"
              :domain="domain"
              :injected="nodeInjected(item.n)"
              :open="menuField === nodeBinding(item.n).name"
              @toggle="toggleMenu(nodeBinding(item.n))"
              @close="menuField = null"
              @var-insert="(name: string) => onMenuVarInsert(nodeBinding(item.n), name)"
              @field-extract="(field: IOFieldBinding) => emit('fieldExtract', field)"
              @field-assign="(field: IOFieldBinding, name: string) => emit('fieldAssign', field, name)"
              @field-promote="(field: IOFieldBinding) => onFieldPromote(field)"
              @field-assert="(field: IOFieldBinding) => emit('fieldAssert', field)"
              @field-registry="onRegistryMenu"
            />
          </span>
          <!-- 注入态隐藏加行(I1 防编辑误导的容器面:写入必被覆盖) -->
          <button
            v-if="!readonly && !nodeInjected(item.n) && nodeStr(item.n) === null"
            type="button"
            class="arr-add"
            title="同容器下一可用下标实例化模板空壳行"
            @click="addArrayRow(item.n)"
          >+ 加行</button>
        </div>
        <div v-show="isOpen(item.n)" class="arr-body" :class="{ 'body-locked': nodeInjected(item.n) }">
        <div v-if="nodeStr(item.n) !== null" class="node-tpl-ctl">
          <input
            type="text"
            class="ctl tpl"
            :value="nodeStr(item.n) ?? ''"
            placeholder="${var.name} — 清空恢复结构编辑"
            :disabled="readonly"
            @input="e => setValue(nodeBinding(item.n), (e.target as HTMLInputElement).value)"
          >
          <p class="node-tpl-hint">整容器字符串值(${var.x} 运行时按变量原类型解析发送)· 清空输入恢复结构编辑</p>
        </div>
        <template v-else>
        <div v-for="(row, i) in item.n.rows" :key="i" class="arr-row">
          <span class="arr-idx">{{ i }}</span>
          <div class="arr-row-body">
            <FieldForm
              nested
              :nodes="row"
              :body="body"
              :field-actions="fieldActions"
              :var-choices="varChoices"
              :inject-choices="injectChoices"
              :candidates="candidates"
              :readonly="readonly"
              :domain="domain"
              :assertable="assertable"
              :strategy-tags="strategyTags"
              :injected="injected"
              :extracted="extracted"
              :state-control="stateControl"
              :overlay="overlay"
              :query-badges="queryBadges"
              :query-hint="queryHint"
              @update:body="(v: any) => emit('update:body', v)"
              @strategy-jump="(i: number) => emit('strategyJump', i)"
              @field-extract="(f: IOFieldBinding) => emit('fieldExtract', f)"
              @field-assign="(f: IOFieldBinding, n: string) => emit('fieldAssign', f, n)"
              @field-assert="(f: IOFieldBinding) => emit('fieldAssert', f)"
              @var-insert="(f: IOFieldBinding, n: string) => emit('varInsert', f, n)"
              @var-promote="(f: IOFieldBinding, n: string, v: unknown) => emit('varPromote', f, n, v)"
              @field-state="(p: string, s: FieldState | null) => emit('fieldState', p, s)"
              @field-query="(f: IOFieldBinding) => emit('fieldQuery', f)"
              @registry-mark="(p) => emit('registryMark', p)"
            />
          </div>
          <button
            v-if="!readonly"
            type="button"
            class="arr-del"
            title="删除该行(splice,后续行下标前移)"
            @click="removeArrayRow(item.n, i)"
          >×</button>
        </div>
        <p v-if="!item.n.rows.length" class="arr-empty">
          空数组 —「+ 加行」按目录模板实例化空壳行
        </p>
        </template>
        </div>
      </div>

      <!-- ── 开放字典节点:KV 编辑器(§5.3)────────────────────── -->
      <div v-else-if="item.n && item.n.kind === 'dict'" class="dict-node">
        <div class="node-head">
          <button type="button" class="obj-toggle" @click="toggleSection(item.n)">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" :class="{ open: isOpen(item.n) }"><polyline points="9 6 15 12 9 18"/></svg>
          </button>
          <span class="label-text">{{ item.n.entry.name }}</span>
          <span class="path-badge" :title="item.n.path">{{ item.n.path }}</span>
          <span class="ui-tag k-json">object</span>
          <span v-if="nodeStr(item.n) === null" class="arr-count">{{ item.n.entries.length }} 键</span>
          <!-- P6:整容器策略角标/注入徽标(同对象/数组节点) -->
          <button
            v-for="t in strategyTags?.[item.n.path] ?? []"
            :key="t.idx"
            type="button"
            class="strategy-tag"
            :title="`跳转到下方策略 ${t.label}`"
            @click.stop="emit('strategyJump', t.idx)"
          >{{ t.label }}</button>
          <span v-if="nodeInjected(item.n)" class="node-injected" :title="injectedTitle(nodeBinding(item.n))">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
            <span>已注入 · 运行时覆盖整个区块</span>
          </span>
          <span v-if="nodeExtracted(item.n)" class="node-extracted" :title="extractedTitle(nodeBinding(item.n))">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            <span>已提取 · 运行时读取整个区块</span>
          </span>
          <span v-if="nodeTpl(item.n)" class="node-tpl-badge" title="整容器引用变量模板 — 展开可编辑,清空恢复结构编辑">引用变量</span>
          <FieldStateSelect
            v-if="stateControl"
            :state="item.n.state"
            :overlay="hasOverlay(item)"
            @change="(s) => emit('fieldState', templatePathOf(item), s)"
            @reset="() => emit('fieldState', templatePathOf(item), null)"
          />
          <!-- 容器级策略菜单(P3):整字典快捷策略入口,同对象/数组区块 -->
          <span v-if="fieldActions && item.n.path !== '$'" class="node-fa">
            <FieldActionMenu
              :field="nodeBinding(item.n)"
              :value="String(getValue(nodeBinding(item.n)) ?? '')"
              :var-choices="varChoices ?? []"
              :inject-choices="injectChoices ?? []"
              :domain="domain"
              :injected="nodeInjected(item.n)"
              :open="menuField === nodeBinding(item.n).name"
              @toggle="toggleMenu(nodeBinding(item.n))"
              @close="menuField = null"
              @var-insert="(name: string) => onMenuVarInsert(nodeBinding(item.n), name)"
              @field-extract="(field: IOFieldBinding) => emit('fieldExtract', field)"
              @field-assign="(field: IOFieldBinding, name: string) => emit('fieldAssign', field, name)"
              @field-promote="(field: IOFieldBinding) => onFieldPromote(field)"
              @field-assert="(field: IOFieldBinding) => emit('fieldAssert', field)"
              @field-registry="onRegistryMenu"
            />
          </span>
          <button
            v-if="!readonly && !nodeInjected(item.n) && nodeStr(item.n) === null"
            type="button"
            class="arr-add"
            title="新增开放键(目录未声明,键自由命名)"
            @click="addDictKey(item.n)"
          >+ 添加键</button>
        </div>
        <div v-show="isOpen(item.n)" class="arr-body" :class="{ 'body-locked': nodeInjected(item.n) }">
        <div v-if="nodeStr(item.n) !== null" class="node-tpl-ctl">
          <input
            type="text"
            class="ctl tpl"
            :value="nodeStr(item.n) ?? ''"
            placeholder="${var.name} — 清空恢复结构编辑"
            :disabled="readonly"
            @input="e => setValue(nodeBinding(item.n), (e.target as HTMLInputElement).value)"
          >
          <p class="node-tpl-hint">整容器字符串值(${var.x} 运行时按变量原类型解析发送)· 清空输入恢复结构编辑</p>
        </div>
        <template v-else>
        <div v-for="kv in dictKvs(item.n)" :key="kv.key" class="kv-row">
          <input
            type="text"
            class="kv-key"
            :value="kv.key"
            :disabled="readonly"
            @change="e => renameDictKey(kv.node, kv.key, (e.target as HTMLInputElement).value)"
          >
          <div class="kv-value">
            <textarea
              v-if="isStructured(kv.value)"
              class="ctl ctl-code"
              rows="3"
              :value="formatJson(kv.value)"
              :disabled="readonly"
              @input="e => setDictValue(kv.node, kv.key, parseJsonOrRaw((e.target as HTMLTextAreaElement).value))"
            />
            <input
              v-else
              type="text"
              class="ctl"
              :value="String(kv.value ?? '')"
              :disabled="readonly"
              @input="e => setDictValue(kv.node, kv.key, (e.target as HTMLInputElement).value)"
            >
          </div>
          <button
            v-if="!readonly"
            type="button"
            class="arr-del"
            title="删除该键"
            @click="removeDictKey(kv.node, kv.key)"
          >×</button>
        </div>
        <p v-if="!item.n.entries.length" class="arr-empty">空字典 —「+ 添加键」自由落键</p>
        </template>
        </div>
      </div>

      <!-- ── 叶子节点:字段行(ui_kind 选控件,§5.3)──────────────
           v-else-if="item.f" 显式判别(vue-tsc 无法反演上方三个
           item.n && kind 守卫的合取否定;f 真值直接收窄叶子分支)。
           isFoldedLeaf 剪除:collapse 目录叶子不占直接渲染面(§5.4
           折叠区收纳;合成标量行随容器折叠,不剪) -->
      <div
        v-else-if="item.f && !isFoldedLeaf(item)"
        class="field"
        :class="['sk-' + item.f.source_kind, { required: item.f.required }]"
      >
      <label class="field-label">
        <span class="label-text">{{ item.f.name }}</span>
        <span v-if="item.f.required" class="req-mark">*</span>
        <!-- 深层字段 path 角标(D5):path ≠ $.+name(深层/别名)→ path 即治理线索;
             平铺字段维持灰 chip,零噪音 -->
        <span v-if="item.f.path !== '$.' + item.f.name" class="path-badge">{{ item.f.path }}</span>
        <span v-else class="field-path">{{ item.f.path }}</span>
        <span class="ui-tag" :class="`k-${item.f.ui_kind}`">{{ item.f.ui_kind }}</span>
        <span v-if="assertable?.includes(item.f.path)" class="assertable-mark" title="可断言字段">✓</span>
        <span class="src-tag" :class="`s-${item.f.source_kind}`">
          <template v-if="item.f.source_kind === 'independent'">literal</template>
          <template v-else-if="item.f.source_kind === 'lookup'">static · ${ var }</template>
          <template v-else-if="item.f.source_kind === 'generated'">dynamic · Assign</template>
          <template v-else>{{ item.f.source_kind }}</template>
        </span>
        <!-- 字段状态控制(§5.4):行尾状态下拉,写 step.field_states 增量
             (状态回写与值回写两通路分离) -->
        <FieldStateSelect
          v-if="stateControl"
          :state="stateOf(item)"
          :overlay="hasOverlay(item)"
          @change="(s) => emit('fieldState', templatePathOf(item), s)"
          @reset="() => emit('fieldState', templatePathOf(item), null)"
        />
        <button
          v-for="t in strategyTags?.[item.f.path] ?? []"
          :key="t.idx"
          type="button"
          class="strategy-tag"
          :title="`跳转到下方策略 ${t.label}`"
          @click.stop="emit('strategyJump', t.idx)"
        >{{ t.label }}</button>
        <!-- 动态取数源查钮(§7):请求侧 value_source 绑定字段 — 打开
             Canvas 的行集选择器(一查多填;响应契约参考无查询语义) -->
        <button
          v-if="item.f.value_source && domain !== 'response'"
          type="button"
          class="vs-query-btn"
          title="从被测系统查询候选值"
          @click.stop="emit('fieldQuery', item.f)"
        >查</button>
        <!-- 取数旁「将用谁」(页面稿 P08;第三步第三片 · 画布):环境 · 账户,悬停说清
             身份条目与来源;还不知道(未保存 / 预览里没有这一格)时不出字 -->
        <span
          v-if="item.f.value_source && domain !== 'response' && queryHint"
          class="vs-hint"
          :class="`hint-${queryHint.tone}`"
          :title="queryHint.title"
          data-testid="vs-query-hint"
        >{{ queryHint.text }}</span>
        <span
          v-if="queryBadges?.[item.f.path]"
          class="vs-badge"
          :class="{ changed: queryBadges[item.f.path].changed }"
          :title="vsBadgeTitle(item.f.path)"
        >view:{{ queryBadges[item.f.path].view }}</span>
      </label>
      <div class="field-control">
        <!-- 动态注入态(assign 覆盖值):只读提示条代替值控件 — 原值仍存
             body,策略失败且 onFailure=continue 时兜底出网(下行透出) -->
        <div v-if="isInjected(item.f)" class="ctl-injected-wrap">
          <div class="ctl-injected" :title="injectedTitle(item.f)">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
            <span>已使用动态策略注入 · 运行时覆盖此值</span>
          </div>
          <FieldActionMenu
            v-if="fieldActions"
            :field="item.f"
            :value="String(getValue(item.f) ?? '')"
            :var-choices="varChoices ?? []"
            :inject-choices="injectChoices ?? []"
            :domain="domain"
            :injected="true"
            :open="menuField === item.f.name"
            @toggle="toggleMenu(item.f)"
            @close="menuField = null"
            @var-insert="(name) => onMenuVarInsert(item.f, name)"
            @field-extract="(field) => emit('fieldExtract', field)"
            @field-assign="(field, name) => emit('fieldAssign', field, name)"
            @field-promote="(field) => onFieldPromote(field)"
            @field-assert="(field) => emit('fieldAssert', field)"
            @field-registry="onRegistryMenu"
          />
        </div>
        <!-- enum 非空即 select(spec §7.1 顺车票):plate 目录在 ui_kind='text'
             字段上回填 enum(action/active_tab/sort_order 等),select 分支
             不得以 ui_kind='select' 合取 — 否则先命中的 text 分支吞掉枚举面。
             值为模板串 → 降级 text 输入(选项列表不含模板值);number 型 enum
             写值经 coerceEnumOut Number 包裹,回显 String() 匹配 option 值 -->
        <div v-else-if="item.f.enum && item.f.enum.length > 0" class="ctl-with-var">
          <input
            v-if="isTpl(getValue(item.f))"
            type="text"
            class="ctl tpl"
            :value="getValue(item.f) as string"
            :placeholder="placeholderFor(item.f)"
            :disabled="readonly"
            @input="e => setValue(item.f, (e.target as HTMLInputElement).value)"
          />
          <select
            v-else
            class="ctl"
            :value="String(getValue(item.f) ?? '')"
            :disabled="readonly"
            @change="e => setValue(item.f, coerceEnumOut(item.f, (e.target as HTMLSelectElement).value))"
          >
            <option value="">— select —</option>
            <option v-for="opt in item.f.enum" :key="String(opt)" :value="String(opt)">{{ String(opt) }}</option>
          </select>
          <FieldActionMenu
            v-if="fieldActions"
            :field="item.f"
            :value="String(getValue(item.f) ?? '')"
            :var-choices="varChoices ?? []"
            :inject-choices="injectChoices ?? []"
            :domain="domain"
            :open="menuField === item.f.name"
            @toggle="toggleMenu(item.f)"
            @close="menuField = null"
            @var-insert="(name) => onMenuVarInsert(item.f, name)"
            @field-extract="(field) => emit('fieldExtract', field)"
            @field-assign="(field, name) => emit('fieldAssign', field, name)"
            @field-promote="(field) => onFieldPromote(field)"
            @field-assert="(field) => emit('fieldAssert', field)"
            @field-registry="onRegistryMenu"
          />
        </div>

        <!-- text / unknown (Type B fallback) -->
        <div v-else-if="item.f.ui_kind === 'text' || item.f.ui_kind === 'unknown'" class="ctl-with-var">
          <div class="ctl-cand-wrap">
            <input
              type="text"
              class="ctl"
              :value="getValue(item.f) as string"
              :placeholder="placeholderFor(item.f)"
              :disabled="readonly"
              @input="e => setValue(item.f, (e.target as HTMLInputElement).value)"
            />
            <!-- 候选下拉(#2 策略改造):assertion.target / extract.expression
                 从响应字段选 JSONPath,不手打。候选由调用方按字段名映射传入 -->
            <button
              v-if="candidatesFor(item.f).length"
              type="button"
              class="cand-btn"
              title="从候选值选择"
              @click="candOpenField = candOpenField === item.f.name ? null : item.f.name"
            >▾</button>
            <!-- 字段动作菜单(#4/#5 变量工作台):引用/提取/注入/断言。
                 fieldActions 门控 — 仅 Canvas 请求体场景传 -->
            <div v-if="candOpenField === item.f.name" class="cand-list">
              <button
                v-for="c in candidatesFor(item.f)"
                :key="c"
                type="button"
                class="cand-item"
                @click="applyCandidate(item.f, c)"
              >
                <code>{{ c }}</code>
              </button>
            </div>
            <FieldActionMenu
              v-if="fieldActions"
              :field="item.f"
              :value="String(getValue(item.f) ?? '')"
              :var-choices="varChoices ?? []"
              :inject-choices="injectChoices ?? []"
              :domain="domain"
              :open="menuField === item.f.name"
              @toggle="toggleMenu(item.f)"
              @close="menuField = null"
              @var-insert="(name) => onMenuVarInsert(item.f, name)"
              @field-extract="(field) => emit('fieldExtract', field)"
              @field-assign="(field, name) => emit('fieldAssign', field, name)"
              @field-promote="(field) => onFieldPromote(field)"
              @field-assert="(field) => emit('fieldAssert', field)"
              @field-registry="onRegistryMenu"
            />
          </div>
        </div>

        <!-- number(值为模板串 → 降级 text 输入,见文件头注释) -->
        <div v-else-if="item.f.ui_kind === 'number'" class="ctl-with-var">
          <div class="ctl-cand-wrap">
            <input
              v-if="isTpl(getValue(item.f))"
              type="text"
              class="ctl tpl"
              :value="getValue(item.f) as string"
              :placeholder="placeholderFor(item.f)"
              :disabled="readonly"
              @input="e => setValueTplNum(item.f, (e.target as HTMLInputElement).value)"
            />
            <input
              v-else
              type="number"
              class="ctl"
              :value="getValue(item.f) as number | string"
              :placeholder="placeholderFor(item.f)"
              :disabled="readonly"
              @input="e => setValueNum(item.f, e)"
            />
            <FieldActionMenu
              v-if="fieldActions"
              :field="item.f"
              :value="String(getValue(item.f) ?? '')"
              :var-choices="varChoices ?? []"
              :inject-choices="injectChoices ?? []"
              :domain="domain"
              :open="menuField === item.f.name"
              @toggle="toggleMenu(item.f)"
              @close="menuField = null"
              @var-insert="(name) => onMenuVarInsert(item.f, name)"
              @field-extract="(field) => emit('fieldExtract', field)"
              @field-assign="(field, name) => emit('fieldAssign', field, name)"
              @field-promote="(field) => onFieldPromote(field)"
              @field-assert="(field) => emit('fieldAssert', field)"
              @field-registry="onRegistryMenu"
            />
          </div>
        </div>

        <!-- boolean(值为模板串 → 降级 text 输入) -->
        <div v-else-if="item.f.ui_kind === 'boolean'" class="ctl-with-var">
          <input
            v-if="isTpl(getValue(item.f))"
            type="text"
            class="ctl tpl"
            :value="getValue(item.f) as string"
            :placeholder="placeholderFor(item.f)"
            :disabled="readonly"
            @input="e => setValue(item.f, (e.target as HTMLInputElement).value)"
          />
          <label v-else class="ctl-bool">
            <input
              type="checkbox"
              :checked="Boolean(getValue(item.f))"
              :disabled="readonly"
              @change="e => setValue(item.f, (e.target as HTMLInputElement).checked)"
            />
            <span>{{ getValue(item.f) ? 'true' : 'false' }}</span>
          </label>
          <FieldActionMenu
            v-if="fieldActions"
            :field="item.f"
            :value="String(getValue(item.f) ?? '')"
            :var-choices="varChoices ?? []"
            :inject-choices="injectChoices ?? []"
            :domain="domain"
            :open="menuField === item.f.name"
            @toggle="toggleMenu(item.f)"
            @close="menuField = null"
            @var-insert="(name) => onMenuVarInsert(item.f, name)"
            @field-extract="(field) => emit('fieldExtract', field)"
            @field-assign="(field, name) => emit('fieldAssign', field, name)"
            @field-promote="(field) => onFieldPromote(field)"
            @field-assert="(field) => emit('fieldAssert', field)"
            @field-registry="onRegistryMenu"
          />
        </div>

        <!-- textarea -->
        <div v-else-if="item.f.ui_kind === 'textarea'" class="ctl-with-var col">
          <textarea
            class="ctl ctl-area"
            rows="3"
            :value="getValue(item.f) as string"
            :placeholder="placeholderFor(item.f)"
            :disabled="readonly"
            @input="e => setValue(item.f, (e.target as HTMLTextAreaElement).value)"
          />
          <FieldActionMenu
            v-if="fieldActions"
            :field="item.f"
            :value="String(getValue(item.f) ?? '')"
            :var-choices="varChoices ?? []"
            :inject-choices="injectChoices ?? []"
            :domain="domain"
            :open="menuField === item.f.name"
            @toggle="toggleMenu(item.f)"
            @close="menuField = null"
            @var-insert="(name) => onMenuVarInsert(item.f, name)"
            @field-extract="(field) => emit('fieldExtract', field)"
            @field-assign="(field, name) => emit('fieldAssign', field, name)"
            @field-promote="(field) => onFieldPromote(field)"
            @field-assert="(field) => emit('fieldAssert', field)"
            @field-registry="onRegistryMenu"
          />
        </div>

        <!-- json (dark code editor) -->
        <div v-else-if="item.f.ui_kind === 'json'" class="ctl-with-var col">
          <textarea
            class="ctl ctl-code"
            rows="4"
            :value="formatJson(getValue(item.f))"
            placeholder="JSON object"
            :disabled="readonly"
            @input="e => setValue(item.f, parseJsonOrRaw((e.target as HTMLTextAreaElement).value))"
          />
          <FieldActionMenu
            v-if="fieldActions"
            :field="item.f"
            :value="String(getValue(item.f) ?? '')"
            :var-choices="varChoices ?? []"
            :inject-choices="injectChoices ?? []"
            :domain="domain"
            :open="menuField === item.f.name"
            @toggle="toggleMenu(item.f)"
            @close="menuField = null"
            @var-insert="(name) => onMenuVarInsert(item.f, name)"
            @field-extract="(field) => emit('fieldExtract', field)"
            @field-assign="(field, name) => emit('fieldAssign', field, name)"
            @field-promote="(field) => onFieldPromote(field)"
            @field-assert="(field) => emit('fieldAssert', field)"
            @field-registry="onRegistryMenu"
          />
        </div>

        <!-- file (placeholder) -->
        <div v-else-if="item.f.ui_kind === 'file' || item.f.ui_kind === 'binary'" class="ctl-file">
          <span class="file-tag">{{ item.f.ui_kind }}</span>
          <span class="file-hint">暂不支持文件字段</span>
        </div>

        <!-- unknown (Type B) — text fallback -->
        <input
          v-else
          type="text"
          class="ctl"
          :value="getValue(item.f) as string"
          :placeholder="placeholderFor(item.f)"
          @input="e => setValue(item.f, (e.target as HTMLInputElement).value)"
        />
      </div>
      <p v-if="item.f.description" class="field-desc">
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
        {{ item.f.description }}
      </p>
      <!-- 兜底原值行(注入态):策略失败且 onFailure=continue 时以此值发送 -->
      <p v-if="isInjected(item.f)" class="injected-fallback">
        原值 <code>{{ fallbackText(item.f) }}</code> · 策略失败且继续(continue)时以此发送
      </p>
      <!-- 提取提示行(域感知提取):运行时读取此值 → 变量;只读取不覆盖,
           值控件上方照常可编辑(与注入态的只读提示条分面) -->
      <p v-if="isExtracted(item.f)" class="extracted-hint" :title="extractedTitle(item.f)">
        已提取 → 变量 <code>{{ extractedVars(item.f) }}</code> · 运行时读取此值(可编辑)
      </p>
      </div>
    </template>

    <!-- 已折叠字段(§5.4 折叠区 = collapse):目录叶子解析态 collapse 不占
         直接渲染面,深浅皆收于此;展开编辑走同一 body 通路(setValue + D8
         剪枝),行尾状态下拉可翻回 form。容器(对象/数组/字典)collapse
         原地折叠面板,不进此区;合成标量行随容器折叠,亦不收。 -->
    <div v-if="!nested && foldedLeaves.length" class="folded" data-testid="folded-fields">
      <button type="button" class="folded-toggle" @click="foldedOpen = !foldedOpen">
        <span class="folded-arrow" :class="{ open: foldedOpen }">▸</span>
        <span class="folded-title">已折叠字段 · {{ foldedLeaves.length }}</span>
        <span class="folded-hint">折叠面板收纳 · 值仍在请求体</span>
      </button>
      <div v-if="foldedOpen" class="folded-body">
        <div v-for="r in foldedLeaves" :key="r.f.path" class="folded-row">
          <label class="folded-label">
            <span class="label-text">{{ r.f.path.replace(/^\$\.?/, '') }}</span>
            <span class="path-badge" :title="r.f.path">{{ r.f.path }}</span>
            <!-- P6:策略角标同叶子行(path 键控,跳转策略卡入口不因折叠丢) -->
            <button
              v-for="t in strategyTags?.[r.f.path] ?? []"
              :key="t.idx"
              type="button"
              class="strategy-tag"
              :title="`跳转到下方策略 ${t.label}`"
              @click.stop="emit('strategyJump', t.idx)"
            >{{ t.label }}</button>
            <FieldStateSelect
              v-if="stateControl"
              :state="r.lf.state"
              :overlay="overlay?.[r.lf.templatePath] !== undefined"
              @change="(s: FieldState) => emit('fieldState', r.lf.templatePath, s)"
              @reset="() => emit('fieldState', r.lf.templatePath, null)"
            />
          </label>
          <div class="folded-control">
            <!-- 注入只读态(同叶子行 I1):值控件换提示条 — 折叠不丢提示 -->
            <div v-if="isInjected(r.f)" class="ctl-injected-wrap">
              <div class="ctl-injected" :title="injectedTitle(r.f)">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
                <span>已使用动态策略注入 · 运行时覆盖此值</span>
              </div>
            </div>
            <!-- 提取提示行(同叶子行):折叠不丢提示,值控件照常可编辑 -->
            <p v-else-if="isExtracted(r.f)" class="extracted-hint" :title="extractedTitle(r.f)">
              已提取 → 变量 <code>{{ extractedVars(r.f) }}</code> · 运行时读取此值(可编辑)
            </p>
            <!-- 控件随 ui_kind 分形(同叶子行惯例;typed 值为模板串 →
                 降级 text 输入,不拒显) -->
            <textarea
              v-else-if="r.f.ui_kind === 'json' || isStructured(getValue(r.f))"
              class="ctl ctl-code"
              rows="3"
              :value="formatJson(getValue(r.f))"
              :placeholder="placeholderFor(r.f)"
              :disabled="readonly"
              @input="e => setValue(r.f, parseJsonOrRaw((e.target as HTMLTextAreaElement).value))"
            />
            <label v-else-if="r.f.ui_kind === 'boolean'" class="ctl-bool">
              <input
                type="checkbox"
                :checked="Boolean(getValue(r.f))"
                :disabled="readonly"
                @change="e => setValue(r.f, (e.target as HTMLInputElement).checked)"
              />
              <span>{{ getValue(r.f) ? 'true' : 'false' }}</span>
            </label>
            <input
              v-else-if="r.f.ui_kind === 'number' && !isTpl(getValue(r.f))"
              type="number"
              class="ctl"
              :value="getValue(r.f) as number | string"
              :placeholder="placeholderFor(r.f)"
              :disabled="readonly"
              @input="e => { const v = (e.target as HTMLInputElement).value; setValue(r.f, v === '' ? '' : Number(v)) }"
            />
            <select
              v-else-if="r.f.enum && r.f.enum.length > 0 && !isTpl(getValue(r.f))"
              class="ctl"
              :value="String(getValue(r.f) ?? '')"
              :disabled="readonly"
              @change="e => setValue(r.f, coerceEnumOut(r.f, (e.target as HTMLSelectElement).value))"
            >
              <option value="">— select —</option>
              <option v-for="opt in r.f.enum" :key="String(opt)" :value="String(opt)">{{ String(opt) }}</option>
            </select>
            <input
              v-else
              type="text"
              class="ctl"
              :value="getValue(r.f) as string"
              :placeholder="placeholderFor(r.f)"
              :disabled="readonly"
              @input="e => setValue(r.f, (e.target as HTMLInputElement).value)"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { FieldState, IOFieldBinding } from '@/types/plate'
import type { VarEntry } from '@/utils/var-registry'
import type { QueryBadge, QueryHint } from '@/utils/composerDebug'
import { getByPath, pruneByPath, setByPath } from '@/utils/jsonpath'
import type {
  FieldArrayNode, FieldDictNode, FieldLeafNode, FieldObjectNode, FieldTreeNode,
} from '@/utils/declarations'
import FieldActionMenu from './FieldActionMenu.vue'
import FieldStateSelect from './FieldStateSelect.vue'
import { parseJson } from '../../utils/json'

/** 递归内部标记:嵌套渲染不重复「其他字段」区/策略角标引导(顶层专属)。 */
const props = defineProps<{
  /** 平铺模式行集(StrategyForm / 响应契约参考);树模式不传。 */
  bindings?: IOFieldBinding[]
  /** 树模式节点集(Canvas 请求体:buildTree 产物,值×结构合并树 §5)。 */
  nodes?: FieldTreeNode[]
  body: any
  /**
   * 字段动作菜单门控(#4/#5 变量工作台):仅 Canvas 请求体场景传。
   * 开启后每个字段控件挂 ☰ 菜单(引用/提取/注入/断言);
   * StrategyForm 复用本组件处不传 → 模板零变化。
   */
  fieldActions?: boolean
  /** 引用子列表(config/数据集出身,插 ${var.x} 文本)— Canvas 传入 */
  varChoices?: VarEntry[]
  /** 注入子列表(extract 出身 + 时序门控 disabled 标记)— Canvas 传入 */
  injectChoices?: Array<VarEntry & { disabled?: boolean }>
  /**
   * 候选值映射(#2 策略改造):字段名 → 候选 JSONPath 列表。
   * 策略表单场景:assertion.target / extract.expression 从响应
   * assertable_fields 选,不手打;缺省无候选按钮。
   */
  candidates?: Record<string, string[]>
  /**
   * 只读门控(IO 双签卡片 Response 页):契约参考用 — 控件 disabled、
   * 不发 update:body;☰ 菜单保留(提取/断言仍可用)。
   */
  readonly?: boolean
  /**
   * 字段域(IO 双签卡片):'request'(默认四项菜单)|
   * 'response'(契约参考,菜单仅 提取/断言 两项)。
   */
  domain?: 'request' | 'response'
  /** 可断言字段的 plate 域路径列表(Response 页 ✓ 标线) */
  assertable?: string[]
  /** 策略角标(需求1):字段 path → 角标数组(label 由 Canvas 预计算含编号,
   *  idx = step.strategy 数组下标);点击上抛 strategyJump 由 Canvas 定位
   *  下方策略卡。key = path(实例地址,唯一)— name 在数组行间共享会
   *  误挂全行;StrategyForm 复用本组件处不传 → 零角标。 */
  strategyTags?: Record<string, Array<{ label: string; idx: number }>>
  /** 请求体字段动态注入态(Canvas 传入):path → 命中的 assign 策略
   *  (source/target 供提示条悬停)。命中字段值被 assign 运行时覆盖 →
   *  值控件换只读提示条,原值降级为 continue 兜底(见 injected-fallback)。
   *  仅 assign(写入才覆盖;extract 只读取,另见 extracted)。
   *  StrategyForm/响应页复用处不传 → 零影响。 */
  injected?: Record<string, Array<{ source: string; target: string }>>
  /** 请求体字段提取态(Canvas 传入,域感知提取):path → 命中的 extract
   *  策略(varName/expression 供提示悬停)。提取运行时只读取不覆盖 →
   *  值控件保持可编辑,仅显「已提取」提示行;容器头徽标不锁体。
   *  复用处不传 → 零影响。 */
  extracted?: Record<string, Array<{ varName: string; expression: string }>>
  /** 字段状态控制门控(§5.4):行尾状态下拉写 step.field_states —
   *  仅 Canvas 请求体场景传;只读/响应/策略表单复用处不传 → 零控件。 */
  stateControl?: boolean
  /** step.field_states 增量(Canvas 传入):标记显式覆盖行(可重置)。 */
  overlay?: Record<string, FieldState>
  /** 动态取数源 view 徽标(2026-09-07 §7.5,Canvas 传入):path → 命中
   *  分组的 view 与取数时间 — 已查过的字段亮「view:xxx」来源徽标。
   *  徽标钉 view 不钉 group(拆组是渲染层视角)。复用处不传 → 零徽标。 */
  queryBadges?: Record<string, QueryBadge>
  /** 取数旁「将用谁」的小字(环境 · 账户;Canvas 传入);没有调试条件时为 null */
  queryHint?: QueryHint | null
  /** 递归内部标记(容器/行组嵌套渲染)— 外部调用方不传。 */
  nested?: boolean
}>()
const emit = defineEmits<{
  'update:body': [any]
  /** 策略角标点击(需求1):idx = step.strategy 数组下标,Canvas 定位策略卡 */
  'strategyJump': [idx: number]
  /** 快捷策略创建(菜单动作,Canvas 落地为策略骨架) */
  'fieldExtract': [field: IOFieldBinding]
  'fieldAssign': [field: IOFieldBinding, varName: string]
  'fieldAssert': [field: IOFieldBinding]
  /** 插入 ${var.<name>} 文本(原 Ⓥ 行为,Canvas 可用于引导提示) */
  'varInsert': [field: IOFieldBinding, name: string]
  /** 设为变量(D8 提升):值整串替换为 ${var.<name>},原值随事件上抛登记默认值 */
  'varPromote': [field: IOFieldBinding, name: string, value: unknown]
  /**
   * 字段状态控制(§5.4):path = 模板路径(增量 keyed 于目录态);
   * state = form/collapse/carry,null = 清除该条增量(重置回共识默认)。
   * Canvas 落地为 step.field_states 稀疏写入(§3.1)。
   */
  'fieldState': [path: string, state: FieldState | null]
  /**
   * 动态取数源查询(2026-09-07 §7):查钮点击,field 携带 value_source —
   * Canvas 定位绑定分组并打开 ValueSourcePicker(一查多填)。
   */
  'fieldQuery': [field: IOFieldBinding]
  /**
   * 加入断言管理(spec v3 §5):FAM fieldRegistry 上抛,载荷带字段当前
   * 字面量 value(任意字段可注入 — path 即地址,不预设模板化,varName
   * 不再采集)。stepIndex 由 Canvas 补。
   */
  'registryMark': [payload: { field: IOFieldBinding; value: unknown }]
}>()

// ─── 渲染行集:树模式(四节点)或平铺模式(叶子行)─────────────────

/** 判别联合:容器行(仅 n)/ 叶子行(f 必有)— v-else 叶子分支内
 *  item.f 由联合收窄保证非空,模板免逐一非空断言。 */
type RenderItem =
  | { n: FieldObjectNode | FieldArrayNode | FieldDictNode; f?: undefined; lf?: undefined }
  | { n?: undefined; f: IOFieldBinding; lf?: FieldLeafNode }

const renderItems = computed<RenderItem[]>(() => {
  if (props.nodes) {
    return props.nodes.map((n): RenderItem => {
      if (n.kind === 'leaf') return { f: n.binding, lf: n }
      return { n }
    })
  }
  return (props.bindings ?? []).map((f): RenderItem => ({ f }))
})

/** 字段状态控制辅助:解析态 / 模板路径 / 显式覆盖标记。 */
function stateOf(item: RenderItem): FieldState {
  return item.lf?.state ?? item.n?.state ?? 'form'
}
function templatePathOf(item: RenderItem): string {
  return item.lf?.templatePath ?? item.n?.templatePath ?? item.f?.path ?? ''
}
/** 取数来源徽标悬停(§7.5):view + 最近取数时间。 */
function vsBadgeTitle(path: string): string {
  const b = props.queryBadges?.[path]
  if (!b) return ''
  return `view:${b.view}` + (b.fetchedAt ? ` · fetched_at ${b.fetchedAt}` : '')
    // 取数那一刻的条件(第三步第三片 · 画布):之后顶部换过调试条件,如实注明 ——
    // 这一格的值是按原条件取的,不会自动重取
    + (b.source ? ` · 取数时将用 ${b.source}` : '')
    + (b.changed ? '(调试条件之后变过,这一格是按原条件取的)' : '')
}
function hasOverlay(item: RenderItem): boolean {
  const p = templatePathOf(item)
  return !!p && props.overlay?.[p] !== undefined
}

// ─── 折叠区(§5.4 折叠区 = collapse):叶子收区,容器原地折叠 ──────

/** 折叠区叶子:目录叶子解析态 collapse → 不占直接渲染面,收进顶部
 *  「已折叠字段」区。合成标量行(synthetic)随所属数组容器原地折叠,
 *  不收 —— 收了会把折叠数组的行搬空(展开容器反而没行)。 */
function isFoldedLeaf(item: RenderItem): boolean {
  return item.lf?.state === 'collapse' && !item.lf.synthetic
}

/** 折叠区行集:全树收集 collapse 目录叶子(深浅皆收,文档序;仅顶层
 *  渲染区块 — 嵌套实例不重复收集)。 */
const foldedLeaves = computed<Array<{ lf: FieldLeafNode; f: IOFieldBinding }>>(() => {
  if (props.nested || !props.nodes) return []
  const out: Array<{ lf: FieldLeafNode; f: IOFieldBinding }> = []
  const walk = (ns: FieldTreeNode[]): void => {
    for (const n of ns) {
      if (n.kind === 'leaf') {
        if (n.state === 'collapse' && !n.synthetic) out.push({ lf: n, f: n.binding })
      } else if (n.kind === 'object') {
        walk(n.children)
      } else if (n.kind === 'array') {
        for (const row of n.rows) walk(row)
      }
    }
  }
  walk(props.nodes)
  return out
})

/** 折叠区默认收起(挂载即折,不跨步骤记忆 — 同「其他字段」约定) */
const foldedOpen = ref(false)

// ─── 区块折叠面板:开合状态(path 键控,跨 body 重算保持;────────────
//     对象/数组/开放字典三类区块共用;未见过 = 目录解析态默认:
//     collapse 收起,form 展开 —— 嵌套内容过长时目录盖 collapse,
//     需要时点击展开(注入粒度))

type SectionNode = FieldObjectNode | FieldArrayNode | FieldDictNode

const sectionOpen = ref<Record<string, boolean>>({})
function isOpen(n: SectionNode): boolean {
  const v = sectionOpen.value[n.path]
  return v === undefined ? n.state !== 'collapse' : v
}
function toggleSection(n: SectionNode) {
  sectionOpen.value[n.path] = !isOpen(n)
}

/**
 * 容器区块头策略菜单的合成载体:目录条目 → IOFieldBinding(path 用
 * 实例路径,行内嵌套容器如 $.container[1].box_no 与叶子同源寻址;
 * 注入粒度 —— 恢复目录化前整容器叶子的快捷策略入口,
 * 提取/注入/断言作用于整个容器值)。
 */
function nodeBinding(n: SectionNode): IOFieldBinding {
  return {
    name: n.entry.name,
    path: n.path,
    required: n.entry.required,
    default: n.entry.default ?? null,
    example: n.entry.example ?? null,
    description: n.entry.description,
    enum: n.entry.enum ?? null,
    ui_kind: n.entry.ui_kind,
    source_kind: n.entry.source_kind,
    value_source: n.entry.value_source ?? null,
  }
}

/**
 * 整容器注入态(注入粒度):assign target 命中容器实例
 * 路径(Canvas requestInjected 键,path 键控与叶子同源)— 头部徽标 +
 * 体锁定 + 菜单值写入项禁用,叶子行 I1 只读语义的容器面继任。
 */
function nodeInjected(n: SectionNode): boolean {
  return isInjected(nodeBinding(n))
}

/** 整容器提取态:extract expression 命中容器实例路径 — 头部绿色徽标,
 *  不锁体不藏加行(提取只读取,与 P6 注入徽标的锁定面分家) */
function nodeExtracted(n: SectionNode): boolean {
  return isExtracted(nodeBinding(n))
}

/** 容器字符串态(恢复值写入项):整容器值是非空字符串
 *  (引用共享变量/设为变量写入的 ${var.x},或手输的任意串)— 行组/KV
 *  编辑让位给单行输入(清空恢复结构编辑)。空串/缺省(getValue 的 ''
 *  兜底)不算 — 回落结构渲染,空容器照常见行组/加行。 */
function nodeStr(n: SectionNode): string | null {
  const v = getValue(nodeBinding(n))
  return typeof v === 'string' && v !== '' ? v : null
}

/** 容器模板态:字符串值含 ${...} → 头部亮「引用变量」徽标(收起态也
 *  可见);普通字符串只有输入框,不冒充变量引用 */
function nodeTpl(n: SectionNode): boolean {
  const s = nodeStr(n)
  return s !== null && s.includes('${')
}

// ─── 数组行组:加行(模板空壳)/删行(splice,§5.3 行尾删除)────────

/** body 浅拷贝(数组根保形):数组根 spread 保数组性 — 对象 spread
 *  {...body} 会把数组洗成 {0:…} 数字键对象;空 body 按 rel 首段形态
 *  建容器:`[` 开头建 [],否则 {}。 */
function copyBody(rel: string): any {
  if (Array.isArray(props.body)) return [...props.body]
  if (props.body && typeof props.body === 'object') return { ...props.body }
  return rel.startsWith('[') ? [] : {}
}

function addArrayRow(n: FieldArrayNode) {
  if (props.readonly) return
  const rel = n.path.replace(/^\$\.?/, '')
  const next = copyBody(rel)
  const cur = getByPath(next, rel)
  const arr = Array.isArray(cur) ? cur : []
  // 模板实例化空壳(§5.2):对象模板 → {};嵌套数组模板 → [](行内递归);
  // 标量数组(无模板)→ 标量空壳 ''(push {} 会洗掉字符串数组的标量性)
  arr.push(
    n.templates.length
      ? (n.templates[0].type === 'array' ? [] : {})
      : '',
  )
  setByPath(next, rel, arr)
  sectionOpen.value[n.path] = true   // 加行自动展开:新行立即可见
  emit('update:body', next)
}

function removeArrayRow(n: FieldArrayNode, i: number) {
  if (props.readonly) return
  const rel = n.path.replace(/^\$\.?/, '')
  const next = copyBody(rel)
  const arr = getByPath(next, rel)
  if (!Array.isArray(arr)) return
  arr.splice(i, 1) // 行删除 = splice(下标前移;与清空剪枝 pruneByPath 语义分流)
  setByPath(next, rel, arr)
  emit('update:body', next)
}

// ─── 开放字典:KV 编辑器(§5.3;键重命名/删键/添键整字典回写)──────

function writeDict(
  n: FieldDictNode,
  mutator: (o: Record<string, unknown>) => void,
) {
  if (props.readonly) return
  const rel = n.path.replace(/^\$\.?/, '')
  const cur = getByPath(props.body, rel)
  const o: Record<string, unknown> =
    cur && typeof cur === 'object' && !Array.isArray(cur)
      ? { ...(cur as Record<string, unknown>) }
      : {}
  mutator(o)
  if (!rel) {
    emit('update:body', o) // 根字典:next 即对象本体(setByPath 空 rel no-op)
    return
  }
  const next = copyBody(rel)
  setByPath(next, rel, o)
  emit('update:body', next)
}

/** dict KV 行绑定:收窄后的 dict 节点随行携带 —— 嵌套 v-for 的行内
 *  事件闭包里 item.n 的属性收窄不传播(vue-tsc 降回容器联合),
 *  kv.node 静态定型 FieldDictNode 即免收窄。 */
function dictKvs(n: FieldObjectNode | FieldArrayNode | FieldDictNode): Array<{
  node: FieldDictNode; key: string; value: unknown
}> {
  return n.kind === 'dict'
    ? n.entries.map((kv) => ({ node: n, ...kv }))
    : []
}

function setDictValue(n: FieldDictNode, key: string, val: unknown) {
  writeDict(n, (o) => { o[key] = val })
}

function renameDictKey(n: FieldDictNode, oldKey: string, newKey: string) {
  const k = newKey.trim()
  if (!k || k === oldKey) return
  writeDict(n, (o) => {
    if (!(oldKey in o) || k in o) return
    o[k] = o[oldKey]
    delete o[oldKey]
  })
}

function removeDictKey(n: FieldDictNode, key: string) {
  writeDict(n, (o) => { delete o[key] })
}

function addDictKey(n: FieldDictNode) {
  writeDict(n, (o) => {
    let base = 'key'
    let i = 2
    while (base in o) base = `key_${i++}`
    o[base] = ''
  })
  sectionOpen.value[n.path] = true   // 添键自动展开:新键行立即可见
}

// ─── 候选下拉 / 动作菜单 / 变量插入(既有行为,平移)────────────────

/** 候选下拉开合状态(同屏至多一个)— 存字段名而非对象引用:
 *  props.bindings 被 Vue 包 reactive proxy,v-for 元素与原始对象
 *  === 不等(菜单 menuField 踩过同坑,存 name 后列表才能展开) */
const candOpenField = ref<string | null>(null)
function candidatesFor(f: IOFieldBinding): string[] {
  return props.candidates?.[f.name] ?? []
}
function applyCandidate(f: IOFieldBinding, c: string) {
  setValue(f, c)
  candOpenField.value = null
}

/**
 * 字段动作菜单开合状态(同屏至多一个;与候选下拉互斥)。
 * 存字段名而非对象引用 — props.bindings 会被 Vue 包 reactive proxy,
 * v-for 元素与调用方原始对象引用不等(=== 失败,菜单不开)。
 */
const menuField = ref<string | null>(null)
function toggleMenu(f: IOFieldBinding) {
  candOpenField.value = null
  menuField.value = menuField.value === f.name ? null : f.name
}

/**
 * 菜单"引用共享变量"插值(语义修订):先清空再写入 —
 * 值整串替换为 ${var.<name>}。点选变量即明确指向该变量,追加旧值会
 * 拼出 '旧值${var.x}' 混串静默改变语义(要混排模板手编输入框即可);
 * 非字符串现值(number/boolean/整容器对象)同样整串替换。
 */
function onMenuVarInsert(f: IOFieldBinding, name: string) {
  setValue(f, `\${var.${name}}`)
  emit('varInsert', f, name)
  menuField.value = null
}

/**
 * 菜单"设为变量"(D8 提升语义):与"引用共享变量"同为整串替换,
 * 差别在 ① 变量名默认取字段名,同名(共享变量/extract 任一出身)自动
 * 加 _2/_3 后缀;② 原值随 varPromote 上抛,由 Canvas → CaseComposer
 * 登记进 definition.config.vars 作默认值(引用是挑既有变量,提升是
 * 建新变量并留存原值)。容器头同样可用(恢复)。
 */
function onFieldPromote(f: IOFieldBinding) {
  const original = getValue(f)
  const base = f.name.replace(/[^A-Za-z0-9_.]/g, '_').replace(/^_+|_+$/g, '') || 'var'
  const taken = new Set([
    ...(props.varChoices ?? []).map((v) => v.name),
    ...(props.injectChoices ?? []).map((v) => v.name),
  ])
  let name = base
  let n = 2
  while (taken.has(name)) name = `${base}_${n++}`
  setValue(f, `\${var.${name}}`)
  emit('varPromote', f, name, original)
  menuField.value = null
}

/**
 * 菜单「加入断言管理」(spec v3 §5):无守卫直通 — 任意字段可注入
 * (path 即注入地址,与模板化解耦);取值与 onFieldPromote 同源
 * (getValue,body 寻址)作 value 预填。Canvas 组装 path。
 */
function onRegistryMenu(field: IOFieldBinding) {
  // 响应侧字段是**只读契约树**(body=null),getValue 会回落到 example ——
  // 把那个 example 当 value 存进条目,用户之后补上注入地址的那一刻它就成
  // 了真正注入请求体的值(隐蔽陷阱)。响应侧条目本无注入面,故一律空串。
  const value = props.domain === 'response' ? '' : getValue(field)
  emit('registryMark', { field, value })
  menuField.value = null
}

/**
 * 值是否为模板串(${...})— number/boolean/select 控件遇模板降级
 * text 输入:number input 拒显非数字、checkbox/select 无法承载串值。
 * 运行期引擎(resolve_template)对整串模板按变量原类型解析,合法。
 */
function isTpl(v: unknown): boolean {
  return typeof v === 'string' && v.includes('${')
}

/** enum select 写值包裹(spec §7.1):select.value 恒为 string — number 型
 *  enum(type integer/number)写回 body 前 Number 包裹,不然落 "2" 字符串;
 *  空串维持 ''(D8 清空语义:深层剪枝/平铺空串,与既有分支同约定) */
function coerceEnumOut(f: IOFieldBinding, raw: string): unknown {
  if (raw === '') return ''
  return f.type === 'integer' || f.type === 'number' ? Number(raw) : raw
}

/** 动态注入态:该字段命中 assign(target=$.call.request.body.<path>)→ 值控件只读化
 *  (key = path:数组行实例各得其所,name 在行间共享会整列误标) */
function isInjected(f: IOFieldBinding): boolean {
  return (props.injected?.[f.path]?.length ?? 0) > 0
}

/** 提示条悬停:命中策略的 source → target(多条全列) */
function injectedTitle(f: IOFieldBinding): string {
  return (props.injected?.[f.path] ?? [])
    .map((h) => `${h.source} → ${h.target}`)
    .join('\n')
}

/** 提取态(域感知提取):该字段命中 extract(expression=
 *  $.call.request.body<path>,Canvas requestExtracted 键)→ 值控件保持可编辑
 *  (提取只读取),提示行标"运行时读取此值"(与 assign 注入态只读化分面) */
function isExtracted(f: IOFieldBinding): boolean {
  return (props.extracted?.[f.path]?.length ?? 0) > 0
}

/** 提取提示悬停:命中策略的 expression → 变量名(多条全列) */
function extractedTitle(f: IOFieldBinding): string {
  return (props.extracted?.[f.path] ?? [])
    .map((h) => `${h.expression} → ${h.varName}`)
    .join('\n')
}

/** 提取提示行内变量名串(多条 · 连接) */
function extractedVars(f: IOFieldBinding): string {
  return (props.extracted?.[f.path] ?? []).map((h) => h.varName).join('、')
}

/** 兜底原值展示:空 → (空);对象 JSON 化;长值靠 CSS 截断 */
function fallbackText(f: IOFieldBinding): string {
  const v = getValue(f)
  if (v === '' || v === null || v === undefined) return '(空)'
  return typeof v === 'object' ? JSON.stringify(v) : String(v)
}

/** number 控件输入:清空存 ''(对齐「其他字段」分支约定,不落幻影 0) */
function setValueNum(f: IOFieldBinding, e: Event) {
  const v = (e.target as HTMLInputElement).value
  setValue(f, v === '' ? '' : Number(v))
}

/** number 字段模板态输入:纯数字串回归 number;模板/混排保持字符串 */
function setValueTplNum(f: IOFieldBinding, v: string) {
  if (v !== '' && !isTpl(v) && !Number.isNaN(Number(v))) {
    setValue(f, Number(v))
    return
  }
  setValue(f, v)
}

// ─── 「其他字段」区已撤销(2026-09-14 设计否决)──────────────────────

/** 结构值(对象/数组)走 JSON 域,其余按原始值文本编辑(未声明 → 类型未知,text 是诚实兜底) */
function isStructured(v: unknown): boolean {
  return typeof v === 'object' && v !== null
}

// ─── 值读写(path 寻址;深层清空 D8 剪枝)────────────────────────────

function getValue(f: IOFieldBinding): unknown {
  if (!props.body) return f.default ?? f.example ?? ''
  return getByPath(props.body, f.path.replace(/^\$\.?/, '')) ?? f.default ?? f.example ?? ''
}

function setValue(f: IOFieldBinding, val: unknown) {
  if (props.readonly) return
  const rel = f.path.replace(/^\$\.?/, '')
  const next = copyBody(rel)
  if (val === '' && /[.\[]/.test(rel)) {
    // D8:深层清空=删叶子+容器级剪枝(防幻影容器残留);
    // 平铺字段清空维持 ''(现状,见 setValueNum 同约定)
    pruneByPath(next, rel)
  } else {
    setByPath(next, rel, val)
  }
  emit('update:body', next)
}

function placeholderFor(f: IOFieldBinding): string {
  const ex = f.example
  if (ex !== null && ex !== undefined) return String(ex)
  if (f.description) return f.description
  return f.required ? `${f.name} (必填)` : f.name
}

/** JSON field semantics: empty → null, non-JSON → raw string (user is typing). */
function parseJsonOrRaw(s: string): unknown {
  return s.trim() ? parseJson(s, s) : null
}

function formatJson(v: unknown): string {
  if (v === null || v === undefined || v === '') return ''
  if (typeof v === 'string') return v
  return JSON.stringify(v, null, 2)
}
</script>

<style scoped>
.field-form {
  display: flex; flex-direction: column; gap: 0.875rem;
}
.field { display: flex; flex-direction: column; gap: 0.25rem; padding-left: 0.375rem; }
.field.required .label-text { color: var(--proof-text); }

/* ── 容器节点(§5.3):对象折叠面板 / 数组行组 / 开放字典 KV ── */
.obj-node, .arr-node, .dict-node {
  display: flex; flex-direction: column; gap: 0.375rem;
  border-left: 3px solid rgb(var(--proof-rgb-primary) / 0.4); border-radius: 0.25rem;
  background: var(--surface-raised); padding: 0.5rem 0.625rem;
}
.node-head {
  display: flex; align-items: center; gap: 0.375rem;
  font-size: 0.75rem; font-weight: 500;
}
.obj-toggle {
  width: 1.25rem; height: 1.25rem; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  border: none; border-radius: 0.25rem; background: transparent;
  color: var(--color-text-secondary); cursor: pointer; transition: all 0.15s;
}
.obj-toggle:hover { background: var(--color-border-tertiary); color: var(--proof-text); }
.obj-toggle svg { transition: transform 0.15s; }
.obj-toggle svg.open { transform: rotate(0deg); }
.obj-toggle svg:not(.open) { transform: rotate(-90deg); }
/* 容器级策略菜单锚点(P3):浮层 .fa-menu 需要 positioned 祖先;
   ☰ 已改外置静态按钮),锚内容自适应不再固定 22×20 */
.node-fa {
  position: relative; flex-shrink: 0;
  margin-left: 0.125rem;
}
.obj-body {
  display: flex; flex-direction: column; gap: 0.75rem;
  padding: 0.5rem 0 0.125rem 0.625rem; border-left: 1px dashed var(--color-border-secondary); margin-left: 0.25rem;
}
/* 数组/字典区块体:与 obj-body 同款缩进导轨(区块级折叠 P2) */
.arr-body {
  display: flex; flex-direction: column; gap: 0.625rem;
  padding: 0.5rem 0 0.125rem 0.625rem; border-left: 1px dashed var(--color-border-secondary); margin-left: 0.25rem;
}
.arr-count {
  font-family: var(--font-mono); font-size: 0.625rem;
  color: var(--color-text-tertiary); background: var(--soft-neutral-bg); padding: 0.0625rem 0.3125rem; border-radius: 0.1875rem;
}
.arr-add {
  flex-shrink: 0; margin-left: auto;
  border: 1px dashed rgb(var(--proof-rgb-primary) / 0.4); border-radius: 0.25rem;
  background: transparent; color: var(--proof-primary);
  font-size: 0.65625rem; font-family: var(--font-mono); font-weight: 600;
  padding: 0.0625rem 0.5rem; line-height: 1.5; cursor: pointer; transition: all 0.15s;
}
.arr-add:hover { background: var(--proof-selected); border-color: var(--proof-primary); }
.arr-row { display: flex; gap: 0.375rem; align-items: flex-start; }
.arr-idx {
  flex-shrink: 0; width: 1.25rem; margin-top: 0.25rem; text-align: center;
  font-family: var(--font-mono); font-size: 0.65625rem; font-weight: 700;
  color: var(--proof-primary); background: var(--proof-selected); border-radius: 0.1875rem; padding: 0.0625rem 0;
}
.arr-row-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.625rem; }
.arr-del {
  flex-shrink: 0; width: 1.625rem; height: 2rem;
  background: var(--proof-subtle); border: 1.5px solid var(--proof-border); border-radius: 0.5rem;
  color: var(--color-text-tertiary); cursor: pointer; font-size: 0.875rem; line-height: 1;
  transition: all 0.15s;
}
.arr-del:hover:not(:disabled) {
  border-color: rgb(var(--proof-rgb-failed) / 0.4); background: var(--proof-failed-bg); color: var(--proof-failed);
}
.arr-del:disabled { cursor: not-allowed; opacity: 0.5; }
.arr-empty, .dict-empty {
  margin: 0; font-size: 0.6875rem; color: var(--color-text-tertiary); font-style: normal;
}
.kv-row { display: flex; gap: 0.375rem; align-items: flex-start; }
.kv-key {
  flex-shrink: 0; width: 8.125rem; box-sizing: border-box;
  background: var(--proof-subtle); border: 1.5px dashed var(--proof-border); border-radius: 0.5rem;
  padding: 0.4375rem 0.625rem; font-size: 0.75rem;
  font-family: var(--font-mono); color: var(--color-text-strong);
}
.kv-key:focus { outline: none; border-color: var(--proof-primary); background: var(--c-surface); }
.kv-value { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.25rem; }

/* 控件 + Ⓥ 按钮同排(text)/叠排(textarea/json)。
   relative:☰ 菜单浮层的锚点(enum/bool/textarea/json 分支没有
   .ctl-cand-wrap,☰ 外置后统一在本层挂靠) */
.ctl-with-var { display: flex; gap: 0.375rem; align-items: stretch; position: relative; }
.ctl-with-var .ctl { flex: 1; min-width: 0; }
.ctl-with-var.col { flex-direction: column; align-items: flex-end; }
.var-btn {
  flex-shrink: 0;
  width: 1.875rem;
  background: var(--proof-subtle); border: 1.5px solid var(--proof-border); border-radius: 0.5rem;
  color: var(--proof-passed); cursor: pointer; font-size: 0.8125rem;
  transition: all 0.15s;
}
.ctl-with-var.col .var-btn { width: 1.875rem; height: 1.5rem; font-size: 0.6875rem; }
.var-btn:hover { border-color: rgb(var(--proof-rgb-passed) / 0.4); background: var(--proof-passed-bg); }
.var-btn.dark { background: #313244; border-color: #45475a; color: #a6e3a1; }
.var-btn.dark:hover { border-color: rgb(var(--proof-rgb-passed) / 0.4); }

/* 候选下拉(#2):输入框内嵌 ▾ + 绝对定位候选列表 */
.ctl-cand-wrap { position: relative; flex: 1; min-width: 0; display: flex; }
.ctl-cand-wrap .ctl { flex: 1; }
.cand-btn {
  position: absolute; right: 0.25rem; top: 50%; transform: translateY(-50%);
  width: 1.25rem; height: 1.25rem;
  border: none; border-radius: 0.25rem; background: transparent;
  color: var(--color-text-tertiary); cursor: pointer; font-size: 0.625rem; line-height: 1;
  display: flex; align-items: center; justify-content: center;
}
.cand-btn:hover { background: var(--color-border-tertiary); color: var(--color-text-strong); }
.cand-list {
  position: absolute; top: calc(100% + 0.125rem); left: 0; right: 0;
  z-index: 30;
  max-height: 12.5rem; overflow-y: auto;
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary); border-radius: 0.375rem;
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.12);
  padding: 0.1875rem;
}
.cand-item {
  display: block; width: 100%; text-align: left;
  padding: 0.3125rem 0.5rem; border: none; border-radius: 0.25rem;
  background: transparent; cursor: pointer;
}
.cand-item:hover { background: var(--soft-neutral-bg); }
.cand-item code {
  font-family: var(--font-mono); font-size: 0.6875rem; color: var(--proof-text);
}

.field-label {
  display: flex; align-items: center; gap: 0.375rem;
  font-size: 0.75rem; font-weight: 500;
}
.label-text { color: var(--proof-text); font-weight: 600; }
.req-mark { color: var(--proof-failed); font-weight: 700; }
.field-path {
  font-family: var(--font-mono); font-size: 0.625rem;
  color: var(--color-text-tertiary); background: var(--soft-neutral-bg); padding: 0.0625rem 0.25rem; border-radius: 0.1875rem;
}
/* 深层字段 path 角标(D5):path ≠ $.+name 的字段以角标替代灰 chip —
   mono 小字 slate 族(对齐 .fa-note/策略角标惯例) */
.path-badge {
  font-family: var(--font-mono); font-size: 0.59375rem;
  padding: 0.0625rem 0.3125rem; border-radius: 0.1875rem;
  background: var(--soft-neutral-bg); color: var(--color-text-strong); border: 1px solid var(--color-border-tertiary);
  cursor: default;
  max-width: 21.25rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ui-tag {
  font-size: 0.5625rem; font-weight: 700; text-transform: uppercase;
  padding: 0.0625rem 0.25rem; border-radius: 0.1875rem;
  background: var(--proof-selected); color: var(--proof-primary);
}
.ui-tag.k-number { background: var(--proof-warning-bg); color: var(--proof-warning); }
.ui-tag.k-boolean { background: var(--proof-passed-bg); color: var(--proof-passed); }
.ui-tag.k-select { background: var(--proof-blocked-bg); color: var(--proof-blocked); }
.ui-tag.k-textarea { background: var(--proof-failed-bg); color: var(--proof-failed); }
.ui-tag.k-json { background: #1e1e2e; color: #a6e3a1; }
.ui-tag.k-file, .ui-tag.k-binary { background: var(--soft-neutral-bg); color: var(--color-text-strong); }
.ui-tag.k-unknown { background: var(--proof-failed-bg); color: var(--proof-failed); }
/* assertable ✓ 标(Response 页契约参考线) */
.assertable-mark {
  font-size: 0.6875rem; font-weight: 700; color: var(--proof-passed);
}
/* PRD §5.6 4 色 source_kind 视觉区分 (literal / static / dynamic / auto) */
.src-tag {
  font-size: 0.5625rem; font-weight: 600;
  padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  background: var(--soft-neutral-bg); color: var(--color-text-strong);        /* literal 灰 */
}
.src-tag.s-lookup { background: var(--proof-blocked-bg); color: var(--proof-blocked); }   /* static 紫 */
.src-tag.s-generated { background: var(--proof-blocked-bg); color: var(--proof-blocked); } /* dynamic 紫 */
/* 策略角标(需求1):字段已挂策略 → 行尾定位入口,点击跳转下方策略卡 */
.strategy-tag {
  font-family: var(--font-mono); font-size: 0.5625rem; font-weight: 700;
  padding: 0.0625rem 0.375rem; border-radius: 0.1875rem; border: none; cursor: pointer;
  background: var(--proof-selected); color: var(--accent);
}
.strategy-tag:hover { background: rgb(var(--proof-rgb-primary) / 0.22); color: var(--proof-hover); }
/* 动态取数源查钮(§7):青绿族 — 与策略角标(靛)区分,指向查询动作 */
.vs-query-btn {
  font-size: 0.625rem; font-weight: 700;
  padding: 0.0625rem 0.4375rem; border-radius: 0.1875rem; border: 1px solid rgb(var(--proof-rgb-info) / 0.4);
  cursor: pointer; background: var(--proof-info-bg); color: var(--proof-info);
}
.vs-query-btn:hover { background: var(--proof-info-bg); border-color: rgb(var(--proof-rgb-info) / 0.4); }
/* 取数来源徽标(§7.5):只读展示,钉 view 不钉 group */
.vs-badge {
  font-family: var(--font-mono); font-size: 0.5625rem; font-weight: 600;
  padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  background: var(--proof-passed-bg); color: var(--proof-passed);
}
/* 取数旁「将用谁」:与查钮同一段,小字;取不到账户时点黄 */
.vs-hint {
  font-size: 0.625rem; padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  background: var(--proof-passed-bg); color: var(--proof-passed);
}
.vs-hint.hint-gap { background: var(--proof-warning-bg); color: var(--proof-warning); font-weight: 600; }
.vs-badge.changed { background: var(--proof-warning-bg); color: var(--proof-warning); }
/* 字段行 4 色左边框 */
.field.sk-independent { border-left: 3px solid var(--color-border-secondary); }    /* literal 灰 */
.field.sk-lookup { border-left: 3px solid var(--proof-blocked); }            /* static 紫 */
.field.sk-generated { border-left: 3px solid var(--proof-warning); }         /* dynamic 橙 (auto-extract 提示色) */

/* 动态注入态提示条:琥珀族与 sk-generated 橙同源 — 值由 assign 运行时覆盖。
   wrap 相对定位给 ☰ 菜单浮层做锚(同 ctl-cand-wrap)。 */
.ctl-injected-wrap { position: relative; display: flex; gap: 0.375rem; width: 100%; }
.ctl-injected {
  flex: 1; min-width: 0;
  display: flex; align-items: center; gap: 0.375rem;
  background: var(--proof-warning-bg); border: 1.5px dashed var(--proof-warning); border-radius: 0.5rem;
  padding: 0.4375rem 0.625rem;
  font-size: 0.75rem; color: var(--proof-warning);
  cursor: default; user-select: none;
}
.ctl-injected svg { flex-shrink: 0; }
/* 容器头注入徽标(P6):同琥珀族紧凑形态 — 整区块运行时被 assign 覆盖 */
.node-injected {
  display: inline-flex; align-items: center; gap: 0.25rem;
  padding: 0.0625rem 0.5rem; border-radius: 62.4375rem;
  background: var(--proof-warning-bg); border: 1.5px dashed var(--proof-warning);
  font-size: 0.6875rem; color: var(--proof-warning);
  cursor: default; user-select: none; flex-shrink: 0;
}
.node-injected svg { flex-shrink: 0; }
/* 注入容器体锁定(P6):原值仍在(策略失败 continue 兜底)但只读 —
   惨淡化 + 拦截交互(I1 防编辑误导的容器面) */
.body-locked { pointer-events: none; opacity: 0.55; }
/* 提取态(域感知提取):绿色族(与变量注册表 extract 出身徽章同源)—
   只读取不覆盖,值控件不锁,仅提示运行时读取 */
.node-extracted {
  display: inline-flex; align-items: center; gap: 0.25rem;
  padding: 0.0625rem 0.5rem; border-radius: 62.4375rem;
  background: var(--proof-passed-bg); border: 1.5px dashed var(--proof-passed);
  font-size: 0.6875rem; color: var(--proof-passed);
  cursor: default; user-select: none; flex-shrink: 0;
}
.node-extracted svg { flex-shrink: 0; }
/* 容器模板态(恢复值写入项):整容器值 = ${var.x} 串 —
   头部靛蓝徽标(收起态也可见)+ 单行模板输入替行组/KV 编辑 */
.node-tpl-badge {
  display: inline-flex; align-items: center;
  padding: 0.0625rem 0.5rem; border-radius: 62.4375rem;
  background: var(--proof-selected); border: 1.5px dashed var(--proof-primary);
  font-size: 0.6875rem; color: var(--accent);
  cursor: default; user-select: none; flex-shrink: 0;
}
.node-tpl-ctl { display: flex; flex-direction: column; gap: 0.1875rem; }
.node-tpl-hint {
  margin: 0;
  font-size: 0.6875rem; color: var(--accent);
}
.extracted-hint {
  display: flex; align-items: center; gap: 0.25rem;
  margin: 0.0625rem 0 0;
  font-size: 0.6875rem; color: var(--proof-passed);
}
.extracted-hint code {
  font-family: var(--font-mono); font-size: 0.65625rem;
  background: var(--proof-passed-bg); border-radius: 0.1875rem; padding: 0 0.3125rem;
  max-width: 60%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
/* 兜底原值行:continue 语义透出,长值 code 内截断 */
.injected-fallback {
  display: flex; align-items: center; gap: 0.25rem;
  margin: 0.0625rem 0 0;
  font-size: 0.6875rem; color: var(--sl-warn);
}
.injected-fallback code {
  font-family: var(--font-mono); font-size: 0.65625rem;
  background: var(--proof-warning-bg); border-radius: 0.1875rem; padding: 0 0.3125rem;
  max-width: 60%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.ctl {
  width: 100%;
  /* border-box: content-box 下 100% + padding + 边框会超出策略卡/字段行容器 */
  box-sizing: border-box;
  background: var(--proof-subtle); border: 1.5px solid var(--proof-border); border-radius: 0.5rem;
  padding: 0.4375rem 0.625rem;
  font-size: 0.8125rem; color: var(--proof-text); font-family: inherit;
  transition: all 0.15s;
  outline: none;
}
.ctl:hover { border-color: rgb(var(--proof-rgb-primary) / 0.4); }
.ctl:focus { background: var(--c-surface); border-color: var(--proof-primary); box-shadow: 0 0 0 2px rgb(var(--proof-rgb-primary) / 0.15); }
.ctl::placeholder { color: var(--color-border-secondary); }

/* 模板态降级输入(typed 字段值为 ${...}):等宽字体 + 靛蓝底提示语域切换 */
.ctl.tpl {
  font-family: var(--font-mono); font-size: 0.75rem;
  border-color: rgb(var(--proof-rgb-primary) / 0.4); background: var(--proof-selected);
}

.ctl-area { resize: vertical; min-height: 3.75rem; }
.ctl-code {
  font-family: var(--font-mono); font-size: 0.75rem; line-height: 1.5;
  background: #1e1e2e; color: #a6e3a1; border-color: #313244;
}
.ctl-code:focus { background: #1e1e2e; color: #a6e3a1; border-color: var(--proof-dark-primary); }

.ctl-bool {
  display: flex; align-items: center; gap: 0.5rem;
  font-size: 0.8125rem; cursor: pointer;
}
.ctl-bool input { width: 1rem; height: 1rem; accent-color: var(--proof-primary); }

.ctl-file {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.4375rem 0.625rem; background: var(--proof-subtle); border: 1.5px dashed var(--color-border-secondary); border-radius: 0.5rem;
  color: var(--proof-muted); font-size: 0.75rem;
}
.file-tag { font-weight: 700; color: var(--color-text-strong); }
.file-hint { font-size: 0.6875rem; }

.field-desc {
  display: flex; align-items: flex-start; gap: 0.3125rem;
  margin: 0.0625rem 0 0;
  font-size: 0.71875rem; color: var(--color-text-secondary); line-height: 1.5;
}
.field-desc svg { flex-shrink: 0; margin-top: 0.125rem; color: var(--color-text-tertiary); }

/* ── 已折叠字段区(§5.4 折叠区):中性 slate —— 渐进披露而非警示
   (与「其他字段」琥珀警示区分;值仍在 body,仅布局收纳) ── */
.folded {
  padding: 0.5rem 0.625rem 0.5rem 0.75rem;
  background: var(--surface-raised);
  border: 1px solid var(--color-border-tertiary);
  border-left: 3px solid var(--color-text-tertiary);
  border-radius: 0.5rem;
}
.folded-toggle {
  display: flex; align-items: center; gap: 0.375rem;
  width: 100%; padding: 0; border: none; background: transparent;
  font-size: 0.75rem; text-align: left; cursor: pointer;
}
.folded-arrow {
  display: inline-block; font-size: 0.625rem; color: var(--color-text-secondary);
  transition: transform 0.15s;
}
.folded-arrow.open { transform: rotate(90deg); }
.folded-title { font-weight: 600; color: var(--color-text-strong); }
.folded-hint { margin-left: auto; font-size: 0.6875rem; color: var(--color-text-tertiary); }
.folded-body { margin-top: 0.625rem; display: flex; flex-direction: column; gap: 0.625rem; }
.folded-row { display: flex; flex-direction: column; gap: 0.25rem; padding-left: 0.375rem; }
.folded-label { display: flex; align-items: center; gap: 0.375rem; font-size: 0.75rem; }
.folded-control .ctl { width: 100%; }
</style>
