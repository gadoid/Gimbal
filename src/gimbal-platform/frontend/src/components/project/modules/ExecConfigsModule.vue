<!-- ExecConfigsModule.vue — 执行配置中心(UPC M4 切片 11 模块表第 4 行;
     可见 = 各页签能力的并集,由 registry 判定;Public 的公共 Carry 因此
     保留,模块内各页签分别受对应能力控制 —— 模块表口径)。

     区块:
     ① 项目 ExecConfig(页签门 = project_exec_config;前端从零交付,
        后端项目变体 API 切片 7 已有):列表 / 新建 / 置默认 / 删除,
        数据走切片 7 项目路径 `/projects/{id}/exec-configs`(被替代的
        全局 `?projectId=` 参数随切片 12 退役)。集合读取失败按
        reportFailure(scope='project')上报 —— 404 not_found 即项目级
        失效进错误态,其余(403 能力门/操作级)局部提示不清项目。
        深度编辑器(systems/carryOverrides 逐项编辑)不另做一份:行上的
        「深度编辑」进个人配置页那个编辑器的项目变体(P05 切片二,2026-12-26;
        /profile/exec-configs?projectId=&configId=,带过去落在那一行)。
     ② 项目 Carry 与装配面(页签门 = project_carry):旧「配置」页签的
        Carry 部分 —— ProjectConfigPanel 收编(旧页签的默认环境部分
        拆去 settings 模块,面板内已移除该节)。

     多用户执行改造第一批(2026-12-15,台账 §3.99;页面稿 P02 / P06):模块改为
     页签(模块内页签 ?tab=,与成员与令牌模块同款)——
       执行配置  ?tab=exec         项目 ExecConfig 列表(原区块 ①)
       项目凭证  ?tab=credentials  直达页签;页头写明维护的是哪个池
       Carry     ?tab=carry        默认值(只读)+ carry 同步
       资源检查  ?tab=check        实例×凭证匹配 + 身份条目装载 + 生效预览
     原「项目配置中心」长面板的左栏锚点导航随之撤下:六个分区按职责归入
     Carry / 资源检查 两个页签(ProjectConfigPanel 按 section 渲染),项目
     凭证自成页签。旧页内锚点 #prj-cfg-instances / -slots / -preview /
     -carry / -drift / -credentials 仍可深链(按 hash 落到对应页签)。
     项目凭证页签按容器能力 project_credential_pool 判定(能力矩阵:仅普通
     项目为真)—— 此前面板只按「非公共」判断,私有空间也会渲染出一节,而后端
     并不给它这个池。

     改造计划 S06(2026-12-30;页面稿 §2 / P04):账户组合并入本中心,成第二个
     页签 ——
       账户组合  ?tab=combos       原「账户组合」模块整段(AccountCombosModule,
                                 列表 / 两代组合 / 编辑 / 诊断 / 绑定不变)
     页签门 = account_combo(仅正常项目与私有空间);只有这一项权限的项目也进得来
     (中心可见 = 页签能力的并集),落组合页签。旧模块路径 /account-combos 由守卫
     改写到这里。该页签激活时页根挂 .list-frame(ProjectLayout 判):页签条固定在
     上,组合列表自己滚、分页条落底,与它独立成模块时同形。 -->
<template>
  <!-- 页签条(模块内页签 ?tab=,与成员与令牌模块同款) -->
  <nav class="tabs" data-testid="prj-xc-tabs">
    <button
      v-for="t in visibleTabs" :key="t.key"
      type="button" class="tab"
      :class="{ on: tab === t.key }"
      :data-testid="`prj-xc-tab-${t.key}`"
      @click="switchTab(t.key)"
    >{{ t.label }}</button>
  </nav>

  <!-- ① 执行配置 -->
  <section v-if="tab === 'exec' && execConfigCap" class="xc-section" data-testid="prj-xc-section">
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
            <th style="width:14.5rem" class="c-center">操作</th>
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
                <!-- 深度编辑 = 读面入口(项目成员都有):进共用编辑器的项目变体,
                     能不能改由那一页按 exec_config.manage 与行能力位决定 -->
                <button type="button" class="act-btn" :data-testid="`prj-xc-edit-${r.id}`"
                        title="打开这一套配置的完整编辑器(在哪 / 以谁 / carry 覆盖 / 参与者映射)"
                        @click="openDeepEdit(r)">深度编辑</button>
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
        {{ emptyHint }}
      </p>
    </template>
  </section>

  <!-- ② 账户组合(改造计划 S06):原账户组合模块整段,行为不变 -->
  <AccountCombosModule v-else-if="tab === 'combos'" :context="context" />

  <!-- ③ 项目凭证(直达页签 ?tab=credentials):页头写明维护的是哪个池 ——
       与个人中心「我的凭证」是两个池,写入面各走各的端点 -->
  <section
    v-else-if="tab === 'credentials'"
    id="prj-cfg-credentials" class="xc-section" data-testid="prj-cfg-credentials"
  >
    <header class="xc-head">
      <h2 data-testid="prj-cred-pool-title">{{ context.name }} 项目凭证</h2>
      <p class="hint" data-testid="prj-cred-pool-hint">
        项目共享的登录账户池:项目管理员维护,成员只读(不见用户名与口令)。
        与「我的凭证」(个人中心)是两个池 —— 这里的登记不进任何人的个人池,个人凭证也不会出现在这里。
      </p>
    </header>
    <ProjectCredentialsPanel
      :project="{ id: projectId }"
      :can-manage="canManageCredential"
      :prefill="credPrefill"
      :filter-system="typeof route.query.system === 'string' ? route.query.system : ''"
      :filter-env="typeof route.query.env === 'string' ? route.query.env : ''"
      @clear-filter="router.replace({ query: { ...route.query, system: undefined, env: undefined } })"
      @prefill-done="onPrefillDone"
    />
  </section>

  <!-- ④ Carry / ⑤ 资源检查(旧「配置」页签的 Carry 部分与装配面;分区由
       ProjectConfigPanel 按 section 渲染)。:key="tab":两个页签互切时重新挂载 ——
       面板只在挂载时按 section 取数,原地改属性不会重取 -->
  <ProjectConfigPanel
    v-else-if="carryCap"
    :key="tab"
    :section="tab === 'check' ? 'check' : 'carry'"
    :project-id="projectId"
    :kind="context.kind"
    :can-manage-credential="canManageCredential"
    :can-open-batch="canOpenBatch"
    :default-environment-id="defaultEnvironmentId"
    :data-testid="tab === 'carry' ? 'prj-carry-section' : 'prj-check-section'"
    @go-credentials="onGoCredentials"
  />
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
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
import { accountComboTabVisible } from '@/router/projectModules'
import ProjectConfigPanel from '@/components/project/ProjectConfigPanel.vue'
import ProjectCredentialsPanel from '@/components/project/ProjectCredentialsPanel.vue'
import AccountCombosModule from '@/components/project/modules/AccountCombosModule.vue'
import type { ProjectContext } from '@/api/projects'

const props = defineProps<{ context: ProjectContext }>()

const route = useRoute()
const router = useRouter()
const projectId = computed(() => props.context.id)
const caps = computed(() => props.context.capabilities)
const execConfigCap = computed(() => caps.value['project_exec_config'] === true)
const carryCap = computed(() => caps.value['project_carry'] === true)
const isPublic = computed(() => props.context.kind === 'public')
/** 项目凭证池(能力矩阵 project_credential_pool:仅普通项目开启) */
const credentialPoolCap = computed(() => caps.value['project_credential_pool'] === true)
/** 账户组合页签(改造计划 S06:原账户组合模块的页签门,account_combo) */
const comboCap = computed(() => accountComboTabVisible(caps.value))

// ── 页签(模块内页签 ?tab=;registry 顺序 = 缺省落首个可见页签)────────
type TabKey = 'exec' | 'combos' | 'credentials' | 'carry' | 'check'
const TAB_KEYS: readonly TabKey[] = ['exec', 'combos', 'credentials', 'carry', 'check']
/** 旧页内锚点 → 页签(左栏锚点导航撤下后,书签 / 深链仍落到所在页签 ——
 *  只落页签,不滚到分区:分区在页签内自上而下排列,六个 id 全在这张表里) */
const HASH_TO_TAB: Record<string, TabKey> = {
  'prj-cfg-instances': 'check', 'prj-cfg-slots': 'check', 'prj-cfg-preview': 'check',
  'prj-cfg-carry': 'carry', 'prj-cfg-drift': 'carry', 'prj-cfg-drift-readonly': 'carry',
  'prj-cfg-credentials': 'credentials',
}
const visibleTabs = computed<Array<{ key: TabKey; label: string }>>(() => [
  ...(execConfigCap.value ? [{ key: 'exec' as const, label: '执行配置' }] : []),
  ...(comboCap.value ? [{ key: 'combos' as const, label: '账户组合' }] : []),
  ...(credentialPoolCap.value ? [{ key: 'credentials' as const, label: '项目凭证' }] : []),
  ...(carryCap.value ? [{ key: 'carry' as const, label: 'Carry' }] : []),
  ...(carryCap.value && !isPublic.value ? [{ key: 'check' as const, label: '资源检查' }] : []),
])
/** 当前页签:?tab= 合法且可见 → 用它;否则按旧锚点 hash 落;否则首个可见 */
const tab = computed<TabKey>(() => {
  const q = String(route.query.tab ?? '')
  if ((TAB_KEYS as readonly string[]).includes(q)
      && visibleTabs.value.some((x) => x.key === q)) return q as TabKey
  const h = HASH_TO_TAB[String(route.hash ?? '').replace(/^#/, '')]
  if (h && visibleTabs.value.some((x) => x.key === h)) return h
  return visibleTabs.value[0].key
})
function switchTab(key: TabKey): void {
  void router.replace({ query: { ...route.query, system: undefined, env: undefined, tab: key }, hash: '' })
}
/** 资源检查区「登记凭证」带过来的预填(实例的系统与当前标签):项目凭证
 *  面板挂载后按它打开登记表单(页面稿 P02:根据来源预填系统和环境)。 */
const credPrefill = ref<{ system: string; envId: number } | null>(null)
function onGoCredentials(target: { system: string; envId: number }): void {
  credPrefill.value = target
  switchTab('credentials')
}
/** 登记表单关了(保存或取消):回到来源的资源检查页签;面板随页签重新挂载,
 *  新登记的账户出现在实例 × 凭证匹配里。 */
function onPrefillDone(): void {
  credPrefill.value = null
  switchTab('check')
}
// 自己点别的页签离开(表单没走保存 / 取消):预填不留着,免得下次进这个页签
// 凭空弹出登记表单
watch(tab, (t) => {
  if (t !== 'credentials') credPrefill.value = null
})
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
/** 空态指路:运行面板的「另存为项目配置」只对协作 / 公共项目开(另存弹窗
 *  按项目种类判,私有空间不出项目档)—— 私有空间只留「在此新建」 */
const emptyHint = computed(() => props.context.kind === 'private'
  ? '这个空间还没有执行配置 —— 在此新建。'
  : '项目还没有执行配置 —— 项目管理员可在此新建,或在运行场景时把当前配置「另存为项目配置」。')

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

/** 深度编辑:进共用编辑器的项目变体(个人配置页同一份代码,带 projectId /
 *  configId 落到那一行)。push 不 replace —— 浏览器后退回到本模块的页签。 */
function openDeepEdit(r: ExecConfigRow): void {
  void router.push({
    path: '/profile/exec-configs',
    query: { projectId: String(projectId.value), configId: String(r.id) },
  })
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

// 执行配置列表只在落到该页签时拉(落到别的页签不必取;刷新走各写面自己重拉)
let xcLoaded = false
watch(tab, (t) => {
  if (t === 'exec' && !xcLoaded) {
    xcLoaded = true
    void loadXc()
  }
}, { immediate: true })
</script>

<style scoped>
/* 下划线活跃页签(与成员与令牌模块同款令牌色) */
.tabs { display: flex; gap: 0.25rem; border-bottom: 1px solid var(--sl-line); }
.tab {
  border: none;
  background: none;
  padding: 0.45rem 0.9rem;
  cursor: pointer;
  font-size: 0.875rem;
  color: var(--sl-ink-2);
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}
.tab:hover { color: var(--sl-ink); }
.tab.on { color: var(--sl-accent); border-bottom-color: var(--sl-accent); font-weight: 600; }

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
