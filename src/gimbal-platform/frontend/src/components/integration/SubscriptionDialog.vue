<!-- SubscriptionDialog.vue — 订阅知情确认弹窗(个人侧方案 §2 W0a③/W2)。
     打开即取 subscription-summary:将以我的凭证执行的步骤(非只读
     高亮)、所需凭证别名、服务地址、数据集归属、周期;确认后才调用
     subscribe(重新确认 = 同一入口,后端刷新指纹并恢复调度)。
     页面稿 P14(迁移 0085):重新确认时并行取订阅比对,顶部先列
     「与你上次确认相比变了哪几项」;首订 / 读不到不画。 -->
<template>
  <div v-if="open" class="sub-mask" data-testid="sub-dialog" @click.self="$emit('close')">
    <div role="dialog" aria-labelledby="sub-title" class="sub-dialog">
      <h2 id="sub-title">订阅确认 — 以你的凭证执行</h2>

      <!-- 页面稿 P14:重新确认时先说清「与你上次确认相比变了哪几项」
           (订阅比对读面,与摘要并行取;首订 / 读不到不画,不影响确认) -->
      <div v-if="changedLines.length" class="sub-changed" data-testid="sub-changed">
        <p class="sub-changed-title">与你上次确认相比,有 {{ changedLines.length }} 项变了:</p>
        <ul class="sub-changed-list">
          <li v-for="l in changedLines" :key="l">{{ l }}</li>
        </ul>
      </div>
      <p v-else-if="compareUnresolved" class="sub-hint" data-testid="sub-unresolved">
        当前条件算不出来(场景缺失或装载故障),请核对下面的摘要后确认。
      </p>
      <p v-else-if="compareLegacy" class="sub-hint" data-testid="sub-unrecorded">
        这条订阅是旧版本确认的,没有分项记录;本次确认后会逐项记录。
      </p>
      <!-- 比对读面读不到(评审 P2):增强面,不阻塞确认 —— 但要说一声,没列差异不等于没变 -->
      <p v-if="compareUnavailable" class="sub-hint" data-testid="sub-compare-unavailable">
        订阅比对读不到 —— 这次没有列「与你上次确认相比变了哪几项」,不等于没变:请逐项核对下面的摘要再确认。
      </p>

      <div v-if="loading" class="sub-hint">加载执行内容摘要…</div>
      <template v-else-if="summary">
        <p class="sub-hint">
          订阅后,以下内容将<b>以你的凭证</b>按周期自动执行;
          模板主人后续修改(场景/方案/数据集/周期/服务地址)会先暂停等你重新确认。
        </p>

        <h3>执行步骤</h3>
        <table class="sub-table" data-testid="sub-steps">
          <thead><tr><th>服务</th><th>方法</th><th>路径</th><th>读写</th></tr></thead>
          <tbody>
            <tr v-for="(s, i) in summary.steps" :key="i">
              <td class="mono">{{ s.service }}</td>
              <td class="mono">{{ s.method }}</td>
              <td class="mono sub-path">{{ s.path }}</td>
              <td>
                <span class="sub-rw" :class="s.readonly ? 'ro' : 'rw'" data-testid="sub-rw">
                  {{ s.readonly ? '读' : '写' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>

        <p class="sub-hint" data-testid="sub-aliases">
          所需凭证别名:<b>{{ summary.authAliases.length ? summary.authAliases.join('、') : '无(匿名调用)' }}</b>
          <template v-if="summary.authAliases.length">
            — 须在「我的凭证」配置<b>同名</b>别名,缺任一项实例会停在「缺凭证」
          </template>
        </p>
        <p class="sub-hint" data-testid="sub-urls">
          服务地址:<span v-if="Object.keys(summary.baseUrls).length" class="mono">
            {{ Object.entries(summary.baseUrls).map(([s, u]) => `${s}→${u}`).join(';') }}
          </span><template v-else>按场景/方案声明</template>
          (地址来自全局服务别名,执行前会与订阅时核对)
        </p>
        <p class="sub-hint" data-testid="sub-dataset">
          数据集:{{ summary.datasetName ? `${summary.datasetName}(模板主人提供首行值)` : '未选择' }};
          周期:{{ summary.cron }}
        </p>
        <!-- authz M2a S8:普通项目模板可选凭证来源(项目集成默认项目凭证) -->
        <div v-if="projectCredentialsAvailable" class="sub-src">
          <label class="sub-hint">
            凭证来源:
            <select v-model="credSource" data-testid="sub-cred-source">
              <option value="project">项目凭证(项目管理员维护,不可见明文)</option>
              <option value="personal">个人凭证(我的账户池)</option>
            </select>
          </label>
        </div>
        <!-- 0072(计划切片 2):执行配置绑定 —— 显式选个人/项目配置,或
             缺省走模板项目默认;改选后重取摘要(指纹含配置投影+版本) -->
        <div v-if="(summary.execConfigOptions ?? []).length" class="sub-src">
          <label class="sub-hint">
            执行配置:
            <select v-model="execConfigId" data-testid="sub-exec-config" @change="crossEnvNote = null">
              <option :value="null">
                未显式绑定{{ summary.execConfig ? `(现按默认「${summary.execConfig.name}」解析)` : '(无项目默认,零配置执行)' }}
              </option>
              <option v-for="o in summary.execConfigOptions" :key="o.id" :value="o.id">
                {{ o.name }}({{ o.scope === 'user' ? '个人' : '项目' }}
                · v{{ o.revision }}{{ o.isDefault ? ' · 默认' : '' }})
              </option>
            </select>
          </label>
        </div>
        <!-- 第十二份评审:跨环境换用在确认面拦 —— 摘要 / 预览给的原因,
             有原因就不能确认(集成订阅暂不支持跨环境换用) -->
        <p v-if="crossEnvNote" class="sub-err" data-testid="sub-cross-env">{{ crossEnvNote }}</p>
      </template>
      <!-- 独立渲染(不挂 summary 的 else-if 链):409 重拉摘要后摘要与
           「请重新核对」提示需同时可见 -->
      <p v-if="errText" class="sub-err" data-testid="sub-err">{{ errText }}</p>

      <div class="sub-acts">
        <button type="button" class="sub-ghost" @click="$emit('close')">取消</button>
        <button
          type="button" class="sub-primary" data-testid="sub-confirm"
          :disabled="loading || confirming || !summary || !!crossEnvNote"
          @click="confirm"
        >{{ confirming ? '确认中…' : '确认订阅' }}</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  fetchSubscriptionCompare, fetchSubscriptionSummary,
  previewSubscriptionConfirmation,
  subscribeIntegrationTask, integrationErr, integrationErrCode,
  type SubscriptionConfirmation, type SubscriptionCompare,
  type SubscriptionSummary,
} from '@/api/integration'
import { consentChangeLine } from '@/utils/consentBlocks'
import { toast } from '@/utils/toast'

const props = defineProps<{
  open: boolean
  taskId: number
  /** authz M2a S8:普通项目模板 = true(可选项目凭证;缺省项目来源) */
  projectCredentialsAvailable?: boolean
}>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'done'): void }>()

const summary = ref<SubscriptionSummary | null>(null)
/** 页面稿 P14:本人在这模板上的订阅比对(已订阅才有内容;读不到 = null) */
const compare = ref<SubscriptionCompare | null>(null)
const changedLines = computed(() => (compare.value?.subscribed
  ? (compare.value.blocks ?? [])
    .filter((b) => b.state === 'changed')
    .map((b) => consentChangeLine(b, b.key))
  : []))
const compareUnresolved = computed(() =>
  !!compare.value?.subscribed && compare.value.current != null
  && !compare.value.current.resolvable)
const compareLegacy = computed(() =>
  !!compare.value?.subscribed && !compare.value.recorded && compare.value.matches)
/** S8:凭证来源(随摘要回显的确认值初始化;重新订阅可切换) */
const credSource = ref<'personal' | 'project'>('project')
/** 0072:执行配置绑定(随摘要回显初始化;null = 未显式走项目默认) */
const execConfigId = ref<number | null>(null)
const loading = ref(false)
const confirming = ref(false)
const errText = ref('')
/** 跨环境换用(第十二份评审):摘要 / 预览给的原因,有原因就不能确认。
 *  它属于「当前选中的执行配置」—— 改选后清掉,确认时按新选择重新预览
 *  (只改凭证来源不动配置时不清:原因与凭证来源无关)。 */
const crossEnvNote = ref<string | null>(null)

/** 摘要与比对各带序号:同一个弹窗实例会服务多个任务(宿主换 taskId 不重
 *  挂载),关掉再开 / 换任务之后,上一个任务晚到的回包不落 —— 不把 A 的摘要
 *  或「变了哪几项」画进 B 的确认面(确认本身另有服务端 expectedFingerprint
 *  兜底,这里管的是核对面上看到的是不是当前任务的)。 */
let summarySeq = 0
let compareSeq = 0

async function loadSummary(): Promise<void> {
  const my = ++summarySeq
  const taskId = props.taskId
  summary.value = null
  errText.value = ''
  crossEnvNote.value = null
  loading.value = true
  try {
    const got = await fetchSubscriptionSummary(taskId)
    if (my !== summarySeq) return
    summary.value = got
    // 0071:回显是 DTO 形态(personal|project)—— 编辑前与回显一致
    const echoed = got.confirmation.credentialSource
    credSource.value = echoed === 'project' ? 'project' : 'personal'
    // 0072:绑定回显(未显式 = null)
    execConfigId.value = got.confirmation.execConfigId ?? null
    crossEnvNote.value = got.crossEnvSwap ?? null
  } catch (e) {
    if (my !== summarySeq) return
    errText.value = integrationErr(e)
  } finally {
    if (my === summarySeq) loading.value = false
  }
}

/** 比对这次没取到 = 真(读面不可达 / 403 / 5xx):不画清单,但明说一声 ——
 *  没列差异不等于没变(评审 P2)。 */
const compareUnavailable = ref(false)

/** 订阅比对与摘要并行取、互不牵连:读不到就不画清单,确认照常(增强)。
 *  回「这一次有没有取到」(撞 409 重取时据此换提示)。 */
async function loadCompare(): Promise<boolean> {
  const my = ++compareSeq
  const taskId = props.taskId
  compare.value = null
  compareUnavailable.value = false
  try {
    const got = await fetchSubscriptionCompare(taskId)
    if (my !== compareSeq) return false
    compare.value = got
    return true
  } catch {
    if (my === compareSeq) compareUnavailable.value = true
    return false
  }
}

watch(() => props.open, (v) => {
  if (v && props.taskId) {
    void loadSummary()
    void loadCompare()
  } else {
    // 关掉:在途的回包不再落(重开时重新取)
    summarySeq += 1
    compareSeq += 1
  }
})

async function confirm(): Promise<void> {
  if (!summary.value || crossEnvNote.value) return   // 确认按钮本就禁用,守卫兜底
  confirming.value = true
  try {
    // 0071:单次提交确认 DTO 与 expectedFingerprint —— 凭证来源是
    // 七项确认输入之一,编辑后(与回显不一致)先带 DTO 重取摘要
    // (POST preview)拿新指纹;摘要之后内容又变会 409 consent_stale,
    // 重拉摘要重新核对。0072:执行配置绑定同律 —— 改选(含改回未显式)
    // 后指纹含新配置投影+版本,同样先 preview。
    const base = summary.value.confirmation
    const confirmation: SubscriptionConfirmation = {
      ...(props.projectCredentialsAvailable
        ? { ...base, credentialSource: credSource.value }
        : base),
      execConfigId: execConfigId.value,
    }
    let expected = summary.value.fingerprint
    if (confirmation.credentialSource !== base.credentialSource
        || (confirmation.execConfigId ?? null)
          !== (base.execConfigId ?? null)) {
      const preview = await previewSubscriptionConfirmation(
        props.taskId, confirmation)
      expected = preview.fingerprint
      // 第十二份评审:预览说改选的这份配置换用跨环境 → 显示原因、不提交
      // (走到预览时原因必已清掉:改选配置即清,只改凭证来源时按钮本就禁用)
      if (preview.crossEnvSwap) {
        crossEnvNote.value = preview.crossEnvSwap
        return
      }
    }
    await subscribeIntegrationTask(props.taskId, confirmation, expected)
    toast.success('已订阅 — 内容已确认,按周期执行')
    emit('done')
    emit('close')
  } catch (e) {
    if (integrationErrCode(e) === 'consent_stale') {
      // 摘要与**比对**同步重取(评审 P2):顶部的「变了哪几项」是按上一份输入
      // 算的,只刷新摘要它就留着旧的。loadSummary 会清 errText,提示放它之后
      const compared = (await Promise.all([loadSummary(), loadCompare()]))[1]
      errText.value = compared
        ? '模板内容已变更,已刷新摘要 — 请重新核对后确认'
        : '模板内容已变更,已刷新摘要 — 比对读不到,上面没有列差异不等于没变,请逐项核对后确认'
    } else {
      errText.value = integrationErr(e)
    }
  } finally {
    confirming.value = false
  }
}
</script>

<style scoped>
.sub-mask {
  position: fixed; inset: 0; z-index: 60; display: flex;
  align-items: center; justify-content: center;
  background: rgb(15 23 42 / 45%);
}
.sub-dialog {
  width: min(35rem, 92vw); max-height: 86vh; overflow: auto;
  background: var(--c-surface); border-radius: 0.75rem; padding: 1.125rem 1.25rem;
  display: flex; flex-direction: column; gap: 0.625rem;
  box-shadow: 0 18px 50px rgb(15 23 42 / 25%);
}
.sub-dialog h2 { margin: 0; font-size: 1rem; }
.sub-dialog h3 { margin: 0.25rem 0 0; font-size: 0.8125rem; color: var(--proof-text); }
.sub-hint { margin: 0; font-size: 0.75rem; color: var(--proof-muted); line-height: 1.7; }
.sub-err { margin: 0; font-size: 0.78125rem; color: var(--sl-bad); }
/* 页面稿 P14:重新确认时的「变了哪几项」清单(琥珀,与详情页暂停横幅同色系) */
.sub-changed {
  margin: 0; padding: 0.5rem 0.75rem; border-radius: 0.5rem;
  background: var(--proof-warning-bg); border: 1px solid rgb(var(--proof-rgb-warning) / 0.4);
}
.sub-changed-title { margin: 0; font-size: 0.78125rem; font-weight: 600; color: var(--sl-warn); }
.sub-changed-list {
  margin: 0.25rem 0 0; padding-left: 1.1rem; font-size: 0.75rem;
  color: var(--proof-text); line-height: 1.7;
}
.sub-table { width: 100%; border-collapse: collapse; font-size: 0.75rem; }
.sub-table th, .sub-table td {
  text-align: left; padding: 0.25rem 0.5rem; border-bottom: 1px solid var(--proof-border);
}
.sub-path { max-width: 12.5rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sub-rw {
  font-size: 0.65625rem; padding: 0.0625rem 0.4375rem; border-radius: 62.4375rem;
  border: 1px solid; white-space: nowrap;
}
.sub-rw.rw { color: var(--proof-failed); background: rgb(var(--proof-rgb-failed) / 10%); border-color: rgb(var(--proof-rgb-failed) / 35%); font-weight: 600; }
.sub-rw.ro { color: var(--proof-muted); background: rgb(var(--proof-rgb-muted) / 8%); border-color: rgb(var(--proof-rgb-muted) / 30%); }
.sub-src { margin: 0.625rem 0 0; }
.sub-src select {
  margin-left: 0.375rem; padding: 0.25rem 0.5rem; border-radius: 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-muted) / 30%); font-size: 0.75rem;
}
.sub-acts { display: flex; justify-content: flex-end; gap: 0.5rem; }
.sub-ghost, .sub-primary {
  font-size: 0.8125rem; padding: 0.375rem 1rem; border-radius: 0.5rem; cursor: pointer;
}
.sub-ghost { background: none; border: 1px solid var(--proof-control-border); color: var(--proof-muted); }
.sub-primary {
  color: var(--proof-on-primary); background: var(--accent); border: none;
}
.sub-primary:disabled { opacity: .5; cursor: not-allowed; }
</style>
