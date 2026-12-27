/** RebindAccountDialog —— P02 批量换绑(v0.43 ①):默认不勾选、三类区分、
 *  二次确认、整批提交、409 漂移面带「刷新重试」。Sheet 走 teleport,
 *  DOM 断言一律查 document.body。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import RebindAccountDialog from '../RebindAccountDialog.vue'
import { rebindAliases } from '@/api/service-aliases'
import { ApiError } from '@/api/http'
import type { AuthReferences } from '@/api/auth_sessions'

// 上限常量照后端契约给实数(后端 AliasRebindIn.aliases max_length=100)
vi.mock('@/api/service-aliases', () => ({
  rebindAliases: vi.fn(), REBIND_MAX_ALIASES: 100,
}))
vi.mock('@/utils/toast', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn(), dismiss: vi.fn() } }))

const SOURCE = { id: 7, system: 'fin', envId: 1, username: 'u1', isDefault: true }
/** 所选账户所在的池(宿主给;提交时一并声明 —— 服务端按它重演逐条取用) */
const PERSONAL = { source: 'personal' } as const
const ACCOUNTS = [
  { id: 7, envId: 1, username: 'u1', isDefault: true },
  { id: 9, envId: 2, username: 'u2', isDefault: false },
]
const REFS: AuthReferences = {
  identityRefs: [
    { aliasName: 'qa-a', baseService: 'fin-svc', envId: 1, refMode: 'username', refUsername: 'u1',
      scenarioRefs: { visible: [{ scenarioId: 'sc-1', name: '场景一', kinds: ['template'], ownerId: 1 }], hidden_count: 2 } },
    { aliasName: 'qa-b', baseService: 'fin-svc', envId: 3, refMode: 'username', refUsername: 'u1',
      scenarioRefs: { visible: [], hidden_count: 0 } },
    { aliasName: 'qa-d', baseService: 'fin-svc', envId: 1, refMode: 'default', refUsername: null,
      scenarioRefs: { visible: [], hidden_count: 0 } },
  ],
  scenarioRefs: { visible: [], hidden_count: 0 },
}
const loadRefs = vi.fn(async () => REFS)

const q = (sel: string) => document.body.querySelector(sel) as HTMLElement
const text = (sel: string) => q(sel)?.textContent ?? ''

function mountDialog() {
  return mount(RebindAccountDialog, {
    props: { open: true, source: SOURCE, accounts: ACCOUNTS, loadRefs, pool: PERSONAL },
    attachTo: document.body,
  })
}

beforeEach(() => {
  document.body.innerHTML = ''
  vi.clearAllMocks()
  loadRefs.mockResolvedValue(REFS)
})

async function pickTargetAndCheck(targetVal: string, alias: string) {
  const sel = q('[data-testid="rebind-target"]') as unknown as HTMLSelectElement
  sel.value = targetVal
  sel.dispatchEvent(new Event('change'))
  await nextTick()
  q(`[data-testid="rebind-check-${alias}"]`).click()
  await nextTick()
}

describe('RebindAccountDialog — P02 批量换绑', () => {
  it('默认不勾选;跟随默认的条目不可勾并说明;跨环境条目单列', async () => {
    const w = mountDialog()
    await flushPromises()
    expect((q('[data-testid="rebind-check-qa-a"]') as HTMLInputElement).checked).toBe(false)
    expect((q('[data-testid="rebind-check-qa-b"]') as HTMLInputElement).checked).toBe(false)
    expect(q('[data-testid="rebind-check-qa-d"]').matches(':disabled')).toBe(true)
    expect(text('[data-testid="rebind-default-hint"]')).toContain('不参与换绑')
    expect(text('[data-testid="rebind-row-qa-b"]')).toContain('跨环境潜在引用')
    expect(q('[data-testid="rebind-confirm"]').hasAttribute('disabled')).toBe(true)
    w.unmount()
  })

  it('勾选后二次确认才提交;payload 带旧值做乐观锁;成功回执 rebound', async () => {
    vi.mocked(rebindAliases).mockResolvedValue([])
    const w = mountDialog()
    await flushPromises()
    await pickTargetAndCheck('9', 'qa-a')
    // 逐条旧→新 + 影响范围 + 不可见计数
    const diff = text('[data-testid="rebind-diff-qa-a"]')
    expect(diff).toContain('u1')
    expect(diff).toContain('u2')
    expect(text('[data-testid="rebind-row-qa-a"]')).toContain('场景一')
    expect(text('[data-testid="rebind-row-qa-a"]')).toContain('另有 2 个不可见引用')
    // 第一次点:只武装,不发请求
    q('[data-testid="rebind-confirm"]').click()
    await nextTick()
    expect(vi.mocked(rebindAliases)).not.toHaveBeenCalled()
    // 第二次点:提交整批
    q('[data-testid="rebind-confirm-armed"]').click()
    await flushPromises()
    expect(vi.mocked(rebindAliases).mock.calls[0][0]).toEqual({
      system: 'fin', fromUsername: 'u1', toUsername: 'u2',
      aliases: ['qa-a'],
      toAccountId: 9, toSource: 'personal', toProjectId: null,
    })
    expect(w.emitted('rebound')?.length).toBe(1)
    w.unmount()
  })

  it('409 漂移:整批被拒,点名条目与当前值,给「刷新重试」', async () => {
    vi.mocked(rebindAliases).mockRejectedValue(new ApiError(
      409, 'rebind_ref_changed', 'qa-a 的引用用户名已变化(现为 u9)',
      { code: 'rebind_ref_changed', message: 'qa-a 的引用用户名已变化(现为 u9)',
        aliasName: 'qa-a', refMode: 'username', refUsername: 'u9' }))
    const w = mountDialog()
    await flushPromises()
    await pickTargetAndCheck('9', 'qa-b')
    q('[data-testid="rebind-confirm"]').click()
    await nextTick()
    q('[data-testid="rebind-confirm-armed"]').click()
    await flushPromises()
    const errText = text('[data-testid="rebind-error"]')
    expect(errText).toContain('qa-a')
    expect(errText).toContain('u9')
    // 刷新重试:重取反查、清空勾选
    q('[data-testid="rebind-refresh"]').click()
    await flushPromises()
    expect(loadRefs.mock.calls.length).toBe(2)
    expect((q('[data-testid="rebind-check-qa-b"]') as HTMLInputElement).checked).toBe(false)
    w.unmount()
  })
})

describe('RebindAccountDialog — 自评审整改(台账 §3.169)', () => {
  it('说明写明身份条目是全局资源(换绑对所有项目与个人的执行生效)', async () => {
    const w = mountDialog()
    await flushPromises()
    expect(text('[data-testid="rebind-sheet"]')).toContain('全局资源')
    w.unmount()
  })

  it('按钮空态:没勾选时说「先勾选」;一条可换的都没有时直说', async () => {
    const w = mountDialog()
    await flushPromises()
    expect(text('[data-testid="rebind-confirm"]')).toBe('先选目标账户,再勾选条目')
    w.unmount()
    document.body.innerHTML = ''

    loadRefs.mockResolvedValue({
      ...REFS,
      identityRefs: REFS.identityRefs.filter(i => i.refMode !== 'username'),
    })
    const w2 = mountDialog()
    await flushPromises()
    expect(text('[data-testid="rebind-confirm"]')).toBe('没有可换绑的条目')
    w2.unmount()
  })
})

describe('RebindAccountDialog — 逐条预演取用结果 + 异步代次(评审整改 P2-02 / P2-07;台账 §3.172)', () => {
  /** 同系统跨环境同名:bob 在环境 2 与环境 3 各有一个账户 */
  const CROSS_ACCOUNTS = [
    SOURCE,
    { id: 9, envId: 2, username: 'bob', isDefault: false },
    { id: 12, envId: 3, username: 'bob', isDefault: false },
  ]
  const entry = (aliasName: string, envId: number) => ({
    aliasName, baseService: 'fin-svc', envId, refMode: 'username', refUsername: 'u1',
  })
  const CROSS_REFS: AuthReferences = {
    identityRefs: [entry('qa-a', 2), entry('qa-b', 3), entry('qa-c', 5)],
    scenarioRefs: { visible: [], hidden_count: 0 },
  }
  const check = (a: string) => q(`[data-testid="rebind-check-${a}"]`) as HTMLInputElement
  async function pick(v: string) {
    const sel = q('[data-testid="rebind-target"]') as unknown as HTMLSelectElement
    sel.value = v
    sel.dispatchEvent(new Event('change'))
    await nextTick()
  }
  function mountCross(accounts = CROSS_ACCOUNTS) {
    return mount(RebindAccountDialog, {
      props: { open: true, source: SOURCE, accounts, loadRefs, pool: PERSONAL },
      attachTo: document.body,
    })
  }

  it('没选目标账户前不能勾选(先预演再勾,不让人盲勾)', async () => {
    const w = mountDialog()
    await flushPromises()
    expect(check('qa-a').disabled).toBe(true)
    expect(text('[data-testid="rebind-confirm"]')).toBe('先选目标账户,再勾选条目')
    w.unmount()
  })

  it('选中环境 2 的 bob:环境 2 的条目取得到(可勾);环境 3 的条目会取到环境 3 的同名账户 —— 不可勾并说明;环境 5 的条目歧义', async () => {
    loadRefs.mockResolvedValue(CROSS_REFS)
    const w = mountCross()
    await flushPromises()
    await pick('9')
    expect(check('qa-a').disabled).toBe(false)
    expect(text('[data-testid="rebind-outcome-qa-a"]')).toContain('取到: bob(环境#2)')
    expect(check('qa-b').disabled).toBe(true)
    expect(text('[data-testid="rebind-outcome-qa-b"]')).toContain('环境#3 的同名账户')
    expect(text('[data-testid="rebind-outcome-qa-b"]')).toContain('不是你选的这个')
    expect(check('qa-c').disabled).toBe(true)
    expect(text('[data-testid="rebind-outcome-qa-c"]')).toContain('歧义')
    w.unmount()
  })

  it('换一个目标账户:可勾的换成另一条,已勾选的清空、武装解除', async () => {
    loadRefs.mockResolvedValue(CROSS_REFS)
    const w = mountCross()
    await flushPromises()
    await pick('9')
    check('qa-a').click()
    await nextTick()
    q('[data-testid="rebind-confirm"]').click()
    await nextTick()
    expect(q('[data-testid="rebind-confirm-armed"]')).not.toBeNull()
    await pick('12')
    expect(check('qa-a').disabled).toBe(true)
    expect(check('qa-a').checked).toBe(false)
    expect(check('qa-b').disabled).toBe(false)
    expect(q('[data-testid="rebind-confirm-armed"]')).toBeNull()
    expect(text('[data-testid="rebind-confirm"]')).toBe('先勾选要换绑的条目')
    w.unmount()
  })

  it('池里只有这一个同名账户:别的环境的条目跨标签也取得到,照常可勾', async () => {
    loadRefs.mockResolvedValue(CROSS_REFS)
    const w = mountCross([SOURCE, { id: 9, envId: 2, username: 'bob', isDefault: false }])
    await flushPromises()
    await pick('9')
    expect(check('qa-c').disabled).toBe(false)
    expect(text('[data-testid="rebind-outcome-qa-c"]')).toContain('只有它')
    w.unmount()
  })

  it('所选账户在这些条目上都取不到:按钮直说', async () => {
    loadRefs.mockResolvedValue({
      ...CROSS_REFS, identityRefs: [entry('qa-b', 3)],
    })
    const w = mountCross()
    await flushPromises()
    await pick('9')
    expect(text('[data-testid="rebind-confirm"]')).toBe('所选账户在这些条目上都取不到')
    w.unmount()
  })

  it('异步:关了 A 立刻开 B,A 晚到的反查不覆盖 B 的条目', async () => {
    let release: (r: AuthReferences) => void = () => {}
    const slow = new Promise<AuthReferences>((resolve) => { release = resolve })
    const refsB = vi.fn(async () => ({
      ...REFS, identityRefs: [{ ...REFS.identityRefs[0]!, aliasName: 'qa-from-b' }],
    }))
    const w = mount(RebindAccountDialog, {
      props: { open: true, source: SOURCE, accounts: ACCOUNTS, loadRefs: vi.fn(() => slow),
                pool: PERSONAL },
      attachTo: document.body,
    })
    await flushPromises()
    expect(text('[data-testid="rebind-sheet"]')).toContain('扫描引用中')
    // 宿主关了弹窗(数据置空),又对另一个账户打开
    await w.setProps({ open: false, source: null, loadRefs: null })
    await w.setProps({
      open: true, source: { ...SOURCE, id: 8, username: 'u9' }, loadRefs: refsB,
    })
    await flushPromises()
    expect(q('[data-testid="rebind-row-qa-from-b"]')).not.toBeNull()
    release(REFS)                    // A 的反查此刻才回来
    await flushPromises()
    expect(q('[data-testid="rebind-row-qa-from-b"]')).not.toBeNull()
    expect(q('[data-testid="rebind-row-qa-a"]')).toBeNull()
    w.unmount()
  })
})

describe('RebindAccountDialog — 反查代次与候选读取失败(评审整改 P2-06 / P2-05;台账 §3.173)', () => {
  const bodyText = (sel: string) =>
    Array.from(document.body.querySelectorAll(sel)).map((o) => o.textContent ?? '').join('|')

  it('同一次打开内:晚到的旧反查不覆盖新的反查', async () => {
    // A(7 / u1)换绑到 B(8 / u9)的请求在途时打开 B;B 的第一次反查很慢,
    // A 成功触发 B 的第二次反查 —— 第二次先回,第一次后回
    const B = { ...SOURCE, id: 8, username: 'u9', isDefault: false }
    const entry = (aliasName: string) => ({
      aliasName, baseService: 'fin-svc', envId: 1, refMode: 'username', refUsername: 'u1',
    })
    const refs = (names: string[]): AuthReferences => ({
      identityRefs: names.map(entry), scenarioRefs: { visible: [], hidden_count: 0 },
    })
    let releaseSubmit: (r: unknown[]) => void = () => {}
    vi.mocked(rebindAliases).mockReturnValue(new Promise((resolve) => {
      releaseSubmit = resolve
    }) as never)
    let releaseSlow: (r: AuthReferences) => void = () => {}
    const slow = new Promise<AuthReferences>((resolve) => { releaseSlow = resolve })
    const load = vi.fn()
      .mockResolvedValueOnce(refs(['qa-a']))    // A 的反查
      .mockReturnValueOnce(slow)                // B 的第一次反查(慢)
      .mockResolvedValueOnce(refs(['qa-a', 'qa-new']))   // 第二次(先回)
    const w = mount(RebindAccountDialog, {
      props: { open: true, source: SOURCE, accounts: [SOURCE, B], loadRefs: load,
                pool: PERSONAL },
      attachTo: document.body,
    })
    await flushPromises()
    await pickTargetAndCheck('8', 'qa-a')
    q('[data-testid="rebind-confirm"]').click()
    await nextTick()
    q('[data-testid="rebind-confirm-armed"]').click()
    await flushPromises()
    expect(rebindAliases).toHaveBeenCalledTimes(1)       // A 的提交在途
    // 宿主关掉弹窗,又对 B 打开
    await w.setProps({ open: false, source: null })
    await w.setProps({ open: true, source: B })
    await flushPromises()
    expect(load).toHaveBeenCalledTimes(2)
    expect(text('[data-testid="rebind-sheet"]')).toContain('扫描引用中')
    releaseSubmit([])                                  // A 成功 → 触发 B 的第二次反查
    await flushPromises()
    expect(load).toHaveBeenCalledTimes(3)
    expect(q('[data-testid="rebind-row-qa-new"]')).not.toBeNull()
    releaseSlow(refs(['qa-old']))                      // B 的第一次反查此刻才回来
    await flushPromises()
    expect(q('[data-testid="rebind-row-qa-new"]')).not.toBeNull(), '新反查的结果还在'
    expect(q('[data-testid="rebind-row-qa-old"]')).toBeNull(), '旧反查不得盖上来'
    w.unmount()
  })

  it('候选账户读取失败:说的是「读取失败」而不是「没有其他账户」,且不能提交', async () => {
    const w = mount(RebindAccountDialog, {
      props: { open: true, source: SOURCE, accounts: [], accountsFailed: true, loadRefs,
                pool: PERSONAL },
      attachTo: document.body,
    })
    await flushPromises()
    const options = bodyText('[data-testid="rebind-target"] option')
    expect(options).toContain('读取失败')
    expect(options).not.toContain('没有其他账户')
    expect((q('[data-testid="rebind-check-qa-a"]') as HTMLInputElement).disabled).toBe(true)
    expect(q('[data-testid="rebind-confirm"]').hasAttribute('disabled')).toBe(true)
    w.unmount()
  })
})

describe('RebindAccountDialog — 目标账户与池的声明、条数上限(2026-12-26 第三轮评审 P1-02 / P3-01;台账 §3.174)', () => {
  async function pick(v: string) {
    const sel = q('[data-testid="rebind-target"]') as unknown as HTMLSelectElement
    sel.value = v
    sel.dispatchEvent(new Event('change'))
    await nextTick()
  }
  async function confirm() {
    q('[data-testid="rebind-confirm"]').click()
    await nextTick()
    q('[data-testid="rebind-confirm-armed"]').click()
    await flushPromises()
  }

  it('提交时声明目标账户与所属池:个人池(不带项目)—— 逐条预演只是打开弹窗那一刻的,服务端按这份声明再验一遍', async () => {
    vi.mocked(rebindAliases).mockResolvedValue([])
    const w = mountDialog()
    await flushPromises()
    await pickTargetAndCheck('9', 'qa-a')
    await confirm()
    expect(vi.mocked(rebindAliases).mock.calls[0][0]).toEqual({
      system: 'fin', fromUsername: 'u1', toUsername: 'u2', aliases: ['qa-a'],
      toAccountId: 9, toSource: 'personal', toProjectId: null,
    })
    w.unmount()
  })

  it('项目池:toSource=project,带宿主给的项目 id', async () => {
    vi.mocked(rebindAliases).mockResolvedValue([])
    const w = mount(RebindAccountDialog, {
      props: { open: true, source: SOURCE, accounts: ACCOUNTS, loadRefs,
               pool: { source: 'project', projectId: 3 } },
      attachTo: document.body,
    })
    await flushPromises()
    await pickTargetAndCheck('9', 'qa-a')
    await confirm()
    expect(vi.mocked(rebindAliases).mock.calls[0][0]).toMatchObject({
      toAccountId: 9, toSource: 'project', toProjectId: 3,
    })
    w.unmount()
  })

  it('409 rebind_target_drift(打开弹窗之后账户池变了):点名说明、不写误导的「现为」;刷新重试连候选账户一起重取', async () => {
    const message = 'rebind_target_drift: qa-a 换绑后取到了同名的另一个账户,不是所选账户 —— 账户池变了,请刷新后重试'
    vi.mocked(rebindAliases).mockRejectedValue(new ApiError(
      409, 'rebind_target_drift', message,
      { code: 'rebind_target_drift', message, aliasName: 'qa-a',
        refMode: 'username', refUsername: 'u2' }))
    const reloadAccounts = vi.fn(async () => undefined)
    const w = mount(RebindAccountDialog, {
      props: { open: true, source: SOURCE, accounts: ACCOUNTS, loadRefs,
               pool: PERSONAL, reloadAccounts },
      attachTo: document.body,
    })
    await flushPromises()
    await pickTargetAndCheck('9', 'qa-a')
    await confirm()
    const errText = text('[data-testid="rebind-error"]')
    expect(errText).toContain('账户池变了')
    expect(errText).not.toContain('现为')      // 「现为 u2」是回滚前的事务内值,会误导
    expect(reloadAccounts).not.toHaveBeenCalled()
    q('[data-testid="rebind-refresh"]').click()
    await flushPromises()
    expect(loadRefs).toHaveBeenCalledTimes(2)
    expect(reloadAccounts).toHaveBeenCalledTimes(1)
    expect((q('[data-testid="rebind-check-qa-a"]') as HTMLInputElement).checked).toBe(false)
    w.unmount()
  })

  it('一次最多 100 条(与后端同一上限):勾满 100 之后其余不可勾,提交的清单不超', async () => {
    const many = Array.from({ length: 101 }, (_, i) => ({
      aliasName: `qa-${i}`, baseService: 'fin-svc', envId: 1,
      refMode: 'username', refUsername: 'u1',
    }))
    loadRefs.mockResolvedValue({
      identityRefs: many, scenarioRefs: { visible: [], hidden_count: 0 },
    })
    vi.mocked(rebindAliases).mockResolvedValue([])
    const w = mountDialog()
    await flushPromises()
    await pick('9')
    for (let i = 0; i < 101; i += 1) {
      q(`[data-testid="rebind-check-qa-${i}"]`).click()
      await nextTick()
    }
    const last = q('[data-testid="rebind-check-qa-100"]') as HTMLInputElement
    expect(last.disabled).toBe(true)
    expect(last.checked).toBe(false)
    expect(text('[data-testid="rebind-cap-hint"]')).toContain('100')
    await confirm()
    expect(vi.mocked(rebindAliases).mock.calls[0][0].aliases).toHaveLength(100)
    w.unmount()
  })
})
