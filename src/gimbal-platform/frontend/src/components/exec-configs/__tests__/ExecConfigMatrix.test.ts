/**
 * ExecConfigMatrix.test.ts — 执行配置「矩阵预览」的钉(第四步第四片;台账 §3.181;
 * 页面稿 P05 操作表「切换矩阵」、优化点 8;需求稿 §2.1 的贯穿例子 = T04)。
 *
 *  · 表:列 = 系统、行 = 参与者、格内一行一个基础服务,带 直接 / 继承 / 覆盖 / 覆盖已失效;
 *  · 共享资源的缺项(映射层)与本次运行缺项(场景层)分区;点行 / 缺项 / 补齐都回编辑器;
 *  · 验证场景:调生效预览(入参带配置 id)→ 使用 N 项,共 M 项、当前解析环境、无需使用;
 *    草稿脏了说清、保存后自动重验;失败重试、场景读不到的说法、晚到的旧结论不盖新的;
 *  · 没保存不能验证;没有管理权不给「补齐」;窄屏按参与者折叠。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import ExecConfigMatrix from '@/components/exec-configs/ExecConfigMatrix.vue'
import { ApiError } from '@/api/httpError'
import type { EffectiveConfigPreview, PreviewParticipant } from '@/api/runs'
import type { ParticipantComboRow } from '@/api/accountCombos'
import { matrixSourceOf, type MatrixEntryInput } from '@/utils/exec-config-matrix'

const previewMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/runs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/runs')>()),
  previewEffectiveConfig: previewMock,
}))

function tid(w: VueWrapper, id: string) {
  const el = w.find(`[data-testid="${id}"]`)
  if (!el.exists()) throw new Error(`找不到 data-testid="${id}"`)
  return el
}

const COMBO: ParticipantComboRow = {
  id: 7, projectId: 7, name: '标准组', description: '', isDefault: false, revision: 3,
  kind: 'participant', system: 'ERP',
  entries: [{ service: 'fin-service', participants: { maker: 'erp-a', auditor: 'erp-b' } }],
  referenceCount: 1, configReferenceCount: 1,
}
const SYSTEM_OF = (s: string): string | null => ({
  'crm-order': 'CRM', 'fin-service': 'ERP', 'fin-stock': 'ERP', 'wms-stock': 'WMS',
} as Record<string, string>)[s] ?? null
const CATALOG = new Set(['crm-order', 'fin-service', 'fin-stock', 'wms-stock'])
const off = { on: false, comboId: 0, overrides: {} }
const ENTRIES: MatrixEntryInput[] = [
  { service: 'crm-order', direct: { maker: 'crm-a' }, ref: off },
  { service: 'fin-service', direct: {}, ref: { on: true, comboId: 7, overrides: { maker: 'erp-a2' } } },
  { service: 'wms-stock', direct: { keeper: 'wms-k' }, ref: off },
]
const sourceOf = (entries = ENTRIES, combos: ParticipantComboRow[] = [COMBO], state: 'ready' | 'loading' | 'error' = 'ready') =>
  matrixSourceOf(entries, combos, state)
const SCENARIOS = [{ id: 'sc-order', name: '订单全流程' }, { id: 'sc-other', name: '别的场景' }]

type Props = Partial<InstanceType<typeof ExecConfigMatrix>['$props']>
function mountMatrix(props: Props = {}) {
  return mount(ExecConfigMatrix, {
    props: {
      source: sourceOf(), systemOf: SYSTEM_OF, catalogNames: CATALOG, scenarios: SCENARIOS,
      execConfigId: 51, dirty: false, envNames: { 1: 'SIT', 2: 'UAT' }, canEdit: true,
      ...props,
    } as never,
  })
}
const text = (w: VueWrapper, id: string) => tid(w, id).text()

function p(key: string, display: string, service: string, identity: string | null, steps: number[],
         over: Partial<PreviewParticipant> = {}): PreviewParticipant {
  return {
    key, display, service, label: `p-${key}-${service}`, identity, steps, hooks: [],
    source: identity ? 'exec_config' : null,
    account: identity ? { id: 1, username: `u_${identity}`, envId: 1, isDefault: true } : null,
    ...over,
  }
}
const ok = (participants: PreviewParticipant[], over: Partial<EffectiveConfigPreview> = {}): EffectiveConfigPreview => ({
  env: { environmentId: 1, environmentSource: 'identities' },
  services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  execConfigId: 51, execConfigSource: 'personal', participants, ...over,
})

beforeEach(() => {
  document.body.innerHTML = ''
  previewMock.mockReset()
})

describe('矩阵预览 · 表(映射层 = 当前草稿)', () => {
  it('列 = 系统、行 = 参与者;格内一行一个基础服务,带 直接 / 继承 / 覆盖;点映射行回编辑器', async () => {
    const w = mountMatrix()
    expect(w.findAll('[data-testid^="ec-mx-col-"]').map((c) => c.text())).toEqual(
      expect.arrayContaining([expect.stringContaining('CRM'), expect.stringContaining('ERP'), expect.stringContaining('WMS')]))
    expect(w.find('[data-testid="ec-mx-row-maker"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-row-auditor"]').exists()).toBe(true)
    expect(text(w, 'ec-mx-line-maker-crm-order-direct')).toContain('crm-a')
    expect(text(w, 'ec-mx-line-maker-crm-order-direct')).toContain('直接')
    expect(text(w, 'ec-mx-line-maker-fin-service-overridden')).toContain('erp-a2')
    expect(text(w, 'ec-mx-line-maker-fin-service-overridden')).toContain('覆盖')
    expect(text(w, 'ec-mx-line-auditor-fin-service-inherited')).toContain('erp-b')
    expect(text(w, 'ec-mx-line-auditor-fin-service-inherited')).toContain('继承')
    expect(tid(w, 'ec-mx-line-maker-fin-service-overridden').find('.svc-flag').classes()).toContain('amber')
    expect(tid(w, 'ec-mx-line-maker-crm-order-direct').find('.svc-flag').classes()).toContain('ink')
    // 没验证场景:空格是「—」,不是「无需使用」;也没有「本次运行缺项」
    expect(text(w, 'ec-mx-cell-maker-WMS')).toBe('—')
    expect(w.find('[data-testid="ec-mx-gaps"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-mx-legend"]').exists()).toBe(true)
    // 点映射行 / 空格都回编辑器那一条服务
    await tid(w, 'ec-mx-open-maker-crm-order').trigger('click')
    expect(w.emitted('open')?.[0]).toEqual([{ service: 'crm-order' }])
    w.unmount()
  })

  it('同一系统多个基础服务:格内两行,各点出是哪个服务', () => {
    const w = mountMatrix({ source: sourceOf([
      { service: 'fin-service', direct: { maker: 'erp-a' }, ref: off },
      { service: 'fin-stock', direct: { maker: 'erp-s' }, ref: off },
    ]) })
    const cell = text(w, 'ec-mx-cell-maker-ERP')
    expect(cell).toContain('fin-service')
    expect(cell).toContain('fin-stock')
    expect(cell).toContain('erp-a')
    expect(cell).toContain('erp-s')
    w.unmount()
  })

  it('失效的覆盖:行标红划掉;「共享资源的缺项」点名,点了回那一条', async () => {
    const w = mountMatrix({ source: sourceOf([
      { service: 'fin-service', direct: {},
        ref: { on: true, comboId: 7, overrides: { maker: 'erp-a2', ghost: 'erp-x' } } },
    ]) })
    expect(text(w, 'ec-mx-line-ghost-fin-service-orphaned')).toContain('覆盖已失效')
    expect(text(w, 'ec-mx-issue-fin-service')).toContain('ghost')
    expect(tid(w, 'ec-mx-col-ERP').text()).toContain('引用有问题')
    await tid(w, 'ec-mx-issue-fin-service').find('button').trigger('click')
    expect(w.emitted('open')?.[0]).toEqual([{ service: 'fin-service' }])
    // 折叠态行头的「映射」数:失效的覆盖不算
    await tid(w, 'ec-mx-fold').trigger('click')
    expect(text(w, 'ec-mx-card-head-maker')).toContain('映射 1')
    expect(text(w, 'ec-mx-card-head-auditor')).toContain('映射 1')
    expect(text(w, 'ec-mx-card-head-ghost')).toContain('映射 0')
    w.unmount()
  })

  it('组合清单没取到:那一格写「待定」、不进缺项,另起一句说去哪刷新', () => {
    const w = mountMatrix({ source: sourceOf(ENTRIES, [], 'error') })
    expect(text(w, 'ec-mx-cell-maker-ERP')).toContain('待定')
    expect(w.find('[data-testid="ec-mx-issue-fin-service"]').exists()).toBe(false)
    expect(text(w, 'ec-mx-unknown')).toContain('fin-service')
    expect(text(w, 'ec-mx-unknown')).toContain('刷新')
    expect(tid(w, 'ec-mx-col-ERP').text()).toContain('待定')               // 列头也点出
    w.unmount()
  })

  it('草稿改了表即时跟着变(映射层取当前草稿,不等保存)', async () => {
    const w = mountMatrix()
    expect(w.find('[data-testid="ec-mx-row-clerk"]').exists()).toBe(false)
    await w.setProps({ source: sourceOf([
      ...ENTRIES, { service: 'crm-order', direct: { clerk: 'crm-c' }, ref: off },
    ]) })
    expect(w.find('[data-testid="ec-mx-row-clerk"]').exists()).toBe(true)
    expect(text(w, 'ec-mx-line-clerk-crm-order-direct')).toContain('crm-c')
    w.unmount()
  })

  it('没有服务条目:空态指回「编辑配置」', async () => {
    const w = mountMatrix({ source: sourceOf([]) })
    expect(text(w, 'ec-mx-empty')).toContain('还没有服务条目')
    expect(w.find('[data-testid="ec-mx-table"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-mx-fold"]').exists()).toBe(false)      // 没有列,不给折叠
    await tid(w, 'ec-mx-to-edit').trigger('click')
    expect(w.emitted('to-edit')).toHaveLength(1)
    w.unmount()
  })
})

describe('矩阵预览 · 验证场景(场景层 = 生效预览,验已保存的内容)', () => {
  it('选场景 → 按配置 id 调生效预览;显示 使用 N 项,共 M 项、当前解析环境;用到的格高亮,没用到压暗,空格写「无需使用」', async () => {
    previewMock.mockResolvedValue(ok([
      p('maker', '制单人', 'crm-order', 'crm-a', [1, 2]),
      p('maker', '制单人', 'fin-service', 'erp-a2', [3]),
    ]))
    const w = mountMatrix()
    expect(w.find('[data-testid="ec-mx-pickme"]').exists()).toBe(true)
    expect(previewMock).not.toHaveBeenCalled()
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(1)
    expect(previewMock).toHaveBeenCalledWith({ scenarioId: 'sc-order', execConfigId: 51 })
    expect(text(w, 'ec-mx-count')).toBe('使用 2 项,共 4 项')
    expect(text(w, 'ec-mx-env')).toContain('SIT')
    expect(w.find('[data-testid="ec-mx-pickme"]').exists()).toBe(false)
    // 行上带显示名;被用到的格高亮、带账户与步骤
    expect(text(w, 'ec-mx-row-maker')).toContain('制单人')
    expect(tid(w, 'ec-mx-part-maker-crm-order').classes()).toContain('is-used')
    expect(text(w, 'ec-mx-part-maker-crm-order')).toContain('账户 u_crm-a')
    expect(text(w, 'ec-mx-part-maker-crm-order')).not.toContain('草稿里已配')   // 已匹配的不说这句
    expect(text(w, 'ec-mx-part-maker-crm-order')).toContain('第 1、2 步')
    // 场景没用到:压暗;空格 = 无需使用
    expect(tid(w, 'ec-mx-part-keeper-wms-stock').classes()).toContain('is-unused')
    expect(text(w, 'ec-mx-none-maker-WMS')).toBe('无需使用')
    // 映射一行没少
    expect(text(w, 'ec-mx-line-keeper-wms-stock-direct')).toContain('wms-k')
    expect(text(w, 'ec-mx-gaps-ok')).toContain('2 项都有匹配')
    expect(w.find('[data-testid="ec-mx-fix-maker-crm-order"]').exists()).toBe(false)   // 已匹配的不给「补齐」
    w.unmount()
  })

  it('缺口:「本次运行缺项」点名并给「补齐」(带服务与参与者);格上红标;场景带进来的行与列都标出', async () => {
    previewMock.mockResolvedValue(ok([
      p('maker', '制单人', 'crm-order', 'crm-a', [1]),
      p('keeper', '仓管员', 'wms-stock', null, [5]),
      p('auditor', '审核人', 'fin-service', null, [4], { reason: 'override_orphaned' }),
    ]))
    const w = mountMatrix({ source: sourceOf([ENTRIES[0]]) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(text(w, 'ec-mx-gap-keeper-wms-stock')).toContain('仓管员')
    expect(text(w, 'ec-mx-gap-keeper-wms-stock')).toContain('wms-stock')
    expect(text(w, 'ec-mx-gap-keeper-wms-stock')).toContain('第 5 步')
    expect(text(w, 'ec-mx-gap-auditor-fin-service')).toContain('覆盖已失效')
    expect(tid(w, 'ec-mx-col-WMS').text()).toContain('场景用到')
    expect(tid(w, 'ec-mx-row-keeper').text()).toContain('场景用到')
    expect(text(w, 'ec-mx-cell-keeper-WMS')).toContain('待匹配')
    expect(tid(w, 'ec-mx-cell-keeper-WMS').find('.svc-flag.red').exists()).toBe(true)  // 红标
    expect(text(w, 'ec-mx-count')).toBe('使用 3 项,共 1 项')
    await tid(w, 'ec-mx-gapfix-keeper-wms-stock').trigger('click')
    expect(w.emitted('open')?.at(-1)).toEqual([{ service: 'wms-stock', key: 'keeper', fix: true }])
    await tid(w, 'ec-mx-fix-auditor-fin-service').trigger('click')
    expect(w.emitted('open')?.at(-1)).toEqual([{ service: 'fin-service', key: 'auditor', fix: true }])
    w.unmount()
  })

  it('草稿里已经配了、库里还没有的缺口:格上映照出草稿的映射,缺口标「草稿里已配」', async () => {
    previewMock.mockResolvedValue(ok([p('keeper', '仓管员', 'wms-stock', null, [5])]))
    const w = mountMatrix({ dirty: true })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    const cell = text(w, 'ec-mx-cell-keeper-WMS')
    expect(cell).toContain('wms-k')            // 草稿里的
    expect(cell).toContain('待匹配')          // 库里还没有
    expect(cell).toContain('草稿里已配,保存后生效')
    expect(text(w, 'ec-mx-dirty')).toContain('已保存')
    expect(text(w, 'ec-mx-gap-keeper-wms-stock')).toContain('草稿里已配,保存后生效')
    w.unmount()
  })

  it('保存之后(dirty 由真变假)自动重新验证一次', async () => {
    previewMock.mockResolvedValue(ok([p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    const w = mountMatrix({ dirty: true })
    expect(w.find('[data-testid="ec-mx-dirty"]').exists()).toBe(false)   // 没选场景:不说这句
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(1)
    await w.setProps({ dirty: false })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="ec-mx-dirty"]').exists()).toBe(false)
    // 干着再变干 / 变脏:不重验
    await w.setProps({ dirty: true })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('换了一份配置:上一份的结论作废,选中的场景照旧验', async () => {
    previewMock.mockResolvedValue(ok([p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    const w = mountMatrix()
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    await w.setProps({ execConfigId: 52 })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(2)
    expect(previewMock.mock.calls.at(-1)).toEqual([{
      scenarioId: 'sc-order', execConfigId: 52,
    }])
    w.unmount()
  })

  it('引用的组合在别处改了(修订签名变了):选中的场景重验一次 —— 结论按库里的组合现算(自评审整改)', async () => {
    previewMock.mockResolvedValue(ok([p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    const w = mountMatrix({ comboStamp: '7@3' })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(1)
    await w.setProps({ comboStamp: '7@4' })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(2)
    expect(previewMock.mock.calls.at(-1)).toEqual([{ scenarioId: 'sc-order', execConfigId: 51 }])
    // 同一个签名再来一次:不重验;没选场景:签名变了也没什么可验
    await w.setProps({ comboStamp: '7@4' })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(2)
    w.unmount()
    const e = mountMatrix({ comboStamp: '7@3' })
    await e.setProps({ comboStamp: '7@4' })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(2)
    e.unmount()
  })

  it('读失败:如实报错 + 重试;场景读不到(404):说「场景不存在或无权查看」,映射层照常', async () => {
    previewMock.mockRejectedValueOnce(new Error('网关超时'))
    const w = mountMatrix()
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(text(w, 'ec-mx-error')).toContain('网关超时')
    previewMock.mockRejectedValueOnce(new ApiError(404, 'scenario_not_found', 'scenario not found'))
    await tid(w, 'ec-mx-retry').trigger('click')
    await flushPromises()
    expect(text(w, 'ec-mx-error')).toContain('场景不存在或无权查看')
    expect(w.find('[data-testid="ec-mx-table"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-retry"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-pickme"]').exists()).toBe(false)      // 报错时不再劝人选
    // 状态码不是 404、错误码是 scenario_not_found:同一句
    previewMock.mockRejectedValueOnce(new ApiError(409, 'scenario_not_found', 'gone'))
    await tid(w, 'ec-mx-retry').trigger('click')
    await flushPromises()
    expect(text(w, 'ec-mx-error')).toContain('场景不存在或无权查看')
    w.unmount()
  })

  it('连点两个场景:慢的那次回来不盖掉新的', async () => {
    let releaseFirst!: (v: EffectiveConfigPreview) => void
    previewMock.mockImplementationOnce(() => new Promise<EffectiveConfigPreview>((res) => { releaseFirst = res }))
      .mockResolvedValue(ok([p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    const w = mountMatrix()
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await tid(w, 'ec-mx-scenario').setValue('sc-other')
    await flushPromises()
    expect(text(w, 'ec-mx-count')).toBe('使用 1 项,共 4 项')
    releaseFirst(ok([p('keeper', '仓管员', 'wms-stock', null, [5]), p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    await flushPromises()
    expect(text(w, 'ec-mx-count')).toBe('使用 1 项,共 4 项')
    expect(w.find('[data-testid="ec-mx-loading"]').exists()).toBe(false)
    w.unmount()
  })

  it('没保存的配置不能验证:下拉禁用并说明;没有可选场景时占位说明', () => {
    const a = mountMatrix({ execConfigId: null })
    expect((tid(a, 'ec-mx-scenario').element as HTMLSelectElement).disabled).toBe(true)
    expect(text(a, 'ec-mx-novalidate')).toContain('保存之后才能验证')
    expect(tid(a, 'ec-mx-scenario').text()).toContain('保存后才能验证场景')
    expect(a.find('[data-testid="ec-mx-pickme"]').exists()).toBe(false)
    a.unmount()

    const b = mountMatrix({ scenarios: [] })
    expect((tid(b, 'ec-mx-scenario').element as HTMLSelectElement).disabled).toBe(true)
    expect(tid(b, 'ec-mx-scenario').text()).toContain('没有可选的验证场景')
    expect(b.find('[data-testid="ec-mx-pickme"]').exists()).toBe(false)
    b.unmount()

    const c = mountMatrix({ scenariosCapped: true })
    expect(text(c, 'ec-mx-capped')).toContain('场景超过 2 条')
    c.unmount()
  })

  it('没有管理权:缺口照样点名,但不给「补齐」', async () => {
    previewMock.mockResolvedValue(ok([p('keeper', '仓管员', 'wms-stock', null, [5])]))
    const w = mountMatrix({ canEdit: false, source: sourceOf([ENTRIES[0]]) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(text(w, 'ec-mx-gap-keeper-wms-stock')).toContain('仓管员')
    expect(w.find('[data-testid="ec-mx-gapfix-keeper-wms-stock"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-mx-fix-keeper-wms-stock"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('矩阵预览 · 验证场景的来去(宿主存着选中的场景)', () => {
  it('带着选中的场景挂上(从编辑器补齐回来):直接验,不用重选', async () => {
    previewMock.mockResolvedValue(ok([p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    const w = mountMatrix({ scenarioId: 'sc-order' })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledWith({ scenarioId: 'sc-order', execConfigId: 51 })
    expect(text(w, 'ec-mx-count')).toBe('使用 1 项,共 4 项')
    w.unmount()
  })

  it('把验证场景改回「不验证」:场景层撤掉,回到只有映射层', async () => {
    previewMock.mockResolvedValue(ok([p('keeper', '仓管员', 'wms-stock', null, [5])]))
    const w = mountMatrix({ source: sourceOf([ENTRIES[0]]) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(w.findAll('[data-testid^="ec-mx-gap-"]')).toHaveLength(1)
    await tid(w, 'ec-mx-scenario').setValue('')
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="ec-mx-gaps"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-mx-count"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-mx-col-WMS"]').exists()).toBe(false)    // 场景带进来的列撤了
    expect(text(w, 'ec-mx-pickme')).toContain('选一个验证场景')
    w.unmount()
  })

  it('验证过之后配置又成了未保存态(没有 id):说保存后才能验证,不给重试;映射层照常', async () => {
    previewMock.mockResolvedValue(ok([p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    const w = mountMatrix()
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(1)
    await w.setProps({ execConfigId: null })
    await flushPromises()
    expect(previewMock).toHaveBeenCalledTimes(1)                               // 没有再调
    expect(text(w, 'ec-mx-error')).toContain('保存之后才能验证场景')
    expect(w.find('[data-testid="ec-mx-retry"]').exists()).toBe(false)
    expect(text(w, 'ec-mx-table')).toContain('crm-a')
    w.unmount()
  })

  it('连点两个场景:慢的那次回来的是错误,也不盖掉新的结论', async () => {
    let failFirst!: (e: Error) => void
    previewMock.mockImplementationOnce(() => new Promise<EffectiveConfigPreview>((_res, rej) => { failFirst = rej }))
      .mockResolvedValue(ok([p('maker', '制单人', 'crm-order', 'crm-a', [1])]))
    const w = mountMatrix()
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await tid(w, 'ec-mx-scenario').setValue('sc-other')
    await flushPromises()
    expect(text(w, 'ec-mx-count')).toBe('使用 1 项,共 4 项')
    failFirst(new Error('旧场景超时'))
    await flushPromises()
    expect(w.find('[data-testid="ec-mx-error"]').exists()).toBe(false)
    expect(text(w, 'ec-mx-count')).toBe('使用 1 项,共 4 项')
    expect(w.find('[data-testid="ec-mx-loading"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('矩阵预览 · 格里的几种少见情形', () => {
  it('不在主档的服务自成一组:列头标「不在主档」', () => {
    const w = mountMatrix({ source: sourceOf([{ service: 'legacy-thing', direct: { ops: 'legacy-a' }, ref: off }]) })
    expect(text(w, 'ec-mx-col-legacy-thing')).toContain('不在主档')
    expect(w.find('[data-testid="ec-mx-col-CRM"]').exists()).toBe(false)
    w.unmount()
  })

  it('已匹配却取不到账户(条目的标签对不上环境):如实写「取不到账户」,环境写未解析', async () => {
    previewMock.mockResolvedValue(ok([
      p('maker', '制单人', 'crm-order', 'crm-a', [1], { account: null }),
    ], { env: { environmentId: null, environmentSource: 'identities' } }))
    const w = mountMatrix()
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(text(w, 'ec-mx-part-maker-crm-order')).toContain('取不到账户')
    expect(text(w, 'ec-mx-env')).toContain('未解析')
    w.unmount()
  })

  it('场景带进来的列上已有匹配(不是这份配置给的):格上单独列出条目与账户,不另起映射行', async () => {
    // 账户名与条目名故意不像(条目 wms-k、账户 wms_user):断言「格里有条目名」才不是被账户名蒙过的
    previewMock.mockResolvedValue(ok([p('clerk', '办事员', 'wms-stock', 'wms-k', [6], {
      account: { id: 5, username: 'wms_user', envId: 1, isDefault: true },
    })]))
    const w = mountMatrix({ source: sourceOf([ENTRIES[0]]) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(tid(w, 'ec-mx-col-WMS').text()).toContain('场景用到')
    expect(tid(w, 'ec-mx-row-clerk').text()).toContain('场景用到')
    const cell = text(w, 'ec-mx-cell-clerk-WMS')
    expect(cell).toContain('wms-k')
    expect(cell).toContain('账户 wms_user')
    expect(cell).toContain('第 6 步')
    expect(cell).not.toContain('待匹配')
    expect(cell).not.toContain('无需使用')
    w.unmount()
  })

  it('场景把一个系统里配置没有的基础服务带进来:落在同一个系统列(列头列出两个服务),格内多一段「待匹配 + 补齐」;草稿里那段压暗', async () => {
    previewMock.mockResolvedValue(ok([p('auditor', '审核人', 'fin-stock', null, [6])]))
    const w = mountMatrix({ source: sourceOf([ENTRIES[1]]) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(tid(w, 'ec-mx-col-ERP').text()).toContain('fin-service、fin-stock')
    const cell = text(w, 'ec-mx-cell-auditor-ERP')
    expect(cell).toContain('fin-stock')
    expect(cell).toContain('待匹配')
    expect(cell).toContain('第 6 步')
    expect(cell).toContain('erp-b')                     // 草稿里 fin-service 上的继承照旧列出
    expect(tid(w, 'ec-mx-part-auditor-fin-service').classes()).toContain('is-unused')
    expect(tid(w, 'ec-mx-part-auditor-fin-stock').classes()).toContain('is-used')
    // 带进来的那一段不是映射行:没有「回编辑器」的点击面(点了就多一个节点),只给「补齐」
    expect(w.find('[data-testid="ec-mx-open-auditor-fin-stock"]').exists()).toBe(false)
    await tid(w, 'ec-mx-fix-auditor-fin-stock').trigger('click')
    expect(w.emitted('open')?.at(-1)).toEqual([{ service: 'fin-stock', key: 'auditor', fix: true }])
    w.unmount()
  })

  it('同一系统两个基础服务、场景只用到其中一个:用到的高亮带步骤,另一个压暗;步骤只挂在用到的那一行', async () => {
    previewMock.mockResolvedValue(ok([p('maker', '制单人', 'fin-service', 'erp-a', [3])]))
    const w = mountMatrix({ source: sourceOf([
      { service: 'fin-service', direct: { maker: 'erp-a' }, ref: off },
      { service: 'fin-stock', direct: {}, ref: off },
    ]) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(tid(w, 'ec-mx-part-maker-fin-service').classes()).toContain('is-used')
    expect(text(w, 'ec-mx-part-maker-fin-service')).toContain('第 3 步')
    expect(tid(w, 'ec-mx-part-maker-fin-stock').classes()).toContain('is-unused')
    expect(text(w, 'ec-mx-part-maker-fin-stock')).not.toContain('第 3 步')
    // 「无需使用」按基础服务判:兄弟服务 fin-service 被用到,fin-stock 这一段照写(压暗)
    expect(tid(w, 'ec-mx-none-maker-fin-stock').text()).toBe('无需使用')
    w.unmount()
  })

  it('草稿里有这个基础服务、这位参与者(草稿里的行)在上面没映射、场景用到了:这一段写「—」+ 待匹配,不写「无需使用」', async () => {
    // 制单人在草稿的 CRM 上有映射(所以是草稿里的行),在 WMS 这一条上没配;场景在 WMS 上用到了他
    previewMock.mockResolvedValue(ok([p('maker', '制单人', 'wms-stock', null, [5])]))
    const w = mountMatrix({ source: sourceOf([
      { service: 'crm-order', direct: { maker: 'crm-a' }, ref: off },
      { service: 'wms-stock', direct: {}, ref: off },          // 条目在、还没配参与者
    ]) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(tid(w, 'ec-mx-part-maker-wms-stock').classes()).toContain('is-used')
    expect(text(w, 'ec-mx-cell-maker-WMS')).toContain('待匹配')
    expect(text(w, 'ec-mx-cell-maker-WMS')).not.toContain('无需使用')   // 用到了,只是没配
    expect(w.find('[data-testid="ec-mx-none-maker-WMS"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('矩阵预览 · 窄屏:按参与者折叠', () => {
  it('切到折叠:每位参与者一张卡,行头带 已匹配 / 待匹配 / 映射 的数;展开后格照常、补齐照常', async () => {
    previewMock.mockResolvedValue(ok([
      p('maker', '制单人', 'crm-order', 'crm-a', [1]),
      p('keeper', '仓管员', 'wms-stock', null, [5]),
    ]))
    const w = mountMatrix()
    expect(w.find('[data-testid="ec-mx-table"]').exists()).toBe(true)
    await tid(w, 'ec-mx-fold').trigger('click')
    expect(w.find('[data-testid="ec-mx-table"]').exists()).toBe(false)
    expect(w.find('[data-testid="ec-mx-card-maker"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-card-body-maker"]').exists()).toBe(false)      // 缺省收着
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(text(w, 'ec-mx-card-head-maker')).toContain('已匹配 1 · 待匹配 0 · 映射 2')
    expect(text(w, 'ec-mx-card-head-keeper')).toContain('已匹配 0 · 待匹配 1 · 映射 1')
    await tid(w, 'ec-mx-card-head-keeper').trigger('click')
    expect(text(w, 'ec-mx-card-body-keeper')).toContain('WMS')
    expect(text(w, 'ec-mx-card-body-keeper')).toContain('待匹配')
    await tid(w, 'ec-mx-fix-keeper-wms-stock').trigger('click')
    expect(w.emitted('open')?.at(-1)).toEqual([{ service: 'wms-stock', key: 'keeper', fix: true }])
    await tid(w, 'ec-mx-card-head-keeper').trigger('click')
    expect(w.find('[data-testid="ec-mx-card-body-keeper"]').exists()).toBe(false)   // 再点收起
    // 切回表
    await tid(w, 'ec-mx-fold').trigger('click')
    expect(w.find('[data-testid="ec-mx-table"]').exists()).toBe(true)
    expect(w.find('[data-testid="ec-mx-cards"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('T04(需求稿 §2.1):订单全流程 —— 矩阵只报 WMS 缺项,补齐后无缺项', () => {
  const FLOW: PreviewParticipant[] = [
    p('maker', '制单人', 'crm-order', 'crm_a', [1]),
    p('maker', '制单人', 'fin-service', 'erp_a', [2]),
    p('seller2', '另一位销售员', 'fin-service', 'erp_b', [3]),
    p('auditor', '审核人', 'fin-service', 'erp_mgr', [4]),
    p('keeper', '仓管员', 'wms-stock', null, [5]),        // 出库这一步:缺
  ]
  const CFG: MatrixEntryInput[] = [
    { service: 'crm-order', direct: { maker: 'crm_a' }, ref: off },
    { service: 'fin-service', direct: { maker: 'erp_a', seller2: 'erp_b', auditor: 'erp_mgr' }, ref: off },
  ]

  it('只报 仓管员 × WMS 一处,定位到出库步骤;其余按原型落成 已匹配 / 无需使用', async () => {
    previewMock.mockResolvedValue(ok(FLOW))
    const w = mountMatrix({ source: sourceOf(CFG, []) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(w.findAll('[data-testid^="ec-mx-gap-"]')).toHaveLength(1)
    expect(text(w, 'ec-mx-gap-keeper-wms-stock')).toContain('第 5 步')
    expect(text(w, 'ec-mx-count')).toBe('使用 5 项,共 4 项')
    const cell = (key: string, col: string) => text(w, `ec-mx-cell-${key}-${col}`)
    expect(cell('maker', 'CRM')).toContain('crm_a')
    expect(cell('maker', 'ERP')).toContain('erp_a')
    expect(cell('maker', 'WMS')).toBe('无需使用')
    expect(cell('seller2', 'CRM')).toBe('无需使用')
    expect(cell('seller2', 'ERP')).toContain('erp_b')
    expect(cell('seller2', 'WMS')).toBe('无需使用')
    expect(cell('auditor', 'ERP')).toContain('erp_mgr')
    expect(cell('keeper', 'CRM')).toBe('无需使用')
    expect(cell('keeper', 'ERP')).toBe('无需使用')
    expect(cell('keeper', 'WMS')).toContain('待匹配')
    // 「补齐」指到 WMS 那一条、仓管员这一位
    await tid(w, 'ec-mx-gapfix-keeper-wms-stock').trigger('click')
    expect(w.emitted('open')?.at(-1)).toEqual([{ service: 'wms-stock', key: 'keeper', fix: true }])
    w.unmount()
  })

  it('补齐(WMS 上映射加上、保存)再验证:缺口消失,使用 5 项、共 5 项', async () => {
    previewMock.mockResolvedValue(ok(FLOW))
    const w = mountMatrix({ source: sourceOf(CFG, []) })
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(w.findAll('[data-testid^="ec-mx-gap-"]')).toHaveLength(1)
    // 补齐并保存:草稿与库里的都有了
    previewMock.mockResolvedValue(ok(FLOW.map((r) => r.key === 'keeper'
      ? { ...r, identity: 'wms_k', source: 'exec_config' as const } : r)))
    await w.setProps({
      source: sourceOf([...CFG, { service: 'wms-stock', direct: { keeper: 'wms_k' }, ref: off }], []),
      dirty: false,
    })
    await flushPromises()
    // 表上的映射即时出来了;场景层要重新验证一次才对得上
    expect(text(w, 'ec-mx-cell-keeper-WMS')).toContain('wms_k')
    await tid(w, 'ec-mx-scenario').setValue('sc-other')
    await tid(w, 'ec-mx-scenario').setValue('sc-order')
    await flushPromises()
    expect(w.findAll('[data-testid^="ec-mx-gap-"]')).toHaveLength(0)
    expect(text(w, 'ec-mx-gaps-ok')).toContain('5 项都有匹配')
    expect(text(w, 'ec-mx-count')).toBe('使用 5 项,共 5 项')
    w.unmount()
  })
})
