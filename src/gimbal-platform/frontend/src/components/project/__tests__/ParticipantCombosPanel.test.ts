/**
 * ParticipantCombosPanel.test.ts — 参与者组合面板钉(第四步第二片;台账
 * §3.179;页面稿 P04)。
 *
 * 核心验收:
 *  · 列表:系统列、参与者映射摘要、「被 N 套配置引用」、筛选(搜索词 +
 *    引用情况);被配置引用、而我没有改的权限的行说明「只有项目管理员能改」
 *    (改造计划 S09 评审项:被配置引用的组合归配置管理);
 *  · 新建:系统(主档)→ 本系统的服务 → 每个服务若干「参与者键 → 身份条目」
 *    行,候选限本服务已登记的条目;本地校验拦下四种,不发请求;
 *  · 保存恒先探测(probe-context,kind = participant):坏行拦、「同名不同
 *    内容」拦、「同名同内容」直接复用不再建;创建请求体形状;
 *  · 编辑只提交变了的字段;删掉了被引用配置正覆盖着的参与者 → 先确认;
 *    引用情况读取失败 → 确认一次后照存(不拦);
 *  · 影响块:引用它的配置 + 各自覆盖,单套读取失败只标出;
 *  · 复制预填;诊断带「参与者」列;删除 409 in_use → 冲突面板列配置;
 *  · 能力位缺位即只读。
 *
 * 探测/诊断/影响走真实端点的 api client(这里 mock 的是 api 模块本身,
 * 断言「组件确实消费了端点契约」)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ParticipantCombosPanel from '@/components/project/modules/ParticipantCombosPanel.vue'
import * as api from '@/api/accountCombos'
import * as execApi from '@/api/execConfigs'
import * as aliasApi from '@/api/service-aliases'
import * as servicesApi from '@/api/services'
import { ApiError } from '@/api/httpError'
import { confirmAction } from '@/utils/confirmAction'
import { toast } from '@/utils/toast'
import type { ProjectContext } from '@/api/projects'
import type {
  ParticipantComboRow, ComboProbeContext, AccountComboConfigRef,
  AccountComboParticipantEntry,
} from '@/api/accountCombos'
import type { SystemSubConfig } from '@/api/execConfigs'

vi.mock('@/api/accountCombos', () => ({
  listAccountCombos: vi.fn(),
  createAccountCombo: vi.fn(),
  getAccountCombo: vi.fn(),
  updateAccountCombo: vi.fn(),
  setDefaultAccountCombo: vi.fn(),
  deleteAccountCombo: vi.fn(),
  probeComboContext: vi.fn(),
  getComboDiagnosis: vi.fn(),
}))
vi.mock('@/api/execConfigs', () => ({ getProjectExecConfig: vi.fn() }))
vi.mock('@/api/service-aliases', () => ({ listAllAliases: vi.fn() }))
vi.mock('@/api/services', () => ({ listServices: vi.fn() }))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), warning: vi.fn(), error: vi.fn() },
}))

/** 主档:两个系统三个服务 */
const SVC = [
  { name: 'erp-order', system: 'ERP', kind: 'plate', abbr: '', description: '', inCatalog: true, createdAt: null, updatedAt: null },
  { name: 'erp-stock', system: 'ERP', kind: 'plate', abbr: '', description: '', inCatalog: true, createdAt: null, updatedAt: null },
  { name: 'crm-main', system: 'CRM', kind: 'plate', abbr: '', description: '', inCatalog: true, createdAt: null, updatedAt: null },
]
const ALIASES = [
  { aliasName: 'erp-a', baseService: 'erp-order' },
  { aliasName: 'erp-b', baseService: 'erp-order' },
  { aliasName: 'erp-k', baseService: 'erp-stock' },
  { aliasName: 'crm-a', baseService: 'crm-main' },
]

function ctxOf(overrides: Partial<ProjectContext> = {}): ProjectContext {
  return {
    id: 7, uid: 'p-7', kind: 'normal', name: 'N7', isDefault: false,
    status: 'active',
    effectivePermissions: {
      'project.read': true, 'content.create': true, 'content.write': true,
      'content.delete': true,
      'execute': true,
    },
    capabilities: { account_combo: true, scenario: true, suite: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...overrides,
  }
}

function rowOf(id: number, over: Partial<ParticipantComboRow> = {}): ParticipantComboRow {
  return {
    id, projectId: 7, name: `参与者组合${id}`, description: '', isDefault: false,
    revision: 1, kind: 'participant', system: 'ERP',
    entries: [{ service: 'erp-order', participants: { maker: 'erp-a' } }],
    referenceCount: 0, configReferenceCount: 0,
    capabilities: { edit: true, delete: true, setDefault: false },
    ...over,
  }
}

const okDiag = {
  service: 'erp-order', alias: 'erp-a', participantKey: 'maker',
  aliasRegistered: true, baseMatch: true, system: 'ERP', instanceCount: 1,
  myAccountsLoaded: false, projectAccountsAvailable: true, ok: true,
}
function probeOf(p: Partial<ComboProbeContext>): ComboProbeContext {
  return {
    projectId: 7, nameExists: false, exactMatch: false,
    matchingComboId: null, entries: [{ ...okDiag }],
    ...p,
  }
}

const ref = (service: string, comboRef: number, overrides: Record<string, string>): SystemSubConfig => ({
  service, bindings: {}, carryOverrides: {}, mode: 'reference', comboRef, overrides,
})

function tid(w: ReturnType<typeof mount>, id: string) {
  const el = w.find(`[data-testid="${id}"]`)
  if (!el.exists()) throw new Error(`找不到 data-testid="${id}"`)
  return el
}

async function settle(): Promise<void> {
  for (let i = 0; i < 4; i++) await flushPromises()
}

/** 影响夹具:组合 3 被两套配置引用;配置 1 对 erp-order 覆盖了 finance;
 *  配置 2 默认读取失败(secondFails: false 时读得到、无覆盖)。 */
function mockImpact(o: { secondFails?: boolean } = {}): void {
  const { secondFails = true } = o
  vi.mocked(api.getAccountCombo).mockResolvedValue({
    ...rowOf(3, { configReferenceCount: 2 }),
    configs: [
      { configId: 1, configName: '北京回归', services: ['erp-order'] },
      { configId: 2, configName: '上海回归', services: ['erp-order'] },
    ],
  })
  vi.mocked(execApi.getProjectExecConfig).mockImplementation(async (pid: number, cid: number) => {
    if (pid !== 7) throw new Error('projectId 应为 7')
    if (cid === 2 && secondFails) throw new Error('boom')
    return { id: cid, name: 'x', systems: [ref('erp-order', 3, { finance: 'erp-f' })] } as never
  })
}

async function mountPanel(
  rows: ParticipantComboRow[] = [], context = ctxOf(),
) {
  const w = mount(ParticipantCombosPanel, {
    props: { context, rows, loading: false },
    global: {
      stubs: {
        // href 只放 configId(既有断言);完整的 to 放在 data-to 上(「矩阵预览 ↗」带 tab=matrix,第四步收尾)
        RouterLink: { props: ['to'], template: '<a :href="String(to.query.configId)" :data-to="JSON.stringify(to)"><slot /></a>' },
      },
    },
  })
  await settle()
  return w
}

/** 新建:选系统 → 选服务 → 填第一行参与者 */
async function fillCreate(
  w: ReturnType<typeof mount>,
  o: { system?: string; service?: string; key?: string; target?: string; name?: string } = {},
): Promise<void> {
  const { system = 'ERP', service = 'erp-order', key = 'maker', target = 'erp-a', name = 'ERP 标准组' } = o
  await tid(w, 'prj-pcb-name').setValue(name)
  await tid(w, 'prj-pcb-system').setValue(system)
  await tid(w, 'prj-pcb-svc-pick').setValue(service)
  await tid(w, 'prj-pcb-key-0-0').setValue(key)
  await tid(w, 'prj-pcb-target-0-0').setValue(target)
}

function optionsOf(w: ReturnType<typeof mount>, id: string): string[] {
  return tid(w, id).findAll('option').map((o) => (o.element as HTMLOptionElement).value)
}

describe('参与者组合面板(第四步第二片)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(confirmAction).mockResolvedValue(true)
    vi.mocked(aliasApi.listAllAliases).mockResolvedValue(ALIASES as never)
    vi.mocked(servicesApi.listServices).mockResolvedValue(
      { services: SVC, unregistered: [], plateReachable: true } as never)
    vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({}))
    vi.mocked(api.createAccountCombo).mockResolvedValue(rowOf(11, { name: 'ERP 标准组' }))
    vi.mocked(api.updateAccountCombo).mockResolvedValue(rowOf(3))
    // 编辑总是读一次引用情况(列表行上的计数可能是旧的):默认读得到、没人引用
    vi.mocked(api.getAccountCombo).mockImplementation(
      async (_pid: number, cid: number) => ({ ...rowOf(cid), configs: [] }))
  })

  describe('列表与筛选', () => {
    it('一行一份:系统列、参与者映射摘要(服务: 键 → 条目)、修订;未引用 = —', async () => {
      const w = await mountPanel([
        rowOf(1, {
          description: '订单与库存',
          entries: [
            { service: 'erp-order', participants: { maker: 'erp-a', auditor: 'erp-b' } },
            { service: 'erp-stock', participants: { keeper: 'erp-k' } },
          ],
        }),
        rowOf(2, { system: 'CRM', entries: [{ service: 'crm-main', participants: { ops: 'crm-a' } }] }),
      ])
      const r1 = tid(w, 'prj-pcb-1')
      expect(r1.text()).toContain('参与者组合1')
      expect(r1.text()).toContain('订单与库存')
      expect(r1.text()).toContain('r1')
      const summary = tid(w, 'prj-pcb-summary-1').text()
      expect(summary).toContain('erp-order: maker → erp-a;auditor → erp-b')
      expect(summary).toContain('erp-stock: keeper → erp-k')
      // 末尾不留分隔符
      expect(summary.endsWith(';')).toBe(false)
      expect(tid(w, 'prj-pcb-2').text()).toContain('CRM')
      expect(w.find('[data-testid="prj-pcb-refs-1"]').exists()).toBe(false)
      w.unmount()
    })

    it('被引用:「被 N 套配置引用」是个入口;0 份时是空态', async () => {
      const w = await mountPanel([rowOf(1, { configReferenceCount: 2 })])
      expect(tid(w, 'prj-pcb-refs-1').text()).toBe('被 2 套配置引用')
      w.unmount()
      const e = await mountPanel([])
      expect(tid(e, 'prj-pcb-empty').text()).toContain('项目还没有参与者组合')
      e.unmount()
    })

    it('被配置引用、而这一行我没有改的权限(成员):说明「只有项目管理员能改」,编辑键不出;没被引用只是没权限的、或被引用但有权限的都不写这句', async () => {
      const w = await mountPanel([rowOf(1, {
        configReferenceCount: 2, capabilities: { edit: false, delete: true, setDefault: false },
      })])
      expect(tid(w, 'prj-pcb-refs-1').text()).toBe('被 2 套配置引用')
      expect(tid(w, 'prj-pcb-locked-1').text()).toContain('被配置引用的组合只有项目管理员能改')
      expect(w.find('[data-testid="prj-pcb-edit-1"]').exists()).toBe(false)
      w.unmount()
      const e = await mountPanel([rowOf(2, {
        capabilities: { edit: false, delete: true, setDefault: false },
      })])
      expect(e.find('[data-testid="prj-pcb-locked-2"]').exists()).toBe(false)
      e.unmount()
      // 管理员看被引用的:能改,不写这句
      const a = await mountPanel([rowOf(3, { configReferenceCount: 1 })])
      expect(tid(a, 'prj-pcb-refs-3').text()).toBe('被 1 套配置引用')
      expect(a.find('[data-testid="prj-pcb-locked-3"]').exists()).toBe(false)
      expect(a.find('[data-testid="prj-pcb-edit-3"]').exists()).toBe(true)
      a.unmount()
    })

    it('筛选:搜索词(名称 / 系统 / 参与者键 / 条目名)∧ 引用情况;筛空有提示', async () => {
      const w = await mountPanel([
        rowOf(1, { configReferenceCount: 1 }),
        rowOf(2, { name: '客服组', system: 'CRM', entries: [{ service: 'crm-main', participants: { ops: 'crm-a' } }] }),
      ])
      await tid(w, 'prj-pcb-search').setValue('ops')
      await flushPromises()
      expect(w.find('[data-testid="prj-pcb-1"]').exists()).toBe(false)
      expect(tid(w, 'prj-pcb-count').text()).toBe('共 2 份,筛出 1 份')
      await tid(w, 'prj-pcb-search').setValue('')
      await tid(w, 'prj-pcb-ref-filter').setValue('referenced')
      await flushPromises()
      expect(w.find('[data-testid="prj-pcb-2"]').exists()).toBe(false)
      await tid(w, 'prj-pcb-ref-filter').setValue('unreferenced')
      await flushPromises()
      expect(w.find('[data-testid="prj-pcb-1"]').exists()).toBe(false)
      expect(tid(w, 'prj-pcb-2').exists()).toBe(true)
      await tid(w, 'prj-pcb-search').setValue('不存在的词')
      await flushPromises()
      expect(tid(w, 'prj-pcb-filter-empty').text()).toContain('没有符合筛选')
      w.unmount()
    })

    it('能力位缺位即只读:没有编辑 / 删除;诊断照有;没有新建权 = 没有新建与复制', async () => {
      const bare = rowOf(1)
      delete bare.capabilities
      const w = await mountPanel([bare], ctxOf({
        effectivePermissions: { 'project.read': true },
      }))
      expect(w.find('[data-testid="prj-pcb-edit-1"]').exists()).toBe(false)
      expect(w.find('[data-testid="prj-pcb-del-1"]').exists()).toBe(false)
      expect(w.find('[data-testid="prj-pcb-copy-1"]').exists()).toBe(false)
      expect(w.find('[data-testid="prj-pcb-new"]').exists()).toBe(false)
      expect(tid(w, 'prj-pcb-diag-1').exists()).toBe(true)
      w.unmount()
    })
  })

  describe('新建对话框:系统 → 服务 → 参与者行', () => {
    it('先选系统才有服务;服务候选只有本系统的、未加过的;条目候选限本服务', async () => {
      const w = await mountPanel()
      await tid(w, 'prj-pcb-new').trigger('click')
      await flushPromises()
      expect(tid(w, 'prj-pcb-dialog').text()).toContain('新建参与者组合')
      expect(tid(w, 'prj-pcb-svc-pick').attributes('disabled')).toBeDefined()
      expect(tid(w, 'prj-pcb-entries-empty').text()).toContain('先选系统')
      await tid(w, 'prj-pcb-system').setValue('ERP')
      await flushPromises()
      expect(optionsOf(w, 'prj-pcb-svc-pick')).toEqual(['', 'erp-order', 'erp-stock'])
      expect(tid(w, 'prj-pcb-svc-pick').attributes('disabled')).toBeUndefined()
      expect(tid(w, 'prj-pcb-entries-empty').text()).toContain('还没有选服务')
      await tid(w, 'prj-pcb-svc-pick').setValue('erp-order')
      await flushPromises()
      // 加完归位:同一服务不可再加
      expect(optionsOf(w, 'prj-pcb-svc-pick')).toEqual(['', 'erp-stock'])
      expect((tid(w, 'prj-pcb-svc-pick').element as HTMLSelectElement).value).toBe('')
      expect(optionsOf(w, 'prj-pcb-target-0-0')).toEqual(['', 'erp-a', 'erp-b'])
      await tid(w, 'prj-pcb-row-add-0').trigger('click')
      await tid(w, 'prj-pcb-key-0-0').setValue('maker')
      await tid(w, 'prj-pcb-target-0-0').setValue('erp-a')
      await tid(w, 'prj-pcb-svc-pick').setValue('erp-stock')
      await flushPromises()
      expect(optionsOf(w, 'prj-pcb-target-1-0')).toEqual(['', 'erp-k'])
      // 行可删、服务可移除
      await tid(w, 'prj-pcb-row-del-0-1').trigger('click')
      expect(w.find('[data-testid="prj-pcb-part-0-1"]').exists()).toBe(false)
      await tid(w, 'prj-pcb-entry-del-1').trigger('click')
      expect(w.find('[data-testid="prj-pcb-entry-1"]').exists()).toBe(false)
      w.unmount()
    })

    it('换系统清掉已填的映射(先确认);取消 = 不换、映射保留', async () => {
      const w = await mountPanel()
      await tid(w, 'prj-pcb-new').trigger('click')
      await fillCreate(w)
      vi.mocked(confirmAction).mockResolvedValue(false)
      await tid(w, 'prj-pcb-system').setValue('CRM')
      await flushPromises()
      expect(confirmAction).toHaveBeenCalledTimes(1)
      expect((tid(w, 'prj-pcb-system').element as HTMLSelectElement).value).toBe('ERP')
      expect((tid(w, 'prj-pcb-key-0-0').element as HTMLInputElement).value).toBe('maker')
      vi.mocked(confirmAction).mockResolvedValue(true)
      await tid(w, 'prj-pcb-system').setValue('CRM')
      await flushPromises()
      expect(confirmAction).toHaveBeenLastCalledWith(expect.stringContaining('清掉'), '切换系统', expect.anything())
      expect((tid(w, 'prj-pcb-system').element as HTMLSelectElement).value).toBe('CRM')
      expect(w.find('[data-testid="prj-pcb-entry-0"]').exists()).toBe(false)
      w.unmount()
    })

    it('主档读取失败 ≠ 没有系统:错误行 + 重试', async () => {
      vi.mocked(servicesApi.listServices).mockRejectedValueOnce(new Error('网络断了'))
      const w = await mountPanel()
      await tid(w, 'prj-pcb-new').trigger('click')
      await flushPromises()
      expect(tid(w, 'prj-pcb-catalog-err').text()).toContain('服务主档读取失败')
      await tid(w, 'prj-pcb-catalog-retry').trigger('click')
      await flushPromises()
      expect(w.find('[data-testid="prj-pcb-catalog-err"]').exists()).toBe(false)
      expect(optionsOf(w, 'prj-pcb-system')).toEqual(['', 'CRM', 'ERP'])
      w.unmount()
    })

    it('本地校验拦下(不发探测、不创建):一条都没有 / 没填完整 / 键字符集 / 键重复', async () => {
      const w = await mountPanel()
      await tid(w, 'prj-pcb-new').trigger('click')
      await tid(w, 'prj-pcb-name').setValue('ERP 标准组')
      await tid(w, 'prj-pcb-save').trigger('click')
      await flushPromises()
      expect(tid(w, 'prj-pcb-formerror').text()).toBe('至少要有一个服务的参与者映射')

      await tid(w, 'prj-pcb-system').setValue('ERP')
      await tid(w, 'prj-pcb-svc-pick').setValue('erp-order')
      await tid(w, 'prj-pcb-key-0-0').setValue('maker')
      await tid(w, 'prj-pcb-save').trigger('click')
      await flushPromises()
      expect(tid(w, 'prj-pcb-formerror').text()).toContain('有没填完整的参与者')

      await tid(w, 'prj-pcb-target-0-0').setValue('erp-a')
      await tid(w, 'prj-pcb-key-0-0').setValue('bad-key')
      await tid(w, 'prj-pcb-save').trigger('click')
      await flushPromises()
      expect(tid(w, 'prj-pcb-formerror').text()).toContain('「bad-key」')

      await tid(w, 'prj-pcb-key-0-0').setValue('maker')
      await tid(w, 'prj-pcb-row-add-0').trigger('click')
      await tid(w, 'prj-pcb-key-0-1').setValue(' maker ')
      await tid(w, 'prj-pcb-target-0-1').setValue('erp-b')
      await tid(w, 'prj-pcb-save').trigger('click')
      await flushPromises()
      expect(tid(w, 'prj-pcb-formerror').text()).toContain('参与者键重复(maker)')
      expect(api.probeComboContext).not.toHaveBeenCalled()
      expect(api.createAccountCombo).not.toHaveBeenCalled()
      w.unmount()
    })

    it('探测带 kind = participant:坏行拦下(点名服务 / 参与者 / 条目),不创建', async () => {
      vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({
        entries: [{ ...okDiag, participantKey: 'maker', alias: 'erp-ghost',
                    aliasRegistered: false, baseMatch: false, system: null,
                    instanceCount: 0, myAccountsLoaded: false,
                    projectAccountsAvailable: false, ok: false }],
      }))
      const w = await mountPanel()
      await tid(w, 'prj-pcb-new').trigger('click')
      await fillCreate(w)
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(vi.mocked(api.probeComboContext).mock.lastCall?.[1]).toEqual({
        name: 'ERP 标准组', kind: 'participant',
        entries: [{ service: 'erp-order', participants: { maker: 'erp-a' } }],
      })
      const block = tid(w, 'prj-pcb-probe-block').text()
      expect(block).toContain('erp-order / 参与者 maker → erp-ghost 不可保存')
      expect(block).toContain('身份条目未登记')
      // 探测表带「参与者」列
      expect(tid(w, 'prj-pcb-probe-entry-0').text()).toContain('maker')
      expect(api.createAccountCombo).not.toHaveBeenCalled()
      expect(tid(w, 'prj-pcb-dialog').exists()).toBe(true)
      w.unmount()
    })

    it('同名不同内容 → 拦下指路(不得复用);同名同内容 → 直接复用那一份,不创建', async () => {
      vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({
        nameExists: true, exactMatch: false, matchingComboId: 12,
      }))
      const w = await mountPanel()
      await tid(w, 'prj-pcb-new').trigger('click')
      await fillCreate(w)
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(tid(w, 'prj-pcb-name-block').text()).toContain('不得复用')
      expect(api.createAccountCombo).not.toHaveBeenCalled()
      expect(tid(w, 'prj-pcb-dialog').exists()).toBe(true)
      w.unmount()

      vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({
        nameExists: true, exactMatch: true, matchingComboId: 12,
      }))
      const r = await mountPanel()
      await tid(r, 'prj-pcb-new').trigger('click')
      await fillCreate(r)
      await tid(r, 'prj-pcb-save').trigger('click')
      await settle()
      expect(api.createAccountCombo).not.toHaveBeenCalled()
      expect(toast.success).toHaveBeenLastCalledWith('已复用同名同内容的组合「ERP 标准组」')
      expect(r.emitted('changed')).toHaveLength(1)
      expect(r.find('[data-testid="prj-pcb-dialog"]').exists()).toBe(false)
      r.unmount()
    })

    it('创建:探测 → create(请求体 = 名称 / 描述 / 条目 / kind);后端 422 的消息原样带出', async () => {
      const w = await mountPanel()
      await tid(w, 'prj-pcb-new').trigger('click')
      await fillCreate(w)
      await tid(w, 'prj-pcb-desc').setValue('两服务')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(api.probeComboContext).toHaveBeenCalledTimes(1)
      expect(vi.mocked(api.createAccountCombo).mock.lastCall).toEqual([7, {
        name: 'ERP 标准组', description: '两服务', kind: 'participant',
        entries: [{ service: 'erp-order', participants: { maker: 'erp-a' } }],
      }])
      expect(toast.success).toHaveBeenLastCalledWith('已创建参与者组合「ERP 标准组」')
      expect(w.emitted('changed')).toHaveLength(1)
      expect(w.find('[data-testid="prj-pcb-dialog"]').exists()).toBe(false)
      w.unmount()

      vi.mocked(api.createAccountCombo).mockRejectedValueOnce(
        new ApiError(422, 'account_combo_cross_system', '参与者组合须在同一个系统内:…'))
      const r = await mountPanel()
      await tid(r, 'prj-pcb-new').trigger('click')
      await fillCreate(r)
      await tid(r, 'prj-pcb-save').trigger('click')
      await settle()
      expect(tid(r, 'prj-pcb-formerror').text())
        .toBe('创建失败:参与者组合须在同一个系统内:…')
      expect(r.find('[data-testid="prj-pcb-dialog"]').exists()).toBe(true)
      r.unmount()
    })
  })

  describe('编辑', () => {
    const WITH_FINANCE = [{ service: 'erp-order', participants: { maker: 'erp-a', finance: 'erp-f' } }]

    it('预填(系统 / 服务 / 参与者行);只提交变了的字段;没变 = 不发请求', async () => {
      const row = rowOf(3, { description: '原描述', entries: WITH_FINANCE })
      const w = await mountPanel([row])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      expect(tid(w, 'prj-pcb-dialog').text()).toContain('编辑:参与者组合3')
      expect((tid(w, 'prj-pcb-name').element as HTMLInputElement).value).toBe('参与者组合3')
      expect((tid(w, 'prj-pcb-system').element as HTMLSelectElement).value).toBe('ERP')
      expect((tid(w, 'prj-pcb-key-0-1').element as HTMLInputElement).value).toBe('finance')
      // 条目已删的目标:保值可见、标「已删」
      expect((tid(w, 'prj-pcb-target-0-1').element as HTMLSelectElement).value).toBe('erp-f')
      expect(tid(w, 'prj-pcb-target-0-1').text()).toContain('erp-f(已删,请重选)')
      // 没有引用:引用情况也读一次(行上的计数可能是旧的),读回来是空才说「没有执行配置引用它」
      expect(api.getAccountCombo).toHaveBeenCalledWith(7, 3)
      expect(tid(w, 'prj-pcb-no-refs').text()).toContain('没有执行配置引用它')

      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(toast.info).toHaveBeenLastCalledWith('没有变更')
      expect(api.updateAccountCombo).not.toHaveBeenCalled()
      expect(w.find('[data-testid="prj-pcb-dialog"]').exists()).toBe(false)

      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-desc').setValue('新描述')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(vi.mocked(api.updateAccountCombo).mock.lastCall).toEqual([7, 3, { description: '新描述' }])
      expect(w.emitted('changed')).toHaveLength(1)
      w.unmount()
    })

    it('影响块:引用它的配置 + 各自覆盖(链到编辑器);某一套读取失败只标出,不拦保存', async () => {
      mockImpact()
      const w = await mountPanel([rowOf(3, { configReferenceCount: 2, entries: WITH_FINANCE })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      expect(api.getAccountCombo).toHaveBeenCalledWith(7, 3)
      expect(execApi.getProjectExecConfig).toHaveBeenCalledWith(7, 1)
      expect(execApi.getProjectExecConfig).toHaveBeenCalledWith(7, 2)
      const it1 = tid(w, 'prj-pcb-impact-1')
      expect(it1.text()).toContain('北京回归')
      expect(it1.text()).toContain('erp-order')
      expect(it1.find('a').attributes('href')).toBe('1')
      expect(JSON.parse(it1.find('a').attributes('data-to') ?? '')).toEqual({
        path: '/profile/exec-configs', query: { projectId: '7', configId: '1' },
      })                                                            // 配置名链接照旧落编辑页签
      expect(it1.text()).toMatch(/覆盖了.*erp-order.*finance/)
      // 「哪些实际调用须运行时确认」经矩阵预览回答:块头一句 + 每套配置旁「矩阵预览 ↗」带 tab=matrix(第四步收尾)
      expect(tid(w, 'prj-pcb-impact-note').text()).toContain('矩阵预览')
      const mx = it1.find('[data-testid="prj-pcb-impact-matrix-1"]')
      expect(mx.exists()).toBe(true)
      expect(JSON.parse(mx.attributes('data-to') ?? '')).toEqual({
        path: '/profile/exec-configs', query: { projectId: '7', configId: '1', tab: 'matrix' },
      })
      expect(mx.attributes('target')).toBe('_blank')
      const it2 = tid(w, 'prj-pcb-impact-2')
      expect(tid(w, 'prj-pcb-impact-failed').text()).toContain('读取失败')
      expect(it2.find('[data-testid="prj-pcb-impact-failed"]').exists()).toBe(true)
      expect(tid(w, 'prj-pcb-save').attributes('disabled')).toBeUndefined()
      // 单套读取失败不拦保存:改描述 → 直接保存
      await tid(w, 'prj-pcb-desc').setValue('新描述')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).not.toHaveBeenCalled()
      expect(vi.mocked(api.updateAccountCombo).mock.lastCall).toEqual([7, 3, { description: '新描述' }])
      w.unmount()
    })

    it('影响读取中不许保存(说不出有没有覆盖会失效);读完放开', async () => {
      vi.mocked(api.getAccountCombo).mockResolvedValue({
        ...rowOf(3, { configReferenceCount: 1 }),
        configs: [{ configId: 1, configName: '甲', services: ['erp-order'] }],
      })
      vi.mocked(execApi.getProjectExecConfig).mockResolvedValue({ systems: [] } as never)
      const w = await mountPanel([rowOf(3, { configReferenceCount: 1 })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await w.vm.$nextTick()
      expect(tid(w, 'prj-pcb-save').attributes('disabled')).toBeDefined()
      // 读回来之前:说「正在读取」,不说「没有执行配置引用它」
      expect(w.find('[data-testid="prj-pcb-impact-loading"]').exists()).toBe(true)
      expect(w.find('[data-testid="prj-pcb-no-refs"]').exists()).toBe(false)
      await settle()
      expect(tid(w, 'prj-pcb-save').attributes('disabled')).toBeUndefined()
      w.unmount()
    })

    it('删掉了被引用配置正覆盖着的参与者 → 保存前点名确认;取消 = 不保存', async () => {
      mockImpact({ secondFails: false })
      const w = await mountPanel([rowOf(3, { configReferenceCount: 2, entries: WITH_FINANCE })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-row-del-0-1').trigger('click')     // 删 finance
      vi.mocked(confirmAction).mockResolvedValueOnce(false)
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).toHaveBeenLastCalledWith(
        expect.stringContaining('配置「北京回归」对 erp-order 的 finance'), '有覆盖会失效', expect.anything())
      expect(api.updateAccountCombo).not.toHaveBeenCalled()
      expect(tid(w, 'prj-pcb-dialog').exists()).toBe(true)

      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(vi.mocked(api.updateAccountCombo).mock.lastCall).toEqual([7, 3, {
        entries: [{ service: 'erp-order', participants: { maker: 'erp-a' } }],
      }])
      expect(w.emitted('changed')).toHaveLength(1)
      w.unmount()
    })

    it('只新增参与者(没删任何键)不确认;删的是没被覆盖的键也不确认', async () => {
      mockImpact({ secondFails: false })                                     // 两套都读得到
      const w = await mountPanel([rowOf(3, { configReferenceCount: 2, entries: WITH_FINANCE })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-row-add-0').trigger('click')
      await tid(w, 'prj-pcb-key-0-2').setValue('auditor')
      await tid(w, 'prj-pcb-target-0-2').setValue('erp-b')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).not.toHaveBeenCalled()
      expect(vi.mocked(api.updateAccountCombo).mock.lastCall?.[2]).toEqual({
        entries: [{ service: 'erp-order', participants: { maker: 'erp-a', finance: 'erp-f', auditor: 'erp-b' } }],
      })
      w.unmount()

      vi.mocked(api.updateAccountCombo).mockClear()
      const r = await mountPanel([rowOf(3, { configReferenceCount: 2, entries: WITH_FINANCE })])
      await tid(r, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(r, 'prj-pcb-row-del-0-0').trigger('click')     // 删 maker(没被覆盖)
      await tid(r, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).not.toHaveBeenCalled()
      expect(vi.mocked(api.updateAccountCombo).mock.lastCall?.[2]).toEqual({
        entries: [{ service: 'erp-order', participants: { finance: 'erp-f' } }],
      })
      r.unmount()
    })

    it('引用情况读取失败:标出未知;改条目时确认一次后照存(不拦)', async () => {
      vi.mocked(api.getAccountCombo).mockRejectedValue(new Error('boom'))
      const w = await mountPanel([rowOf(3, { configReferenceCount: 1, entries: WITH_FINANCE })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      expect(tid(w, 'prj-pcb-impact-err').text()).toContain('覆盖情况未知')
      await tid(w, 'prj-pcb-row-del-0-1').trigger('click')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).toHaveBeenLastCalledWith(
        expect.stringContaining('读取失败'), '引用情况未知', expect.anything())
      expect(api.updateAccountCombo).toHaveBeenCalledTimes(1)
      w.unmount()
    })

    // ── 自评审整改(第四步收尾;台账 §3.182)────────────────────────────
    it('列表行上的被引用数是旧的(页面装载后才有配置开始引用):编辑时按读回来的引用情况办 —— 影响块照出,删掉被覆盖的参与者照样确认', async () => {
      // 列表行:计数 0(页面打开时还没人引用);组合详情:现在有 1 套,覆盖了 finance
      vi.mocked(api.getAccountCombo).mockResolvedValue({
        ...rowOf(3, { configReferenceCount: 1 }),
        configs: [{ configId: 1, configName: '北京回归', services: ['erp-order'] }],
      })
      vi.mocked(execApi.getProjectExecConfig).mockResolvedValue(
        { id: 1, name: 'x', systems: [ref('erp-order', 3, { finance: 'erp-f' })] } as never)
      const w = await mountPanel([rowOf(3, { entries: WITH_FINANCE })])      // 行上的计数是 0
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      expect(api.getAccountCombo).toHaveBeenCalledWith(7, 3)                   // 不看行上的计数,照读
      expect(w.find('[data-testid="prj-pcb-impact-1"]').exists()).toBe(true)  // 影响块照出
      expect(w.find('[data-testid="prj-pcb-no-refs"]').exists()).toBe(false)
      await tid(w, 'prj-pcb-row-del-0-1').trigger('click')                    // 删 finance
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).toHaveBeenLastCalledWith(
        expect.stringContaining('配置「北京回归」对 erp-order 的 finance'), '有覆盖会失效', expect.anything())
      w.unmount()
    })

    it('没被引用的组合也读一次引用情况:读回来是空才说「没有执行配置引用它」', async () => {
      vi.mocked(api.getAccountCombo).mockResolvedValue({ ...rowOf(3), configs: [] })
      const w = await mountPanel([rowOf(3)])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      expect(api.getAccountCombo).toHaveBeenCalledWith(7, 3)
      expect(w.find('[data-testid="prj-pcb-no-refs"]').exists()).toBe(true)
      expect(w.find('[data-testid="prj-pcb-impact-wrap"]').exists()).toBe(false)
      w.unmount()
    })

    it('引用它的配置里有一套读取失败:删了参与者时按「引用情况未知」点名那一套确认;只增不删不确认', async () => {
      mockImpact()                                                          // 配置 2(上海回归)读取失败
      const w = await mountPanel([rowOf(3, { configReferenceCount: 2, entries: WITH_FINANCE })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-row-del-0-0').trigger('click')     // 删 maker(配置 1 没覆盖它;配置 2 的情况不知道)
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).toHaveBeenLastCalledWith(
        expect.stringContaining('「上海回归」'), '部分配置的引用情况未知', expect.anything())
      expect(api.updateAccountCombo).toHaveBeenCalledTimes(1)
      w.unmount()

      vi.mocked(api.updateAccountCombo).mockClear()
      vi.mocked(confirmAction).mockClear()
      const r = await mountPanel([rowOf(3, { configReferenceCount: 2, entries: WITH_FINANCE })])
      await tid(r, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(r, 'prj-pcb-row-add-0').trigger('click')       // 只增不删
      await tid(r, 'prj-pcb-key-0-2').setValue('auditor')
      await tid(r, 'prj-pcb-target-0-2').setValue('erp-b')
      await tid(r, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).not.toHaveBeenCalled()
      r.unmount()
    })

    it('引用情况整份读取失败、而这次只增不删:不必按未知确认(只增不减的改动不会让谁的覆盖失效)', async () => {
      vi.mocked(api.getAccountCombo).mockRejectedValue(new Error('boom'))
      const w = await mountPanel([rowOf(3, { configReferenceCount: 1, entries: WITH_FINANCE })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-row-add-0').trigger('click')
      await tid(w, 'prj-pcb-key-0-2').setValue('auditor')
      await tid(w, 'prj-pcb-target-0-2').setValue('erp-b')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).not.toHaveBeenCalled()
      expect(api.updateAccountCombo).toHaveBeenCalledTimes(1)
      w.unmount()
    })

    it('后端 422(条目 / 键 / 条目未登记)的消息原样带出,对话框不关', async () => {
      vi.mocked(api.updateAccountCombo).mockRejectedValueOnce(
        new ApiError(422, 'slot_alias_unknown', '身份条目 erp-x 未登记'))
      const w = await mountPanel([rowOf(3)])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-name').setValue('改名了')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(tid(w, 'prj-pcb-formerror').text()).toBe('保存失败:身份条目 erp-x 未登记')
      expect(tid(w, 'prj-pcb-dialog').exists()).toBe(true)
      w.unmount()
    })
  })

  describe('复制 / 诊断 / 删除 / 影响对话框', () => {
    // ── 自评审整改(第四步收尾;台账 §3.182)────────────────────────────
    it('诊断:关了再点另一份,前一份晚到的回包不落(标题是后者、表也是后者);读取失败可就地重试', async () => {
      let releaseA!: (v: ComboProbeContext) => void
      vi.mocked(api.getComboDiagnosis)
        .mockImplementationOnce(() => new Promise<ComboProbeContext>((res) => { releaseA = res }))
        .mockResolvedValueOnce(probeOf({ entries: [{ ...okDiag, alias: 'erp-b', participantKey: 'auditor' }] }))
      const w = await mountPanel([rowOf(5), rowOf(6, { name: '乙' })])
      await tid(w, 'prj-pcb-diag-5').trigger('click')
      await tid(w, 'prj-pcb-diag-close').trigger('click')
      await tid(w, 'prj-pcb-diag-6').trigger('click')
      await flushPromises()
      releaseA(probeOf({ entries: [{ ...okDiag, alias: 'erp-a', participantKey: 'makerA' }] }))
      await settle()
      const dlg = tid(w, 'prj-pcb-diag-dialog')
      expect(dlg.text()).toContain('诊断:乙')
      expect(dlg.text()).toContain('auditor')
      expect(dlg.text()).not.toContain('makerA')
      // 读取失败:说一句 + 就地重试(不必关了再点)
      vi.mocked(api.getComboDiagnosis)
        .mockRejectedValueOnce(new Error('boom'))
        .mockResolvedValueOnce(probeOf({}))
      await tid(w, 'prj-pcb-diag-close').trigger('click')
      await tid(w, 'prj-pcb-diag-5').trigger('click')
      await settle()
      expect(tid(w, 'prj-pcb-diag-err').text()).toContain('读取失败')
      await tid(w, 'prj-pcb-diag-retry').trigger('click')
      await settle()
      expect(w.find('[data-testid="prj-pcb-diag-entry-0"]').exists()).toBe(true)
      w.unmount()
    })

    it('删除在途时,行上的编辑 / 复制不可点(免得给刚删掉的组合存出一次莫名其妙的失败);删完放开', async () => {
      let release!: () => void
      vi.mocked(api.deleteAccountCombo).mockImplementationOnce(
        () => new Promise<void>((res) => { release = res }))
      const w = await mountPanel([rowOf(7)])
      await tid(w, 'prj-pcb-del-7').trigger('click')
      await flushPromises()
      expect(api.deleteAccountCombo).toHaveBeenCalledWith(7, 7)
      expect(tid(w, 'prj-pcb-edit-7').attributes('disabled')).toBeDefined()
      expect(tid(w, 'prj-pcb-copy-7').attributes('disabled')).toBeDefined()
      release()
      await settle()
      expect(tid(w, 'prj-pcb-edit-7').attributes('disabled')).toBeUndefined()
      w.unmount()
    })

    it('身份条目注册表读取失败:已有条目标「未核对」而不是「已删」,并给就地重试;重试成功候选回来', async () => {
      vi.mocked(aliasApi.listAllAliases).mockRejectedValueOnce(new Error('down'))
      const w = await mountPanel([rowOf(3)])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      const labels = tid(w, 'prj-pcb-target-0-0').findAll('option').map((o) => o.text())
      expect(labels).toContain('erp-a(注册表读取失败,未核对)')
      expect(labels.some((t) => t.includes('已删'))).toBe(false)
      expect(tid(w, 'prj-pcb-alias-err').text()).toContain('注册表读取失败')
      await tid(w, 'prj-pcb-alias-retry').trigger('click')
      await settle()
      expect(w.find('[data-testid="prj-pcb-alias-err"]').exists()).toBe(false)
      expect(optionsOf(w, 'prj-pcb-target-0-0')).toContain('erp-b')
      w.unmount()
    })

    it('复制:原条目预填新建,名称加「副本」,走新建流', async () => {
      const w = await mountPanel([rowOf(4, {
        description: '说明', entries: [{ service: 'erp-stock', participants: { keeper: 'erp-k' } }],
      })])
      await tid(w, 'prj-pcb-copy-4').trigger('click')
      await flushPromises()
      expect(tid(w, 'prj-pcb-dialog').text()).toContain('复制:参与者组合4')
      expect((tid(w, 'prj-pcb-name').element as HTMLInputElement).value).toBe('参与者组合4 副本')
      expect((tid(w, 'prj-pcb-desc').element as HTMLInputElement).value).toBe('说明')
      expect((tid(w, 'prj-pcb-system').element as HTMLSelectElement).value).toBe('ERP')
      expect((tid(w, 'prj-pcb-key-0-0').element as HTMLInputElement).value).toBe('keeper')
      expect((tid(w, 'prj-pcb-target-0-0').element as HTMLSelectElement).value).toBe('erp-k')
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(vi.mocked(api.probeComboContext).mock.lastCall?.[1]).toEqual({
        name: '参与者组合4 副本', kind: 'participant',
        entries: [{ service: 'erp-stock', participants: { keeper: 'erp-k' } }],
      })
      expect(api.createAccountCombo).toHaveBeenCalledTimes(1)
      w.unmount()
    })

    it('诊断:带「参与者」列(服务 | 参与者 | 条目 …)', async () => {
      vi.mocked(api.getComboDiagnosis).mockResolvedValue(probeOf({}))
      const w = await mountPanel([rowOf(5)])
      await tid(w, 'prj-pcb-diag-5').trigger('click')
      await settle()
      expect(api.getComboDiagnosis).toHaveBeenCalledWith(7, 5)
      const row = tid(w, 'prj-pcb-diag-entry-0')
      const cells = row.findAll('td').map((c) => c.text())
      expect(cells.slice(0, 3)).toEqual(['erp-order', 'maker', 'erp-a'])
      expect(cells[3]).toBe('✓')
      await tid(w, 'prj-pcb-diag-close').trigger('click')
      expect(w.find('[data-testid="prj-pcb-diag-dialog"]').exists()).toBe(false)
      w.unmount()
    })

    it('删除:被引用 409 in_use → 冲突面板列出执行配置(链到编辑器),行不消失', async () => {
      vi.mocked(api.deleteAccountCombo).mockRejectedValue(new ApiError(
        409, 'account_combo_in_use', '组合被 1 套执行配置引用', {
          schemes: [] as never,
          configs: [{ configId: 4, configName: '丁', services: ['erp-order'] }] satisfies AccountComboConfigRef[],
        }))
      const w = await mountPanel([rowOf(6, { configReferenceCount: 1 })])
      await tid(w, 'prj-pcb-del-6').trigger('click')
      await settle()
      expect(confirmAction).toHaveBeenLastCalledWith(
        expect.stringContaining('参与者组合6'), '删除参与者组合', expect.objectContaining({ danger: true }))
      const panel = tid(w, 'prj-pcb-inuse')
      expect(panel.text()).toContain('被 1 套执行配置引用')
      expect(panel.text()).toContain('改为直接配置或改引用其他组合')
      const link = tid(w, 'prj-pcb-inuse-link-4')
      expect(link.text()).toBe('丁')
      expect(link.attributes('href')).toBe('4')
      expect(tid(w, 'prj-pcb-6').exists()).toBe(true)
      expect(w.emitted('changed')).toBeUndefined()
      await tid(w, 'prj-pcb-inuse-dismiss').trigger('click')
      expect(w.find('[data-testid="prj-pcb-inuse"]').exists()).toBe(false)
      w.unmount()
    })

    it('删除成功:红色确认后删除,请父模块重取', async () => {
      vi.mocked(api.deleteAccountCombo).mockResolvedValue(undefined)
      const w = await mountPanel([rowOf(7)])
      await tid(w, 'prj-pcb-del-7').trigger('click')
      await settle()
      expect(api.deleteAccountCombo).toHaveBeenCalledWith(7, 7)
      expect(w.emitted('changed')).toHaveLength(1)
      expect(toast.success).toHaveBeenLastCalledWith('已删除:参与者组合7')
      w.unmount()
    })

    it('列表上点「被 N 套配置引用」→ 影响对话框(引用它的配置 + 覆盖)', async () => {
      mockImpact()
      const w = await mountPanel([rowOf(3, { configReferenceCount: 2 })])
      await tid(w, 'prj-pcb-refs-3').trigger('click')
      await settle()
      const dlg = tid(w, 'prj-pcb-impact-dialog')
      expect(dlg.find('[data-testid="prj-pcb-impact-note"]').exists()).toBe(true)
      expect(dlg.find('[data-testid="prj-pcb-impact-matrix-1"]').exists()).toBe(true)
      expect(dlg.text()).toContain('影响:参与者组合3')
      expect(tid(w, 'prj-pcb-impact-1').text()).toContain('finance')
      expect(w.find('[data-testid="prj-pcb-impact-2"]').exists()).toBe(true)
      await tid(w, 'prj-pcb-impact-close').trigger('click')
      expect(w.find('[data-testid="prj-pcb-impact-dialog"]').exists()).toBe(false)
      w.unmount()
    })
  })

  describe('编辑 · 删掉了引用它的配置正在用的服务条目(台账 §3.177 补记 ⑥)', () => {
    const TWO: AccountComboParticipantEntry[] = [
      { service: 'erp-order', participants: { maker: 'erp-a', auditor: 'erp-b' } },
      { service: 'erp-stock', participants: { keeper: 'erp-k' } },
    ]

    function mockRefs(configs: AccountComboConfigRef[]): void {
      vi.mocked(api.getAccountCombo).mockResolvedValue({
        ...rowOf(3, { configReferenceCount: configs.length }),
        configs,
      })
      vi.mocked(execApi.getProjectExecConfig).mockImplementation(async (_pid: number, cid: number) => {
        const c = configs.find((x) => x.configId === cid)
        if (!c) throw new Error('boom')
        return {
          id: cid, name: c.configName,
          systems: c.services.map((svc) => ref(svc, 3, svc === 'erp-order' ? { auditor: 'erp-b2' } : {})),
        } as never
      })
    }

    it('删掉整个服务条目、而有配置在这个服务上引用它 → 保存前点名「整条落缺口」;取消 = 不保存', async () => {
      mockRefs([{ configId: 1, configName: '北京回归', services: ['erp-order', 'erp-stock'] }])
      const w = await mountPanel([rowOf(3, { configReferenceCount: 1, entries: TWO })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-entry-del-1').trigger('click')      // 删整条 erp-stock(没有覆盖)
      vi.mocked(confirmAction).mockResolvedValueOnce(false)
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).toHaveBeenLastCalledWith(
        expect.stringContaining('配置「北京回归」在服务 erp-stock 上引用这份组合'),
        '有配置会整条落缺口', expect.anything())
      expect(api.updateAccountCombo).not.toHaveBeenCalled()

      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).toHaveBeenCalledTimes(2)             // 第二次保存再问一遍
      expect(vi.mocked(api.updateAccountCombo).mock.lastCall?.[2]).toEqual({
        entries: [{ service: 'erp-order', participants: { maker: 'erp-a', auditor: 'erp-b' } }],
      })
      w.unmount()
    })

    it('删的是没有被引用的服务条目 → 不因这条确认;只删参与者走的是另一条(覆盖失效)确认', async () => {
      mockRefs([{ configId: 1, configName: '北京回归', services: ['erp-order'] }])
      const w = await mountPanel([rowOf(3, { configReferenceCount: 1, entries: TWO })])
      await tid(w, 'prj-pcb-edit-3').trigger('click')
      await settle()
      await tid(w, 'prj-pcb-entry-del-1').trigger('click')      // erp-stock 没有配置在用
      await tid(w, 'prj-pcb-save').trigger('click')
      await settle()
      expect(confirmAction).not.toHaveBeenCalled()
      expect(vi.mocked(api.updateAccountCombo).mock.lastCall?.[2]).toEqual({
        entries: [{ service: 'erp-order', participants: { maker: 'erp-a', auditor: 'erp-b' } }],
      })
      w.unmount()
    })
  })
})
