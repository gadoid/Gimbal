<!--
  FieldActionMenu.vue — 字段动作菜单 (#4/#5 变量工作台迁移)

  FieldForm 每个字段控件尾部的 ☰ 按钮 + 浮层菜单(fieldActions 门控开启时
  由 FieldForm 渲染本组件;开合状态 menuField 由 FieldForm 持有,同屏至多
  一个 — 经 open prop 下传 / toggle 事件上抛):
    ├─ 引用共享变量 (Reference)     → 子列表 config 出身 → 插 ${var.x} 文本
    ├─ 设为变量 (Promote)          → emit fieldPromote(直填值提升为 ${var.x},命名/替换在 FieldForm 完成)
    ├─ 提取该字段 (Extract)         → emit fieldExtract(快捷 extract 策略)
    ├─ 向该字段动态注入 (DynamicAssign) → 子列表 extract 出身 → emit fieldAssign
    ├─ 加入断言管理 (Registry)      → emit fieldRegistry(标记进断言管理注册表,spec v3 §5;
    │                                  任意字段可标记 — path 即注入地址,value 取字段当前字面量)
    └─ 断言该字段 (Assertion)       → emit fieldAssert(快捷断言策略)

  措辞对齐 plate _KIND_LABELS;数据全部由调用方传入,零 IO。
  子列表用就地展开(非 el-dropdown 嵌套子菜单 — 测试与 a11y 都更稳)。
  injected=true(字段已挂 assign)时 引用/设为变量/注入 三项禁用 —
  值写入必被运行时覆盖,防矛盾态;提取/断言不受影响。
  容器区块头同样五项齐全(恢复值写入项):整容器值替换为
  ${var.x} 串后由 FieldForm 容器模板态渲染承载(单行模板输入替行组/
  KV 编辑,清空恢复结构编辑)— 与目录化前整容器叶子的能力对齐。
-->
<template>
  <button
    type="button"
    class="cand-btn fa-menu-btn"
    title="变量与策略动作"
    @click.stop="emit('toggle')"
  >☰</button>
  <div v-if="open" class="fa-menu" @click.stop>
    <!-- 主菜单(未展开子列表时) -->
    <template v-if="!subOpen">
      <button
        v-if="domain !== 'response'"
        type="button"
        class="fa-item"
        :class="{ disabled: injected }"
        :disabled="injected"
        :title="injected ? INJECTED_NOTE : undefined"
        @click="subOpen = 'ref'"
      >
        <span class="fa-label">引用共享变量</span><span class="fa-note">Reference</span>
      </button>
      <button
        v-if="domain !== 'response' && !/\$\{var\./.test(value ?? '')"
        type="button"
        class="fa-item fa-promote"
        :class="{ disabled: injected }"
        :disabled="injected"
        :title="injected ? INJECTED_NOTE : undefined"
        @click="emitPromote"
      >
        <span class="fa-label">设为变量</span><span class="fa-note">Promote</span>
      </button>
      <button type="button" class="fa-item" @click="emitExtract">
        <span class="fa-label">提取该字段</span><span class="fa-note">Extract</span>
      </button>
      <button
        v-if="domain !== 'response'"
        type="button"
        class="fa-item"
        :class="{ disabled: injected }"
        :disabled="injected"
        :title="injected ? INJECTED_NOTE : undefined"
        @click="subOpen = 'inject'"
      >
        <span class="fa-label">向该字段动态注入</span><span class="fa-note">DynamicAssign</span>
      </button>
      <!-- 加入断言管理**不按域门控**:响应字段的路径是断言目标(落
           asserts[0].target),请求字段的路径是注入地址(落 entry.path)——
           两侧都成立,只是落点不同(域分流在 Canvas 的 handler)。
           其余四项都写请求体的值,响应侧无从写起 ⇒ 仍按域门控。 -->
      <button
        type="button"
        class="fa-item"
        :class="{ disabled: injected }"
        :disabled="injected"
        :title="injected ? INJECTED_NOTE : undefined"
        @click="emitRegistry"
      >
        <span class="fa-label">加入断言管理</span><span class="fa-note">Registry</span>
      </button>
      <button type="button" class="fa-item" @click="emitAssert">
        <span class="fa-label">断言该字段</span><span class="fa-note">Assertion</span>
      </button>
    </template>

    <!-- 引用子列表:config 出身 → 插 ${var.x} -->
    <template v-else-if="subOpen === 'ref'">
      <p class="fa-sub-title">引用共享变量 → 插入 ${var.x}</p>
      <p v-if="!varChoices.length" class="fa-empty">没有可用变量</p>
      <button
        v-for="e in varChoices"
        :key="e.name"
        type="button"
        class="fa-item fa-var-item"
        @click="emit('varInsert', e.name)"
      >
        <span class="fa-name">{{ e.name }}</span>
        <span class="fa-badge" :class="e.origin">{{ e.origin }}</span>
        <span class="fa-src">共享变量</span>
      </button>
      <p v-if="varChoices.length" class="fa-ds-hint">数据集列运行期注入,不在列表</p>
      <button type="button" class="fa-back" @click="subOpen = null">‹ 返回</button>
    </template>

    <!-- 注入子列表:extract 出身(时序门控 disabled)→ 建 assign 策略 -->
    <template v-else>
      <p class="fa-sub-title">向该字段动态注入 → 建赋值策略</p>
      <p v-if="!injectChoices.length" class="fa-empty">没有可用变量</p>
      <button
        v-for="e in injectChoices"
        :key="e.name"
        type="button"
        class="fa-item fa-var-item"
        :class="{ disabled: e.disabled }"
        :disabled="e.disabled"
        :title="e.disabled ? `步骤 ${(e.stepIdx ?? 0) + 1} 才产出` : undefined"
        @click="pickInject(e)"
      >
        <span class="fa-name">{{ e.name }}</span>
        <span class="fa-badge" :class="e.origin">{{ e.origin }}</span>
        <span class="fa-src">
          <template v-if="e.disabled">步骤 {{ (e.stepIdx ?? 0) + 1 }} 才产出</template>
          <template v-else>步骤 {{ (e.stepIdx ?? 0) + 1 }}</template>
        </span>
      </button>
      <button type="button" class="fa-back" @click="subOpen = null">‹ 返回</button>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import type { IOFieldBinding } from '@/types/plate'
import type { VarEntry } from '@/utils/var-registry'

const props = defineProps<{
  /** 当前字段(提取/断言/注入事件的载体) */
  field: IOFieldBinding
  /** 当前字段值(设为变量的已有模板检测;菜单本身不改值) */
  value?: string
  /** 引用子列表:config 出身 */
  varChoices: VarEntry[]
  /** 注入子列表:extract 出身 + 时序门控 disabled */
  injectChoices: Array<VarEntry & { disabled?: boolean }>
  /**
   * 字段域(IO 双签卡片):'request'(默认,四项菜单)|
   * 'response'(契约参考,仅 提取/断言 两项 — 无值可插、无 request_body 可写)
   */
  domain?: 'request' | 'response'
  /**
   * 动态注入态(FieldForm 注入行传入):值被 assign 运行时覆盖 →
   * 引用/设为变量/注入三项禁用(写入必被覆盖,防矛盾态);
   * 提取/断言是响应域动作,保持可用。
   */
  injected?: boolean
  /** 浮层开合由 FieldForm 持有(同屏至多一个),经 open 下传 */
  open?: boolean
}>()

const emit = defineEmits<{
  /** ☰ 点击(开合切换;FieldForm 管理 menuField 单开状态) */
  'toggle': []
  'close': []
  /** 插入 ${var.<name>}(FieldForm 在本组件外完成值写入) */
  'varInsert': [name: string]
  'fieldExtract': [field: IOFieldBinding]
  'fieldAssign': [field: IOFieldBinding, varName: string]
  'fieldAssert': [field: IOFieldBinding]
  /** 设为变量(D8 提升):直填值 → ${var.<name>};命名/替换在 FieldForm 完成 */
  'fieldPromote': [field: IOFieldBinding]
  /** 加入断言管理(spec v3 §5):任意字段可标记 — FieldForm 取当前字面量为 value 后上抛 registryMark */
  'fieldRegistry': [field: IOFieldBinding]
}>()

/** 子列表开合:null=主菜单 / 'ref'=引用 / 'inject'=注入 */
const subOpen = ref<null | 'ref' | 'inject'>(null)

/** 注入态禁用项的悬停说明(injected=true 时三项值写入动作共用) */
const INJECTED_NOTE = '该字段已挂动态注入策略,值由运行时覆盖 — 如需手填,先删除对应 assign 策略'
// 浮层关闭时重置子列表态:重开回主菜单,不残留上次的子列表
watch(() => props.open, (v) => { if (!v) subOpen.value = null })

/** 注入子列表选中即返回(需求2):上抛 fieldAssign 后整卡收起,免 ‹ 返回 */
function pickInject(e: VarEntry & { disabled?: boolean }) {
  if (e.disabled) return
  emit('fieldAssign', props.field, e.name)
  subOpen.value = null
  emit('close')
}

function emitExtract() { emit('fieldExtract', props.field); emit('close') }
function emitAssert() { emit('fieldAssert', props.field); emit('close') }
function emitPromote() { emit('fieldPromote', props.field); emit('close') }
/** 加入断言管理(spec v3 §5):取值(getValue,body 寻址)与载荷组装在 FieldForm(值上下文在那里) */
function emitRegistry() { emit('fieldRegistry', props.field); emit('close') }
</script>

<style scoped>
/* ☰ 触发按钮基础态(与 FieldForm 候选 ▾ 同源的旧内联样式,保留兜底) */
.cand-btn {
  position: absolute; right: 0.25rem; top: 50%; transform: translateY(-50%);
  width: 1.25rem; height: 1.25rem;
  border: none; border-radius: 0.25rem; background: transparent;
  color: var(--color-text-tertiary); cursor: pointer; font-size: 0.625rem; line-height: 1;
  display: flex; align-items: center; justify-content: center;
}
.cand-btn:hover { background: var(--color-border-tertiary); color: var(--color-text-strong); }
/* ☰ 外置侧钮:此前 absolute 叠在填写框内
   (right:0.25rem,与候选 ▾ 同位)— 改静态 flex 项放置到填写框旁边,
   增大加粗;样式对齐 FieldForm .var-btn 侧钮先例(30px/1.5px 边)。
   行排分支随输入框拉伸高度(align-items:stretch);col 分支
   (textarea/json)落框下方右缘;容器头 .node-fa 内容自适应。 */
.fa-menu-btn {
  position: static; transform: none;
  flex-shrink: 0;
  width: 1.875rem; height: auto; min-height: 1.625rem;
  border: 1.5px solid var(--color-border-tertiary); border-radius: 0.5rem; background: var(--proof-subtle);
  color: var(--proof-primary); cursor: pointer;
  font-size: 0.8125rem; font-weight: 700; line-height: 1;
  display: flex; align-items: center; justify-content: center;
  transition: all 0.15s;
}
.fa-menu-btn:hover { background: var(--proof-selected); border-color: rgb(var(--proof-rgb-primary) / 0.4); color: var(--accent-hover); }

/* 就地浮层(与 FieldForm cand-list 同模式:绝对定位 + 阴影) */
.fa-menu {
  position: absolute; top: calc(100% + 0.125rem); right: 0;
  z-index: 40; min-width: 14.375rem;
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary); border-radius: 0.5rem;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.14);
  padding: 0.25rem;
  display: flex; flex-direction: column; gap: 0.0625rem;
}
.fa-item {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.375rem 0.625rem; border: none; border-radius: 0.375rem;
  background: transparent; cursor: pointer; font-size: 0.75rem;
  text-align: left; color: var(--proof-text);
}
.fa-item:hover { background: var(--soft-neutral-bg); }
.fa-item.disabled { opacity: 0.45; cursor: not-allowed; }
.fa-item.disabled:hover { background: transparent; }
.fa-label { font-weight: 600; flex: 1; }
.fa-note {
  font-family: var(--font-mono); font-size: 0.5625rem; color: var(--color-text-tertiary);
}
.fa-sub-title {
  margin: 0.125rem 0.25rem 0.25rem; font-size: 0.6875rem; color: var(--color-text-secondary);
  font-family: var(--font-mono);
}
.fa-empty { font-size: 0.75rem; color: var(--color-text-tertiary); padding: 0.375rem 0.625rem; margin: 0; }
.fa-var-item { display: grid; grid-template-columns: 1.2fr 3.5rem 4.5rem; gap: 0.375rem; }
.fa-name {
  font-family: var(--font-mono); font-weight: 600; font-size: 0.75rem;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.fa-badge {
  padding: 0.0625rem 0.3125rem; border-radius: 0.25rem; text-align: center;
  font-family: var(--font-mono); font-size: 0.5625rem; font-weight: 700;
}
.fa-badge.extract { background: var(--proof-passed-bg); color: var(--proof-passed); }
.fa-badge.config { background: var(--proof-selected); color: var(--accent); }
.fa-src { font-size: 0.625rem; color: var(--color-text-tertiary); }
.fa-ds-hint {
  margin: 0.125rem 0.25rem; font-size: 0.625rem; color: var(--sl-warn);
}
.fa-back {
  border: none; background: transparent; cursor: pointer;
  padding: 0.3125rem 0.5rem; font-size: 0.6875rem; color: var(--color-text-secondary); text-align: left;
  border-top: 1px dashed var(--color-border-tertiary); border-radius: 0 0 0.375rem 0.375rem;
}
.fa-back:hover { color: var(--accent-hover); }
</style>
