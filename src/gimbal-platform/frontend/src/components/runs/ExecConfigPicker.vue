<!--
  ExecConfigPicker.vue — 执行配置选择器(执行配置分层②;第三步第二片起
  执行器启动条与编排页运行弹窗共用,台账 §3.141)。

  纯展示组件:选项与值都由宿主给,自己不取数、不拼请求。
  * 值 = ''(跟随):请求不带两个键,后端按「方案固定 > 项目默认」解析;
    所选方案固定了执行配置时,这一项的文案是「跟随方案固定 · 某某」并
    多出一项「跟随项目默认」(值 project_default,压过固定);
  * 值 = 配置行 id:请求带 execConfigId(显式选定 —— 那一行的换用、圈定、
    carry 都生效)。项目配置与我的配置分组列出;项目配置的清单由宿主按
    场景所属项目取(执行器此前只列个人配置,页面稿 P07 的口径是两类都列)。
  原生 select:执行器启动条的 testid / id 与样式类沿用,外部用法不变。
-->
<template>
  <select
    :id="inputId"
    class="exec-cfg-select"
    :data-testid="testid"
    :disabled="disabled"
    v-model="model"
    @change="resyncLater"
  >
    <option value="">{{ followText }}</option>
    <!-- 「跟随项目默认」项:方案固定了才有意义(压过固定)。选了它之后换到
         没固定的方案时仍留着这一项(此时与「跟随」同义)—— 值是执行级的
         选择,不静默改写;换回固定的方案时还是用户选的这一项 -->
    <option
      v-if="pinned || model === EXEC_CHOICE_PROJECT_DEFAULT"
      :value="EXEC_CHOICE_PROJECT_DEFAULT"
    >
      {{ pinned ? '跟随项目默认(不用方案固定的配置)' : followLabel }}
    </option>
    <option v-if="missing" :value="model" disabled>
      配置 #{{ model }}(不在清单里,可能已删除或无权查看)
    </option>
    <optgroup v-if="project.length" label="项目配置">
      <option v-for="c in project" :key="`p-${c.id}`" :value="String(c.id)">
        {{ c.name }}{{ c.isDefault ? '(项目默认)' : '' }}
      </option>
    </optgroup>
    <optgroup v-if="personal.length" label="我的配置">
      <option v-for="c in personal" :key="`u-${c.id}`" :value="String(c.id)">
        {{ c.name }}{{ c.isDefault ? '(默认)' : '' }}
      </option>
    </optgroup>
  </select>
</template>

<script setup lang="ts">
import { computed, nextTick } from 'vue'
import type { ExecConfigRow } from '@/api/execConfigs'
import { EXEC_CHOICE_PROJECT_DEFAULT, type ExecChoice } from '@/utils/run-precheck'

const props = withDefaults(defineProps<{
  /** 本人个人配置(个人面清单) */
  personal?: ExecConfigRow[]
  /** 场景所属项目的项目配置(宿主按场景取;取不到给空) */
  project?: ExecConfigRow[]
  /** 所选方案固定的执行配置(Q04);null = 方案没固定 */
  pinned?: { id: number; name: string } | null
  /** 「跟随」那一项在不固定时的文案(执行器沿用「(默认链)」) */
  followLabel?: string
  disabled?: boolean
  inputId?: string
  testid?: string
}>(), {
  personal: () => [],
  project: () => [],
  pinned: null,
  followLabel: '跟随项目默认',
  disabled: false,
  inputId: undefined,
  testid: 'exec-config-picker',
})

const model = defineModel<ExecChoice>({ required: true })

/** 宿主可能不接这次改选(切换执行配置前有确认,取消 = 保持原值;改造计划 S09 评审项):
 *  useModel 在宿主给了 modelValue 时只发 update、不改本地值,而原生 select 已经显示成
 *  新选的那一项 —— 下一拍把显示拨回宿主的值。宿主接了(哪怕晚一点,过了试算与确认)
 *  会照常渲染成新值 */
function resyncLater(e: Event): void {
  const el = e.target as HTMLSelectElement
  void nextTick(() => { if (el.value !== model.value) el.value = model.value })
}

const followText = computed(() =>
  props.pinned ? `跟随方案固定 · ${props.pinned.name}` : props.followLabel)

/** 选中的行不在两份清单里(已删、或换了归属):留一个不可选的占位,
 *  不让下拉显示成空白 —— 用户看得见「选着一个取不到的配置」 */
const missing = computed(() => {
  const v = model.value
  if (!v || v === EXEC_CHOICE_PROJECT_DEFAULT) return false
  const id = Number(v)
  return !(props.personal.some((c) => c.id === id)
    || props.project.some((c) => c.id === id))
})
</script>

<style scoped>
.exec-cfg-select {
  max-width: 11.25rem; padding: 0.1875rem 0.375rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface); color: var(--sl-ink);
}
.exec-cfg-select:disabled { color: var(--proof-muted); background: #F3F5F8; }
</style>
