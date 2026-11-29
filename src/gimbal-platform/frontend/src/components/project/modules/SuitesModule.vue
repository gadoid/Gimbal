<!-- SuitesModule.vue — 用例集模块(UPC M4 切片 11 模块表第 2 行;能力门
     = suite,由 registry 判定)。Public 项目挂原公共用例集页(embedded);
     私有/普通项目的卡片流自 ProjectDetailView 原样迁移(收编旧「页签
     suites」)。列表接入切片 7 项目 API 在切片 12(本片数据面不变)。 -->
<template>
  <SuitesPublic v-if="isPublic" embedded />
  <template v-else>
    <div class="slib-toolbar">
      <input
        v-model="suiteQ"
        class="slib-search"
        placeholder="按名称 / 描述 / 发布者搜索"
        data-testid="prj-suite-q"
        @keyup.enter="loadSuites(1)"
      />
      <div class="seg-group" data-testid="prj-suite-mode-filter">
        <button
          v-for="m in suiteModeFilters"
          :key="m.key"
          type="button"
          class="seg-btn"
          :class="{ on: suiteMode === m.key }"
          :data-testid="`prj-suite-filter-${m.key || 'all'}`"
          @click="suiteMode = m.key"
        >{{ m.label }}</button>
      </div>
      <span class="flex-1" />
      <button v-if="canWrite" type="button" class="slib-create" data-testid="prj-suite-new"
              @click="newSuiteInProject">在本项目新建用例集</button>
    </div>
    <div v-if="!suiteLoaded" class="empty">加载中…</div>
    <div v-else-if="suites.length" class="suite-grid">
      <article
        v-for="s in suites" :key="s.suiteId" class="suite-card"
        :data-testid="`prj-suite-${s.suiteId}`"
        @click="openSuite(s)"
      >
        <header class="sc-tags">
          <span class="mode-chip" :class="s.mode">{{ MODE_LABEL[s.mode] || s.mode }}编排</span>
          <span v-if="s.isDraft" class="draft-chip">草稿</span>
        </header>
        <h3 class="sc-name">{{ s.name }}</h3>
        <p class="sc-desc">{{ s.description || '—' }}</p>
        <div class="sc-stats">
          <div class="sc-stat">
            <span class="k">用例场景</span>
            <span class="v">{{ s.memberCount }}</span>
          </div>
          <!-- 最近执行(仅本人最近一次;原型的通过率/平均耗时无台账 → 排期) -->
          <div class="sc-stat">
            <span class="k">最近执行</span>
            <span class="v run" :class="latestRunTone(s)">
              {{ s.latestRun ? `过 ${s.latestRun.passed ?? 0} / 败 ${s.latestRun.failed ?? 0}` : '—' }}
            </span>
          </div>
        </div>
        <footer class="sc-foot">
          <span class="sc-owner" :title="s.ownerName ?? undefined">{{ s.ownerName || '—' }}</span>
          <div class="sc-ops" @click.stop>
            <button type="button" class="run-btn" :disabled="suiteRunning === s.suiteId"
                    :data-testid="`prj-suite-run-${s.suiteId}`"
                    @click="runSuiteNow(s)">{{ suiteRunning === s.suiteId ? '执行中…' : '▶ 执行' }}</button>
            <button type="button" class="view-btn" :data-testid="`prj-suite-view-${s.suiteId}`"
                    @click="openSuite(s)">查看</button>
          </div>
        </footer>
      </article>
    </div>
    <div v-else class="empty-cta">
      <p>本项目还没有用例集。</p>
    </div>
    <Pagination
      v-if="suiteTotal > 1"
      v-model:page="suitePage"
      v-model:page-size="suitePageSize"
      :total="suiteTotal"
      show-page-size show-jump
    />
  </template>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { createSuite, listSuites, runSuite, type SuiteSummary } from '@/api/suites'
import { MODE_LABEL } from '@/utils/suiteStructure'
import { usePagerSize } from '@/composables/usePagerSize'
import { Pagination } from '@/components/ui/pagination'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import type { ProjectContext } from '@/api/projects'

const SuitesPublic = defineAsyncComponent(() => import('@/views/SuitesPublic.vue'))

const props = defineProps<{ context: ProjectContext }>()
const router = useRouter()

const isPublic = computed(() => props.context.kind === 'public')
const projectId = computed(() => props.context.id)
const canWrite = computed(() =>
  props.context.effectivePermissions['project.content.write'] === true)

// ── 用例集卡片流(原 ProjectDetailView 页签 suites,原样迁移)────────
const suites = ref<SuiteSummary[]>([])
const suiteQ = ref('')
const suiteMode = ref('')
const suitePage = ref(1)
const suiteTotal = ref(0)
const { pageSize: suitePageSize } = usePagerSize('prj-detail-suite', 12)
const suiteLoaded = ref(false)
const suiteRunning = ref<number | null>(null)

const suiteModeFilters = [
  { key: '', label: '全部' },
  { key: 'aggregate', label: MODE_LABEL.aggregate },
  { key: 'chain', label: MODE_LABEL.chain },
  { key: 'fanout', label: MODE_LABEL.fanout },
  { key: 'compose', label: MODE_LABEL.compose },
]

async function loadSuites(page = suitePage.value): Promise<void> {
  if (projectId.value == null) return
  suitePage.value = page
  try {
    const env = await listSuites({
      projectId: projectId.value,
      q: suiteQ.value.trim() || undefined,
      mode: suiteMode.value || undefined,
      page, page_size: suitePageSize.value,
    })
    suites.value = env.items
    suiteTotal.value = env.total
    suiteLoaded.value = true
  } catch (e) {
    // 防抖 watcher 以 void 调本函数 —— 无 catch
    // = 未处理 rejection(UI 零提示且 suiteLoaded 不置位)。失败保留
    // 旧列表(FE-02:失败≠空态),toast 点名。
    toast.error(`用例集加载失败:${(e as Error).message}`)
  }
}

// 搜索防抖 / 模式切换 / 翻页
let suiteQTimer: ReturnType<typeof setTimeout> | undefined
watch(suiteQ, () => {
  clearTimeout(suiteQTimer)
  suiteQTimer = setTimeout(() => void loadSuites(1), 300)
})
// 离开页面 300ms 内的输入不再触发已卸载组件的加载
onBeforeUnmount(() => clearTimeout(suiteQTimer))
watch(suiteMode, () => void loadSuites(1))
watch(suitePageSize, () => void loadSuites(1))

/** 最近执行徽章口径:有失败 → 坏;有通过 → 好;无记录 → 灰 */
function latestRunTone(s: SuiteSummary): string {
  const r = s.latestRun
  if (!r) return 'none'
  if ((r.failed ?? 0) > 0) return 'bad'
  if ((r.passed ?? 0) > 0) return 'ok'
  return 'none'
}

async function runSuiteNow(s: SuiteSummary): Promise<void> {
  suiteRunning.value = s.suiteId
  try {
    await runSuite(s.suiteId)
    toast.success(`已发起用例集执行:${s.name}`)
  } catch (e) {
    toast.error(`执行失败:${(e as Error).message}`)
  } finally {
    suiteRunning.value = null
  }
}

async function newSuiteInProject(): Promise<void> {
  if (projectId.value == null) return
  try {
    const s = await createSuite({ projectId: projectId.value })
    toast.success(`已在项目中创建用例集:${s.name}`)
    await router.push(`/suites/${s.suiteId}/compose`)
  } catch (e) {
    showError('创建用例集', undefined, (e as Error).message)
  }
}
function openSuite(s: SuiteSummary): void {
  void router.push(`/suites/${s.suiteId}`)
}

onMounted(() => { void loadSuites(1) })
</script>

<style scoped>
/* 从 ProjectDetailView 迁移的工具条与卡片流样式(.slib-* 基座全局已有) */
.slib-toolbar { display: flex; gap: 0.625rem; align-items: center; flex-wrap: wrap; margin-bottom: 0; }
.seg-group { display: flex; border: 1px solid var(--sl-line); border-radius: 0.5rem; overflow: hidden; }
.seg-btn {
  padding: 0.4375rem 0.75rem;
  font-size: 0.78125rem;
  cursor: pointer;
  border: none;
  background: transparent;
  color: var(--sl-ink-2);
  border-right: 1px solid var(--sl-line);
}
.seg-btn:last-child { border-right: none; }
.seg-btn:hover { color: var(--sl-ink); }
.seg-btn.on { background: var(--sl-accent-soft); color: var(--sl-accent); font-weight: 600; }

.suite-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(21.25rem, 1fr));
  gap: 0.875rem;
}
.suite-card {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0.875rem 1rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  cursor: pointer;
}
.suite-card:hover { border-color: var(--sl-accent); }
.sc-tags { display: flex; align-items: center; gap: 0.375rem; }
.mode-chip {
  font-size: 0.71875rem;
  padding: 0.125rem 0.5625rem;
  border-radius: 62.4375rem;
  white-space: nowrap;
  color: var(--sl-ink-2);
  background: var(--soft-neutral-bg);
  border: 1px solid var(--sl-line);
}
.mode-chip.chain, .mode-chip.fanout, .mode-chip.compose {
  color: #6d28d9;
  background: rgb(139 92 246 / 8%);
  border-color: rgb(139 92 246 / 30%);
}
.draft-chip {
  font-size: 0.65625rem;
  font-weight: 600;
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  background: var(--sl-warn-soft);
  color: var(--sl-warn);
}
.sc-name { margin: 0; font-size: 0.9375rem; font-weight: 600; color: var(--sl-ink); }
.sc-desc {
  margin: 0;
  font-size: 0.75rem;
  color: var(--sl-ink-3);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 2.125rem;
}
.sc-stats { display: flex; gap: 1.5rem; }
.sc-stat .k { display: block; font-size: 0.6875rem; color: var(--sl-ink-3); }
.sc-stat .v { font-size: 0.875rem; font-weight: 600; color: var(--sl-ink); font-variant-numeric: tabular-nums; }
.sc-stat .v.run.ok { color: var(--sl-ok); }
.sc-stat .v.run.bad { color: var(--sl-bad); }
.sc-stat .v.run.none { font-weight: 400; }
.sc-foot {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding-top: 0.5rem;
  border-top: 1px solid var(--sl-line);
}
.sc-owner {
  flex: 1;
  font-size: 0.75rem;
  color: var(--sl-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.sc-ops { display: flex; gap: 0.5rem; }
.run-btn {
  font-size: 0.75rem;
  padding: 0.25rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  color: var(--sl-accent);
  background: var(--sl-accent-soft);
  border: 1px solid var(--sl-accent-soft-border, var(--sl-accent));
}
.run-btn:hover:not(:disabled) { background: var(--sl-accent); color: #fff; }
.run-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.view-btn {
  font-size: 0.75rem;
  padding: 0.25rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
}
.view-btn:hover { border-color: var(--sl-accent); color: var(--sl-accent); }

.empty { color: var(--sl-ink-3); margin: 0; }
.empty-cta { color: var(--sl-ink-3); }
</style>
