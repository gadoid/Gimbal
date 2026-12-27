<script setup lang="ts">
/** 方案工作台 · 待修复横幅(第三步第四片 P10;页面稿 P10「待修复方案:
 *  显示失效依赖,允许重映射、修复后重新预检」;台账 §3.155)。
 *
 *  blocked 的方案(组合依赖失效)不能运行 —— 预检、派发在装配闸上拒
 *  (409 scheme_repair_required)。回到 ready 只有两条修复命令(后端
 *  §20.3,普通保存改绑会被拒):
 *  - rebind-combo:换绑到合法的同项目组合;
 *  - confirm-no-combo:明确确认无组合语义,须给理由(审计留痕)。
 *  两个命令都带读取时的修订( CAS )。回包处理全在宿主:请求**发出时**
 *  就把回包 Promise 交给它(repairing 事件)—— 宿主按回包行归属决定
 *  「已修复」全套还是只静默重取,409 scheme_revision_conflict 走宿主的
 *  重取话术。为什么不在回包后再 emit:换选方案会按实体 + 修订重挂本件
 *  (评审 P1-01),回包时本件多半已卸载,而 Vue 会吞掉已卸载实例的
 *  emit —— 那样在途的修复结果就永远到不了宿主。其余失败原地报错、
 *  不关横幅(本件还挂着才看得见;卸载了说明换选了,没有人等这条报错)。
 *  只读用户只看到说明 —— 修复要方案写权。组合清单由宿主取(与组合卡共用)。 */
import { computed, ref } from 'vue'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import {
  confirmSchemeNoCombo, rebindSchemeCombo, type SchemeV2,
} from '@/api/scenario-composer'
import { ApiError } from '@/api/httpError'
import { confirmReasonError, repairReasonText } from '@/utils/scheme-workbench'

const props = withDefaults(defineProps<{
  scenarioId: string
  /** 待修复(blocked)的方案:已保存的那一行 */
  scheme: SchemeV2
  combos: ServiceAliasComboRow[]
  loading?: boolean
  loadError?: string
  canManage?: boolean
  /** 暂不给修复动作(有写权但宿主另有原因 —— 例如草稿脏着):给出原因 */
  disabled?: boolean
  /** disabled 且有写权时,代替修复动作的那句说明 */
  disabledHint?: string
}>(), {
  loading: false, loadError: '', canManage: true, disabled: false, disabledHint: '',
})

const emit = defineEmits<{
  /** 修复请求已发出(载荷 = 回包 Promise):宿主统一接回包 —— 成功重取
   *  方案表(回包行仍是当前选中才「已修复」+ 展开预览),409
   *  scheme_revision_conflict 重取方案表。发出时本件必然还挂着,事件
   *  一定送到;回包时可能已被重挂卸载(见组件 docstring)。 */
  repairing: [promise: Promise<SchemeV2>]
  /** 组合清单读失败后的重试 */
  retry: []
  /** 去项目配置的账户组合模块(P04) */
  manage: []
}>()

const picked = ref('')
const confirmOpen = ref(false)
const reason = ref('')
const busy = ref(false)
const error = ref('')

/** 修复命令的体必须带修订(后端 ≥ 1);读面没带(旧后端)就修不了,如实说 */
const revision = computed(() => props.scheme.revision ?? null)

/** 回包在本件这一侧只剩两件事:conflict 不出本地错误(宿主重取后本件
 *  按新行重挂),其余失败原地报错。 */
function failQuietly(e: unknown): void {
  if (e instanceof ApiError && e.hasCode('scheme_revision_conflict')) return
  error.value = e instanceof Error ? e.message : String(e)
}

async function rebind(): Promise<void> {
  const comboId = Number(picked.value)
  if (!Number.isInteger(comboId) || comboId <= 0 || busy.value) return
  if (revision.value == null) {
    error.value = '读面没有带方案版本,无法修复:请刷新页面后重试'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const p = rebindSchemeCombo(props.scenarioId, props.scheme.schemeId, {
      comboId, expectedRevision: revision.value,
    })
    emit('repairing', p)
    await p
    picked.value = ''
  } catch (e) {
    failQuietly(e)
  } finally {
    busy.value = false
  }
}

async function confirmNone(): Promise<void> {
  if (busy.value) return
  const invalid = confirmReasonError(reason.value)
  if (invalid) { error.value = invalid; return }
  if (revision.value == null) {
    error.value = '读面没有带方案版本,无法修复:请刷新页面后重试'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const p = confirmSchemeNoCombo(props.scenarioId, props.scheme.schemeId, {
      expectedRevision: revision.value, reason: reason.value.trim(),
    })
    emit('repairing', p)
    await p
    reason.value = ''
    confirmOpen.value = false
  } catch (e) {
    failQuietly(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="wb-section is-blocked" data-testid="scheme-repair-banner" role="alert">
    <header class="zone-head">
      <span class="zone-name">方案待修复</span>
      <span class="zone-spacer"></span>
      <span v-if="revision != null" class="muted">修订 {{ revision }}</span>
    </header>
    <p class="warn" data-testid="scheme-repair-reason">
      这个方案现在不能运行(发起会被拒绝)。{{ repairReasonText(scheme.repairReason) }}。
      <template v-if="!canManage">有编辑权限的成员可以在这里修复。</template>
    </p>

    <!-- 有写权才出修复动作;暂不给(disabled)时说明原因 -->
    <template v-if="canManage && !disabled">
      <div class="repair-row">
        <label class="repair-label">
          换绑到可用的组合
          <select v-model="picked" class="bind-alias" data-testid="scheme-repair-pick"
                  :disabled="busy || loading || !!loadError || !combos.length">
            <option value="">— 选择同项目的组合 —</option>
            <option v-for="c in combos" :key="c.id" :value="String(c.id)">
              {{ c.name }}{{ c.isDefault ? '(项目默认)' : '' }}
            </option>
          </select>
        </label>
        <button type="button" class="act-btn" data-testid="scheme-repair-rebind"
                :disabled="!picked || busy" @click="rebind">{{ busy ? '处理中…' : '换绑并修复' }}</button>
        <span v-if="loadError" class="warn" data-testid="scheme-repair-combos-error">
          组合清单读取失败:{{ loadError }} — 不代表项目没有组合。
          <button type="button" class="link-btn" data-testid="scheme-repair-combos-retry" @click="emit('retry')">重试</button>
        </span>
        <span v-else-if="loading" class="hint">读取项目组合…</span>
        <span v-else-if="!combos.length" class="hint" data-testid="scheme-repair-no-combos">
          项目当前没有可换绑的组合。
          <button v-if="canManage" type="button" class="link-btn" data-testid="scheme-repair-manage"
                  @click="emit('manage')">去项目配置新建 ↗</button>
        </span>
      </div>

      <div class="repair-row">
        <button type="button" class="link-btn" data-testid="scheme-repair-confirm-toggle"
                :aria-expanded="confirmOpen" @click="confirmOpen = !confirmOpen">
          {{ confirmOpen ? '收起「确认无组合」' : '这个方案不再需要组合…' }}
        </button>
      </div>
      <div v-if="confirmOpen" class="confirm-box" data-testid="scheme-repair-confirm-box">
        <p class="hint">
          明确确认这个方案不绑定组合:之后按执行配置解析,其它检查照常。理由会留在修复记录里(审计留痕)。
        </p>
        <textarea v-model="reason" class="reason-input" rows="2" data-testid="scheme-repair-reason-input"
                  placeholder="例如:组合已随项目迁走,本方案改用执行配置" />
        <button type="button" class="act-btn" data-testid="scheme-repair-confirm"
                :disabled="busy || !reason.trim()" @click="confirmNone">
          {{ busy ? '处理中…' : '确认无组合并修复' }}
        </button>
      </div>

      <p v-if="error" class="err" data-testid="scheme-repair-error">{{ error }}</p>
    </template>
    <p v-else-if="canManage && disabledHint" class="hint" data-testid="scheme-repair-deferred">{{ disabledHint }}</p>
  </section>
</template>

<style scoped>
/* 分区卡片:对齐 SchemeExecConfigSection 的 .wb-section;待修复 = 警示描边 */
.wb-section {
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; padding: 0.75rem 1rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
.wb-section.is-blocked {
  border-color: rgb(var(--proof-rgb-warning) / 45%);
  background: rgb(var(--proof-rgb-warning) / 4%);
}
.zone-head { display: flex; align-items: center; gap: 0.625rem; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--proof-warning);
  padding-left: 0.625rem; border-left: 3px solid var(--proof-warning);
}
.zone-spacer { flex: 1; }
.muted { color: var(--color-text-tertiary); font-size: 0.75rem; }
.hint { margin: 0; font-size: 0.71875rem; color: var(--color-text-secondary); }
.warn {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-warning) / 10%); border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
  color: var(--proof-warning);
}
.err {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: var(--proof-failed-bg); border: 1px solid rgb(var(--proof-rgb-failed) / 40%);
  color: var(--proof-failed);
}
.repair-row { display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap; }
.repair-label { display: inline-flex; align-items: center; gap: 0.375rem; font-size: 0.75rem; color: var(--color-text-primary); }
.bind-alias, .reason-input {
  border: 1px solid var(--color-border-secondary); border-radius: 0.25rem;
  padding: 0.25rem 0.5rem; font-size: 0.8125rem; min-width: 0;
  background: var(--c-surface); color: var(--color-text-primary);
}
.bind-alias:focus, .reason-input:focus {
  border-color: var(--accent); outline: none;
  box-shadow: 0 0 0 2px rgb(var(--proof-rgb-primary) / 0.15);
}
.confirm-box { display: flex; flex-direction: column; gap: 0.5rem; padding: 0.625rem 0.75rem; border: 1px dashed var(--color-border-tertiary); border-radius: 0.5rem; }
.confirm-box .act-btn { align-self: flex-start; }
.act-btn {
  border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; background: var(--c-surface);
  padding: 0.125rem 0.75rem; font-size: 0.75rem; cursor: pointer; color: var(--proof-text);
}
.act-btn:hover:not(:disabled) { border-color: var(--proof-primary); color: var(--proof-primary); }
.act-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.link-btn {
  border: none; background: none; padding: 0; cursor: pointer;
  color: var(--sl-accent); font-size: 0.75rem; text-decoration: none;
}
.link-btn:hover { text-decoration: underline; }
</style>
