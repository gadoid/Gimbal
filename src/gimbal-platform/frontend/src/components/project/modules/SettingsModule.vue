<!-- SettingsModule.vue — 项目设置模块(UPC M4 切片 11 模块表第 6 行;
     可见 = project_default_environment ∨ project_lifecycle 由 registry
     判定,public 全关 → 不可见)。收敛旧「配置」页签的默认环境部分 +
     ProjectEditDialog(名称与描述)+ 归档与删除 + 默认空间 + 转移空间。

     写面口径(切片 7 裁定):默认环境唯一写面 = PATCH
     /projects/{id}/settings(旧 PATCH 再带 defaultEnvironmentId 返回
     422);名称/描述仍走 PATCH /projects/{id}(ProjectEditDialog 已
     随拆分移除默认环境字段)。区块各自受对应能力控制:
     默认环境 = project_default_environment;改名/描述/归档 =
     project.update;恢复 = project.restore(表 C,仅归档态);删除 =
    project.delete;默认空间 = isDefault 资源事实 + 非默认时的「设为默认空间」
    入口(资格 = project.update,与 set-default 端点同键);转移空间 =
    project.transfer(表 C,仅私有空间属主,仅活跃);加入方式(仅普通项目)=
    project.settings(读写都走 settings 端点;私有空间与协作项目补全 · 切片 3)。 -->
<template>
  <div class="set-panel" data-testid="prj-settings-panel">
    <!-- ① 默认环境(能力 = project_default_environment;Public 403 门
         同后端 —— 模块表:项目默认环境能力) -->
    <section v-if="envCap" class="set-section" data-testid="prj-settings-env">
      <h2>默认环境</h2>
      <p class="hint">
        项目内容执行时的环境兜底(环境链:本次指定 &gt; 方案 &gt; <b>项目默认</b> &gt; 我的偏好 &gt; 默认环境)。
      </p>
      <div class="row">
        <select v-model="envId" class="field-select" data-testid="prj-settings-env-select" :disabled="!canUpdate">
          <option value="">(未设置)</option>
          <option v-for="e in envs" :key="e.id" :value="String(e.id)">
            {{ e.name }}<template v-if="e.is_default"> · 默认</template>
          </option>
        </select>
        <button
          v-if="canUpdate" type="button" class="save-btn"
          data-testid="prj-settings-env-save" @click="saveEnv"
        >保存默认环境</button>
      </div>
      <p v-if="envError" class="err" data-testid="prj-settings-env-err">{{ envError }}</p>
    </section>

    <!-- ② 名称与描述 + ③ 归档、恢复与删除(能力 = project.update /
         project.restore / project.delete;恢复只在归档态出现,此时前两位
         对不带运维权限的项目管理员都是假,区块条件须单列它) -->
    <section v-if="canUpdate || canDelete || canRestore" class="set-section" data-testid="prj-settings-meta">
      <h2>项目信息</h2>
      <p class="hint">
        <template v-if="detail?.description">{{ detail.description }}</template>
        <template v-else>(无描述)</template>
      </p>
      <div class="row">
        <button
          v-if="canUpdate" type="button" class="save-btn"
          data-testid="prj-settings-edit" @click="editOpen = true"
        >编辑名称与描述</button>
        <button
          v-if="canUpdate && context.status === 'active'" type="button" class="ghost-btn"
          data-testid="prj-settings-archive" @click="archive"
        >归档项目</button>
        <button
          v-if="canRestore" type="button" class="ghost-btn"
          data-testid="prj-settings-unarchive" @click="unarchive"
        >恢复为活跃</button>
        <button
          v-if="canDelete" type="button" class="danger-btn"
          data-testid="prj-settings-delete" @click="removeProject"
        >删除项目</button>
      </div>
      <p class="hint">
        归档后项目冻结新写入与执行(§13.1),历史按授权可读;删除须先清空或迁走项目内容。
      </p>
    </section>

    <!-- ④ 默认空间(仅私有空间):isDefault 是资源事实。是默认 → 只读说明;
         不是默认 → 「设为默认空间」(资格读 project.update,与 set-default 端点
         同键;归档空间不可为默认,端点另判) -->
    <section v-if="context.kind === 'private' && (isDefault || canSetDefault)" class="set-section" data-testid="prj-settings-default-space">
      <h2>默认空间</h2>
      <p v-if="isDefault" class="hint">
        这是你的<b>默认私有空间</b>:新建场景 / 场景集等未显式指定归属的内容,
        一律落在这里(§4:每用户恰一个,缺省归属是契约规则)。
      </p>
      <template v-else>
        <p class="hint">
          每人恰有一个<b>默认私有空间</b>:未显式指定归属的新建内容落在那里。
          把这个空间设为默认后,原来的默认空间不再是默认。
        </p>
        <div class="row">
          <button
            type="button" class="ghost-btn" data-testid="prj-settings-set-default"
            :disabled="settingDefault" @click="makeDefault"
          >设为默认空间</button>
        </div>
        <p v-if="defaultError" class="err" data-testid="prj-settings-default-err">{{ defaultError }}</p>
      </template>
    </section>

    <!-- ⑤ 转移空间(仅私有空间;资格 = project.transfer,与端点同键;归档 / 删除
         流程中不出必然失败的入口)。受让人取成员选择器 roster(在职、不含自己、
         不含系统账号 —— 与端点的受让人校验同一口径);默认位与同名是端点判的
         资源约束,照常出入口,失败文案原样给出 -->
    <section v-if="canTransfer" class="set-section" data-testid="prj-settings-transfer">
      <h2>转移空间</h2>
      <p class="hint">
        把整个私有空间转给另一名用户:里面的场景 / 场景集 / 报告定义 / 集成任务
        一并归<b>受让人</b>所有;你在这些集成任务上的订阅会暂停、没投递的回调作废,
        你本人此后不再能看到这个空间,也不能由你撤销。
        <template v-if="isDefault">
          这是你的<b>默认空间</b>:转移后默认位切到你的另一个活跃私有空间,
          没有别的活跃空间时无法转移。
        </template>
        受让人名下不能有同名空间。
      </p>
      <div class="row">
        <select
          v-model="transfereeId" class="field-select" data-testid="prj-settings-transferee"
          :disabled="transferring"
        >
          <option value="">选择受让人…</option>
          <option v-for="u in roster" :key="u.id" :value="String(u.id)">
            {{ u.display_name || u.username }}<template v-if="u.display_name">({{ u.username }})</template>
          </option>
        </select>
        <button
          type="button" class="danger-btn" data-testid="prj-settings-transfer-go"
          :disabled="transfereeId === '' || transferring" @click="transferSpace"
        >转移给 TA</button>
      </div>
      <p v-if="rosterLoaded && roster.length === 0" class="hint" data-testid="prj-settings-transfer-empty">
        没有其他可以接收的用户。
      </p>
      <p v-if="transferError" class="err" data-testid="prj-settings-transfer-err">{{ transferError }}</p>
    </section>

    <!-- ⑥ 加入方式(仅普通项目;读面同 ① 的 settings 端点,写面同门 =
         project.settings:项目管理员才改得了,归档起冻结)。改了立即生效,
         旧申请不自动批准(可直接加入时本人点「加入项目」会一并关闭旧申请) -->
    <section
      v-if="context.kind === 'normal'" class="set-section"
      data-testid="prj-settings-join-mode"
    >
      <h2>加入方式</h2>
      <p class="hint">
        项目对全体登录用户列出名称、描述与成员数;不是成员的人按这里的设置进入项目。
      </p>
      <div class="field">
        <label v-for="m in JOIN_MODES" :key="m" class="radio-option">
          <input
            v-model="joinMode" type="radio" name="prj-join-mode" :value="m"
            :data-testid="`prj-settings-join-${m}`"
            :disabled="!canSettings || joinModeSaving" @change="saveJoinMode(m)"
          />
          <span>
            <b>{{ JOIN_MODE_LABEL[m] }}</b>
            <span class="hint radio-desc">{{ JOIN_MODE_DESC[m] }}</span>
          </span>
        </label>
      </div>
      <p v-if="!canSettings" class="hint">只有项目管理员可以修改加入方式。</p>
      <p v-if="joinModeError" class="err" data-testid="prj-settings-join-err">{{ joinModeError }}</p>
    </section>

    <!-- 编辑项目信息(ProjectEditDialog;默认环境字段已随拆分移去 ①) -->
    <ProjectEditDialog
      :open="editOpen"
      :project="detail"
      @update:open="editOpen = $event"
      @saved="refresh"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  archiveProject, deleteProject, getProject, getProjectSettings,
  patchProjectSettings, restoreProject, setDefaultSpace, transferPrivateSpace,
  type ProjectJoinMode, type ProjectOut,
} from '@/api/projects'
import { listEnvironments, type EnvironmentRow } from '@/api/environments'
import { getRoster, type RosterItem } from '@/api/handoff'
import { refreshProjectNames } from '@/composables/useProjectNames'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { confirmAction } from '@/utils/confirmAction'
import ProjectEditDialog from '@/components/project/ProjectEditDialog.vue'
import type { ProjectContext } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'

const props = defineProps<{ context: ProjectContext }>()
const router = useRouter()
const projectStore = useProjectStore()
const authStore = useAuthStore()

const projectId = computed(() => props.context.id)
const perms = computed(() => props.context.effectivePermissions)
const envCap = computed(() => props.context.capabilities['project_default_environment'] === true)
const canUpdate = computed(() => perms.value['project.update'] === true)
// 表 C 的 project.delete 只回答「有没有资格」(私有空间属主 / 带运维权限的
// 项目管理员)。默认空间不可删是资源约束,不进权限位 —— 端点另判 409
// default_space_protected,这里不出必然失败的入口(授权体系切片 1g 前旧
// 投影把这一条烤进了权限位)。
const canDelete = computed(
  () => perms.value['project.delete'] === true && !props.context.isDefault)
// 表 C `project.restore`:私有空间属主 / 普通项目管理员,仅归档时为真(后端
// 投影求值)。S7:此前借 project.delete 位出恢复按钮,而普通项目上该位还要求
// ops.write —— 不带运维权限的项目管理员归档了自己的项目后,接口允许恢复、
// 这里没有入口。
const canRestore = computed(() => perms.value['project.restore'] === true)

// ── ④ 默认空间:set-default 的资格读 project.update(端点同键);归档空间不可为
//    默认(端点 409),「已是默认」是资源事实 —— 两样都不出必然失败的入口 ──
/** 本次会话内刚切成功:context 重取落地前的即时呈现(两者取或) */
const becameDefault = ref(false)
const isDefault = computed(() => props.context.isDefault || becameDefault.value)
const canSetDefault = computed(
  () => props.context.kind === 'private' && !isDefault.value
    && props.context.status === 'active' && perms.value['project.update'] === true)
const settingDefault = ref(false)
const defaultError = ref('')

async function makeDefault(): Promise<void> {
  const ok = await confirmAction(
    `把「${props.context.name}」设为默认私有空间?之后未显式指定归属的新建内容会落在这里。`,
    '设为默认空间',
    { confirmButtonText: '设为默认' },
  )
  if (!ok) return
  defaultError.value = ''
  settingDefault.value = true
  try {
    await setDefaultSpace(projectId.value)
    becameDefault.value = true
    toast.success('默认空间已切换')
    // 共享的 context 同步重取(切换落点 / 侧栏读它);仓库未绑定项目时无事可做,
    // 呈现由上面的 becameDefault 兜住
    await projectStore.reload()
  } catch (e) {
    defaultError.value = String((e as Error)?.message ?? e)
  } finally {
    settingDefault.value = false
  }
}

// ── ⑤ 转移空间:资格读 project.transfer(表 C,仅私有空间属主;端点同键);归档 /
//    删除流程中不出入口。默认空间能不能转、名字会不会撞受让人,是端点判的资源
//    约束(409 带文案)—— 这里照常出入口,失败原样给出 ──
const canTransfer = computed(
  () => props.context.kind === 'private' && props.context.status === 'active'
    && perms.value['project.transfer'] === true)
const roster = ref<RosterItem[]>([])
const rosterLoaded = ref(false)
const transfereeId = ref('')
const transferring = ref(false)
const transferError = ref('')

async function transferSpace(): Promise<void> {
  const who = roster.value.find((u) => String(u.id) === transfereeId.value)
  if (!who) return
  const label = who.display_name || who.username
  const ok = await confirmAction(
    `把私有空间「${props.context.name}」转移给 ${label}?空间里的内容一并归 TA 所有,`
      + '你此后不再能看到它;这不能由你撤销。',
    '转移私有空间',
    { danger: true, confirmButtonText: '转移' },
  )
  if (!ok) return
  transferError.value = ''
  transferring.value = true
  try {
    await transferPrivateSpace(projectId.value, who.id)
    toast.success(`私有空间已转移给 ${label}`)
    // 原属主此刻已看不见这个空间:回项目页,清掉「最近项目」的记忆(侧栏不再
    // 恢复它),并重取「我所在的项目」
    await router.push('/projects')
    projectStore.release()
    void authStore.fetchMe()
    // 项目名表同理:原属主看得见的项目里不再有它
    void refreshProjectNames()
  } catch (e) {
    // 404 not_found = 空间已不归我(比如并发的另一次转移先成了):与项目级
    // 失效同一口径;其余(同名、默认位、并发撞上)是局部错误,留在区块里
    projectStore.reportFailure(projectId.value, e, 'project')
    transferError.value = String((e as Error)?.message ?? e)
  } finally {
    transferring.value = false
  }
}
const defaultEnvironmentId = computed(() => props.context.configuration.defaultEnvironmentId)

// ── ① 默认环境(读写同面 = GET/PATCH /projects/{id}/settings)──────
const envs = ref<EnvironmentRow[]>([])
const envId = ref('')
const envError = ref('')

// 初始化读 settings 聚合面(context.configuration 是挂载时快照,读面
// 以 settings 端点为准;写面同端点 —— 切片 7 裁定的唯一写面)。普通项目的
// 加入方式(⑥)从同一次读取里取
onMounted(() => {
  if (!envCap.value && props.context.kind !== 'normal') return
  getProjectSettings(projectId.value)
    .then((s) => {
      envId.value = s.defaultEnvironmentId != null ? String(s.defaultEnvironmentId) : ''
      joinMode.value = s.joinMode ?? 'apply'
      savedJoinMode = joinMode.value
    })
    .catch(() => { envId.value = defaultEnvironmentId.value != null
      ? String(defaultEnvironmentId.value) : '' })
})

async function saveEnv(): Promise<void> {
  envError.value = ''
  try {
    // 显式空串 → null = 清空(后端按 model_fields_set 区分「未传=不动」)
    const s = await patchProjectSettings(projectId.value, {
      defaultEnvironmentId: envId.value === '' ? null : Number(envId.value),
    })
    envId.value = s.defaultEnvironmentId != null ? String(s.defaultEnvironmentId) : ''
    toast.success('默认环境已保存')
  } catch (e) {
    envError.value = String((e as Error).message ?? e)
  }
}

// ── ⑥ 加入方式(仅普通项目;读写同 ①,写门 = project.settings):选中即存,
//    不另设保存键。只有请求里带了 joinMode,私有空间 / 公共库才会 409 ——
//    这里只对普通项目出区块,碰不到 ──
const JOIN_MODES: ProjectJoinMode[] = ['apply', 'direct']
const JOIN_MODE_LABEL: Record<ProjectJoinMode, string> = {
  apply: '需申请',
  direct: '可直接加入',
}
const JOIN_MODE_DESC: Record<ProjectJoinMode, string> = {
  apply: '非成员在项目页点「申请加入」,项目管理员在成员页签批准或驳回后才能进入。',
  direct: '非成员在项目页点「加入项目」即成为只读成员,不需要审批。',
}
const joinMode = ref<ProjectJoinMode>('apply')
/** 最近一次读到 / 存成的值:保存失败时把单选回拨到这里(单选已被点走,
 *  不回拨界面就停在没存上的那一项) */
let savedJoinMode: ProjectJoinMode = 'apply'
const joinModeSaving = ref(false)
const joinModeError = ref('')
const canSettings = computed(() => perms.value['project.settings'] === true)

async function saveJoinMode(mode: ProjectJoinMode): Promise<void> {
  if (mode === savedJoinMode) return
  joinModeError.value = ''
  joinModeSaving.value = true
  try {
    const s = await patchProjectSettings(projectId.value, { joinMode: mode })
    savedJoinMode = s.joinMode ?? mode
    joinMode.value = savedJoinMode
    toast.success(`加入方式已改为「${JOIN_MODE_LABEL[savedJoinMode]}」`)
  } catch (e) {
    joinMode.value = savedJoinMode
    joinModeError.value = String((e as Error).message ?? e)
  } finally {
    joinModeSaving.value = false
  }
}

// ── ② 名称与描述 + 归档/删除(元数据仍走 getProject / PATCH /projects)
const detail = ref<ProjectOut | null>(null)
const editOpen = ref(false)

async function refresh(): Promise<void> {
  try {
    detail.value = await getProject(projectId.value)
  } catch { /* 保持旧值 */ }
}

async function archive(): Promise<void> {
  const ok = await confirmAction(
    `归档项目「${props.context.name}」?归档后冻结新写入与执行,可随时恢复。`,
    '归档项目',
    { confirmButtonText: '归档' },
  )
  if (!ok) return
  try {
    await archiveProject(projectId.value)
    toast.success('项目已归档')
    void refreshProjectNames()
    await refresh()
  } catch (e) {
    showError('归档项目', undefined, (e as Error).message)
  }
}

async function unarchive(): Promise<void> {
  try {
    await restoreProject(projectId.value)
    toast.success('项目已恢复为活跃')
    void refreshProjectNames()
    await refresh()
  } catch (e) {
    showError('恢复项目', undefined, (e as Error).message)
  }
}

async function removeProject(): Promise<void> {
  const ok = await confirmAction(
    `删除项目「${props.context.name}」?成员关系随项目消失;项目内有场景 / 场景集 / 集成任务时会被拒绝,须先清空或迁走。`,
    '删除项目',
    { danger: true, confirmButtonText: '删除' },
  )
  if (!ok) return
  try {
    await deleteProject(projectId.value)
    toast.success(`项目已删除:${props.context.name}`)
    void refreshProjectNames()
    await router.push('/projects')
  } catch (e) {
    showError('删除项目', undefined, (e as Error).message)
  }
}

onMounted(() => {
  void refresh()
  if (envCap.value) {
    listEnvironments().then((rows) => { envs.value = rows }).catch(() => { envs.value = [] })
  }
  if (canTransfer.value) {
    getRoster()
      .then((r) => { roster.value = r.items })
      .catch(() => { roster.value = [] })
      .finally(() => { rosterLoaded.value = true })
  }
})
</script>

<style scoped>
.set-panel { display: flex; flex-direction: column; gap: 1rem; }
.set-section {
  display: flex;
  flex-direction: column;
  gap: 0.4375rem;
  padding: 0.875rem 1rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
}
.set-section > h2 { margin: 0; font-size: 0.9375rem; font-weight: 600; color: var(--sl-ink); }
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.hint b { color: var(--sl-ink); }
.row { display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; }
.field-select {
  height: 2.125rem;
  padding: 0 0.625rem;
  font-size: 0.8125rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  outline: none;
}
.field-select:focus { border-color: var(--sl-accent); }
.field-select:disabled { opacity: 0.6; cursor: not-allowed; }
.save-btn {
  height: 2.125rem;
  padding: 0 0.875rem;
  font-size: 0.78125rem;
  font-weight: 600;
  color: var(--proof-on-primary);
  background: var(--sl-accent);
  border: none;
  border-radius: 0.5rem;
  cursor: pointer;
  white-space: nowrap;
}
.save-btn:hover { background: var(--proof-light-primary); }
.ghost-btn {
  height: 2.125rem;
  padding: 0 0.875rem;
  font-size: 0.78125rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  cursor: pointer;
}
.ghost-btn:hover { border-color: var(--sl-accent); color: var(--sl-accent); }
.danger-btn {
  height: 2.125rem;
  padding: 0 0.875rem;
  font-size: 0.78125rem;
  color: var(--sl-bad);
  background: var(--c-surface);
  border: 1px solid var(--sl-bad);
  border-radius: 0.5rem;
  cursor: pointer;
}
.danger-btn:hover { background: var(--sl-bad); color: #fff; }
.err { color: var(--sl-bad); font-size: 0.78125rem; margin: 0; }
.field { display: flex; flex-direction: column; gap: 0.5rem; }
.radio-option {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  padding: 0.5rem 0.625rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  cursor: pointer;
}
.radio-option:has(input:disabled) { cursor: default; }
.radio-option:has(input:checked) {
  border-color: var(--sl-accent);
  background: var(--sl-accent-soft);
}
.radio-option input { margin-top: 0.1875rem; accent-color: var(--sl-accent); }
.radio-option b { font-size: 0.8125rem; color: var(--sl-ink); }
.radio-desc { display: block; margin: 0; }
</style>
