/**
 * AdaptationBatchDetail —— 批次工作台(§6,admin-only):
 *   - ops 按状态渲染(pending 有操作组,applied/conflict 无);
 *   - 应用 → applyOp + 重载;
 *   - 无资格直入 → getBatch 403 capability_forbidden → 无权占位
 *     (§8;authz W8 按 code 分发:其他 403 不误占 —— dev-plan 测试项);
 *   - 合并:selection → 种子 → 构造成功后 skip 两条源 op;取消 → 清种子;
 *   - 回滚:确认 → rollbackBatch → restored/conflicts 面板;
 *   - 分层 carry 批的操作面(清理 1e):项目层批落在本人的私有空间 → 属主
 *     有操作面;不是本人空间、也不是项目管理员 → 只读视图。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import AdaptationBatchDetail from '@/views/AdaptationBatchDetail.vue'
import OpConstructDialog from '@/components/adaptations/OpConstructDialog.vue'
import { useAuthStore } from '@/stores/auth'
import * as api from '@/api/adaptations'
import * as confirmModule from '@/utils/confirmAction'
import { ApiError } from '@/api/http'
import * as scenarioApi from '@/api/scenario-composer'
import * as projectsApi from '@/api/projects'

// 工作台另查一次本人私有空间来定操作面;缺省空,分层用例按需给值
vi.mock('@/api/projects', () => ({ listMemberProjects: vi.fn() }))

const scenario = {
  meta: { scenarioId: 'sc-1', name: 'T', module: 'order', priority: 1,
          system: ['fin'] },
  steps: [{ call: { view_hints: {}, headers: {} },
            request: { body: { amount: '${var.amount}', legacy_field: 'L',
                               settle_type: '1' } } }],
  config: { vars: { amount: 100 } },
  dataSetCount: 0, stepCount: 1, tags: [],
} as never

function opIn(id: number, opType: string, payload: Record<string, unknown>,
              status = 'pending'): api.OpOut {
  return {
    id, batchId: 'bt-1', scenarioId: 'sc-1', datasetId: null, opType,
    payload, status: status as api.OpOut['status'], appliedAt: null,
    note: null,
  } as api.OpOut
}

const detail: api.BatchDetail = {
  batchId: 'bt-1', endpointId: 'fin.order.add', fromVersion: '1.0.0',
  toVersion: '1.1.0', status: 'open', operatorId: 1,
  createdAt: '2026-08-22T10:00:00Z', closedAt: null,
  opCounts: { pending: 3 },
  ops: [
    opIn(11, 'addField', { step: 0, field: 'extra', value: 'E' }),
    opIn(12, 'removeField', { step: 0, field: 'legacy_field' }),
    opIn(13, 'mapValue', { step: 0, field: 'settle_type', map: {} },
         'conflict'),
  ],
  snapshots: [
    { entityType: 'scenario', entityId: 'sc-1' },
    { entityType: 'dataset', entityId: 'ds-1' },
  ],
}

/** authz W8:批次详情是 users.manage 面 —— admin=true 注入全能力。 */
function login(admin: boolean) {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.currentUser = {
    id: admin ? 1 : 2, username: 'u',
    role: admin ? 'super_admin' : 'user',
  } as never
  auth.capabilities = admin
    ? ['users.manage', 'ops.write', 'alias.write'] : []
}

async function mountPage() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/adaptations/batches/:batchId', component: { template: '<div/>' } },
      { path: '/adaptations', component: { template: '<div/>' } },
    ],
  })
  router.push('/adaptations/batches/bt-1')
  await router.isReady()
  const w = mount(AdaptationBatchDetail, {
    global: { plugins: [router] },
  })
  await flushPromises()
  return w
}

describe('AdaptationBatchDetail', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
    vi.spyOn(api, 'getBatch').mockResolvedValue(detail)
    vi.spyOn(scenarioApi, 'getScenario').mockResolvedValue(scenario)
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([])
  })

  it('头部 + ops 按状态渲染:pending 有操作组,conflict 只显示状态', async () => {
    login(true)
    const w = await mountPage()

    expect(w.text()).toContain('fin.order.add')
    expect(w.text()).toContain('1.0.0 → 1.1.0')
    const rows = w.findAll('.op-row')
    expect(rows.length).toBe(3)
    expect(rows[0].findAll('.op-action').length).toBeGreaterThan(0)  // pending
    expect(rows[2].findAll('.op-action').length).toBe(0)             // conflict
    expect(w.text()).toContain('快照')
    expect(w.text()).toContain('sc-1')
    w.unmount()
  })

  it('应用一条 pending op → applyOp(id) + 重载', async () => {
    login(true)
    const applySpy = vi.spyOn(api, 'applyOp').mockResolvedValue(
      opIn(11, 'addField', {}, 'applied'))
    const w = await mountPage()

    await w.findAll('.op-row')[0].find('[data-action="apply"]').trigger('click')
    await flushPromises()

    expect(applySpy).toHaveBeenCalledWith(11)
    expect(api.getBatch).toHaveBeenCalledTimes(2)   // 初载 + 重载
    w.unmount()
  })

  it('无资格:getBatch 403 capability_forbidden → 无权占位(工作台不可达)', async () => {
    login(false)
    // authz 后端 9.7 统一契约:403 detail={code:'capability_forbidden',
    // capability:'ops.write'} → http.ts 归一 code='capability_forbidden'
    // (读门 = 平台 ops.write ∨ 批所在项目的 carry.batch.manage)
    vi.mocked(api.getBatch).mockRejectedValue(
      new ApiError(403, 'capability_forbidden', 'requires capability: ops.write',
        { code: 'capability_forbidden', capability: 'ops.write' }))
    const w = await mountPage()

    // 称谓按 D11:不出现裸的「管理员」
    expect(w.text()).toContain('技术运营及以上')
    expect(w.text()).not.toMatch(/(?<!项目|超级)管理员/)
    expect(w.find('.op-row').exists()).toBe(false)     // 工作台不渲染
    expect(w.text()).not.toContain('批次不存在或已清理')  // 非 404 空态
    expect(w.text()).not.toContain('fin.order.add')
    w.unmount()
  })

  it('其他 403 不误占无权占位(authz W8 按 code 分发):password_change_required 走通用报错', async () => {
    login(true)
    vi.mocked(api.getBatch).mockRejectedValue(
      new ApiError(403, 'password_change_required', '密码已被重置,请先修改密码',
        { code: 'password_change_required' }))
    const w = await mountPage()
    expect(w.text()).not.toContain('技术运营及以上')     // 不误占
    w.unmount()
  })

  it('合并:选中一删一增 → 构造 renameField 成功后 skip 两条源 op', async () => {
    login(true)
    const createSpy = vi.spyOn(api, 'createOp').mockResolvedValue(
      opIn(99, 'renameField', { step: 0, from: 'legacy_field', to: 'extra' }))
    const skipSpy = vi.spyOn(api, 'skipOp').mockImplementation(
      (id: number) => Promise.resolve(opIn(id, 'removeField', {}, 'skipped')))
    const w = await mountPage()
    const vm = w.vm as unknown as {
      selectedOps: api.OpOut[]
      startMerge: () => void
    }

    vm.selectedOps = [detail.ops[0], detail.ops[1]]   // add + remove 同 step
    await vm.startMerge()

    // startMerge 只打开预填对话框(§6.3);listScenarios 未 mock(真实请求
    // 必败 → 下拉为空),经 defineExpose({form, submit}) 契约手填场景并提交
    const dlg = w.findComponent(OpConstructDialog)
    const dvm = dlg.vm as unknown as {
      form: { scenarioId: string }
      submit: () => Promise<void>
    }
    dvm.form.scenarioId = 'sc-1'
    await dvm.submit()
    await flushPromises()

    expect(createSpy).toHaveBeenCalledWith('bt-1', {
      opType: 'renameField', scenarioId: 'sc-1', datasetId: null,
      payload: { step: 0, from: 'legacy_field', to: 'extra' },
    })
    expect(skipSpy).toHaveBeenCalledWith(11)
    expect(skipSpy).toHaveBeenCalledWith(12)
    expect(api.getBatch).toHaveBeenCalledTimes(2)      // 末尾重载
    w.unmount()
  })

  it('回滚:确认 → rollbackBatch → restored/conflicts 面板', async () => {
    login(true)
    vi.spyOn(confirmModule, 'confirmAction')
      .mockResolvedValue(true)   // 新栈确认(取消/ESC=false 语义在 confirmAction 单测)
    const rbSpy = vi.spyOn(api, 'rollbackBatch').mockResolvedValue({
      batchId: 'bt-1', status: 'rolled_back',
      restored: [{ entityType: 'scenario', entityId: 'sc-1' }],
      conflicts: [
        { entityType: 'dataset', entityId: 'ds-1', note: '恢复写入被拒,已跳过' },
      ],
    })
    const w = await mountPage()

    await w.find('[data-action="rollback"]').trigger('click')
    await flushPromises()

    expect(rbSpy).toHaveBeenCalledWith('bt-1')
    // 报告对话框经 Portal 渲染 → body 断言
    expect(document.body.textContent).toContain('sc-1')
    expect(document.body.textContent).toContain('恢复写入被拒,已跳过')
    w.unmount()
  })

  /** 项目列表行(授权体系切片 1g:每行带表 C 的项目级投影 behaviors)。 */
  function projectRow(id: number, kind: 'private' | 'normal', batchManage: boolean) {
    return {
      id, name: `P${id}`, kind, description: '', memberCount: 1,
      myRole: kind === 'private' ? null : batchManage ? 'admin' : 'member',
      behaviors: { 'carry.batch.manage': batchManage },
    } as never
  }

  /** 按给定的批次详情挂载(getBatch 的 mock 换成该详情)。 */
  async function mountPageWith(d: typeof detail) {
    vi.spyOn(api, 'getBatch').mockResolvedValue(d)
    return mountPage()
  }

  it('分层 carry 批:项目层批落在本人的私有空间 → 属主有操作面(表 C carry.batch.manage)', async () => {
    login(false)                       // 无 ops.write
    useAuthStore().projects = []       // 私有空间不在 auth.projects 里
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([projectRow(77, 'private', true)])
    vi.spyOn(api, 'getBatch').mockResolvedValue({
      ...detail, carryScope: 'project', carryScopeId: 77,
    })
    const w = await mountPage()

    expect(w.find('[data-action="construct"]').exists()).toBe(true)
    expect(w.text()).not.toContain('只读视图')
    expect(w.findAll('.op-row')[0].findAll('.op-action').length).toBeGreaterThan(0)
    w.unmount()
  })

  it('分层 carry 批:项目层批上只是普通成员(无 carry.batch.manage)→ 只读视图', async () => {
    login(false)
    useAuthStore().projects = []
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([projectRow(88, 'normal', false)])
    vi.spyOn(api, 'getBatch').mockResolvedValue({
      ...detail, carryScope: 'project', carryScopeId: 88,
    })
    const w = await mountPage()

    expect(w.find('[data-action="construct"]').exists()).toBe(false)
    expect(w.text()).toContain('只读视图')
    w.unmount()
  })

  it('分层 carry 批:项目层批的本项目管理员 → 有操作面(读列表下发的位,不读 /auth/me 的角色快照)', async () => {
    login(false)
    useAuthStore().projects = []       // 角色快照故意留空:判定不读 auth.projects
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([projectRow(5, 'normal', true)])
    vi.spyOn(api, 'getBatch').mockResolvedValue({
      ...detail, carryScope: 'project', carryScopeId: 5,
    })
    const w = await mountPage()

    expect(w.find('[data-action="construct"]').exists()).toBe(true)
    expect(w.text()).not.toContain('只读视图')
    w.unmount()
  })

  it('平台 admin 不加分:不是项目管理员的 Admin+ 对项目层批只读;别人的个人层批同样只读(写批不旁路)', async () => {
    login(true)
    useAuthStore().projects = [{ id: 5, name: 'P', kind: 'normal', role: 'member' }]
    vi.mocked(projectsApi.listMemberProjects).mockResolvedValue([projectRow(5, 'normal', false)])
    const project = await mountPageWith({
      ...detail, carryScope: 'project', carryScopeId: 5,
    })
    expect(project.find('[data-action="construct"]').exists()).toBe(false)
    expect(project.text()).toContain('只读视图')
    project.unmount()

    // 个人层批:Admin+ 写不得(与不存在同形)—— 此前 Admin+ 一律有操作面
    const personal = await mountPageWith({
      ...detail, carryScope: 'user', carryScopeId: 2,
    })
    expect(personal.find('[data-action="construct"]').exists()).toBe(false)
    personal.unmount()
  })
})
