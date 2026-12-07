<!-- ExecConfigsModule.vue — 执行配置模块(UPC M4 切片 11 模块表第 4 行;
     可见 = project_exec_config ∨ project_carry 任一开启,由 registry
     判定;Public 的公共 Carry 因此保留,模块内各区块分别受对应能力
     控制 —— 模块表口径)。

     区块:
     ① 项目 ExecConfig(区块门 = project_exec_config;前端从零交付,
        后端项目变体 API 切片 7 已有):列表 / 新建 / 置默认 / 删除,
        数据走切片 7 项目路径 `/projects/{id}/exec-configs`(被替代的
        全局 `?projectId=` 参数随切片 12 退役)。集合读取失败按
        reportFailure(scope='project')上报 —— 404 not_found 即项目级
        失效进错误态,其余(403 能力门/操作级)局部提示不清项目。
        深度编辑器(systems/carryOverrides 逐项编辑)对标个人面
        /exec-configs,本片交付列表面 + 骨架,承接登记见台账 §3.45。
     ② 项目 Carry 与装配面(区块门 = project_carry):旧「配置」页签的
        Carry 部分 —— ProjectConfigPanel 收编(旧页签的默认环境部分
        拆去 settings 模块,面板内已移除该节)。 -->
<template>
  <!-- ① 项目 ExecConfig -->
  <section v-if="execConfigCap" class="xc-section" data-testid="prj-xc-section">
    <header class="xc-head">
      <h2>项目执行配置</h2>
      <p class="hint">
        项目内共享的执行配置变体(在哪 / 以谁 / carry 覆盖):项目成员可读,
        项目管理员维护;执行链按 场景显式 &gt; 显式个人 &gt; 项目默认 &gt; 项目层 消费。
      </p>
    </header>
    <!-- 加载 / 错误 / 空态三行独占一块:居中(与 .list-frame__state 同一口径) -->
    <div v-if="xcLoading" class="hint xc-state">加载中…</div>
    <p v-else-if="xcError" class="hint xc-state" data-testid="prj-xc-err">
      执行配置读取失败 —— 不代表项目没有配置,刷新重试。
    </p>
    <template v-else>
      <!-- 门控①:写面(新建 / 设默认 / 删除)读表 C 的 exec_config.manage(与
           后端写门同一个键)—— content.write 对开发者也为真,照它渲染则点下去
           必 403(后端 S6 补了角色判定;前端此前自己拼「三键任一」,切片 1g
           改读这一个键) -->
      <div v-if="canManageExecConfig" class="xc-create">
        <input
          v-model="xcName"
          class="slib-search"
          placeholder="新配置名称(≤64 字)"
          data-testid="prj-xc-name"
          @keyup.enter="createXc"
        />
        <button type="button" class="slib-create" :disabled="!xcName.trim() || xcBusy"
                data-testid="prj-xc-create" @click="createXc">新建执行配置</button>
      </div>
      <div v-if="xcRows.length" class="lib-card">
        <table class="slib-table">
          <thead><tr>
            <th>配置</th>
            <th style="width:7.5rem">默认</th>
            <th style="width:8rem">版本</th>
            <th style="width:11rem">系统 / carry 覆盖</th>
            <th style="width:9rem" class="c-center">操作</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in xcRows" :key="r.id" class="slib-row"
                :data-testid="`prj-xc-${r.id}`">
              <td>
                <div class="sl-name">{{ r.name }}</div>
                <div v-if="r.description" class="muted xc-desc">{{ r.description }}</div>
              </td>
              <td><span v-if="r.isDefault" class="xc-default">默认</span><span v-else class="muted">—</span></td>
              <td class="mono muted">r{{ r.revision }}</td>
              <td class="muted">
                {{ r.systems.length }} 个系统 · {{ carryOverrideCount(r) }} 项覆盖
              </td>
              <td class="c-center" @click.stop>
                <!-- 行上的设默认 / 删除读行能力位(授权体系切片 2c,缺位即只读);
                     新建没有行,读项目级的那一个键 -->
                <button v-if="rowActs(r).setDefault" type="button" class="act-btn"
                        :disabled="xcBusy" :data-testid="`prj-xc-default-${r.id}`"
                        @click="setDefaultXc(r)">设为默认</button>
                <button v-if="rowActs(r).delete" type="button" class="act-btn danger"
                        :disabled="xcBusy" :data-testid="`prj-xc-del-${r.id}`"
                        @click="removeXc(r)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="hint xc-state" data-testid="prj-xc-empty">
        项目还没有执行配置 —— 项目管理员可新建,或在个人执行配置页复制为项目变体。
      </p>
    </template>
  </section>

  <!-- ② 项目 Carry 与装配面(旧「配置」页签的 Carry 部分) -->
  <ProjectConfigPanel
    v-if="carryCap"
    :project-id="projectId"
    :kind="context.kind"
    :can-manage-credential="canManageCredential"
    :can-open-batch="canOpenBatch"
    :default-environment-id="defaultEnvironmentId"
    data-testid="prj-carry-section"
  />
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  createProjectExecConfig, deleteProjectExecConfig, listProjectExecConfigs,
  setDefaultProjectExecConfig, type ExecConfigRow,
} from '@/api/execConfigs'
import { ApiError } from '@/api/httpError'
import { useProjectStore } from '@/stores/project'
import { confirmAction } from '@/utils/confirmAction'
import { execConfigRowActions } from '@/utils/rowCaps'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import ProjectConfigPanel from '@/components/project/ProjectConfigPanel.vue'
import type { ProjectContext } from '@/api/projects'

const props = defineProps<{ context: ProjectContext }>()

const projectId = computed(() => props.context.id)
const caps = computed(() => props.context.capabilities)
const execConfigCap = computed(() => caps.value['project_exec_config'] === true)
const carryCap = computed(() => caps.value['project_carry'] === true)
/** 写面各读表 C 的那一个键(与后端写门同键;归档起由投影冻结):
 *  项目执行配置 = exec_config.manage(私有 owner / normal admin);
 *  项目凭证的登记 = credential.manage(normal admin);
 *  carry 同步生成批 = carry.batch.manage(私有 owner / normal admin)。
 *  此前是一个「三键任一」的合成位,三类写面共用。 */
const canManageExecConfig = computed(() =>
  props.context.effectivePermissions['exec_config.manage'] === true)
const canManageCredential = computed(() =>
  props.context.effectivePermissions['credential.manage'] === true)
const canOpenBatch = computed(() =>
  props.context.effectivePermissions['carry.batch.manage'] === true)
const defaultEnvironmentId = computed(() =>
  props.context.configuration.defaultEnvironmentId)

// ── ① 项目 ExecConfig(列表 / 新建 / 置默认 / 删除)─────────────────
const store = useProjectStore()
const xcRows = ref<ExecConfigRow[]>([])
const xcLoading = ref(true)
/** 读失败(FE-02:失败≠空态);404 not_found(project 寻址)上报
 *  reportFailure → 项目级失效进错误态,其余局部提示。 */
const xcError = ref(false)

async function loadXc(): Promise<void> {
  xcLoading.value = true
  xcError.value = false
  try {
    xcRows.value = await listProjectExecConfigs(projectId.value)
  } catch (e) {
    store.reportFailure(projectId.value, e, 'project')
    if (store.entryOf(projectId.value)?.state !== 'error') xcError.value = true
  } finally {
    xcLoading.value = false
  }
}

function carryOverrideCount(r: ExecConfigRow): number {
  return r.systems.reduce(
    (n, s) => n + Object.keys(s.carryOverrides ?? {}).length, 0)
}

/** 行上的动作只读行能力位(适配在 utils/rowCaps.ts):缺位一律只读。 */
function rowActs(r: ExecConfigRow) {
  return execConfigRowActions(r.capabilities, { isDefault: r.isDefault })
}

const xcName = ref('')
const xcBusy = ref(false)

async function createXc(): Promise<void> {
  const name = xcName.value.trim()
  if (!name || xcBusy.value) return
  xcBusy.value = true
  try {
    const row = await createProjectExecConfig(projectId.value, { name })
    xcName.value = ''
    toast.success(`已创建执行配置:${row.name}`)
    await loadXc()
  } catch (e) {
    if (e instanceof ApiError && e.status === 409) {
      toast.error('创建失败:配置重名(项目内名称唯一)')
    } else {
      showError('创建执行配置', undefined, (e as Error).message)
    }
  } finally {
    xcBusy.value = false
  }
}

async function setDefaultXc(r: ExecConfigRow): Promise<void> {
  xcBusy.value = true
  try {
    await setDefaultProjectExecConfig(projectId.value, r.id)
    toast.success(`已设为默认:${r.name}`)
    await loadXc()
  } catch (e) {
    showError('设为默认', undefined, (e as Error).message)
  } finally {
    xcBusy.value = false
  }
}

async function removeXc(r: ExecConfigRow): Promise<void> {
  const ok = await confirmAction(
    `删除执行配置「${r.name}」?引用它的方案在执行时将回退到层序合成的默认值。`,
    '删除执行配置',
    { danger: true, confirmButtonText: '删除' },
  )
  if (!ok) return
  xcBusy.value = true
  try {
    await deleteProjectExecConfig(projectId.value, r.id)
    toast.success(`已删除:${r.name}`)
    await loadXc()
  } catch (e) {
    showError('删除执行配置', undefined, (e as Error).message)
  } finally {
    xcBusy.value = false
  }
}

onMounted(() => { if (execConfigCap.value) void loadXc() })
</script>

<style scoped>
.xc-section {
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
  padding: 0.875rem 1rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
}
.xc-head h2 { margin: 0; font-size: 0.9375rem; font-weight: 600; color: var(--sl-ink); }
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.xc-state { padding: 1.25rem; text-align: center; }
.muted { color: var(--sl-ink-3); }
.mono { font-family: var(--font-mono, monospace); }
.xc-create { display: flex; gap: 0.5rem; align-items: center; }
.xc-desc {
  font-size: 0.71875rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 28rem;
}
.xc-default {
  font-size: 0.71875rem;
  padding: 0.0625rem 0.5625rem;
  border-radius: 62.4375rem;
  color: var(--sl-accent);
  background: var(--sl-accent-soft);
  border: 1px solid var(--sl-accent-soft-border, var(--sl-accent));
}
.c-center { text-align: center !important; }
.act-btn {
  height: 1.6875rem;
  padding: 0 0.625rem;
  margin-right: 0.375rem;
  font-size: 0.75rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  cursor: pointer;
  white-space: nowrap;
}
.act-btn:hover:not(:disabled) { border-color: var(--sl-accent); color: var(--sl-accent); }
.act-btn.danger:hover:not(:disabled) { border-color: var(--sl-bad); color: var(--sl-bad); }
.act-btn:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
