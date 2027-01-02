/**
 * SuiteRunPreflight —— 逐单元的生效明细与临时调整(页面稿 P12;第五步 5-4,
 * 后端 5-3 台账 §3.185)。核对:
 * - 编排模式的校验回包带 units:按 前置 / 成员 / 后置 分组,逐单元列出环境、
 *   凭证池、生效配置、参与者(身份 / 账户 / 来源)、缺口与这一单元的结论;
 * - 缺口可就地补齐、已匹配的可临时调整(复用运行弹窗的抽屉):改了就按新的
 *   一份重新校验 —— 结论才是带着它发起会得到的那个;发起事件带同一份;
 * - 调整只存在这次预检里:关掉即清;晚到的旧回包不落;单元键不认识(422)
 *   清掉调整重校验一次;重新校验失败不拿上一份结论顶替(标明是改动之前的
 *   那一份,发起键不可点);宿主换场景集再开不显示上一个场景集的结论;
 * - 聚合模式没有逐单元明细(units 为空 / 旧后端缺键):不出这一节。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { DOMWrapper, enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import * as suitesApi from '@/api/suites'
import { ApiError } from '@/api/http'
import { listExecConfigs, listProjectExecConfigs } from '@/api/execConfigs'
import { listEnvironments } from '@/api/environments'
import type { ParticipantOverride } from '@/api/runs'
import type { SuiteUnitContext, SuiteUnitParticipant, ValidateOut } from '@/api/suites'

const candidatesMock = vi.hoisted(() => vi.fn())
/** 执行配置行名单:个人一份、项目一份(名字换算用) */
const configLists = vi.hoisted(() => ({
  personal: [{ id: 5, name: '商户B视角', isDefault: true, revision: 1, systems: [] }],
  project: [{ id: 8, name: '审计视角', isDefault: false, revision: 1, systems: [] }],
}))
vi.mock('@/api/runs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/runs')>()
  return { ...real, getParticipantCandidates: candidatesMock }
})
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ can: () => false }),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn(),
  listProjectExecConfigs: vi.fn(),
}))
vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([{ id: 3, name: '上海' }]),
}))

enableAutoUnmount(afterEach)

type Overrides = Record<string, ParticipantOverride[]>

const MAKER: SuiteUnitParticipant = {
  key: 'maker', display: '制单人', service: 'b0-svc', label: 'p-maker-b0-svc',
  identity: 't24-a', steps: [1, 2], source: 'exec_config',
  account: { id: 11, username: 'maker01', envId: 3, isDefault: true },
}
const CHECK_GAP: SuiteUnitParticipant = {
  key: 'checker', display: '审核人', service: 'b0-svc', label: 'p-checker-b0-svc',
  identity: null, steps: [3], source: null, account: null,
}
const CHECK_GAP_ROW = { key: 'checker', display: '审核人', service: 'b0-svc', label: 'p-checker-b0-svc' }

const OVER_CHECKER: Overrides = { a: [{ key: 'checker', service: 'b0-svc', identity: 't24-b' }] }
const OVER_MAKER: Overrides = { a: [{ key: 'maker', service: 'b0-svc', identity: 't24-b' }] }

/** 请求体里调整到的那一格:标成「本次临时」,带着调整前的原条目 */
function adjusted(p: SuiteUnitParticipant, ov: Overrides, ref: string): SuiteUnitParticipant {
  const hit = (ov[ref] ?? []).find((o) => o.key === p.key && o.service === p.service)
  if (!hit) return p
  return {
    ...p, identity: hit.identity, source: 'request_override', originalIdentity: p.identity,
    account: { id: 12, username: 'checker01', envId: 3, isDefault: false },
  }
}

/** 校验回包:单元 a 的参与者行按请求体里的调整解析;审核人那一格补上了
 *  单元才没有结论、整体才 ok */
function outWith(ov: Overrides = {}): ValidateOut {
  const rows = [MAKER, CHECK_GAP].map((p) => adjusted(p, ov, 'a'))
  const fixed = rows.every((p) => p.identity !== null)
  const units: SuiteUnitContext[] = [
    {
      ref: 'setup', scenarioId: 'sc-pre', name: '铺数据', role: 'before', env: {},
      credentialSource: 'personal', execConfigId: null, execConfigSource: null,
      circled: [], participants: [], gaps: [], missingAuths: [], error: null,
    },
    {
      ref: 'a', scenarioId: 'sc-a', name: '下单', role: 'main',
      env: { environmentId: 3, environmentSource: 'identity' },
      credentialSource: 'personal', execConfigId: 5, execConfigSource: 'project_default',
      circled: ['t24-a', 't24-b'], participants: rows,
      gaps: fixed ? [] : [CHECK_GAP_ROW],
      missingAuths: [],
      error: fixed ? null
        : { code: 'participant_unmapped', message: 'participant_unmapped: 单元 a: 审核人(checker)× b0-svc' },
    },
    {
      ref: 'teardown', scenarioId: 'sc-post', name: '清数据', role: 'after', env: null,
      credentialSource: 'personal', execConfigId: 8, execConfigSource: 'scheme',
      circled: [], participants: [], gaps: [], missingAuths: ['qa-x'],
      error: { code: 'env_mixed', message: 'env_mixed: 单元 teardown: 身份条目标签不一致' },
    },
  ]
  return {
    ok: fixed, mode: 'compose', unitCount: 3, estimatedRuns: 3, runCap: 200,
    gates: 0, degraded: false, inFlight: null,
    // P1-04-R2:编排模式回包必须带 launch 凭据(canRun 的新守卫)
    launch: fixed ? { inputCredential: 'launch-sig', suiteRev: 4 } : undefined,
    items: fixed
      ? [{ level: 'ok', code: 'runnable', message: '可以运行' }]
      : [{ level: 'error', code: 'participant_unmapped', message: '单元 a 有参与者未匹配', refs: ['a'], units: ['sc-a'] }],
    units,
  }
}

function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}
function has(sel: string): boolean {
  return document.body.querySelector(sel) !== null
}
function text(sel: string): string {
  return q(sel).text().replace(/\s+/g, ' ')
}
/** 按 data-testid 点(抽屉与弹窗都渲染在 body 里) */
async function click(testid: string): Promise<void> {
  ;(q(`[data-testid="${testid}"]`).element as HTMLElement).click()
  await flushPromises()
}

async function mountDlg(props: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  await router.push('/')
  await router.isReady()
  const w = mount(SuiteRunPreflight, {
    props: { open: false, suiteId: 7, ...props },
    global: { plugins: [router], stubs: { QTip: true } },
  })
  await w.setProps({ open: true })
  await flushPromises()
  return w
}

/** 单元 a 的一格:打开抽屉 → 选条目 →「仅本次使用」 */
async function adjust(rowTestid: string, identity: string): Promise<void> {
  await click(`suite-unit-${rowTestid}`)
  await click(`pad-pick-${identity}`)
  await click('pad-apply')
}
const fillChecker = () => adjust('fill-a-p-checker-b0-svc', 't24-b')

beforeEach(() => {
  vi.restoreAllMocks()
  document.body.innerHTML = ''
  // restoreAllMocks 不重置 vi.fn() 上的实现:名字换算的三处每条用例前复位
  vi.mocked(listExecConfigs).mockReset().mockResolvedValue(configLists.personal)
  vi.mocked(listProjectExecConfigs).mockReset().mockResolvedValue(configLists.project)
  vi.mocked(listEnvironments).mockReset()
    .mockResolvedValue([{ id: 3, name: '上海', description: '', lines: {}, owner_id: null, is_default: false }])
  candidatesMock.mockReset()
  candidatesMock.mockResolvedValue({
    key: 'checker', display: '审核人', service: 'b0-svc', label: 'p-checker-b0-svc',
    baseService: 'b0-svc', system: 'wms', credentialSource: 'personal',
    candidates: [
      { aliasName: 't24-b', display: null, envId: 3, baseService: 'b0-svc', refMode: 'default',
        account: { id: 12, username: 'checker01', envId: 3, isDefault: false }, problem: null, loginUrl: 'http://login' },
      { aliasName: 't24-a', display: '制单人甲', envId: 3, baseService: 'b0-svc', refMode: 'username',
        account: { id: 11, username: 'maker01', envId: 3, isDefault: true }, problem: null, loginUrl: 'http://login' },
    ],
    poolAccounts: [
      { id: 12, username: 'checker01', envId: 3, isDefault: false },
      { id: 11, username: 'maker01', envId: 3, isDefault: true },
    ],
  })
  vi.spyOn(suitesApi, 'validateSuite').mockImplementation(async (_id, _cs, ov) => outWith(ov ?? {}))
})

describe('SuiteRunPreflight · 逐单元的生效明细', () => {
  it('按前置 / 成员 / 后置分组;每个单元列环境、凭证池、生效配置与参与者行', async () => {
    await mountDlg({ projectId: 5 })
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(true)
    expect(text('[data-testid="suite-unit-group-before"]')).toContain('前置 · 1')
    expect(text('[data-testid="suite-unit-group-main"]')).toContain('成员 · 1')
    expect(text('[data-testid="suite-unit-group-after"]')).toContain('后置 · 1')

    const a = q('[data-testid="suite-unit-a"]').text().replace(/\s+/g, ' ')
    expect(a).toContain('下单')
    expect(text('[data-testid="suite-unit-env-a"]')).toBe('环境 上海 · 身份标签')
    expect(text('[data-testid="suite-unit-pool-a"]')).toBe('凭证池 个人')
    expect(text('[data-testid="suite-unit-config-a"]')).toBe('执行配置 跟随项目默认 · 商户B视角')
    expect(text('[data-testid="suite-unit-circled-a"]')).toBe('圈定 2 项')
    // 参与者行:身份 / 用于 / 账户 / 来源
    const maker = text('[data-testid="suite-unit-row-a-p-maker-b0-svc"]')
    expect(maker).toContain('制单人')
    expect(maker).toContain('第 1、2 步')
    expect(maker).toContain('t24-a')
    expect(maker).toContain('maker01')
    expect(maker).toContain('执行配置')

    // 方案固定的那一行按 id 在项目清单里找到名字;没有环境层的如实写
    expect(text('[data-testid="suite-unit-config-teardown"]')).toBe('执行配置 方案固定 · 审计视角')
    expect(text('[data-testid="suite-unit-env-teardown"]')).toBe('环境 —')
    expect(text('[data-testid="suite-unit-env-setup"]')).toBe('环境 未指定')
    expect(text('[data-testid="suite-unit-config-setup"]')).toBe('执行配置 不带执行配置')
    expect(has('[data-testid="suite-unit-circled-setup"]')).toBe(false)
  })

  it('单元的结论与缺项:未通过的单元写结论;未匹配的行给「补齐」;没取到账户的声明点名', async () => {
    await mountDlg()
    expect(text('[data-testid="suite-unit-error-a"]')).toContain('participant_unmapped: 单元 a')
    expect(text('[data-testid="suite-unit-error-teardown"]')).toContain('env_mixed')
    expect(has('[data-testid="suite-unit-fill-a-p-checker-b0-svc"]')).toBe(true)
    expect(text('[data-testid="suite-unit-gaps-a"]')).toContain('审核人(checker)× b0-svc')
    expect(text('[data-testid="suite-unit-missing-teardown"]')).toContain('qa-x')
    // 已匹配的行没有「补齐」,有「临时调整」
    expect(has('[data-testid="suite-unit-fill-a-p-maker-b0-svc"]')).toBe(false)
    expect(has('[data-testid="suite-unit-adjust-a-p-maker-b0-svc"]')).toBe(true)
    // 缺口没补上:不能发起
    expect((q('[data-testid="suite-preflight-run"]').element as HTMLButtonElement).disabled).toBe(true)
  })

  it('聚合模式 / 旧后端:units 空或缺键都不出这一节', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 2, estimatedRuns: 2, runCap: 200, gates: 0,
      degraded: false, inFlight: null, items: [], units: [],
    })
    await mountDlg()
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(false)
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(
      7, undefined, undefined, undefined, undefined)
  })

  it('配置名与环境名读不到:按 id 点名,不阻塞', async () => {
    vi.mocked(listExecConfigs).mockRejectedValue(new Error('down'))
    vi.mocked(listProjectExecConfigs).mockRejectedValue(new Error('down'))
    vi.mocked(listEnvironments).mockRejectedValue(new Error('down'))
    await mountDlg()
    expect(text('[data-testid="suite-unit-env-a"]')).toBe('环境 #3 · 身份标签')
    expect(text('[data-testid="suite-unit-config-a"]')).toBe('执行配置 跟随项目默认 · 配置 #5')
  })

  it('没有项目上下文:项目配置的名字取不到(不取项目清单),按 id 点名', async () => {
    await mountDlg()
    expect(listProjectExecConfigs).not.toHaveBeenCalled()
    expect(text('[data-testid="suite-unit-config-teardown"]')).toBe('执行配置 方案固定 · 配置 #8')
    expect(text('[data-testid="suite-unit-config-a"]')).toBe('执行配置 跟随项目默认 · 商户B视角')
  })

  it('名字换算按所属项目取:同一个项目再开不重取,换了项目重取', async () => {
    const w = await mountDlg({ projectId: 5 })
    expect(listProjectExecConfigs).toHaveBeenCalledTimes(1)
    expect(listEnvironments).toHaveBeenCalledTimes(1)
    await w.setProps({ open: false })
    await flushPromises()
    await w.setProps({ open: true })
    await flushPromises()
    expect(listProjectExecConfigs).toHaveBeenCalledTimes(1)
    expect(text('[data-testid="suite-unit-config-teardown"]')).toBe('执行配置 方案固定 · 审计视角')
    // 宿主复用这一个弹窗打开了另一个项目的场景集:项目清单按新的项目重取
    vi.mocked(listProjectExecConfigs).mockResolvedValue(
      [{ id: 8, name: '审计视角·乙项目', isDefault: false, revision: 1, systems: [] }])
    await w.setProps({ open: false })
    await flushPromises()
    await w.setProps({ projectId: 6, open: true })
    await flushPromises()
    expect(listProjectExecConfigs).toHaveBeenLastCalledWith(6)
    expect(text('[data-testid="suite-unit-config-teardown"]')).toBe('执行配置 方案固定 · 审计视角·乙项目')
  })
})

describe('SuiteRunPreflight · 逐单元的临时调整', () => {
  it('缺口就地补齐:按新的一份重新校验,行上标「本次临时」,发起带同一份', async () => {
    const w = await mountDlg()
    await fillChecker()
    // 候选按这一单元的场景取;改造计划 S09 起带这一单元生效的配置行(后端据此认圈定)
    expect(candidatesMock).toHaveBeenLastCalledWith({
      scenarioId: 'sc-a', key: 'checker', service: 'b0-svc', credentialSource: 'personal',
      execConfigId: 5,
    })
    // 重新校验:请求体带这一单元的调整
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, OVER_CHECKER, undefined, undefined)
    const row = text('[data-testid="suite-unit-row-a-p-checker-b0-svc"]')
    expect(row).toContain('t24-b')
    expect(row).toContain('checker01')
    expect(row).toContain('本次临时')
    expect(row).toContain('原为缺口')
    expect(has('[data-testid="suite-unit-error-a"]')).toBe(false)
    expect(text('[data-testid="suite-unit-adjust-count"]')).toContain('临时调整 1 项')
    // 结论跟着变:现在能发起,事件带同一份
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', OVER_CHECKER, undefined, { inputCredential: 'launch-sig', suiteRev: 4 }])
  })

  it('已匹配的行可临时调整;恢复回到执行配置的映射,重新校验不再带它', async () => {
    const w = await mountDlg()
    await click('suite-unit-adjust-a-p-maker-b0-svc')
    // 抽屉针对的是这一格(已匹配的:标题是「临时调整参与者」);候选按这一单元取
    expect(text('[data-testid="pad-title"]')).toBe('临时调整参与者')
    expect(candidatesMock).toHaveBeenLastCalledWith({
      scenarioId: 'sc-a', key: 'maker', service: 'b0-svc', credentialSource: 'personal',
      execConfigId: 5,
    })
    expect(text('[data-testid="pad-current"]')).toContain('t24-a')
    await click('pad-pick-t24-b')
    // 差异块的「现在」一侧带这一格实际取到的账户 maker01 与环境(宿主把账户
    // 传进了现状;条目名 t24-a 本来就在现状里,要看的是账户名)
    expect(text('[data-testid="pad-diff-line"]')).toContain('t24-a(maker01 · 上海)')
    await click('pad-apply')
    const maker = text('[data-testid="suite-unit-row-a-p-maker-b0-svc"]')
    expect(maker).toContain('本次临时')
    expect(maker).toContain('原 t24-a')
    expect(text('[data-testid="suite-unit-adjust-a-p-maker-b0-svc"]')).toBe('换一个')
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, OVER_MAKER, undefined, undefined)
    // 恢复这一格:回到执行配置的映射,校验不带调整
    await click('suite-unit-restore-a-p-maker-b0-svc')
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, undefined, undefined, undefined)
    expect(has('[data-testid="suite-unit-adjust-count"]')).toBe(false)
    expect(text('[data-testid="suite-unit-row-a-p-maker-b0-svc"]')).not.toContain('本次临时')
    expect(w.emitted('run')).toBeUndefined()
  })

  it('全部恢复:清掉所有单元的调整并重新校验', async () => {
    await mountDlg()
    await fillChecker()
    expect(has('[data-testid="suite-unit-restore-all"]')).toBe(true)
    await click('suite-unit-restore-all')
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, undefined, undefined, undefined)
    expect(has('[data-testid="suite-unit-fill-a-p-checker-b0-svc"]')).toBe(true)
  })

  it('调整只存在这次预检里:关掉再开就清了,校验不带调整', async () => {
    const w = await mountDlg()
    await fillChecker()
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, OVER_CHECKER, undefined, undefined)
    await w.setProps({ open: false })
    await flushPromises()
    await w.setProps({ open: true })
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, undefined, undefined, undefined)
    expect(has('[data-testid="suite-unit-adjust-count"]')).toBe(false)
  })

  it('换凭证来源:按新池重新校验,已做的调整照带', async () => {
    await mountDlg({ projectId: 5 })
    await fillChecker()
    await q('[data-testid="pf-cred-source"]').setValue('project')
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, 'project', OVER_CHECKER, undefined, undefined)
    expect(text('[data-testid="suite-unit-adjust-count"]')).toContain('临时调整 1 项')
  })

  it('重新校验期间:上一份明细还在、标「重新检查中」;哪怕上一份结论是可运行,发起键也不可点', async () => {
    const w = await mountDlg()
    // 先补上缺口:上一份结论 = 可运行(发起键此刻能点)
    await fillChecker()
    expect((q('[data-testid="suite-preflight-run"]').element as HTMLButtonElement).disabled).toBe(false)
    // 再改一格:回包悬着
    let release: (v: ValidateOut) => void = () => {}
    vi.mocked(suitesApi.validateSuite).mockImplementationOnce(
      () => new Promise((resolve) => { release = resolve }))
    await adjust('adjust-a-p-maker-b0-svc', 't24-b')
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(true)
    expect(has('[data-testid="suite-preflight-rechecking"]')).toBe(true)
    expect((q('[data-testid="suite-preflight-run"]').element as HTMLButtonElement).disabled).toBe(true)
    release(outWith({ a: [...OVER_CHECKER.a, ...OVER_MAKER.a] }))
    await flushPromises()
    expect(has('[data-testid="suite-preflight-rechecking"]')).toBe(false)
    expect((q('[data-testid="suite-preflight-run"]').element as HTMLButtonElement).disabled).toBe(false)
    w.unmount()
  })

  it('晚到的旧回包不落:连改两次,屏上是后一次的结论', async () => {
    // 回包由用例放行(不用真实计时器:那一版对时序敏感,整文件跑时偶发红 —— 台账 §3.188 ⑥)
    await mountDlg()
    // 第一次改动(审核人补齐):回包悬着,带的是那一次的结论(只有审核人调整了)
    let release: (v: ValidateOut) => void = () => {}
    vi.mocked(suitesApi.validateSuite).mockImplementationOnce(
      () => new Promise((resolve) => { release = resolve }))
    await fillChecker()
    // 第二次改动(制单人也换一个)在它回来之前就做了:回包立即到,两处都调整了
    await adjust('adjust-a-p-maker-b0-svc', 't24-b')
    release(outWith(OVER_CHECKER))       // 第一次的回包这时才到 —— 晚到,不落
    await flushPromises()
      expect(text('[data-testid="suite-unit-row-a-p-maker-b0-svc"]')).toContain('本次临时')
      expect(text('[data-testid="suite-unit-row-a-p-checker-b0-svc"]')).toContain('本次临时')
      expect(text('[data-testid="suite-unit-adjust-count"]')).toContain('临时调整 2 项')
    })

  it('单元键不认识(场景集在别处改了,422):清掉调整重校验一次,不绕圈', async () => {
    const w = await mountDlg()
    await fillChecker()
    const callsBefore = vi.mocked(suitesApi.validateSuite).mock.calls.length
    vi.mocked(suitesApi.validateSuite).mockImplementationOnce(async () => {
      throw new ApiError(422, 'participant_override_invalid', '有不属于本场景集的单元', { units: ['a'] })
    })
    await adjust('adjust-a-p-maker-b0-svc', 't24-b')
    // 带着调整的那一次 422,清掉后再校验一次:只多两次调用
    expect(vi.mocked(suitesApi.validateSuite).mock.calls.length).toBe(callsBefore + 2)
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, undefined, undefined, undefined)
    expect(has('[data-testid="suite-unit-adjust-count"]')).toBe(false)
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(true)
    expect(has('[data-testid="suite-preflight-failed"]')).toBe(false)
    w.unmount()
  })

  it('首次预检失败时按钮禁用且不得发起', async () => {
    vi.mocked(suitesApi.validateSuite).mockRejectedValue(new Error('down'))
    const w = await mountDlg()
    expect(has('[data-testid="suite-preflight-failed"]')).toBe(true)
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(false)
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    expect(w.emitted('run')).toBeUndefined()
    expect(q('[data-testid="suite-preflight-run"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('重新校验失败:不拿上一份结论顶替 —— 明细留着并标明是改动前的那一份,发起键不可点;再检查通过才恢复', async () => {
    const w = await mountDlg()
    await fillChecker()                        // 上一份结论 = 可运行,发起键能点
    const run = () => (q('[data-testid="suite-preflight-run"]').element as HTMLButtonElement).disabled
    expect(run()).toBe(false)
    vi.mocked(suitesApi.validateSuite).mockRejectedValueOnce(new Error('500'))
    await adjust('adjust-a-p-maker-b0-svc', 't24-b')      // 改了一格,这次检查没回来
    // 屏上不再把上一份当成当前结论:有横幅、发起键不可点;明细与调整都还在
    expect(has('[data-testid="suite-preflight-stale"]')).toBe(true)
    expect(text('[data-testid="suite-preflight-stale"]')).toContain('改动之前')
    expect(has('[data-testid="suite-preflight-failed"]')).toBe(false)
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(true)
    expect(has('[data-testid="suite-preflight-summary"]')).toBe(true)
    expect(run()).toBe(true)
    // 再改一格 → 按新的一份重新检查通过 → 横幅退、发起键恢复
    await adjust('adjust-a-p-maker-b0-svc', 't24-b')
    expect(has('[data-testid="suite-preflight-stale"]')).toBe(false)
    expect(run()).toBe(false)
    w.unmount()
  })

  it('重校验失败(评审的复现):屏上显示的是 t24-a、发起事件却带 t24-b —— 现在写明原因并给重试键,通过后才可发起,发起带的就是通过的那一份', async () => {
    const w = await mountDlg()
    await fillChecker()                                   // 上一份结论 = 可运行
    const run = () => (q('[data-testid="suite-preflight-run"]').element as HTMLButtonElement).disabled
    expect(run()).toBe(false)
    // 把制单人从 t24-a 改成 t24-b:这次校验的服务不可用
    vi.mocked(suitesApi.validateSuite).mockRejectedValueOnce(
      new ApiError(503, 'service_unavailable', '预检服务暂不可用'))
    await adjust('adjust-a-p-maker-b0-svc', 't24-b')
    expect(run()).toBe(true)                              // 不可点:不会带着没通过的那一份出发
    expect(text('[data-testid="suite-preflight-stale"]')).toContain('预检服务暂不可用')
    expect(has('[data-testid="suite-preflight-retry"]')).toBe(true)
    // 重试:按当前输入(两处调整)再查一次;通过 → 横幅退、发起键恢复
    await click('suite-preflight-retry')
    const both = { a: [...OVER_CHECKER.a, ...OVER_MAKER.a] }
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(7, undefined, both, undefined, undefined)
    expect(has('[data-testid="suite-preflight-stale"]')).toBe(false)
    expect(run()).toBe(false)
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', both, undefined, { inputCredential: 'launch-sig', suiteRev: 4 }])
    w.unmount()
  })

  it('首次 503 后重试在途和换场景集后的过期成功回包均不放行', async () => {
    vi.mocked(suitesApi.validateSuite).mockRejectedValueOnce(
      new ApiError(503, 'service_unavailable', '预检服务暂不可用'))
    const w = await mountDlg()
    expect(text('[data-testid="suite-preflight-failed"]')).toContain('预检服务暂不可用')
    const blocked = () => (q('[data-testid="suite-preflight-run"]').element as HTMLButtonElement).disabled
    expect(blocked()).toBe(true)
    let finish!: (out: ValidateOut) => void
    vi.mocked(suitesApi.validateSuite).mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
    await click('suite-preflight-retry')
    expect(blocked()).toBe(true)
    vi.mocked(suitesApi.validateSuite).mockRejectedValueOnce(new Error('场景集 8 校验失败'))
    await w.setProps({ suiteId: 8 })
    await flushPromises()
    finish(outWith(OVER_CHECKER))
    await flushPromises()
    expect(blocked()).toBe(true)
    expect(text('[data-testid="suite-preflight-failed"]')).toContain('场景集 8 校验失败')
    vi.mocked(suitesApi.validateSuite).mockResolvedValueOnce({ ...outWith(OVER_CHECKER), degraded: true })
    await click('suite-preflight-retry')
    expect(blocked()).toBe(true)
    vi.mocked(suitesApi.validateSuite).mockResolvedValueOnce(outWith(OVER_CHECKER))
    await click('suite-preflight-retry')
    expect(blocked()).toBe(false)
    await click('suite-preflight-run')
    expect(w.emitted('run')).toEqual([['personal', {}, undefined, { inputCredential: 'launch-sig', suiteRev: 4 }]])
    w.unmount()
  })

  it('聚合按成员显示配置来源和实际凭证池', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValueOnce({
      ...outWith(OVER_CHECKER), mode: 'aggregate', units: [],
      memberSources: [{
        scenarioId: 'sc-a', name: '下单', schemeId: 'default', credentialSource: 'personal',
        execConfigSource: 'scheme', execConfigId: 8, configError: false,
      }],
    })
    const w = await mountDlg({ projectId: 5 })
    expect(text('[data-testid="suite-member-sources"]')).toContain('下单 · 方案 default · 个人凭证 · 方案固定 · 审计视角')
    w.unmount()
  })

  it('重跑必须核实同一凭证池，临时调整仅供查看', async () => {
    const rerun = { inputCredential: 'proof', suiteRev: 0, executionId: 44, only: ['a'], originalCredentialSource: 'project' as const,
      currentCredentialSource: 'personal' as const }
    vi.mocked(suitesApi.validateSuite).mockResolvedValueOnce({ ...outWith(OVER_CHECKER), rerun })
    const w = await mountDlg({ scope: { rerunExecutionId: 44 }, projectId: 5 })
    expect(has('[data-testid="pf-cred-source"]')).toBe(false)
    expect(has('[data-testid="suite-unit-restore-all"]')).toBe(false)
    expect(q('[data-testid="suite-preflight-run"]').attributes('disabled')).toBeDefined()
    expect(text('[data-testid="suite-replay-pools"]')).toContain('原凭证池为项目凭证，本次凭证池为个人凭证')
    w.unmount()
  })

  it('换一个场景集再开(宿主复用同一个弹窗):不显示上一个场景集的结论;关掉时在途的回包也不落', async () => {
    const out8: ValidateOut = { ...outWith(), unitCount: 9 }
    const w = await mountDlg()                 // 场景集 7:结论已到
    expect(text('[data-testid="suite-preflight-summary"]')).toContain('3 个单元')
    await w.setProps({ open: false })
    await w.setProps({ suiteId: 8 })
    let release: (v: ValidateOut) => void = () => {}
    vi.mocked(suitesApi.validateSuite).mockImplementationOnce(
      () => new Promise((resolve) => { release = resolve }))
    await w.setProps({ open: true })
    await flushPromises()
    // 8 的结论还没回来:是「检查中…」,不是 7 的摘要与单元行(那些行还带可点的调整键)
    expect(has('[data-testid="suite-preflight-summary"]')).toBe(false)
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(false)
    expect(document.body.textContent).toContain('检查中…')
    release(out8)
    await flushPromises()
    expect(text('[data-testid="suite-preflight-summary"]')).toContain('9 个单元')

    // 8 的结论在途时关掉,回包此后才到(弹窗关着):换到 9 再开,不能显示 8 的
    await w.setProps({ open: false })
    vi.mocked(suitesApi.validateSuite).mockImplementationOnce(async () => {
      await new Promise((r) => setTimeout(r, 30))
      return out8
    })
    await w.setProps({ open: true })
    await w.setProps({ open: false })
    await new Promise((r) => setTimeout(r, 60))
    await flushPromises()
    await w.setProps({ suiteId: 9 })
    vi.mocked(suitesApi.validateSuite).mockImplementationOnce(
      () => new Promise(() => {}))             // 9 的结论悬着
    await w.setProps({ open: true })
    await flushPromises()
    expect(has('[data-testid="suite-preflight-summary"]')).toBe(false)
    expect(has('[data-testid="suite-unit-contexts"]')).toBe(false)
    expect(document.body.textContent).toContain('检查中…')
    w.unmount()
  })
})

describe('第六轮 P2-01 · 配置清单缓存标记与列表同生命周期', () => {
  /** A、B 两个项目各自的配置行(name 区分,便于断言下拉里是谁的行) */
  const rowsA = { personal: [], project: [{ id: 9, name: 'A的工作配置', isDefault: true, revision: 1, systems: [] as never, scope: 'project' as const }] }
  const rowsB = { personal: [], project: [{ id: 4, name: 'B的工作配置', isDefault: true, revision: 1, systems: [] as never, scope: 'project' as const }] }

  function projectRows(pid: number) {
    return pid === 5 ? rowsA.project : rowsB.project
  }

  beforeEach(() => {
    vi.mocked(listExecConfigs).mockReset().mockResolvedValue([])
    vi.mocked(listProjectExecConfigs).mockReset()
      .mockImplementation(async (pid: number) => projectRows(pid))
    vi.mocked(listEnvironments).mockReset().mockResolvedValue([])
  })

  /** 断言执行配置下拉的**项目行**选项(名字出现在 select 里 = 清单在;
   *  「跟随」的占位选项不属于任何项目,不计) */
  function projectOptions(): string[] {
    const sel = document.body.querySelector('[data-testid="pf-exec-config"]')
    if (!sel) return []
    return [...(sel as HTMLSelectElement).options]
      .map((o) => o.textContent?.trim() ?? '')
      .filter((txt) => !txt.startsWith('('))
  }

  it('A → B 失败 → A:回 A 时重新取数,清单不为空(修前命中失效缓存标记,永空)', async () => {
    const w = await mountDlg({ projectId: 5, execProjectId: 5 })
    await flushPromises()
    expect(projectOptions().join('|')).toContain('A的工作配置')
    // 去 B:项目行请求失败(loadNames 里两清单各自 catch,失败不置缓存)
    vi.mocked(listProjectExecConfigs).mockReset()
      .mockImplementation(async (pid: number) => {
        if (pid === 6) throw new Error('network down')
        return projectRows(pid)
      })
    await w.setProps({ projectId: 6, execProjectId: 6 })
    // 重新开窗触发 check → loadNames(宿主实际是关窗换套件再开;这里直接换 prop 同路径)
    await w.setProps({ open: false })
    await w.setProps({ open: true })
    await flushPromises()
    // 失败:清单空、缓存标记未置
    expect(projectOptions()).toEqual([])
    // 回 A:请求恢复 —— 修前 namesLoadedFor 仍指 A(换项目时没失效),
    // 命中缓存跳过重取,清单永远空;修后标记与清单一同失效,回 A 重取
    vi.mocked(listProjectExecConfigs).mockReset()
      .mockImplementation(async (pid: number) => projectRows(pid))
    await w.setProps({ open: false })
    await w.setProps({ projectId: 5, execProjectId: 5, open: true })
    await flushPromises()
    await flushPromises()
    expect(projectOptions().join('|')).toContain('A的工作配置')
    w.unmount()
  })

  it('A → B 在途 → A:A 的请求回来落地(标记随清单失效,不命中旧标记)', async () => {
    const w = await mountDlg({ projectId: 5, execProjectId: 5 })
    await flushPromises()
    expect(projectOptions().join('|')).toContain('A的工作配置')
    // B 的项目行请求挂起
    let releaseB!: (v: never[]) => void
    vi.mocked(listProjectExecConfigs).mockReset()
      .mockImplementation((pid: number) => pid === 6
        ? new Promise((r) => { releaseB = r as (v: never[]) => void })
        : Promise.resolve(projectRows(pid) as never[]))
    await w.setProps({ open: false })
    await w.setProps({ projectId: 6, execProjectId: 6, open: true })
    await flushPromises()
    // B 在途:清单清空(第五轮 P2-02 行为保持)
    expect(projectOptions()).toEqual([])
    // 回 A:A 的请求发出并落地
    await w.setProps({ open: false })
    await w.setProps({ projectId: 5, execProjectId: 5, open: true })
    await flushPromises()
    await flushPromises()
    expect(projectOptions().join('|')).toContain('A的工作配置')
    // B 的晚到回包落地:被序号守卫挡住,不盖掉 A 的清单
    releaseB(rowsB.project as never[])
    await flushPromises()
    expect(projectOptions().join('|')).toContain('A的工作配置')
    expect(projectOptions().join('|')).not.toContain('B的工作配置')
    w.unmount()
  })

  /** 第七轮 P2-01:预检**没有**成员明细(units/memberSources 皆空 →
   *  loadNames 不被调)时,B 的弹窗也不能挂 A 的配置行 —— 清理独立于
   *  预检明细:归属项目一变即清清单+失效缓存与在途。 */
  it('A → B 预检未返回成员明细:B 不显示 A 的配置(清理独立于明细,第七轮 P2-01)', async () => {
    // validateSuite 回包不带 units/memberSources → loadNames 不会被触发
    vi.spyOn(suitesApi, 'validateSuite').mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 1, estimatedRuns: 1, runCap: 100,
      gates: 0, degraded: false, items: [],
    } as never)
    const w = await mountDlg({ projectId: 5, execProjectId: 5 })
    await flushPromises()
    // A 的清单到位(有名字映射需求时 loadNames 正常取数;这里直接给 A 置上:
    // 用例聚焦「切到 B 时清理不依赖明细」,先经有明细的回包把 A 的清单带出来)
    vi.spyOn(suitesApi, 'validateSuite').mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 1, estimatedRuns: 1, runCap: 100,
      gates: 0, degraded: false, items: [],
      units: [{ ref: 'a', scenarioId: 'sc-a', envId: 3, pool: 'personal',
                participants: [], circled: [], gaps: [] } as never],
    } as never)
    await w.setProps({ open: false })
    await w.setProps({ open: true })
    await flushPromises()
    await flushPromises()
    expect(projectOptions().join('|')).toContain('A的工作配置')
    // 明细归零:此后预检回包不再触发 loadNames
    vi.spyOn(suitesApi, 'validateSuite').mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 1, estimatedRuns: 1, runCap: 100,
      gates: 0, degraded: false, items: [],
    } as never)
    await w.setProps({ open: false })
    await w.setProps({ projectId: 6, execProjectId: 6, open: true })
    await flushPromises()
    await flushPromises()
    // 修前:B 弹窗仍挂 A 的清单(loadNames 没被调、没人清它);
    // 修后:execCtxPid 一变清单即被清空,下拉没有 A 的行
    expect(projectOptions()).toEqual([])
    w.unmount()
  })
})
