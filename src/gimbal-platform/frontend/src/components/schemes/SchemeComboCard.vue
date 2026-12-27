<script setup lang="ts">
/** 方案工作台 · 账户组合卡(第三步第四片 P10,页面稿 P10「参与者与组合」的
 *  旧模式 —— 原方案的组合引用;台账 §3.155):查看绑定的组合、换绑、解除,
 *  未绑定时写明身份实际来自哪里、项目有默认组合时给「推荐 · 应用」。
 *
 *  纯展示组件:组合清单由宿主取(与待修复横幅共用一份),变更只改方案草稿
 *  的 accountComboId —— 随方案「保存」整包 PUT 落库(后端写面校验:存在 ∧
 *  可读 ∨ 同项目)。所以这里没有单独的「保存」。
 *  - 选择组合不会自动生效:点「应用」才写进草稿(页面稿:选择推荐组合必须
 *    点击应用);
 *  - 组合永远垫底:方案自带的显式绑定与组合条目落在同一个服务键上时方案的
 *    那条胜出 —— 逐条点出来(utils/scheme-workbench.comboShadowedServices);
 *  - 待修复(blocked)的方案不走这里:普通保存改绑会被后端拒,横幅另出。 */
import { computed, ref } from 'vue'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import type { ServiceBinding } from '@/api/scenario-composer'
import { comboShadowedServices, recommendedCombo } from '@/utils/scheme-workbench'

const props = withDefaults(defineProps<{
  /** 方案草稿里的 accountComboId(null = 未绑定) */
  modelValue: number | null
  /** 方案自带的显式绑定(遮蔽提示的输入) */
  schemeBindings: Record<string, ServiceBinding>
  /** 当前项目的组合清单(宿主取;待修复横幅共用) */
  combos: ServiceAliasComboRow[]
  loading?: boolean
  /** 清单读失败(非空):不显示成「项目没有组合」 */
  loadError?: string
  /** 未绑定时身份实际来自哪里(宿主按方案与生效预览算的;空串 = 还不知道) */
  identitySource?: string
  canManage?: boolean
  /** 只读:不出换绑 / 解除 / 应用(查看照常) */
  disabled?: boolean
}>(), {
  loading: false, loadError: '', identitySource: '', canManage: true, disabled: false,
})

const emit = defineEmits<{
  'update:modelValue': [v: number | null]
  /** 去项目配置的账户组合模块编辑共享组合(P04) */
  manage: []
  /** 组合清单读失败后的重试 */
  retry: []
}>()

/** 下拉里挑的那个(字符串;'' = 没挑)。挑了不生效,点「应用」才写进草稿 */
const picked = ref('')

const current = computed<ServiceAliasComboRow | null>(
  () => props.combos.find((c) => c.id === props.modelValue) ?? null)
/** 绑着一个不在清单里的组合:已不存在,或当前无权查看 —— 读面分不出来,话里不说死。
 *  (读取中 / 读失败两种状态在模板里排在它前面,这里不重复判) */
const boundButMissing = computed(() => props.modelValue != null && !current.value)
const shadows = computed(() => comboShadowedServices(props.schemeBindings, current.value?.entries))
const recommended = computed(() => recommendedCombo(props.combos, props.modelValue))
const others = computed(() => props.combos.filter((c) => c.id !== props.modelValue))

function apply(): void {
  const id = Number(picked.value)
  if (!Number.isInteger(id) || id <= 0) return
  emit('update:modelValue', id)
  picked.value = ''
}
function applyRecommended(): void {
  if (recommended.value) emit('update:modelValue', recommended.value.id)
}
function unbind(): void {
  emit('update:modelValue', null)
}
</script>

<template>
  <section class="wb-section" data-testid="scheme-combo-section">
    <header class="zone-head">
      <span class="zone-name">账户组合</span>
      <span class="zone-spacer"></span>
      <button v-if="canManage" type="button" class="link-btn" data-testid="scheme-combo-manage"
              @click="emit('manage')">在项目配置里管理 ↗</button>
    </header>
    <p class="hint">
      旧模式的组合引用:组合里的「服务 → 身份条目」垫在方案自带的绑定之下,改动会传播到所有引用它的方案。
      新方案不必先建组合 —— 在执行配置里按参与者绑定即可。
    </p>

    <p v-if="loadError" class="warn" data-testid="scheme-combo-error">
      组合清单读取失败:{{ loadError }} — 不代表项目没有组合。
      <button type="button" class="link-btn" data-testid="scheme-combo-retry" @click="emit('retry')">重试</button>
    </p>
    <p v-else-if="loading" class="hint" data-testid="scheme-combo-loading">读取项目组合…</p>

    <!-- 已绑定:名称 / 默认标记 / 修订 / 条目 / 遮蔽提示 / 换绑与解除 -->
    <template v-else-if="current">
      <p class="combo-line" data-testid="scheme-combo-current">
        已绑定 <b>{{ current.name }}</b>
        <span v-if="current.isDefault" class="tag-default" data-testid="scheme-combo-is-default">项目默认</span>
        <span class="muted">修订 {{ current.revision }}</span>
      </p>
      <ul v-if="current.entries.length" class="combo-entries" data-testid="scheme-combo-entries">
        <li v-for="e in current.entries" :key="e.service">
          <span class="mono">{{ e.service }}</span> → <span class="mono">{{ e.alias }}</span>
        </li>
      </ul>
      <p v-for="s in shadows" :key="s.service" class="warn" data-testid="scheme-combo-shadow">
        方案自带的绑定「{{ s.service }} → {{ s.schemeAlias }}」遮蔽了组合里的「{{ s.service }} → {{ s.comboAlias }}」(组合永远垫底)。
        要让组合的那一条生效,清掉方案里这个服务的绑定。
      </p>
      <div v-if="!disabled" class="combo-ops">
        <select v-model="picked" class="bind-alias" data-testid="scheme-combo-pick">
          <option value="">— 换一个组合 —</option>
          <option v-for="c in others" :key="c.id" :value="String(c.id)">{{ c.name }}{{ c.isDefault ? '(项目默认)' : '' }}</option>
        </select>
        <button type="button" class="act-btn" data-testid="scheme-combo-apply"
                :disabled="!picked" @click="apply">应用</button>
        <button type="button" class="act-btn" data-testid="scheme-combo-unbind" @click="unbind">解除绑定</button>
        <span class="muted">随方案「保存」落库</span>
      </div>
    </template>

    <!-- 绑着一个不在清单里的组合 -->
    <p v-else-if="boundButMissing" class="warn" data-testid="scheme-combo-missing">
      绑定的账户组合 #{{ modelValue }} 不在当前项目的组合清单里(已不存在,或当前无权查看)。
      <template v-if="!disabled">换绑到可用的组合,或解除绑定后保存。</template>
    </p>

    <!-- 未绑定:真实来源 -->
    <p v-else data-testid="scheme-combo-unbound" class="hint">
      未绑定组合。<template v-if="identitySource">身份与映射来自 {{ identitySource }}。</template>
    </p>

    <!-- 换绑 / 解除 / 应用(已绑定且在清单里的那一支在上面;这里兜住未绑定与
         「绑着但不在清单里」两种) -->
    <div v-if="!disabled && !current && !loadError && !loading" class="combo-ops">
      <template v-if="recommended">
        <span class="hint" data-testid="scheme-combo-recommended">推荐:项目默认组合「{{ recommended.name }}」</span>
        <button type="button" class="act-btn" data-testid="scheme-combo-apply-recommended"
                @click="applyRecommended">应用</button>
      </template>
      <template v-if="combos.length">
        <select v-model="picked" class="bind-alias" data-testid="scheme-combo-pick">
          <option value="">— 选择组合 —</option>
          <option v-for="c in others" :key="c.id" :value="String(c.id)">{{ c.name }}{{ c.isDefault ? '(项目默认)' : '' }}</option>
        </select>
        <button type="button" class="act-btn" data-testid="scheme-combo-apply"
                :disabled="!picked" @click="apply">应用</button>
      </template>
      <span v-else class="hint" data-testid="scheme-combo-empty">项目还没有账户组合。</span>
      <button v-if="modelValue != null" type="button" class="act-btn" data-testid="scheme-combo-unbind"
              @click="unbind">解除绑定</button>
      <span class="muted">随方案「保存」落库</span>
    </div>
  </section>
</template>

<style scoped>
/* 分区卡片:对齐 SchemeExecConfigSection 的 .wb-section */
.wb-section {
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; padding: 0.75rem 1rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
.zone-head { display: flex; align-items: center; gap: 0.625rem; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--color-text-primary);
  padding-left: 0.625rem; border-left: 3px solid var(--accent);
}
.zone-spacer { flex: 1; }
.link-btn {
  border: none; background: none; padding: 0; cursor: pointer;
  color: var(--sl-accent); font-size: 0.75rem; text-decoration: none;
}
.link-btn:hover { text-decoration: underline; }
.hint { margin: 0; font-size: 0.71875rem; color: var(--color-text-secondary); }
.muted { color: var(--color-text-tertiary); font-size: 0.75rem; }
.mono { font-family: var(--font-mono); font-size: 0.75rem; }
.warn {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-warning) / 10%); border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
  color: var(--proof-warning);
}
.combo-line { margin: 0; font-size: 0.8125rem; color: var(--color-text-primary); display: flex; align-items: center; gap: 0.375rem; flex-wrap: wrap; }
.combo-line b { font-weight: 600; }
.tag-default {
  font-size: 0.625rem; font-weight: 600; padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  color: var(--proof-passed); background: var(--proof-passed-bg); white-space: nowrap;
}
.combo-entries { margin: 0; padding: 0 0 0 1.125rem; display: flex; flex-direction: column; gap: 0.1875rem; font-size: 0.75rem; color: var(--color-text-secondary); }
.combo-ops { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.bind-alias {
  border: 1px solid var(--color-border-secondary); border-radius: 0.25rem;
  padding: 0.25rem 0.5rem; font-size: 0.8125rem; min-width: 0;
  background: var(--c-surface); color: var(--color-text-primary);
}
.bind-alias:focus {
  border-color: var(--accent); outline: none;
  box-shadow: 0 0 0 2px rgb(var(--proof-rgb-primary) / 0.15);
}
.act-btn {
  border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; background: var(--c-surface);
  padding: 0.125rem 0.75rem; font-size: 0.75rem; cursor: pointer; color: var(--proof-text);
}
.act-btn:hover:not(:disabled) { border-color: var(--proof-primary); color: var(--proof-primary); }
.act-btn:disabled { opacity: 0.6; cursor: not-allowed; }
</style>
