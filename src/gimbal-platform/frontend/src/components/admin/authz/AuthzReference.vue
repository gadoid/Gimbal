<!-- AuthzReference.vue — 授权看板第 ① 块:角色能力参照(授权体系第 3 期;
     行为稿 §8.3)。
     四张表:平台三角色 × 能力(表 A)、项目里的主体 × 行为(表 C 的主体矩阵)、
     三类项目 × 能力开关、三类项目 × 行级功能开关。全部读后端参照端点的
     求值结果 —— 这里不判任何权限,只把结果排成表,界面不可能与代码漂移;
     键的人话在 authzText.ts。
     主体矩阵按「不计生命周期,谁能做」回答:格里的四个词是 能做 / 看行
     (资格落在行上,由行级授权条件决定)/ 另需平台能力 / 不能;归档之后
     哪些行为冻结,每个行为键带一列生命周期。最后一列是表 C 原样,给要
     追到规则出处的人看。 -->
<template>
  <div class="authz-ref">
    <p v-if="loading" class="slib-loading">加载中…</p>
    <p v-else-if="failed" class="slib-empty" role="alert" data-testid="authz-ref-failed">
      读取角色能力参照失败,稍后再试。
    </p>

    <template v-else-if="reference">
      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          平台角色 × 能力
          <QTip text="平台能力(表 A):谁持有哪一项。项目里的行为另见下一张表 —— 这里的能力不随项目变化" />
        </h3>
        <table class="slib-table" data-testid="authz-platform">
          <thead>
            <tr>
              <th>能力</th>
              <th v-for="role in reference.platform.roles" :key="role.role" class="c-center">
                {{ platformRoleLabel(role.role) }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="cap in reference.platform.capabilities" :key="cap.name" :data-testid="`authz-cap-${cap.name}`">
              <td>{{ capabilityLabel(cap.name) }}<span class="authz-key">{{ cap.name }}</span></td>
              <td v-for="role in reference.platform.roles" :key="role.role" class="c-center">
                <span :class="cap.roles.includes(role.role) ? 'authz-on' : 'authz-off'">
                  {{ cap.roles.includes(role.role) ? '✓' : '—' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="lib-card authz-sec">
        <div class="authz-h-row">
          <h3 class="authz-h">
            项目里的主体 × 行为
            <QTip text="把各容器的主体形态代进表 C 求值的结果。能做 = 直接命中条件;看行 = 资格落在具体的行上,由行级授权条件决定;另需平台能力 = 这一列的主体差的是平台能力,持相应平台能力的同一主体能做" />
          </h3>
          <div class="authz-kinds" role="radiogroup" aria-label="容器类型">
            <button
              v-for="k in KIND_ORDER"
              :key="k"
              type="button"
              role="radio"
              class="authz-kind"
              :class="{ 'is-on': k === kind }"
              :aria-checked="k === kind"
              :data-testid="`authz-kind-${k}`"
              @click="kind = k"
            >{{ authzKindLabel(k) }}</button>
          </div>
        </div>

        <table class="slib-table authz-matrix" data-testid="authz-matrix">
          <thead>
            <tr>
              <th>行为</th>
              <th>生命周期</th>
              <th v-for="col in matrix.columns" :key="col.id" class="c-center" :title="columnTitle(col)">
                {{ columnLabel(col) }}
              </th>
              <th>条件(表 C 原样)</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="group in groups" :key="group.family">
              <tr class="authz-family">
                <td :colspan="matrix.columns.length + 3">{{ group.family }}</td>
              </tr>
              <tr
                v-for="row in group.rows"
                :key="row.key"
                :data-testid="`authz-behavior-${row.key}`"
              >
                <td>
                  {{ behaviorLabel(row.key) }}
                  <span class="authz-key" :title="`冻结于:${row.frozenIn.join('、') || '无'}`">{{ row.key }}</span>
                </td>
                <td class="muted">{{ lifeLabel(row.life) }}</td>
                <td
                  v-for="col in matrix.columns"
                  :key="col.id"
                  class="c-center"
                  :class="`is-${matrix.cells[row.key]?.[col.id] ?? 'none'}`"
                  :data-testid="`authz-cell-${row.key}-${col.id}`"
                  :title="verdictTitle(matrix.cells[row.key]?.[col.id])"
                >{{ verdictText(matrix.cells[row.key]?.[col.id], row) }}</td>
                <td class="muted authz-cond">{{ cellText(row.cells[kind], reference.vocabulary) }}</td>
              </tr>
            </template>
          </tbody>
        </table>

        <p class="authz-legend" data-testid="authz-legend">
          <span class="authz-on">能做</span>直接命中条件;
          <span class="is-row">看行</span>资格落在具体的行上,行上的按钮读行能力位;
          <span class="is-platform">另需平台能力</span>差的是平台能力;
          <span class="authz-off">不能</span>。
          条件里的词:
          <span v-for="(text, term) in reference.vocabulary" :key="term">{{ term }} = {{ text }};</span>
          带「.」的是平台能力名,括号里是谁持有。
        </p>
      </section>

      <section v-if="rowCaps" class="lib-card authz-sec">
        <div class="authz-h-row">
          <h3 class="authz-h">
            行能力参照(每个按钮谁能按)
            <QTip text="把表 C 上界、表 B 谓词、行级授权条件与类型开关一起代入在线求值引擎(row_caps.bit)的结果。能做 = 活跃状态下恒成立;看条件 = 取决于行状态或本人与该行的关系(见最后一列说明);不能 = 已被上界、条件或开关关闭" />
          </h3>
          <div class="authz-kinds authz-kinds--wrap" role="radiogroup" aria-label="对象类型">
            <button
              v-for="obj in rowCaps.objects"
              :key="obj.objectType"
              type="button"
              role="radio"
              class="authz-kind"
              :class="{ 'is-on': obj.objectType === rowObjType }"
              :aria-checked="obj.objectType === rowObjType"
              :data-testid="`authz-row-obj-${obj.objectType}`"
              @click="rowObjType = obj.objectType"
            >{{ rowObjectLabel(obj.objectType) }}</button>
          </div>
        </div>

        <table v-if="activeRowObj" class="slib-table authz-rowcaps" data-testid="authz-row-caps">
          <thead>
            <tr>
              <th>功能位</th>
              <th>生命周期</th>
              <th
                v-for="col in rowCaps.columns"
                :key="col.id"
                class="c-center"
                :title="rowColumnTitle(col)"
              >{{ rowColumnLabel(col) }}</th>
              <th>条件 / 上界</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="bit in activeRowObj.bits"
              :key="bit.feature"
              :data-testid="`authz-row-bit-${activeRowObj.objectType}-${bit.feature}`"
            >
              <td>
                {{ ROW_FEATURE_LABEL[bit.feature] ?? bit.feature }}
                <span class="authz-key">{{ bit.feature }}</span>
                <span v-if="bit.jwtOnly" class="authz-jwt" title="此功能仅接受网页/JWT 主体,访问令牌不可用">仅 JWT</span>
              </td>
              <td class="muted" :title="bit.frozenIn.length ? `冻结于:${bit.frozenIn.join('、')}` : '不受项目归档冻结'">
                {{ bit.life ? lifeLabel(bit.life) : '不限' }}
              </td>
              <td
                v-for="col in rowCaps.columns"
                :key="col.id"
                class="c-center"
                :class="`is-${bit.cells[col.id] ?? 'none'}`"
                :data-testid="`authz-rcell-${activeRowObj.objectType}-${bit.feature}-${col.id}`"
                :title="bit.cells[col.id] === 'cond' ? rowConditionSummary(bit, rowCaps.factLabels) : undefined"
              >{{ rowVerdictText(bit.cells[col.id]) }}</td>
              <td class="muted authz-cond">
                <span v-if="bit.conditions.length">{{ rowConditionSummary(bit, rowCaps.factLabels) }}</span>
                <span class="authz-bound">
                  {{ bit.bound ? `上界:${behaviorLabel(bit.bound)}` : '无项目级上界' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>

        <p class="authz-legend" data-testid="authz-row-caps-legend">
          <span class="authz-on">能做</span>活跃状态下直接可用;
          <span class="is-cond">看条件</span>取决于具体行状态或本人与该行的关系;
          <span class="authz-off">不能</span>。
          按进行中项目、未吊销令牌、待审批申请、未软删模板求值(归档冻结见「生命周期」列)。
          <span v-if="activeRowObj?.tokenNarrowing">
            访问令牌主体另受收窄:{{ rowCaps.factLabels[activeRowObj.tokenNarrowing] ?? activeRowObj.tokenNarrowing }}。
          </span>
        </p>
      </section>

      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          三类项目 × 能力开关
          <QTip text="某一类项目里有没有这个功能面。开 / 关好理解;不适用 = 这类容器根本没有这个面(比如公共库没有项目令牌)" />
        </h3>
        <table class="slib-table" data-testid="authz-switches">
          <thead>
            <tr>
              <th>能力</th>
              <th v-for="k in reference.switches.kinds" :key="k" class="c-center">{{ authzKindLabel(k) }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="cap in reference.switches.capabilities" :key="cap.name">
              <td>{{ containerCapabilityLabel(cap.name) }}<span class="authz-key">{{ cap.name }}</span></td>
              <td
                v-for="k in reference.switches.kinds"
                :key="k"
                class="c-center"
                :class="switchClass(cap.kinds[k])"
              >{{ switchLabel(cap.kinds[k]) }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          三类项目 × 行级功能开关
          <QTip text="逐位的开关:某一类对象上的哪一项功能,在哪类项目里开放。只管这一项出不出现;出了之后行上谁能不能做,另由表 B 与表 C 判" />
        </h3>
        <table class="slib-table" data-testid="authz-row-features">
          <thead>
            <tr>
              <th>功能</th>
              <th v-for="k in reference.switches.kinds" :key="k" class="c-center">{{ authzKindLabel(k) }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in reference.switches.rowFeatures" :key="`${row.objectType}.${row.feature}`">
              <td>{{ rowFeatureText(row.objectType, row.feature) }}<span class="authz-key">{{ row.objectType }}.{{ row.feature }}</span></td>
              <td
                v-for="k in reference.switches.kinds"
                :key="k"
                class="c-center"
                :class="switchClass(row.kinds[k])"
              >{{ switchLabel(row.kinds[k]) }}</td>
            </tr>
          </tbody>
        </table>
        <p class="authz-legend" data-testid="authz-row-types">
          整类随模块开关的对象类型(每个位跟着括号里的能力开关):
          <span v-for="row in reference.switches.rowTypes" :key="row.objectType" class="authz-rowtype">
            {{ rowObjectLabel(row.objectType) }}(← {{ containerCapabilityLabel(row.capability) }})
          </span>。
        </p>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getAuthzReference, type AuthzKind, type AuthzReference } from '@/api/adminAuthz'
import QTip from '@/components/scenario-lib/QTip.vue'
import { containerCapabilityLabel } from '@/utils/capabilityText'
import { platformRoleLabel } from '@/utils/platformRole'
import {
  ROW_FEATURE_LABEL, authzKindLabel, behaviorLabel, capabilityLabel, cellText, columnLabel,
  columnTitle, groupBehaviors, lifeLabel, rowColumnLabel, rowColumnTitle,
  rowConditionSummary, rowFeatureText, rowObjectLabel, rowVerdictText, switchLabel,
  verdictText, verdictTitle,
} from '../authzText'

/** 矩阵的容器切换顺序:普通项目在最前(日常最常问的那张) */
const KIND_ORDER: readonly AuthzKind[] = ['normal', 'private', 'public']

const reference = ref<AuthzReference | null>(null)
const loading = ref(true)
const failed = ref(false)
const kind = ref<AuthzKind>('normal')
const rowObjType = ref('scenario')

const matrix = computed(() => reference.value?.behaviors.matrices[kind.value] ?? { columns: [], cells: {} })
const groups = computed(() => groupBehaviors(reference.value?.behaviors.table ?? []))
const rowCaps = computed(() => reference.value?.rowCapabilities ?? null)
const activeRowObj = computed(() => {
  const objs = rowCaps.value?.objects ?? []
  return objs.find((o) => o.objectType === rowObjType.value) ?? objs[0] ?? null
})

function switchClass(on: boolean | null): string {
  return on === true ? 'authz-on' : (on === false ? 'authz-off' : 'authz-na')
}

onMounted(async () => {
  try {
    reference.value = await getAuthzReference()
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.authz-ref { display: flex; flex-direction: column; gap: 0.75rem; padding: 0.25rem; }
.authz-sec { padding: 0.875rem 1rem; }
.authz-h { margin: 0 0 0.625rem; font-size: 0.875rem; font-weight: 600; display: flex; align-items: center; gap: 0.375rem; }
.authz-h-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem; margin-bottom: 0.625rem; }
.authz-h-row .authz-h { margin: 0; }
.authz-kinds { display: inline-flex; gap: 0.125rem; padding: 0.125rem; border-radius: 0.5rem; background: var(--soft-neutral-bg); }
.authz-kinds--wrap { flex-wrap: wrap; }
.authz-kind {
  border: 0; background: transparent; cursor: pointer;
  padding: 0.1875rem 0.625rem; border-radius: 0.375rem;
  font-size: 0.71875rem; color: var(--proof-muted);
}
.authz-kind:hover { color: var(--sl-accent); }
.authz-kind.is-on { background: var(--c-surface); color: var(--sl-accent); font-weight: 600; }
.authz-key {
  margin-left: 0.375rem;
  font-family: ui-monospace, monospace; font-size: 0.65625rem;
  color: var(--color-text-tertiary);
}
.authz-matrix .authz-family td {
  padding: 0.375rem 0.75rem;
  font-size: 0.6875rem; font-weight: 600; letter-spacing: 0.06em;
  color: var(--sl-th-ink); background: color-mix(in srgb, var(--sl-th-bg) 55%, transparent);
}
.authz-cond { font-size: 0.71875rem; }
.authz-on { color: var(--sl-ok); font-weight: 600; }
.authz-off { color: var(--color-text-tertiary); }
.authz-na { color: var(--color-text-tertiary); font-style: italic; }
.is-row, .is-cond { color: var(--sl-accent); }
.is-platform { color: var(--proof-warn, #b7791f); }
.is-yes { color: var(--sl-ok); font-weight: 600; }
.is-no { color: var(--color-text-tertiary); }
.is-none { color: var(--color-text-tertiary); }
.authz-jwt {
  margin-left: 0.375rem; padding: 0.0625rem 0.3125rem; border-radius: 0.25rem;
  font-size: 0.625rem; font-weight: 600;
  color: var(--proof-warn, #b7791f);
  background: color-mix(in srgb, var(--proof-warn, #b7791f) 14%, transparent);
}
.authz-bound { display: inline-block; margin-left: 0.375rem; color: var(--color-text-tertiary); }
.authz-legend { margin: 0.75rem 0 0; font-size: 0.71875rem; color: var(--proof-text); line-height: 1.7; }
.authz-rowtype { margin-right: 0.5rem; white-space: nowrap; }
.muted { color: var(--color-text-secondary); }
</style>
