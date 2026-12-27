<!-- ProjectCredentialsPanel.vue — 项目凭证(项目「执行配置」模块的「项目凭证」
     页签,账户池;2026-12-15 起是直达页签,页头的池归属由 ExecConfigsModule 写)。
     项目凭证 = 归属项目的登录账户((system, env, username) 唯一):
     项目管理员维护(r5-2.2 起 Admin+ 不旁路),成员只读且无用户名(密码
     恒掩码;明文唯一出口 = 拨测)。registry 重构:alias/url/slot 退役
     —— 登录地址在环境×系统实例,装载在身份条目;一处改密所有装载
     同时生效。行卡对齐个人凭证页语言(username mono 领衔 + 默认 chip +
     类型徽章 + 引用计数);操作「测试」一键 + ⋯ 菜单(与 Auths 同构);
     拨测走共享 CredentialTestDialog;删除走 confirmAction。
     2026-12-23(维护动线收尾,页面稿 P02):列表按系统 / 环境 / 凭证类型筛选 +
     搜索(客户端过滤,与「我的凭证」同一套口径);资源检查区「登记凭证」带过来
     的预填(系统 / 标签)在挂载时打开登记表单,表单关了发 prefill-done 回来源;
     行上的引用计数点开反查(GET /projects/{id}/credentials/{cid}/references,
     侧板与「我的凭证」共用 CredentialRefsSheet)。 -->
<template>
  <div class="pcp" data-testid="project-credentials">
    <div class="head">
      <span class="label">
        项目凭证<template v-if="!loadError"> · <span data-testid="prj-cred-head-count">{{ rows.length }} 个账户</span></template>
      </span>
      <span class="flex-1" />
      <button
        v-if="canManage" type="button" class="add-btn"
        data-testid="prj-cred-add" @click="openCreate"
      >+ 登记账户</button>
    </div>
    <p class="hint">
      项目共享的登录账户:手动执行可切换为项目凭证,项目集成默认用它;成员看不到明文。
    </p>
    <div
      v-if="!loading && !loadError && (rows.length || hasFilter)" class="slib-toolbar pcp-filters"
      data-testid="prj-cred-filters"
    >
      <input
        v-model="search" class="slib-search" placeholder="搜索 username / system"
        data-testid="prj-cred-search"
      />
      <!-- 客户端过滤:系统取值来自已加载数据,环境选项与表单共用(与「我的凭证」同) -->
      <select v-model="systemFilter" class="slib-search pcp-select" aria-label="按系统筛选" data-testid="prj-cred-filter-system">
        <option value="">全部系统</option>
        <option v-for="s in systemOptions" :key="s" :value="s">{{ s }}</option>
      </select>
      <select v-model="envFilter" class="slib-search pcp-select" aria-label="按环境筛选" data-testid="prj-cred-filter-env">
        <option value="">全部环境</option>
        <option v-for="e in envs" :key="e.id" :value="String(e.id)">{{ e.name }}</option>
      </select>
      <!-- P02 附带小件(页面稿 v0.43 ①):拨测记忆本机列对齐个人页 → 状态可筛 -->
      <select v-model="probeFilter" class="slib-search pcp-select" aria-label="按拨测状态筛选" data-testid="prj-cred-filter-probe">
        <option value="all">拨测:全部</option>
        <option value="ok">测通</option>
        <option value="fail">测败</option>
        <option value="untested">未测</option>
      </select>
      <span class="svc-stats tight">
        <button
          v-for="t in TT_FILTERS" :key="t" type="button" class="svc-chip"
          :class="{ on: typeFilter === t }" :data-testid="`prj-cred-tt-filter-${t}`"
          @click="typeFilter = t"
        >{{ t === 'all' ? '全部类型' : t }}</button>
      </span>
      <button v-if="hasFilter" type="button" class="svc-link" data-testid="prj-cred-filter-clear" @click="clearFilters">清除筛选</button>
      <span class="muted pcp-count" data-testid="prj-cred-filter-count">{{ filtered.length }} / {{ rows.length }}</span>
    </div>
    <p v-if="loading" class="hint">加载中…</p>
    <div v-else-if="loadError" class="empty-cta" data-testid="prj-cred-load-error">
      <p>项目凭证读取失败 —— 不代表没有账户。</p>
      <Button variant="outline" size="sm" data-testid="prj-cred-retry" @click="load">重试</Button>
    </div>
    <div v-else-if="!rows.length" class="empty-cta" data-testid="prj-cred-empty">
      <p>尚未登记项目账户 —— 成员执行将各自使用个人凭证。</p>
      <Button v-if="canManage" variant="outline" size="sm" @click="openCreate">+ 登记账户</Button>
    </div>
    <div v-else-if="!filtered.length" class="empty-cta" data-testid="prj-cred-nomatch">
      <p>没有符合筛选条件的账户。</p>
      <Button variant="outline" size="sm" data-testid="prj-cred-nomatch-clear" @click="clearFilters">清除筛选</Button>
    </div>
    <div v-else class="lib-card">
      <table class="slib-table">
        <thead>
          <tr>
            <th style="width:11rem">username</th>
            <th style="width:6.75rem">类型</th>
            <th>系统 / 环境</th>
            <th v-if="canManage" style="width:7rem">登录地址</th>
            <th style="width:8.75rem">引用</th>
            <th style="width:7.5rem">最近拨测</th>
            <th style="width:8.75rem" />
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in filtered" :key="c.id" :data-testid="`prj-cred-${c.id}`" class="cred-row">
            <td>
              <div class="cell-slot">
                <span class="mono slot-name">{{ c.username }}</span>
                <span v-if="c.isDefault" class="svc-chip def-chip" data-testid="prj-cred-default">默认</span>
              </div>
            </td>
            <td><span class="svc-flag" :class="ttClass[c.token_type] ?? 'ink'">{{ c.token_type }}</span></td>
            <td>
              <div class="mono tgt-sys">{{ c.system }}</div>
              <span class="muted tgt-ctx">{{ envName(c.envId) }}</span>
            </td>
            <td v-if="canManage">
              <div class="mono muted tgt-url" :title="c.loginUrl || '实例未配置(服务注册页「实例配置」维护)'">
                {{ c.loginUrl || '—' }}
              </div>
            </td>
            <td>
              <div class="cell-refs">
                <!-- 引用方向:身份条目按 ref 装载本账户;场景经条目取到 —— 点开反查
                     (数据取项目池的端点,侧板与「我的凭证」共用 CredentialRefsSheet) -->
                <button
                  v-if="c.identityRefCount" type="button" class="svc-chip"
                  :data-testid="`prj-cred-refs-${c.id}`"
                  :title="`${c.identityRefCount} 个身份条目 ref 本账户 — 点击反查`"
                  @click="openRefs(c)"
                >{{ c.identityRefCount }} 条目</button>
                <button
                  v-if="c.scenarioRefCount" type="button" class="svc-chip"
                  :data-testid="`prj-cred-refs-scenario-${c.id}`"
                  :title="`${c.scenarioRefCount} 个场景引用装载本账户的条目,点击反查`"
                  @click="openRefs(c)"
                >{{ c.scenarioRefCount }} 场景</button>
                <span v-if="!c.identityRefCount && !c.scenarioRefCount" class="muted unref">未被引用</span>
              </div>
            </td>
            <td>
              <!-- 最近拨测(本机记忆,与「我的凭证」同一份:个人页测过、这里
                   同 id 的行带同一结论;不是事实源,刷新页仍在、换浏览器即无) -->
              <span
                v-if="testMemory[c.id]" class="svc-flag mem-flag"
                :class="testMemory[c.id].ok ? 'green' : 'red'"
                :data-testid="`prj-cred-probe-${c.id}`"
                :title="`上次测试:${testMemory[c.id].ok ? '成功' : '失败'} · ${shortDateTime(new Date(testMemory[c.id].at))}(本机记录)`"
              >{{ testMemory[c.id].ok ? '✓ 测通' : '✗ 测败' }}</span>
              <span v-else class="muted" :data-testid="`prj-cred-probe-${c.id}`">未测</span>
            </td>
            <td>
              <!-- 行内动作读行上的能力位(缺位即只读);已是默认的那行不出「设为默认」 -->
              <div class="cell-acts" v-if="acts(c).probe || acts(c).menu.length">
                <button v-if="acts(c).probe" type="button" class="svc-link" :data-testid="`prj-cred-test-${c.id}`" @click="test(c)">测试</button>
                <DropdownMenu v-if="acts(c).menu.length">
                  <DropdownMenuTrigger class="more-btn" aria-label="账户操作" :data-testid="`prj-cred-more-${c.id}`">⋯</DropdownMenuTrigger>
                  <DropdownMenuContent align="end" class="sl-menu">
                    <DropdownMenuItem v-for="item in acts(c).menu" :key="item.key"
                                      :class="['sl-menu-item', { danger: item.danger }]"
                                      :data-testid="`${MENU_TESTID[item.key]}-${c.id}`"
                                      @click="onMenu(item.key, c)">{{ item.label }}</DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 新建 / 编辑(仅项目管理员;成员视图无入口)。表单与个人凭证页共用同一张
         (CredentialForm,多用户执行改造第一批):项目凭证因此多出 账号字段 / token 类型 /
         有效期 —— 后端 /projects/{id}/credentials 一直收,此前表单没给。 -->
    <Dialog :open="formOpen" @update:open="formOpen = $event">
      <DialogContent class="max-w-[32.5rem]">
        <DialogHeader>
          <DialogTitle>{{ editing ? '编辑项目账户' : '登记项目账户' }}</DialogTitle>
        </DialogHeader>
        <CredentialForm
          :key="formKey"
          :initial-values="formInitial"
          :editing="!!editing"
          :envs="envs"
          :registered-systems="svcSystems"
          :known-systems="knownSystems"
          :catalog-loaded="svcLoaded"
          :min-password="6"
          min-password-message="密码至少 6 位(短密码不受执行记录按值掩码保护)"
          password-placeholder="至少 6 位"
          @submit="save"
        >
          <template #footer>
            <p class="hint">至少 6 位 —— 短密码不受执行记录按值掩码保护(项目成员可见)</p>
            <p v-if="formError" class="err">{{ formError }}</p>
            <DialogFooter class="mt-1">
              <Button type="button" variant="outline" @click="formOpen = false">取消</Button>
              <Button type="submit" data-testid="prj-cred-save" :disabled="saving">
                {{ saving ? '保存中…' : '保存' }}
              </Button>
            </DialogFooter>
          </template>
        </CredentialForm>
      </DialogContent>
    </Dialog>

    <!-- 拨测结果(与个人凭证页共享件) -->
    <CredentialTestDialog
      :open="testOpen"
      :target="testTarget && { name: `${testTarget.system} / ${testTarget.username}`,
                               target: testTarget.loginUrl || '实例未配置登录地址' }"
      :phase="testPhase"
      :result="testResult"
      @update:open="testOpen = $event"
      @retest="onRetest"
    />

    <!-- 被引用反查侧板(与个人凭证页共享件)。项目池的删除不按引用拦截
         (依赖它的实例下次执行暂停),没有个人页那条底部预警 -->
    <CredentialRefsSheet
      :open="refsOpen"
      :title="refsTitle"
      :loading="refsLoading"
      :data="refsData"
      :env-name="envName"
      @update:open="refsOpen = $event"
    />
    <!-- P02 批量换绑(v0.43 ①):凭证行「换成另一个账户」,弹窗共用件 -->
    <RebindAccountDialog
      :open="rebindTarget !== null"
      :source="rebindTarget"
      :accounts="rebindAccounts"
      :accounts-failed="rebindAccountsFailed"
      :load-refs="rebindLoadRefs"
      :pool="rebindPool"
      :reload-accounts="reloadRebindAccounts"
      @update:open="v => { if (!v) closeRebind() }"
      @rebound="onRebound"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * ProjectCredentialsPanel —— 项目账户池面板。
 * api/project_credentials:列表(成员视图 username='')、建/改/换默认/
 * 删/拨测(后端 _manage_gate 分权:项目管理员,r5-2.2 起 Admin+ 不旁路;
 * 审计 project.credential.write)。实体键 (system, env, username) 编辑
 * 态锁定;能改的是口令与展示属性(token 类型 / 有效期 / 账号字段)。
 * 表单与个人凭证页共用 components/credential/CredentialForm.vue(多用户
 * 执行改造第一批,台账 §3.99);patch 只带改动的键。
 */
import { computed, onMounted, ref, watch } from 'vue'
import {
  createProjectCredential, getProjectCredentialReferences, listProjectCredentials,
  patchProjectCredential, removeProjectCredential, setProjectCredentialDefault,
  testProjectCredential, type ProjectCredentialRow,
} from '@/api/project_credentials'
import type { AuthReferences, AuthSession, AuthSessionPatchIn } from '@/api/auth_sessions'
import { credentialRowActions } from '@/utils/rowCaps'
import type { CredentialMenuItem } from '@/utils/rowCaps'
import { listEnvironments } from '@/api/environments'
import { listServices } from '@/api/services'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { confirmAction } from '@/utils/confirmAction'
import { shortDateTime } from '@/utils/datetime'
import {
  loadTestMemory as loadMem, rememberTest as rememberMem,
  type TestMemoryEntry,
} from '@/utils/credentialTestMemory'
import CredentialForm from '@/components/credential/CredentialForm.vue'
import CredentialRefsSheet from '@/components/credential/CredentialRefsSheet.vue'
import RebindAccountDialog from '@/components/credential/RebindAccountDialog.vue'
import type {
  RebindPool, RebindSource, RebindTarget,
} from '@/components/credential/RebindAccountDialog.vue'
import { useAuthStore } from '@/stores/auth'
import CredentialTestDialog from '@/components/credential/CredentialTestDialog.vue'
import { blankCredentialValues, type CredentialFormValues } from '@/components/credential/credentialForm'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'

const props = defineProps<{
  filterSystem?: string
  filterEnv?: string
  project: { id: number }
  /** 资源检查区「登记凭证」带过来的预填(实例的系统与当前标签):挂载时
   *  按它打开登记表单;表单关了(保存或取消)发 prefill-done,由模块切回来源 */
  prefill?: { system: string; envId: number } | null
  /** 能否维护(表 C credential.manage,父级按项目 context 传入;归档起
   *  由投影冻结为假)。只决定出不出「登记账户」与「登录地址」列 —— 行上的
   *  测试 / ⋯ 菜单读行能力位(授权体系切片 2c)。 */
  canManage?: boolean
}>()
const emit = defineEmits<{ 'prefill-done': []; 'clear-filter': [] }>()

/** token_type → 徽标配色档(与个人凭证页同族) */
const ttClass: Record<string, string> = {
  Bearer: 'blue', Basic: 'amber', Cookie: 'green', Authorization: 'red',
}

const rows = ref<ProjectCredentialRow[]>([])

// ── 最近拨测列(P02 附带小件):与「我的凭证」同一份本机记忆;声明在
//    用它的 filtered 之前 ──────────────────────────────────────────
const testMemory = ref<Record<number, TestMemoryEntry>>(loadMem())

// ── 筛选(客户端过滤;项目池接口一次给全量,没有分页参数)──────────────
const TT_FILTERS = ['all', 'Bearer', 'Basic', 'Cookie', 'Authorization'] as const
const search = ref('')
const systemFilter = ref('')
const envFilter = ref('')
watch(() => [props.filterSystem, props.filterEnv], ([system, env]) => {
  systemFilter.value = system ?? ''
  envFilter.value = env ?? ''
}, { immediate: true })
const typeFilter = ref<(typeof TT_FILTERS)[number]>('all')
// 拨测状态筛选(P02 附带小件,页面稿 v0.43 ①):口径 = 本机记忆列
const probeFilter = ref<'all' | 'ok' | 'fail' | 'untested'>('all')
const hasFilter = computed(() => Boolean(
  search.value.trim() || systemFilter.value || envFilter.value
  || typeFilter.value !== 'all' || probeFilter.value !== 'all'))
const systemOptions = computed<string[]>(() =>
  [...new Set([...rows.value.map((r) => r.system), systemFilter.value].filter(Boolean))].sort())
/** 成员视图的 username 是空的(服务端掩码):搜索只按系统命中 */
const filtered = computed<ProjectCredentialRow[]>(() => {
  const q = search.value.trim().toLowerCase()
  return rows.value.filter((c) =>
    (!q || c.username.toLowerCase().includes(q) || c.system.toLowerCase().includes(q))
    && (!systemFilter.value || c.system === systemFilter.value)
    && (!envFilter.value || String(c.envId) === envFilter.value)
    && (typeFilter.value === 'all' || c.token_type === typeFilter.value)
    && (probeFilter.value === 'all'
        || (probeFilter.value === 'untested' ? !testMemory.value[c.id]
            : testMemory.value[c.id]?.ok === (probeFilter.value === 'ok'))))
})
function clearFilters(): void {
  if (props.filterSystem || props.filterEnv) emit('clear-filter')
  search.value = ''
  systemFilter.value = ''
  envFilter.value = ''
  typeFilter.value = 'all'
  probeFilter.value = 'all'
}


/** 行内动作只读行上的能力位(适配在 utils/rowCaps.ts):缺位一律只读。 */
function acts(c: ProjectCredentialRow) {
  return credentialRowActions(c.capabilities, {
    isDefault: !!c.isDefault,
    // 换绑同时要看:平台能力 ops.write + 本面板的管理视图 —— 成员视图的
    // 行用户名是掩码,不能当发起账户(自评审整改,台账 §3.169)
    canRebind: canRebind.value && props.canManage === true })
}
const MENU_TESTID: Record<CredentialMenuItem['key'], string> = {
  setDefault: 'prj-cred-def', edit: 'prj-cred-edit', delete: 'prj-cred-del',
  rebind: 'prj-cred-rebind',
}
function onMenu(key: CredentialMenuItem['key'], c: ProjectCredentialRow): void {
  if (key === 'setDefault') void setDefault(c)
  else if (key === 'edit') openEdit(c)
  else if (key === 'rebind') void openRebind(c)
  else void remove(c)
}

// ── P02 批量换绑(v0.43 ①):改的是全局身份条目,只看 ops.write 能力 ──
let authStore: ReturnType<typeof useAuthStore> | null = null
const canRebind = computed(() => {
  // 惰性取 store:无活动 Pinia 的宿主(单测桩)按无能力处理 ——
  // 生产环境 Pinia 恒在,能力判定不受影响
  try {
    return (authStore ??= useAuthStore()).can('ops.write')
  } catch {
    return false
  }
})
const rebindTarget = ref<RebindSource | null>(null)
const rebindAccounts = ref<RebindTarget[]>([])
/** 候选账户读取失败:弹窗按失败说明、不能提交 —— 空清单不是「没有其他
 *  账户」,半份清单的预演会把多候选误判成唯一(第二轮评审 P2-05) */
const rebindAccountsFailed = ref(false)
/** 打开代次:快速关掉 A 再打开 B 时,A 晚到的候选列表不得覆盖 B 的
 *  (2026-12-26 评审 P2-07) */
let rebindSeq = 0

function closeRebind(): void {
  rebindSeq += 1
  rebindTarget.value = null
}

/** 打开即重取项目池筛同系统:成员视图的行用户名是掩码,不能当候选。 */
async function openRebind(c: ProjectCredentialRow) {
  const my = ++rebindSeq
  rebindTarget.value = { id: c.id, system: c.system, envId: c.envId,
                          username: c.username, isDefault: !!c.isDefault }
  rebindAccounts.value = []
  rebindAccountsFailed.value = false
  await loadRebindAccounts(my, c.system)
}

/** 取候选账户(项目池整取 —— 预演要的是完整的池)。打开时取一次;服务端报
 *  「账户池变了」时弹窗经 reloadAccounts 再取一次:不清旧清单,新的到了整体
 *  替换(2026-12-26 第三轮评审 P1-02)。 */
async function loadRebindAccounts(my: number, system: string): Promise<void> {
  try {
    const list = await listProjectCredentials(props.project.id)
    if (my !== rebindSeq) return   // 关了又开了别的账户:晚到的候选不覆盖
    rebindAccounts.value = list.items
      .filter(a => a.system === system)
      .map(a => ({ id: a.id, envId: a.envId, username: a.username,
                   isDefault: !!a.isDefault }))
    rebindAccountsFailed.value = false
  } catch {
    // 取候选失败不拦弹窗,但弹窗照实说「读取失败」、不能提交 —— 重开一次即可。
    // 清单一并清掉:半旧的清单配「读取失败」会让人以为还能选
    if (my === rebindSeq) {
      rebindAccounts.value = []
      rebindAccountsFailed.value = true
    }
  }
}

/** 所选账户所在的池 = 本项目的凭证池(提交时一并声明) */
const rebindPool = computed<RebindPool>(() => ({
  source: 'project', projectId: props.project.id,
}))
const reloadRebindAccounts = (): Promise<void> =>
  loadRebindAccounts(rebindSeq, rebindTarget.value?.system ?? '')

const rebindLoadRefs = computed(() => {
  const t = rebindTarget.value
  const pid = props.project.id
  return t ? () => getProjectCredentialReferences(pid, t.id) : null
})

/** 换绑成功只重取列表(引用计数随 ref 变化);关弹窗由弹窗自己发
 *  update:open=false —— 它带打开代次:A 的提交在途时关掉又开了 B,A 回来
 *  不关 B(2026-12-26 评审 P2-07)。 */
async function onRebound() {
  await load()
}
const loading = ref(true)
/** 列表读取失败(FE-02):失败 ≠ 没有账户 —— 空态「尚未登记」只给真读到的空
 *  列表(页面稿 P02:读取失败时提供重试,不能显示为「没有账户」) */
const loadError = ref(false)
const envNames = ref<Record<number, string>>({})
const envs = ref<Array<{ id: number; name: string }>>([])

const formOpen = ref(false)
const editing = ref<AuthSession | null>(null)
const saving = ref(false)
const formError = ref('')
/** 每次打开弹窗递增:表单组件在建立时取初值(弹窗关着时它不在树上) */
const formKey = ref(0)
const formInitial = ref<CredentialFormValues>(blankCredentialValues())

// ── 系统主档读面(与个人凭证页对称,C2a):选项来自主档 ───────────
const svcSystems = ref<string[]>([])
/** 主档不可达时不标「未注册」(避免误报) */
const svcLoaded = ref(false)
/** 表单的系统选项来源之二:列表行出现过的系统(之一是主档;编辑行可能是主档外存量) */
const knownSystems = computed<string[]>(() =>
  [...new Set([
    ...rows.value.map((r) => r.system).filter(Boolean),
    ...(props.prefill?.system ? [props.prefill.system] : []),
  ])])

const envName = computed(() => (id: number | null) =>
  id == null ? '环境未定' : envNames.value[id] ?? `环境 #${id}`)

async function load(): Promise<void> {
  loading.value = true
  loadError.value = false
  try {
    const out = await listProjectCredentials(props.project.id)
    rows.value = out.items
  } catch (e) {
    rows.value = []
    loadError.value = true
    showError('加载项目凭证', e)
  } finally {
    loading.value = false
  }
}

function openForm(values: CredentialFormValues): void {
  formInitial.value = values
  formKey.value += 1
  formError.value = ''
  formOpen.value = true
}

function openCreate(): void {
  editing.value = null
  openForm(blankCredentialValues({ system: systemFilter.value, envId: envFilter.value }))
}

function openEdit(c: AuthSession): void {
  editing.value = c
  const src = c.accountFields
  openForm({
    system: c.system,
    envId: c.envId != null ? String(c.envId) : '',
    username: c.username,
    password: '',
    token_type: c.token_type as CredentialFormValues['token_type'],
    expires_in: c.expires_in,
    // 原样交给共用表单(存量可能是数字 / 嵌套;没动过的行由表单按原值提交)
    accountFields: (!src || typeof src !== 'object' || Array.isArray(src)) ? {} : { ...src },
  })
}

/** 账号字段是否没变(存量值可能是非字符串,按字符串比) */
function sameAccountFields(
  a: Record<string, unknown> | null | undefined, b: Record<string, unknown>,
): boolean {
  const norm = (ent: Array<[string, unknown]>) =>
    JSON.stringify(ent.map(([k, v]) => [k, v == null ? '' : String(v)]).sort())
  return norm(Object.entries(a ?? {})) === norm(Object.entries(b))
}

/** 实体键 (system, env, username) 编辑态锁定;能改的是口令与展示属性
 *  (token 类型 / 有效期 / 账号字段)。patch 只带改动的键:口令留空 = 不改,
 *  什么都没动 = 不发请求、表单直接关。 */
async function save(v: CredentialFormValues): Promise<void> {
  formError.value = ''
  const row = editing.value
  const patch: AuthSessionPatchIn = {}
  if (row) {
    if (v.password) patch.password = v.password
    if (v.token_type !== row.token_type) patch.token_type = v.token_type
    if (v.expires_in !== row.expires_in) patch.expires_in = v.expires_in
    if (!sameAccountFields(row.accountFields, v.accountFields)) {
      patch.accountFields = v.accountFields
    }
    if (!Object.keys(patch).length) {
      formOpen.value = false
      return
    }
  }
  saving.value = true
  try {
    if (row) {
      await patchProjectCredential(props.project.id, row.id, patch)
    } else {
      await createProjectCredential(props.project.id, {
        system: v.system,
        envId: Number(v.envId),
        username: v.username,
        password: v.password,
        token_type: v.token_type,
        expires_in: v.expires_in,
        accountFields: v.accountFields,
      })
    }
    formOpen.value = false
    toast.success('项目账户已保存')
    await load()
  } catch (e) {
    formError.value = String((e as Error)?.message ?? e)
  } finally {
    saving.value = false
  }
}

async function setDefault(c: AuthSession): Promise<void> {
  try {
    await setProjectCredentialDefault(props.project.id, c.id)
    toast.success(`「${c.username}」默认已切换`)
    await load()
  } catch (e) {
    showError('切换默认', e)
  }
}

// ── 拨测:状态机与个人凭证页同构(共享弹框) ──────────────────────
const testOpen = ref(false)
const testPhase = ref<'testing' | 'success' | 'fail'>('testing')
const testResult = ref<{ ok: boolean; status_code: number | null; message: string } | null>(null)
const testTarget = ref<AuthSession | null>(null)

async function runTest(c: AuthSession): Promise<void> {
  testTarget.value = c
  testResult.value = null
  testPhase.value = 'testing'
  testOpen.value = true
  try {
    const r = await testProjectCredential(props.project.id, c.id)
    testResult.value = { ok: r.ok, status_code: null, message: r.message }
    testPhase.value = r.ok ? 'success' : 'fail'
    // 结果落本机记忆(与「我的凭证」同一份,行内徽标与状态筛选同源)
    testMemory.value = rememberMem(testMemory.value, c.id, r.ok)
  } catch (e) {
    testResult.value = { ok: false, status_code: null, message: (e as Error).message || '请求失败' }
    testPhase.value = 'fail'
    testMemory.value = rememberMem(testMemory.value, c.id, false)
  }
}
function test(c: AuthSession): void {
  void runTest(c)
}

function onRetest(): void {
  if (testTarget.value) void runTest(testTarget.value)
}

async function remove(c: AuthSession): Promise<void> {
  const ok = await confirmAction(
    `删除项目账户「${c.system} / ${c.username}」?依赖它的项目源实例下次执行将暂停。`,
    '删除项目账户',
    { danger: true, confirmButtonText: '删除' },
  )
  if (!ok) return
  try {
    await removeProjectCredential(props.project.id, c.id)
    toast.success('项目账户已删除')
    await load()
  } catch (e) {
    showError('删除项目账户', e)
  }
}

// ── 被引用反查(侧板与个人凭证页共用;数据取项目池的端点)──────────
const refsOpen = ref(false)
const refsLoading = ref(false)
const refsData = ref<AuthReferences | null>(null)
const refsTarget = ref<AuthSession | null>(null)
const refsTitle = computed(() => {
  const t = refsTarget.value
  if (!t) return ''
  // 成员视图没有账号(username 掩码):标题用 系统 / 环境名
  return `被引用 · ${t.username || `${t.system} / ${envName.value(t.envId)}`}`
})
function openRefs(c: ProjectCredentialRow): void {
  refsTarget.value = c
  refsData.value = null
  refsOpen.value = true
  void loadRefs()
}
async function loadRefs(): Promise<void> {
  const t = refsTarget.value
  if (!t) return
  refsLoading.value = true
  try {
    refsData.value = await getProjectCredentialReferences(props.project.id, t.id)
  } catch (e) {
    showError('反查', e)
    refsData.value = null
  } finally {
    refsLoading.value = false
  }
}

// ── 预填登记(资源检查区「登记凭证」带系统与标签过来)────────────────
watch(formOpen, (open) => {
  if (!open && props.prefill) emit('prefill-done')
})

onMounted(async () => {
  await load()
  if (props.prefill) {
    editing.value = null
    openForm(blankCredentialValues({
      system: props.prefill.system, envId: String(props.prefill.envId) }))
  }
  listEnvironments().then((rows_) => {
    envs.value = rows_.map((e) => ({ id: e.id, name: e.name }))
    envNames.value = Object.fromEntries(rows_.map((e) => [e.id, e.name]))
  }).catch(() => { /* 环境名缺席时回落 #id */ })
  // 系统选项自主档(svcLoaded 未达前不判「未注册」)
  listServices()
    .then((out) => {
      svcSystems.value = [...new Set(out.services.map((s) => s.system).filter(Boolean))]
      svcLoaded.value = true
    })
    .catch(() => { /* 主档不可达 — 选项退化为行并集 */ })
})
</script>

<style scoped>
.pcp { display: flex; flex-direction: column; gap: 0.5rem; }
.pcp-filters { flex-wrap: wrap; }
.pcp-select { width: auto; height: 2.125rem; }
.pcp-count { font-size: 0.75rem; margin-left: auto; white-space: nowrap; }
.head { display: flex; align-items: center; gap: 0.5rem; }
.label { font-size: 0.8125rem; font-weight: 600; color: var(--sl-ink); }
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.add-btn {
  height: 1.75rem;
  padding: 0 0.75rem;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--proof-on-primary);
  background: var(--sl-accent);
  border: none;
  border-radius: 0.375rem;
  cursor: pointer;
  white-space: nowrap;
}
.add-btn:hover { background: var(--proof-light-primary); }

.cred-row:hover td { background: var(--sl-row-hover); }
.cell-slot { display: flex; align-items: center; gap: 0.375rem; min-width: 0; flex-wrap: wrap; }
.slot-name { font-size: 0.78125rem; font-weight: 600; color: var(--sl-ink); }
.def-chip { height: auto; min-height: 1.1875rem; padding: 0 0.5rem; font-size: 0.6875rem; }
.tgt-sys {
  font-size: 0.78125rem;
  max-width: 18rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tgt-url {
  font-size: 0.6875rem;
  max-width: 18rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tgt-ctx { font-size: 0.6875rem; }
.cell-refs { display: flex; flex-wrap: wrap; gap: 0.25rem; align-items: center; }
.unref { font-size: 0.6875rem; }
/* 拨测徽标:与「我的凭证」同款(那份是 Auths.vue 的 scoped 样式,这里要自带) */
.mem-flag { font-size: 0.6875rem; white-space: nowrap; }
.cell-acts { display: flex; align-items: center; justify-content: flex-end; gap: 0.375rem; }
.muted { color: var(--sl-ink-3); }
.mono { font-family: var(--font-mono, monospace); }

.err { color: var(--sl-bad); font-size: 0.78125rem; margin: 0; }
</style>
