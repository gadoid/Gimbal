<script setup lang="ts">
/** 方案工作台 · 执行配置区(第三步第二片 Q04;台账 §3.141):把一份执行配置
 *  固定到方案上。纯展示组件:值进 v-model、清单自取;持久化归壳(draft 的
 *  execConfigId 随方案「保存」整包 PUT —— null / 缺键 = 取消固定)。
 *
 *  选择器与运行弹窗、执行器启动条是同一个(components/runs/ExecConfigPicker);
 *  首项在这里读作「不固定（跟项目默认）」。能固定的只有本人的个人配置与
 *  场景所属项目的项目配置(与后端写面校验同口径;别的行后端 422)。清单
 *  取不到只是没有名字可选(占位按 id 点名),不阻塞 —— 但选不了新行。 */
import { computed, onMounted, ref, watch } from 'vue'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import { listExecConfigs, listProjectExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import type { ExecChoice } from '@/utils/run-precheck'

const props = withDefaults(defineProps<{
  /** 方案固定的执行配置行 id;null = 不固定 */
  modelValue: number | null
  /** 场景所属项目(项目配置只能固定本项目的);null = 没有项目行可列 */
  projectId?: number | null
  /** 场景所属项目是不是**共享的**(协作 / 公共):宿主从已取的项目上下文传
   *  下来,这里不另发请求。个人场景的缺省归属是本人的私有空间(也带
   *  projectId),那里没有别的执行人 —— 固定个人配置是常态,不提示。 */
  shared?: boolean
  disabled?: boolean
}>(), { projectId: null, shared: false, disabled: false })

const emit = defineEmits<{ 'update:modelValue': [v: number | null] }>()

const personal = ref<ExecConfigRow[]>([])
const project = ref<ExecConfigRow[]>([])
async function load(): Promise<void> {
  personal.value = []
  project.value = []
  try { personal.value = await listExecConfigs() } catch { /* 个人面不可达 → 该组为空 */ }
  if (props.projectId != null) {
    try { project.value = await listProjectExecConfigs(props.projectId) } catch { /* 非成员 / 不可达 → 该组为空 */ }
  }
}
onMounted(() => { void load() })
watch(() => props.projectId, () => { void load() })

/** 行 id ↔ 选择器的值('' = 不固定;其余 = 行 id 的串)。这一区没有
 *  「压过固定」那一项(值 project_default 不会出现在这里),非正整数一律读作不固定 */
const choice = computed<ExecChoice>({
  get: () => props.modelValue == null ? '' : String(props.modelValue),
  set: (c) => {
    const id = c === '' ? null : Number(c)
    emit('update:modelValue', Number.isInteger(id) && (id ?? 0) > 0 ? id : null)
  },
})

/** Q05(v0.43 ⑤,P05 切片一):**共享**方案固定了**个人**配置 → 提示。个人
 *  配置仅实际执行主体本人可显式选用(services/exec_config.py 的行解析同
 *  口径),其他执行人解析不到它 —— 预检与派发都拒(exec_config_not_found),
 *  不是回落到各自的默认(2026-12-26 评审 P2-05:提示曾写成后者);要人人
 *  都用同一套,固定项目配置(可先在运行弹窗「另存为项目配置」)。是否共享由宿主按项目种类传入 —— 私有
 *  空间里固定个人配置是常态,不提示(自评审整改,台账 §3.169)。 */
const pinningPersonal = computed(() =>
  props.shared && props.modelValue != null
  && personal.value.some((c) => c.id === props.modelValue))
</script>

<template>
  <section class="wb-section" data-testid="scheme-exec-config-section">
    <header class="zone-head">
      <span class="zone-name">执行配置</span>
      <span class="zone-spacer"></span>
      <span class="zone-hint">固定后,按这个方案的运行都用这一套</span>
    </header>
    <div class="pin-row">
      <label for="scheme-exec-config">固定执行配置</label>
      <ExecConfigPicker
        v-model="choice"
        input-id="scheme-exec-config"
        testid="scheme-exec-config"
        follow-label="不固定（跟项目默认）"
        :personal="personal"
        :project="project"
        :disabled="disabled"
      />
    </div>
    <p class="pin-note">
      不固定 = 跟场景所属项目的默认配置。固定后,方案卡 ▶、运行弹窗的「跟随」与执行器入队都用这一套
      (换用、圈定与 carry 覆盖都来自它);运行弹窗里仍可临时改选别的,或选「跟随项目默认」压过固定。
      被固定的配置不能删除,要删先在这里取消固定。
    </p>
    <p v-if="pinningPersonal" class="pin-warn" data-testid="scheme-pin-personal-warn">
      这份是你的个人配置,方案是共享的 —— 其他执行人「跟随方案」发起会被拒绝(个人配置只有本人能选用,
      方案固定的这一行对他们按不存在处理)。要让所有执行人同一套,请固定项目配置;
      还没有的话,先在运行弹窗把调好的这套「另存为项目配置」。执行人也可以在运行弹窗里显式改选
      一套自己能用的配置,或选「跟随项目默认」压过这份固定。
    </p>
  </section>
</template>

<style scoped>
/* 分区卡片:工作台各分区同一个 .wb-section 形制 */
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
.zone-hint { font-size: 0.6875rem; color: var(--color-text-secondary); }
.pin-row { display: flex; align-items: center; gap: 0.625rem; padding: 0.1875rem 0; }
.pin-row label { width: 9.375rem; flex: none; font-size: 0.8125rem; color: var(--color-text-primary); }
.pin-note { margin: 0; font-size: 0.71875rem; line-height: 1.6; color: var(--color-text-secondary); }
.pin-warn {
  margin: 0; font-size: 0.71875rem; line-height: 1.6; padding: 0.5rem 0.7rem;
  border-radius: 0.5rem; color: var(--proof-warn, #8a6116);
  background: rgb(245 158 11 / 10%); border: 1px solid rgb(245 158 11 / 40%);
}
</style>
