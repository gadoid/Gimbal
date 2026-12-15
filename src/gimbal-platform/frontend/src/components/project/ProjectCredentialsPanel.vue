<!-- ProjectCredentialsPanel.vue — 项目凭证(项目「执行配置」模块的「项目凭证」
     页签,账户池;2026-12-15 起是直达页签,页头的池归属由 ExecConfigsModule 写)。
     项目凭证 = 归属项目的登录账户((system, env, username) 唯一):
     项目管理员维护(r5-2.2 起 Admin+ 不旁路),成员只读且无用户名(密码
     恒掩码;明文唯一出口 = 拨测)。registry 重构:alias/url/slot 退役
     —— 登录地址在环境×系统实例,装载在身份条目;一处改密所有装载
     同时生效。行卡对齐个人凭证页语言(username mono 领衔 + 默认 chip +
     类型徽章 + 引用计数);操作「测试」一键 + ⋯ 菜单(与 Auths 同构);
     拨测走共享 CredentialTestDialog;删除走 confirmAction。 -->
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
    <p v-if="loading" class="hint">加载中…</p>
    <div v-else-if="loadError" class="empty-cta" data-testid="prj-cred-load-error">
      <p>项目凭证读取失败 —— 不代表没有账户。</p>
      <Button variant="outline" size="sm" data-testid="prj-cred-retry" @click="load">重试</Button>
    </div>
    <div v-else-if="!rows.length" class="empty-cta" data-testid="prj-cred-empty">
      <p>尚未登记项目账户 —— 成员执行将各自使用个人凭证。</p>
      <Button v-if="canManage" variant="outline" size="sm" @click="openCreate">+ 登记账户</Button>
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
            <th style="width:8.75rem" />
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in rows" :key="c.id" :data-testid="`prj-cred-${c.id}`" class="cred-row">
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
                <span v-if="c.identityRefCount" class="svc-chip ref-chip">{{ c.identityRefCount }} 条目</span>
                <span v-if="c.scenarioRefCount" class="svc-chip ref-chip">{{ c.scenarioRefCount }} 场景</span>
                <span v-if="!c.identityRefCount && !c.scenarioRefCount" class="muted unref">未被引用</span>
              </div>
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
import { computed, onMounted, ref } from 'vue'
import {
  createProjectCredential, listProjectCredentials, patchProjectCredential,
  removeProjectCredential, setProjectCredentialDefault,
  testProjectCredential, type ProjectCredentialRow,
} from '@/api/project_credentials'
import type { AuthSession, AuthSessionPatchIn } from '@/api/auth_sessions'
import { credentialRowActions } from '@/utils/rowCaps'
import type { CredentialMenuItem } from '@/utils/rowCaps'
import { listEnvironments } from '@/api/environments'
import { listServices } from '@/api/services'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { confirmAction } from '@/utils/confirmAction'
import CredentialTestDialog from '@/components/credential/CredentialTestDialog.vue'
import CredentialForm from '@/components/credential/CredentialForm.vue'
import { blankCredentialValues, type CredentialFormValues } from '@/components/credential/credentialForm'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'

const props = defineProps<{
  project: { id: number }
  /** 能否维护(表 C credential.manage,父级按项目 context 传入;归档起
   *  由投影冻结为假)。只决定出不出「登记账户」与「登录地址」列 —— 行上的
   *  测试 / ⋯ 菜单读行能力位(授权体系切片 2c)。 */
  canManage?: boolean
}>()

/** token_type → 徽标配色档(与个人凭证页同族) */
const ttClass: Record<string, string> = {
  Bearer: 'blue', Basic: 'amber', Cookie: 'green', Authorization: 'red',
}

const rows = ref<ProjectCredentialRow[]>([])

/** 行内动作只读行上的能力位(适配在 utils/rowCaps.ts):缺位一律只读。 */
function acts(c: ProjectCredentialRow) {
  return credentialRowActions(c.capabilities, { isDefault: !!c.isDefault })
}
const MENU_TESTID: Record<CredentialMenuItem['key'], string> = {
  setDefault: 'prj-cred-def', edit: 'prj-cred-edit', delete: 'prj-cred-del',
}
function onMenu(key: CredentialMenuItem['key'], c: ProjectCredentialRow): void {
  if (key === 'setDefault') void setDefault(c)
  else if (key === 'edit') openEdit(c)
  else void remove(c)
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
  [...new Set(rows.value.map((r) => r.system).filter(Boolean))])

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
  openForm(blankCredentialValues())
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
    accountFields: (!src || typeof src !== 'object') ? {}
      : Object.fromEntries(
        Object.entries(src).map(([k, v]) => [k, v == null ? '' : String(v)])),
  })
}

/** 账号字段是否没变(存量值可能是非字符串,按字符串比) */
function sameAccountFields(
  a: Record<string, unknown> | null | undefined, b: Record<string, string>,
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
  } catch (e) {
    testResult.value = { ok: false, status_code: null, message: (e as Error).message || '请求失败' }
    testPhase.value = 'fail'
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

onMounted(async () => {
  await load()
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
.ref-chip { height: auto; min-height: 1.1875rem; padding: 0 0.5rem; font-size: 0.6875rem; cursor: default; }
.unref { font-size: 0.6875rem; }
.cell-acts { display: flex; align-items: center; justify-content: flex-end; gap: 0.375rem; }
.muted { color: var(--sl-ink-3); }
.mono { font-family: var(--font-mono, monospace); }

.err { color: var(--sl-bad); font-size: 0.78125rem; margin: 0; }
</style>
