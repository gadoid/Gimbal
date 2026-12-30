<!-- ProjectWorkingBar.vue — 项目页顶部的工作选择栏(改造计划 S06,2026-12-30;
     收敛稿 §1「当前工作选择」、§2.2)。

     工作选择 = 这个用户在这个项目里「按哪套执行配置做交互式的事」:跟随项目默认,
     或显式选定一套(项目配置 / 我的配置)。只存引用(stores/project:按用户 + 项目记在
     本标签页,刷新可恢复、重登回到跟随默认);**切换只在这里** —— 项目外的三个
     宿主(编排页调试条 / 方案工作台 / 执行器启动条)读它当初值,那里的改选是本次 /
     本批的临时改选,不写回。只影响新的交互:不改别人的默认值,不动排队 / 订阅 / 旧执行。
     选择器直接绑 store(读写),旁边一行写明现在跟的是哪一套(utils/run-precheck 的
     workingChoiceLabel):「跟随项目默认 · 北京标准回归」/「我选的配置 · 上海标准回归」。
     凭证池与实际环境在这里定不下来 —— 池在发起入口选,环境按生效身份的标签解析。
     清单:个人面 + 本项目的项目配置(选择器的两组);项目配置读不到(能力关 / 读失败)
     → 那一组为空,不挡切换。显式选中的行后来删了 / 失权,选择器按既有口径显示
     「不在清单里」,后端照拒。 -->
<template>
  <div class="pwb" data-testid="prj-working-bar">
    <span class="pwb-label">工作配置</span>
    <ExecConfigPicker
      v-model="choice"
      testid="prj-working-choice"
      :personal="personal"
      :project="project"
    />
    <span class="pwb-summary" data-testid="prj-working-summary">{{ summary }}</span>
    <QTip :text="TIP" />
    <router-link class="pwb-manage" :to="manageTo" data-testid="prj-working-manage">管理执行配置 ↗</router-link>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { listExecConfigs, listProjectExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import { useProjectStore } from '@/stores/project'
import { modulePath } from '@/router/projectModules'
import { workingChoiceLabel, type ExecChoice } from '@/utils/run-precheck'
import type { ProjectContext } from '@/api/projects'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import QTip from '@/components/scenario-lib/QTip.vue'

const props = defineProps<{ context: ProjectContext }>()

const TIP = '工作配置 = 你在这个项目里做交互式的事(编排、取数、调试、发起)时按哪一套执行配置:跟随项目默认,或自己选定一套项目配置 / 我的配置。只记你自己、只在这个项目、只在这个标签页(刷新还在,重新登录回到跟随项目默认);不改项目的默认值,也不影响别人的执行、已排队的任务、订阅和历史记录。\n\n在这里切换后,编排页、方案工作台、执行器打开时都按它来;那三处仍可临时改选,只对本次 / 本批生效。\n\n凭证池在发起处选,实际环境按生效身份的标签解析,所以这里不显示。'

const store = useProjectStore()
const projectId = computed(() => props.context.id)

// ── 两份清单(选择器的两组;读失败 = 那一组为空,不挡切换)──────────────
const personal = ref<ExecConfigRow[]>([])
const project = ref<ExecConfigRow[]>([])
let seq = 0
async function load(): Promise<void> {
  const mine = ++seq
  project.value = []
  personal.value = []
  try {
    const rows = await listProjectExecConfigs(projectId.value)
    if (mine === seq) project.value = rows
  } catch { /* 能力关 / 读失败 → 该组为空 */ }
  try {
    const rows = await listExecConfigs()
    if (mine === seq) personal.value = rows
  } catch { /* 个人面不可达 → 该组为空 */ }
}
onMounted(() => { void load() })

// ── 工作选择:读写都走 store(授权请求成功前读不到 = 渲染成跟随)────────
const choice = computed<ExecChoice>({
  get: () => store.workingChoiceOf(projectId.value),
  set: (v) => store.setWorkingChoice(projectId.value, v),
})
const summary = computed(() =>
  workingChoiceLabel(choice.value, { personal: personal.value, project: project.value }))

/** 「管理」的去处:项目配置页签(有项目执行配置能力)或个人配置页 */
const manageTo = computed(() => (
  props.context.capabilities['project_exec_config'] === true
    ? { path: modulePath(projectId.value, 'exec-configs'), query: { tab: 'exec' } }
    : { path: '/profile/exec-configs' }
))
</script>

<style scoped>
.pwb {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
  padding: 0.4375rem 0.875rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  font-size: 0.8125rem;
  color: var(--sl-ink-2);
}
.pwb-label { font-weight: 600; color: var(--sl-ink); }
.pwb-summary { color: var(--sl-ink-2); }
.pwb-manage {
  margin-left: auto;
  color: var(--sl-accent);
  text-decoration: none;
  font-size: 0.78125rem;
}
.pwb-manage:hover { text-decoration: underline; }
</style>
