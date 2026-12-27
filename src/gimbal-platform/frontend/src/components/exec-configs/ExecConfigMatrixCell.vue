<!-- ExecConfigMatrixCell.vue — 矩阵预览的一格(第四步第四片,2026-12-27;台账
     §3.181)。表与「按参与者折叠」两种摆法共用这一份渲染。

     一格 = 一位参与者 × 一个系统。格内分几段,一段一个基础服务(绑定按「参与者 ×
     基础服务」落,系统只是分组 —— v0.6 已定):
     · 草稿里有的基础服务各一段:列出映射到的身份条目,带 直接 / 继承 / 覆盖 /
       覆盖已失效;点这一段 = 回编辑器那一条服务;
     · 场景用到、草稿里却没有的基础服务补在后面(场景把系统 / 基础服务带进来的):
       不另起映射行,只挂场景层。
     验证了场景的,每段下面挂场景层 —— 已匹配的带账户与用到它的步骤,待匹配的红标
     并给「补齐」。「无需使用」按基础服务判:验证了场景、场景在这一格没有步骤用到这个
     基础服务、这一段又没有映射行 → 写「无需使用」(同一系统里兄弟服务被用到,不带动它)。

     映射层是草稿里的(所见即所得),场景层验的是已保存的内容;两边对不上时(草稿里
     已经配了、库里还没有)缺口标「草稿里已配,保存后生效」。 -->
<template>
  <div class="mxc">
    <div v-for="sec in sections" :key="sec.service" class="mxc-part"
         :class="secClass(sec)" :data-testid="`ec-mx-part-${rowKey}-${sec.service}`">
      <!-- 场景带进来的段:一列一个服务时不点服务名(列头就是它),这一行整个不出 -->
      <div v-if="sec.part || multiService" class="mxc-line-row">
        <span v-if="multiService" class="mxc-svc mono" :title="`基础服务 ${sec.service}`">{{ sec.service }}</span>
        <!-- 草稿里的一段:点映射行 = 回编辑器那一条服务 -->
        <button v-if="sec.part" type="button" class="mxc-body" :data-testid="`ec-mx-open-${rowKey}-${sec.service}`"
                :title="`到「编辑配置」里改 ${sec.service} 这一条`"
                @click="emit('open', { service: sec.service })">
          <span v-if="sec.part.unknown" class="svc-flag ink"
                title="组合清单没取到:继承的映射待定,不判">待定</span>
          <span v-else-if="!sec.part.lines.length" class="mxc-none" :data-testid="idleTestId(sec.service)">{{ idleLabel(sec.service) }}</span>
          <span v-for="l in sec.part.lines" :key="l.state + l.identity" class="mxc-line"
                :class="{ 'is-orphan': l.state === 'orphaned' }"
                :data-testid="`ec-mx-line-${rowKey}-${sec.service}-${l.state}`">
            <span class="mono">{{ l.identity }}</span>
            <span class="svc-flag" :class="FLAG_CLASS[l.state]"
                  :title="FLAG_TITLE[l.state]">{{ FLAG_LABEL[l.state] }}</span>
          </span>
        </button>
      </div>
      <div v-for="u in sec.uses" :key="u.kind + u.service" class="mxc-use"
           :class="{ 'is-gap': u.kind === 'gap' }">
        <span v-if="u.kind === 'gap'" class="svc-flag red" :title="gapTitle(u)" data-testid="ec-mx-gapflag">待匹配</span>
        <span v-if="u.kind === 'gap' && u.draftMapped" class="mxc-note">草稿里已配,保存后生效</span>
        <!-- 已保存的内容解析到的条目与草稿里的行不一样(草稿改过 / 这一段草稿里没有)才点出条目 -->
        <span v-if="u.kind === 'matched' && !showsIdentity(sec, u)" class="mono">{{ u.identity }}</span>
        <span v-if="u.kind === 'matched'" class="mxc-meta">账户 {{ u.account ?? '取不到账户' }}</span>
        <span v-if="usedBy(u)" class="mxc-meta">{{ usedBy(u) }}</span>
        <button v-if="u.kind === 'gap' && canEdit" type="button" class="svc-link danger"
                :data-testid="`ec-mx-fix-${rowKey}-${u.service}`"
                @click.stop="emit('open', { service: u.service, key: rowKey, fix: true })">补齐</button>
      </div>
    </div>

    <!-- 草稿里没有基础服务、场景在这一格也没用到:验证了 = 无需使用;没验证 = — -->
    <span v-if="!sections.length" class="mxc-none"
          :class="{ 'is-unused': validated }"
          :data-testid="validated ? `ec-mx-none-${rowKey}-${column.key}` : undefined">
      {{ validated ? '无需使用' : '—' }}
    </span>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { MatrixCell, MatrixCellPart, MatrixColumn, MatrixUse, MapState } from '@/utils/exec-config-matrix'
import { participantUsedBy } from '@/utils/participants'

const props = defineProps<{
  cell: MatrixCell
  column: MatrixColumn
  /** 这一行是哪位参与者(testid 与补齐的坐标用) */
  rowKey: string
  /** 验证了场景:格上带场景层 */
  validated: boolean
  /** 有管理权才给「补齐」 */
  canEdit: boolean
}>()

const emit = defineEmits<{
  /** 回编辑器:service = 那一条服务;带 key + fix = 要补这一格 */
  open: [target: { service: string; key?: string; fix?: boolean }]
}>()

const FLAG_LABEL: Record<MapState, string> = {
  direct: '直接', inherited: '继承', overridden: '覆盖', orphaned: '覆盖已失效',
}
const FLAG_CLASS: Record<MapState, string> = {
  direct: 'ink', inherited: 'blue', overridden: 'amber', orphaned: 'red',
}
const FLAG_TITLE: Record<MapState, string> = {
  direct: '身份条目写在这份配置里',
  inherited: '继承自引用的参与者组合(共享的一份)',
  overridden: '本配置对引用组合的差异',
  orphaned: '覆盖已失效:引用的参与者组合里已经没有这个参与者,运行时这一格落缺口',
}

/** 这一列下不止一个基础服务时,格内每段点出是哪个服务 */
const multiService = computed(() => props.column.services.length > 1)

interface Section {
  service: string
  /** 草稿里的那一段;null = 场景带进来的基础服务(草稿里没有) */
  part: MatrixCellPart | null
  uses: MatrixUse[]
}

/** 格内的几段:草稿里的基础服务各一段(按列的顺序);场景用到、草稿里没有的补在后面 */
const sections = computed<Section[]>(() => {
  const uses = props.cell.uses ?? []
  const out: Section[] = props.cell.parts.map((part) => ({
    service: part.service, part, uses: uses.filter((u) => u.service === part.service),
  }))
  for (const u of uses) {
    if (!out.some((s) => s.service === u.service)) {
      out.push({ service: u.service, part: null, uses: uses.filter((x) => x.service === u.service) })
    }
  }
  return out
})

/** 场景层:这一段的基础服务被用到 → 高亮;验证了却没被用到 → 压暗;场景带进来的段都是用到的 */
function secClass(sec: Section): Record<string, boolean> {
  const uses = props.cell.uses
  if (sec.part === null) return { 'is-used': true }
  if (!uses) return {}
  return {
    'is-used': uses.some((u) => u.service === sec.service),
    'is-unused': !uses.some((u) => u.service === sec.service),
  }
}

function usedBy(u: MatrixUse): string {
  return participantUsedBy(u)
}

function gapTitle(u: MatrixUse): string {
  return u.reason === 'override_orphaned'
    ? '覆盖已失效:引用的参与者组合里已经没有这个参与者' : '验证场景用到,已保存的配置里没有映射'
}

/** 这一段的映射行里已经写着这个条目(不必再点一遍) */
function showsIdentity(sec: Section, u: MatrixUse): boolean {
  return sec.part?.lines.some((l) => l.identity === u.identity) ?? false
}

/** 草稿里的一段上没有映射行:验证了场景、场景在这一格没用到**这个基础服务** → 无需使用;
 *  其余 = —(用到了却没配的那一段写「—」,下面挂待匹配)。按基础服务判,不按格判 ——
 *  一个系统多个基础服务时,兄弟服务被用到不该让这一段说不清是「没用上」还是「没配」 */
function idle(service: string): boolean {
  return props.validated && !(props.cell.uses ?? []).some((u) => u.service === service)
}
function idleLabel(service: string): string {
  return idle(service) ? '无需使用' : '—'
}
/** 一列一个基础服务时格就是它,testid 与「草稿里没有基础服务」的格同一个;一列多个时带服务名 */
function idleTestId(service: string): string | undefined {
  if (!idle(service)) return undefined
  return props.column.services.length > 1
    ? `ec-mx-none-${props.rowKey}-${service}` : `ec-mx-none-${props.rowKey}-${props.column.key}`
}
</script>

<style scoped>
.mxc { display: flex; flex-direction: column; gap: 0.25rem; }
.mxc-part {
  display: flex; flex-direction: column; gap: 0.125rem; padding: 0.125rem 0 0.125rem 0.375rem;
  border-left: 2px solid transparent;
}
.mxc-part.is-used { border-left-color: var(--sl-accent); }
.mxc-part.is-unused { opacity: 0.55; }
.mxc-line-row { display: flex; align-items: center; gap: 0.375rem; min-height: 1.25rem; }
.mxc-svc { font-size: 0.6875rem; color: var(--sl-ink-3); white-space: nowrap; }
.mxc-body {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem 0.5rem; flex: 1;
  padding: 0; border: 0; background: none; text-align: left; cursor: pointer;
  font: inherit; color: inherit; min-width: 0;
}
.mxc-body:hover .mono { text-decoration: underline; }
.mxc-line { display: inline-flex; align-items: center; gap: 0.25rem; min-width: 0; }
.mxc-line .mono { font-size: 0.75rem; word-break: break-all; }
.mxc-line.is-orphan .mono { text-decoration: line-through; color: var(--sl-ink-3); }
.mxc-use {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem 0.5rem;
  font-size: 0.6875rem;
}
.mxc-use .mono { font-size: 0.75rem; word-break: break-all; }
.mxc-note { color: var(--sl-warn); }
.mxc-meta { color: var(--sl-ink-3); }
.mxc-none { color: var(--sl-ink-3); font-size: 0.75rem; }
.mxc-none.is-unused { font-style: normal; }
</style>
