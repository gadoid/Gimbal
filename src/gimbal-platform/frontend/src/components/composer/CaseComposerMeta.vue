<!--
  CaseComposerMeta.vue — ① 基本信息 (平面风统一)
  composer.css 共享层: .c-card / .c-card-head / .c-grid-* / .c-form
-->
<template>
  <div class="c-page">
    <div class="c-card">
      <div class="c-card-head">
        <svg class="c-head-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
          <polyline points="14 2 14 8 20 8"/>
          <line x1="16" y1="13" x2="8" y2="13"/>
          <line x1="16" y1="17" x2="8" y2="17"/>
        </svg>
        <div>
          <h3>核心信息</h3>
          <p class="c-head-desc">
            <span v-if="local.system.length" class="system-chips">
              <span v-for="s in local.system" :key="s" class="system-chip" :class="`s-${s}`">
                {{ systemLabel(s) }}
              </span>
            </span>
            <template v-else>scenarioId 由顶层 definition.scenarioId 管理 (新建时设定, 顶部 crumb 可见)</template>
          </p>
        </div>
        <slot />
      </div>
      <div class="c-form">
        <div class="mf-item"><span class="mf-label">名称 *</span>
          <Input v-model="local.name" placeholder="订单创建 e2e" maxlength="64" />
        </div>
        <div class="mf-item"><span class="mf-label">描述</span>
          <textarea
            v-model="local.description"
            rows="3"
            maxlength="2048"
            class="w-full rounded-field border border-input bg-transparent p-2 text-body"
            placeholder="覆盖订单创建主链路, 验证状态机 + 字段映射"
          ></textarea>
        </div>
        <div class="c-grid-3">
          <div class="mf-item"><span class="mf-label">module *</span>
            <Input v-model="local.module" placeholder="订单" maxlength="64" />
          </div>
          <div class="mf-item"><span class="mf-label">priority *</span>
            <select v-model.number="local.priority" class="meta-select">
              <option :value="0">P0 · 最高</option>
              <option :value="1">P1 · 高</option>
              <option :value="2">P2 · 中</option>
              <option :value="3">P3 · 低</option>
            </select>
          </div>
          <div class="mf-item"><span class="mf-label">version</span>
            <Input v-model="local.version" maxlength="32" />
          </div>
        </div>
      </div>
    </div>

    <div class="c-card">
      <div class="c-card-head">
        <svg class="c-head-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/>
        </svg>
        <div>
          <h3>归属 & 标签</h3>
          <p class="c-head-desc">owner 由服务端自动设为当前用户</p>
        </div>
      </div>
      <div class="c-form">
        <div class="c-grid-2">
          <div class="mf-item"><span class="mf-label">author</span>
            <Input v-model="local.author" placeholder="王" />
          </div>
          <div class="mf-item"><span class="mf-label">owner</span>
            <Input v-model="local.owner" placeholder="(由服务端覆盖)" disabled />
          </div>
        </div>
        <div class="mf-item"><span class="mf-label">归属系统 (V3.2 多系统) *</span>
          <!-- multiple+allow-create:候选 checkbox 芯片 + 自由输入追加
               (回车确认;键入非候选值即自建) -->
          <div class="sys-chips" data-testid="meta-system">
            <label v-for="c in plateSystems" :key="c" class="sys-chip" :class="{ on: local.system.includes(c) }">
              <input
                type="checkbox"
                :value="c"
                :checked="local.system.includes(c)"
                @change="toggleSystem(c)"
              />{{ systemLabel(c) }}
            </label>
            <input
              v-model="systemDraft"
              class="sys-add"
              placeholder="+ 输入系统回车添加"
              @keydown.enter.prevent="addSystem"
            />
          </div>
          <span class="hint">支持多选 — 跨系统编排 (如 fin+logi)</span>
        </div>
        <div class="mf-item"><span class="mf-label">tags</span>
          <TagInput v-model="local.tags" placeholder="按 Enter 添加 tag" />
        </div>
        <div class="mf-item">
          <Switch v-model="local.expire" />
          <span class="switch-label">过期 (expire)</span>
        </div>

        <!-- RS3（Release v4.4 §2.2/§6.1）：版本声明（meta.plate）——
             每个归属系统一行，下拉选择该系统的版本线修订（或 working 预览）。 -->
        <div v-if="local.system.length" class="mf-item" data-testid="meta-plate">
          <span class="mf-label">版本声明 (meta.plate) — 执行按此取定义</span>
          <div v-for="sys in local.system" :key="sys" class="plate-row">
            <span class="plate-sys">{{ systemLabel(sys) }}</span>
            <select
              class="meta-select plate-select"
              :value="local.plate?.[sys] ?? (isIntegrationSystem(sys) ? PLATE_REF_INTEGRATION : PLATE_REF_WORKING)"
              @change="setPlateRef(sys, ($event.target as HTMLSelectElement).value)"
            >
              <!-- b2-10c(归一 v1.0 §1.7):integration 系统固定单项 -->
              <template v-if="isIntegrationSystem(sys)">
                <option :value="PLATE_REF_INTEGRATION">integration · 第三方实时定义</option>
              </template>
              <template v-else>
                <option :value="PLATE_REF_WORKING">working · 预览（不计入入库标准）</option>
                <option v-for="ln in plateLines[sys] ?? []" :key="ln.latest" :value="ln.latest">
                  {{ ln.line }} · 最新 {{ ln.latest }}（{{ ln.revisions }} 个修订）
                </option>
              </template>
            </select>
          </div>
          <span class="hint">精确修订执行才可入库；改版本线跳转到变更适配处理</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, watch, onMounted } from 'vue'
import TagInput from '@/components/TagInput.vue'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { fetchPlateSystems, fetchSystemLines } from '@/api/plate'
import type { MetaView } from '@/types/plate'
import { PLATE_REF_INTEGRATION, PLATE_REF_WORKING } from '@/types/plate'

// ── RS3：版本线数据（GET /endpoint-catalog/{system}/lines）──
interface LineInfo {
  line: string
  revisions: number
  latest: string
  line_scheme: string | null
}
const plateLines = ref<Record<string, LineInfo[]>>({})

async function loadLines(sys: string) {
  if (plateLines.value[sys]) return
  try {
    plateLines.value[sys] = await fetchSystemLines(sys)
  } catch {
    plateLines.value[sys] = []   // 静默降级：下拉只有 working
  }
}

function setPlateRef(sys: string, value: string) {
  if (!local.plate) local.plate = {}
  local.plate[sys] = value
}

// 下拉选项 = plate 已注册系统 (api/plate 统一查询层拉取),
// 不再硬编码 fin/logi/wms/mall/common。SYS_LABELS 只做已知系统的中文
// 显示优化;未知系统 (含已保存场景里的旧值) 回退显示原始 id。
const SYS_LABELS: Record<string, string> = {
  fin: '财务', logi: '物流', wms: '仓储', mall: '商城', common: '通用',
}
function systemLabel(s: string) {
  const v = SYS_LABELS[s] || s
  return s === 'common' ? `common (${v})` : `${s} (${v})`
}

const plateSystems = ref<string[]>([])
const systemDraft = ref('')

function toggleSystem(s: string) {
  const i = local.system.indexOf(s)
  if (i >= 0) local.system.splice(i, 1)
  else {
    local.system.push(s)
    loadLines(s)      // RS3：加入系统时加载其版本线
  }
}
function addSystem() {
  const v = systemDraft.value.trim()
  if (v && !local.system.includes(v)) {
    local.system.push(v)
    loadLines(v)
  }
  systemDraft.value = ''
}

onMounted(async () => {
  try {
    plateSystems.value = await fetchPlateSystems()
    // b2-10c:integration 系统识别(SystemView.kind;失败降级 = 全按 sut)
    try {
      const rows = await (await import('@/utils/catalog-services'))
        .loadCatalogServiceRows()
      systemKinds.value = Object.fromEntries(
        rows.map(r => [r.system, r.kind ?? 'sut']))
    } catch { systemKinds.value = {} }
  } catch (e) {
    // 静默降级:选项为空,下拉 allow-create 手输不受影响
    console.warn('[CaseComposerMeta] plate 系统列表加载失败:', e)
  }
  // RS3：已有系统也加载版本线（编辑已有场景时）
  for (const s of local.system) loadLines(s)
})

// scenarioId 已上移到 definition.scenarioId (顶层),MetaView 不再含该字段。
const props = defineProps<{ modelValue: MetaView }>()
const emit = defineEmits<{ 'update:modelValue': [MetaView] }>()

const local = reactive<MetaView>({ ...props.modelValue })

watch(() => props.modelValue, (v) => {
  Object.assign(local, v)
}, { deep: true })

// A-1 收尾(2026-10-14):系统加入即写 meta.plate[sys] 默认 'working'
// —— 此前下拉显示 working 但只在用户改动时才写,新建场景不碰下拉就
// 存出 plate:null,保存被 C1 闸 422 拒(界面显示 ≠ 存储值)。现在的
// 不变式:显示什么存什么;用户选了修订即覆盖,移除系统不清声明
// (后端闸按 meta.system 逐系统校验,残留键无害)。
// b2-10c(归一 v1.0 §1.7):系统加入时默认声明按 kind —— integration
// 系统写 'integration'(D-F:选单分组选中即正确声明),sut 维持 working。
const systemKinds = ref<Record<string, string>>({})

function isIntegrationSystem(sys: string): boolean {
  return systemKinds.value[sys] === PLATE_REF_INTEGRATION
}

watch(() => local.system, (systems) => {
  if (!systems?.length) return
  if (!local.plate) local.plate = {}
  for (const sys of systems) {
    if (local.plate[sys] === undefined) {
      local.plate[sys] = isIntegrationSystem(sys)
        ? PLATE_REF_INTEGRATION
        : PLATE_REF_WORKING
    }
  }
}, { immediate: true, deep: true })

watch(local, (v) => {
  emit('update:modelValue', { ...v })
}, { deep: true })
</script>

<style scoped>
/* 大部分样式来自 composer.css 共享层 (.c-page/.c-card/.c-form/.c-grid-*) */
.system-chips { display: inline-flex; gap: 0.25rem; }
.system-chip {
  display: inline-block;
  padding: 0.125rem 0.5rem; border-radius: 0.25rem;
  font-size: 0.6875rem; font-weight: 600;
}
.system-chip.s-fin { background: var(--proof-selected); color: var(--proof-active); }
.system-chip.s-logi { background: var(--proof-passed-bg); color: var(--proof-passed); }
.system-chip.s-wms { background: var(--proof-warning-bg); color: var(--proof-warning); }
.system-chip.s-mall { background: var(--proof-failed-bg); color: var(--proof-failed); }
.system-chip.s-common { background: var(--proof-blocked-bg); color: var(--proof-blocked); }

.hint { display: block; font-size: 0.6875rem; color: var(--c-text-tertiary); margin-top: 0.25rem; }
.opt-sys { font-weight: 500; }
.switch-label { margin-left: 0.75rem; font-size: 0.8125rem; color: var(--c-text-secondary); }
.mf-item { display: flex; flex-direction: column; gap: 0.25rem; margin-bottom: 0.75rem; }
.mf-label { font-size: 0.6875rem; font-weight: 600; color: var(--color-text-secondary, var(--color-text-secondary)); }
.meta-select {
  height: 2.125rem; padding: 0 0.5rem; font-size: 0.8125rem;
  color: var(--sl-ink); background: var(--c-surface);
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
}
.sys-chips { display: flex; flex-wrap: wrap; gap: 0.25rem 0.375rem; }
.sys-chip {
  display: inline-flex; align-items: center; gap: 0.25rem;
  padding: 0.125rem 0.625rem; font-size: 0.71875rem;
  color: var(--proof-text); border: 1px solid var(--sl-line); border-radius: 0.625rem;
  cursor: pointer; user-select: none;
}
.sys-chip.on { color: var(--sl-accent); border-color: var(--sl-accent); background: var(--soft-accent-bg); }
.sys-chip input { accent-color: var(--sl-accent); margin: 0; }
.sys-add {
  border: none; outline: none; background: transparent;
  font-size: 0.71875rem; color: var(--sl-accent); width: 8.125rem;
}
.sys-add::placeholder { color: var(--color-text-tertiary); }

/* RS3 版本声明（meta.plate）*/
.plate-row { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.375rem; }
.plate-sys {
  min-width: 6.25rem; font-size: 0.71875rem; font-weight: 600;
  color: var(--c-text-secondary, var(--color-text-secondary)); white-space: nowrap;
}
.plate-select { flex: 1; min-width: 0; }
</style>
