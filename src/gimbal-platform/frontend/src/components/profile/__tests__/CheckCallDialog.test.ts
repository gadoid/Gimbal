/** CheckCallDialog —— 令牌「检查调用」共用件(第五步 5-2;页面稿 P13)。个人令牌
 *  与项目令牌同一个弹窗:按种类选场景 / 方案 / 执行配置,结论与示例取自后端。
 *  这里直接挂载的一组:三种类的请求形状、项目令牌未授予不出临时调用、深链预填
 *  只检查一次、结论区与序号守卫。宿主(TokensSection / ProjectTokensPanel)的
 *  用例把这个组件整个桩掉。 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, DOMWrapper, type VueWrapper } from '@vue/test-utils'
import CheckCallDialog from '@/components/profile/CheckCallDialog.vue'
import * as tokensApi from '@/api/access-tokens'
import type { CheckCallField, CheckCallOut } from '@/api/access-tokens'
import * as ptokApi from '@/api/project_tokens'
import * as scApi from '@/api/scenario-composer'
import * as cfgApi from '@/api/execConfigs'
import * as clipboard from '@/utils/clipboard'
import type { CheckCallTarget } from '@/utils/checkCall'
import { toast } from '@/utils/toast'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))

/** body 查询(弹窗经 ui/Dialog Portal 渲染进 body) */
function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}
/** 「不该出」的断言用这个(q 找不到会抛) */
function has(sel: string): boolean {
  return document.body.querySelector(sel) !== null
}
/** jsdom 的站点 = 当前 origin(curl 的主机按它补,与浏览器里同一条路) */
const ORIGIN = window.location.origin

const mounted: VueWrapper[] = []
afterEach(() => {
  // 用例中途断言失败也不把弹窗留给下一条(body 里残留的会被 q 先找到)
  mounted.forEach((w) => w.unmount())
  mounted.length = 0
  document.body.innerHTML = ''
})

const PERSONAL = { id: 5, name: 'nightly', kind: 'personal' as const }
const PROJECT = { id: 11, name: 'ci', kind: 'project' as const, projectId: 3 }

const STD_FIELDS: CheckCallField[] = [
  { name: 'scenarioId', type: 'string', required: true, description: '场景编号(sc-…)' },
  { name: 'schemeId', type: 'string', description: '方案编号;RAW 写 "raw"' },
  { name: 'participantOverrides', type: '[{key, service, identity}]', description: '请求级的临时调整' },
]

function out(partial: Partial<CheckCallOut> = {}): CheckCallOut {
  return {
    kind: 'standard', path: '/api/runs', tokenKind: 'personal', allowAdhoc: true,
    fields: STD_FIELDS, example: { scenarioId: 'sc-1', schemeId: 'rs-1' },
    notes: ['个人令牌用你的个人凭证池。'], precheck: null, runnable: null,
    blocking: [], scopeMissing: [], ...partial,
  }
}

async function mountDialog(
  token: CheckCallTarget,
  initial: Record<string, unknown> | null = null,
) {
  const w = mount(CheckCallDialog, {
    props: { open: true, token, initial: initial as never },
    attachTo: document.body,
  })
  mounted.push(w)
  await flushPromises()
  return w
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(tokensApi, 'getAccessToken').mockResolvedValue({ recentCalls: [] } as never)
  vi.spyOn(ptokApi, 'getProjectToken').mockResolvedValue({ recentCalls: [] } as never)
  vi.spyOn(scApi, 'listScenarioOptions')
    .mockResolvedValue({ items: [{ scenarioId: 'sc-1', name: '下单' }], total: 1 } as never)
  vi.spyOn(scApi, 'listProjectScenarios')
    .mockResolvedValue({ items: [{ meta: { scenarioId: 'sc-1', name: '下单' } }], total: 1 } as never)
  vi.spyOn(scApi, 'listRunSchemes').mockResolvedValue([
    { schemeId: 'rs-1', name: '甲', isDefault: true },
    { schemeId: 'rs-2', name: '乙', isDefault: false },
  ] as never)
  vi.spyOn(cfgApi, 'listExecConfigs')
    .mockResolvedValue([{ id: 8, name: 'big', isDefault: false, revision: 1 }] as never)
  vi.spyOn(cfgApi, 'listProjectExecConfigs')
    .mockResolvedValue([{ id: 9, name: 'proj', isDefault: true, revision: 1 }] as never)
  vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out())
  vi.spyOn(ptokApi, 'checkCallProjectToken')
    .mockResolvedValue(out({ tokenKind: 'project', allowAdhoc: false }))
})

describe('CheckCallDialog — 打开与候选', () => {
  it('个人令牌:候选走个人面(场景 options 全量 / 个人执行配置 / 详情取最近调用);没选场景不发检查', async () => {
    await mountDialog(PERSONAL)
    expect(tokensApi.checkCallToken).not.toHaveBeenCalled()
    expect(scApi.listScenarioOptions).toHaveBeenCalledWith({ scope: 'all', page: 1, page_size: 200 })
    expect(cfgApi.listExecConfigs).toHaveBeenCalledTimes(1)
    expect(tokensApi.getAccessToken).toHaveBeenCalledWith(5)
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('选一个场景后检查')
    expect(q('[data-testid="check-call-kinds"]').findAll('button').map((b) => b.text()))
      .toEqual(['标准调用', 'RAW', '临时调用'])
    expect(q('[data-testid="check-call-recent"]').text()).toContain('暂无调用')
  })

  it('项目令牌:候选全按所属项目取,检查与最近调用走项目面', async () => {
    await mountDialog({ ...PROJECT, allowAdhoc: true }, { scenarioId: 'sc-1' })
    expect(scApi.listProjectScenarios).toHaveBeenCalledWith(3, { page: 1, page_size: 200 })
    expect(cfgApi.listProjectExecConfigs).toHaveBeenCalledWith(3)
    expect(scApi.listScenarioOptions).not.toHaveBeenCalled()
    expect(ptokApi.getProjectToken).toHaveBeenCalledWith(3, 11)
    expect(ptokApi.checkCallProjectToken).toHaveBeenCalledWith(3, 11, { kind: 'standard', scenarioId: 'sc-1' })
    expect(tokensApi.checkCallToken).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('项目令牌只用所属项目的凭证池')
  })

  it('候选读不到不阻塞:深链带来的场景补进下拉照常可检', async () => {
    vi.spyOn(scApi, 'listScenarioOptions').mockRejectedValue(new Error('boom'))
    vi.spyOn(cfgApi, 'listExecConfigs').mockRejectedValue(new Error('boom'))
    await mountDialog(PERSONAL, { scenarioId: 'sc-deep' })
    expect(tokensApi.checkCallToken).toHaveBeenCalledWith(5, { kind: 'standard', scenarioId: 'sc-deep' })
    const opts = q('[data-testid="check-call-scenario"]').findAll('option').map((o) => o.attributes('value'))
    expect(opts).toContain('sc-deep')
  })
})

describe('CheckCallDialog — 三种调用', () => {
  it('标准调用:选场景 → 选方案 → 选执行配置,请求体与 POST /api/runs 同名;可跑结论 + 示例 + 字段清单', async () => {
    const run = vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out({
      runnable: true, example: { scenarioId: 'sc-1', schemeId: 'rs-2', execConfigId: 8 },
      precheck: { schemeValid: true },
    }))
    await mountDialog(PERSONAL)
    await q('[data-testid="check-call-scenario"]').setValue('sc-1')
    await flushPromises()
    expect(run).toHaveBeenLastCalledWith(5, { kind: 'standard', scenarioId: 'sc-1' })
    await q('[data-testid="check-call-scheme"]').setValue('rs-2')
    await flushPromises()
    await q('[data-testid="check-call-config"]').setValue('8')
    await flushPromises()
    expect(run).toHaveBeenLastCalledWith(5, {
      kind: 'standard', scenarioId: 'sc-1', schemeId: 'rs-2', execConfigId: 8,
    })
    const verdict = q('[data-testid="check-call-verdict"]')
    expect(verdict.text()).toContain('可跑')
    expect(verdict.text()).toContain('这枚令牌发起会通过预检硬门')
    // 示例是后端给的脱敏请求体;curl 在端上补主机与令牌占位符(明文不在手上)
    expect(q('[data-testid="check-call-body"]').text()).toBe(
      JSON.stringify({ scenarioId: 'sc-1', schemeId: 'rs-2', execConfigId: 8 }, null, 2))
    const curl = q('[data-testid="check-call-curl"]').text()
    expect(curl).toContain(`curl -X POST ${ORIGIN}/api/runs`)
    expect(curl).toContain('Authorization: Bearer gtk_••••••••')
    expect(curl).toContain('"schemeId":"rs-2"')
    const fields = q('[data-testid="check-call-fields"]').text()
    expect(fields).toContain('scenarioId*')            // 必带用 * 标
    expect(fields).toContain('participantOverrides')
    expect(fields).toContain('[{key, service, identity}]')
    expect(fields).toContain('当前受支持的请求字段(3)')
    expect(q('[data-testid="check-call-notes"]').text()).toContain('个人令牌用你的个人凭证池')
    expect(has('[data-testid="check-call-blocking"]')).toBe(false)
  })

  it('RAW:方案下拉锁住,请求带 schemeId="raw";不可跑时列原因与范围缺项', async () => {
    const run = vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out({
      kind: 'raw', runnable: false,
      example: { scenarioId: 'sc-1', schemeId: 'raw' },
      blocking: [{ code: 'project_auth_not_in_pool', message: '项目凭证 qa1 不在令牌范围内' }],
      scopeMissing: [{ kind: 'auth', name: 'qa1', deleted: false }, { kind: 'alias', name: 'old', deleted: true }],
      notes: ['schemeId="raw" 是零方案的裸配方'],
    }))
    await mountDialog(PERSONAL, { scenarioId: 'sc-1', schemeId: 'rs-2' })
    await q('[data-testid="check-call-kind-raw"]').trigger('click')
    await flushPromises()
    expect(run).toHaveBeenLastCalledWith(5, { kind: 'raw', scenarioId: 'sc-1', schemeId: 'raw' })
    expect(q('[data-testid="check-call-scheme"]').attributes('disabled')).toBeDefined()
    const verdict = q('[data-testid="check-call-verdict"]')
    expect(verdict.text()).toContain('不可跑')
    expect(verdict.text()).toContain('这枚令牌发起会被拒')
    const blocking = q('[data-testid="check-call-blocking"]')
    expect(blocking.text()).toContain('project_auth_not_in_pool')
    expect(blocking.text()).toContain('项目凭证 qa1 不在令牌范围内')
    const missing = q('[data-testid="check-call-scope-missing"]')
    expect(missing.text()).toContain('令牌范围缺项:')
    expect(missing.text()).toContain('qa1')
    expect(missing.text()).toContain('old(已删)')
    expect(q('[data-testid="check-call-notes"]').text()).toContain('裸配方')
  })

  it('临时调用:不需要场景(场景区收起),请求只带种类;结论「不预检」;示例是步骤模板', async () => {
    const run = vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out({
      kind: 'adhoc', runnable: null,
      fields: [{ name: 'steps', type: '[{endpoint, service, body?}]', required: true, description: '1～10 步' }],
      example: { steps: [{ endpoint: 'fin.order.create', service: 'merchant-b', body: {} }] },
      notes: ['method / path / headers / 地址 / 凭证 / 版本全部由平台补'],
    }))
    await mountDialog(PERSONAL)
    await q('[data-testid="check-call-kind-adhoc"]').trigger('click')
    await flushPromises()
    expect(run).toHaveBeenLastCalledWith(5, { kind: 'adhoc' })
    expect(has('[data-testid="check-call-scenario"]')).toBe(false)
    // 临时调用没有场景与方案,执行配置仍可选(个人令牌只认本人个人行)
    await q('[data-testid="check-call-config"]').setValue('8')
    await flushPromises()
    expect(run).toHaveBeenLastCalledWith(5, { kind: 'adhoc', execConfigId: 8 })
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('临时调用不预检')
    expect(q('[data-testid="check-call-fields"]').text()).toContain('steps*')
    expect(q('[data-testid="check-call-body"]').text()).toContain('fin.order.create')
    // 明文令牌、凭证都不在示例里
    expect(document.body.textContent).not.toMatch(/gtk_[A-Za-z0-9]{8,}/)
  })

  it('复制:curl 与请求体各复制各的;剪贴板不可用时提示手动选择', async () => {
    const copy = vi.spyOn(clipboard, 'copyText').mockResolvedValue(true)
    await mountDialog(PERSONAL, { scenarioId: 'sc-1' })
    await q('[data-testid="check-call-copy-curl"]').trigger('click')
    await q('[data-testid="check-call-copy-body"]').trigger('click')
    await flushPromises()
    expect(copy).toHaveBeenNthCalledWith(1, expect.stringContaining(`curl -X POST ${ORIGIN}/api/runs`))
    expect(copy).toHaveBeenNthCalledWith(2, expect.stringContaining('"scenarioId": "sc-1"'))
    copy.mockResolvedValue(false)
    await q('[data-testid="check-call-copy-curl"]').trigger('click')
    await flushPromises()
    expect(vi.mocked(toast.error)).toHaveBeenCalledWith('复制失败,请手动选择文本')
  })
})

describe('CheckCallDialog — 项目令牌未授予临时调用', () => {
  it('不出「临时调用」那一格,写明未授予;深链带 kind=adhoc 退回标准调用', async () => {
    const run = vi.spyOn(ptokApi, 'checkCallProjectToken')
    await mountDialog(PROJECT, { scenarioId: 'sc-1', kind: 'adhoc' })
    expect(q('[data-testid="check-call-kinds"]').findAll('button').map((b) => b.text()))
      .toEqual(['标准调用', 'RAW'])
    expect(q('[data-testid="check-call-adhoc-locked"]').text()).toContain('临时调用未授予')
    expect(has('[data-testid="check-call-kind-adhoc"]')).toBe(false)
    expect(run).toHaveBeenCalledTimes(1)
    expect(run).toHaveBeenCalledWith(3, 11, { kind: 'standard', scenarioId: 'sc-1' })
  })

  it('已授予:三格都在,临时调用照常检查', async () => {
    const run = vi.spyOn(ptokApi, 'checkCallProjectToken')
    await mountDialog({ ...PROJECT, allowAdhoc: true })
    await q('[data-testid="check-call-kind-adhoc"]').trigger('click')
    await flushPromises()
    expect(has('[data-testid="check-call-adhoc-locked"]')).toBe(false)
    expect(run).toHaveBeenLastCalledWith(3, 11, { kind: 'adhoc' })
  })
})

describe('CheckCallDialog — 深链预填与回包次序', () => {
  it('带场景与方案进入:只检查一次,请求里就是带来的那一对', async () => {
    const run = vi.spyOn(tokensApi, 'checkCallToken')
    await mountDialog(PERSONAL, { scenarioId: 'sc-1', schemeId: 'rs-2', kind: 'standard' })
    expect(run).toHaveBeenCalledTimes(1)
    expect(run).toHaveBeenCalledWith(5, { kind: 'standard', scenarioId: 'sc-1', schemeId: 'rs-2' })
    expect((q('[data-testid="check-call-scenario"]').element as HTMLSelectElement).value).toBe('sc-1')
    expect((q('[data-testid="check-call-scheme"]').element as HTMLSelectElement).value).toBe('rs-2')
  })

  it('带来的方案已不在该场景的方案表里:不硬塞,按默认方案检查(仍只一次)', async () => {
    const run = vi.spyOn(tokensApi, 'checkCallToken')
    await mountDialog(PERSONAL, { scenarioId: 'sc-1', schemeId: 'rs-gone' })
    expect(run).toHaveBeenCalledTimes(1)
    expect(run).toHaveBeenCalledWith(5, { kind: 'standard', scenarioId: 'sc-1' })
    expect((q('[data-testid="check-call-scheme"]').element as HTMLSelectElement).value).toBe('')
  })

  it('晚到的旧回包不落:先查 sc-1(慢)再切 sc-2(快),结论停在 sc-2', async () => {
    let releaseOld: (v: CheckCallOut) => void = () => {}
    vi.spyOn(scApi, 'listScenarioOptions')
      .mockResolvedValue({ items: [{ scenarioId: 'sc-1', name: '' }, { scenarioId: 'sc-2', name: '' }], total: 2 } as never)
    vi.spyOn(tokensApi, 'checkCallToken').mockImplementation((_id, body) => (
      body.scenarioId === 'sc-1'
        ? new Promise<CheckCallOut>((resolve) => { releaseOld = resolve })
        : Promise.resolve(out({ runnable: false, example: { scenarioId: 'sc-2' }, blocking: [{ code: 'x', message: 'sc-2 的原因' }] }))
    ))
    await mountDialog(PERSONAL, { scenarioId: 'sc-1' })
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('检查中…')
    await q('[data-testid="check-call-scenario"]').setValue('sc-2')
    await flushPromises()
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('不可跑')
    releaseOld(out({ runnable: true, example: { scenarioId: 'sc-1' } }))
    await flushPromises()
    // 旧回包(可跑)到了也不顶掉:结论仍是 sc-2 的
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('不可跑')
    expect(q('[data-testid="check-call-verdict"]').text()).not.toContain('会通过预检硬门')
    expect(q('[data-testid="check-call-blocking"]').text()).toContain('sc-2 的原因')
    expect(q('[data-testid="check-call-body"]').text()).toContain('"scenarioId": "sc-2"')
  })

  it('检查失败:结论区写原因,不出示例与复制;清掉场景回到「选一个场景后检查」', async () => {
    vi.spyOn(tokensApi, 'checkCallToken')
      .mockRejectedValueOnce(new Error('403 resource_not_allowed'))
      .mockResolvedValue(out({}))
    await mountDialog(PERSONAL, { scenarioId: 'sc-1' })
    const verdict = q('[data-testid="check-call-verdict"]')
    expect(verdict.text()).toContain('检查没有完成')
    expect(verdict.text()).toContain('403 resource_not_allowed')
    expect(has('[data-testid="check-call-copy-curl"]')).toBe(false)
    expect(q('[data-testid="check-call-curl"]').text()).not.toContain('scenarioId')
    await q('[data-testid="check-call-scenario"]').setValue('')
    await flushPromises()
    expect(q('[data-testid="check-call-verdict"]').text()).toBe('选一个场景后检查')
  })

  it('关掉再开(换一枚令牌 = 宿主的用法):上一次的结论与最近调用不残留', async () => {
    vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out({ runnable: true }))
    const w = await mountDialog(PERSONAL, { scenarioId: 'sc-1' })
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('可跑')
    await q('[data-testid="check-call-close"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(1)
    await w.setProps({ open: false, token: null, initial: null })
    await flushPromises()
    expect(has('[data-testid="check-call-verdict"]')).toBe(false)   // 关着 = 内容卸载
    await w.setProps({
      open: true, token: { ...PROJECT, allowAdhoc: true }, initial: { scenarioId: 'sc-1', kind: 'adhoc' },
    })
    await flushPromises()
    expect(document.body.textContent).toContain('检查调用 · ci')
    // 结论是这枚令牌的:临时调用不预检,上一次的「可跑」不在
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('临时调用不预检')
    expect(ptokApi.checkCallProjectToken).toHaveBeenCalledWith(3, 11, { kind: 'adhoc' })
  })

  it('最近调用:取详情的前 5 条(被拒 / 通过各标各的)', async () => {
    vi.spyOn(tokensApi, 'getAccessToken').mockResolvedValue({
      recentCalls: Array.from({ length: 7 }, (_, i) => ({
        id: 100 - i, action: 'run', at: '2026-12-28T00:00:00Z', denied: i % 2 === 1,
        scenarioName: `场景${i}`, executionId: 900 - i,
      })),
    } as never)
    await mountDialog(PERSONAL)
    const recent = q('[data-testid="check-call-recent"]')
    const rows = recent.element.querySelectorAll('.status-pill')
    expect(rows).toHaveLength(5)
    expect(recent.text()).toContain('#900')
    expect(recent.text()).not.toContain('#894')
    expect(Array.from(rows).map((r) => r.textContent?.trim())).toEqual(['通过', '被拒', '通过', '被拒', '通过'])
  })

  it('详情读失败:只在调用记录处说一声,不影响上面的结论', async () => {
    vi.spyOn(tokensApi, 'getAccessToken').mockRejectedValue(new Error('boom'))
    vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out({ runnable: true }))
    await mountDialog(PERSONAL, { scenarioId: 'sc-1' })
    expect(q('[data-testid="check-call-recent"]').text()).toContain('调用记录读取失败(不影响上面的结论)')
    expect(q('[data-testid="check-call-verdict"]').text()).toContain('可跑')
  })
})

/** 动线评审高#1(2026-12-31):检查调用消费回包里的 precheck 生效条件 ——
 *  环境与执行配置来源在结论区上屏(修前 result.precheck 整份 dict 零消费,
 *  「这次按谁执行」在令牌面完全不可见)。 */
describe('CheckCallDialog — 生效条件摘要(动线评审高#1)', () => {
  it('选了场景:结论区显示实际环境与执行配置来源(precheck.envContext/execConfigSource)', async () => {
    vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out({
      precheck: {
        envContext: { environmentId: 3, environmentSource: 'project' },
        execConfigId: 9, execConfigSource: 'project_default',
      } as never,
      runnable: true,
    }))
    const w = await mountDialog(PERSONAL, {
      kind: 'standard', scenarioId: 'sc-1', schemeId: 'rs-1',
    })
    const summary = q('[data-testid="check-call-effective"]')  // Dialog 走 Portal → body
    expect(summary.text()).toContain('环境 #3')
    expect(summary.text()).toContain('跟随项目默认')
    w.unmount()
  })

  it('回包没有 precheck 或 envContext 为空:不出摘要行(不猜)', async () => {
    vi.spyOn(tokensApi, 'checkCallToken').mockResolvedValue(out({
      precheck: null, runnable: null,
    }))
    const w = await mountDialog(PERSONAL, {
      kind: 'standard', scenarioId: 'sc-1', schemeId: 'rs-1',
    })
    expect(document.body.querySelector('[data-testid="check-call-effective"]')).toBeNull()
    w.unmount()
  })
})

/** 动线评审中#6(2026-12-31):最近调用的回执入口 —— 有执行号直链详情;
 *  临时调用(执行归负责人、不归属项目)按 clientRef 深链执行列表。 */
describe('CheckCallDialog — 最近调用的回执入口(动线评审中#6)', () => {
  it('有 executionId → 执行详情直链;只有 clientRef → ?client_ref= 深链;都没有 → 占位', async () => {
    vi.spyOn(tokensApi, 'getAccessToken').mockResolvedValue({
      recentCalls: [
        { id: 1, action: 'inbound.run', at: null, denied: false, executionId: 12, clientRef: 'cr-1' },
        { id: 2, action: 'inbound.run', at: null, denied: false, executionId: null, clientRef: 'adhoc-77' },
        { id: 3, action: 'inbound.denied', at: null, denied: true, executionId: null, clientRef: null, reason: 'x' },
      ],
    } as never)
    const w = await mountDialog(PERSONAL)
    const exec = q('[data-testid="check-call-recent-exec"]')   // Portal → body
    expect(exec.attributes('href')).toBe('/executions/12')
    const ref = q('[data-testid="check-call-recent-clientref"]')
    expect(ref.attributes('href')).toBe('/executions?client_ref=adhoc-77')
    expect(ref.text()).toContain('adhoc-77')
    const rows = document.body.querySelectorAll('[data-testid="check-call-recent"] > div')
    expect(rows.length).toBe(3)
    expect(rows[2]!.querySelector('a')).toBeNull()   // 第三行无回执可链
    w.unmount()
  })
})
