/**
 * CaseComposerConfig.vue — ③ 配置步 regression (#3 后发现)。
 *
 * 症状:父级 v-model="definition.config" 时,点 "+ 添加变量"/"+ 添加服务"
 * 行不出现(添加服务/前置/后置同理)。
 *
 * 根因是 props 回灌 watch 无条件重建 rows:addVar() push 空 row →
 * emit watch 折叠出 vars 不含空 key 的 dict → 父 v-model 回写 →
 * props watch 深比较不等(多了一个空 key row)→ varsRows/serviceRows
 * 被重建为新数组,用户刚 push 的 row 引用丢失 → 视觉上"没加上"。
 *
 * 这组用例把组件挂成生产用法(父持 config,v-model 双向),
 * 复现并锁死该行为。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { mount, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CaseComposerConfig from '@/components/composer/CaseComposerConfig.vue'
import { getServiceResolution } from '@/api/scenario-composer'
import {
  listServiceInstanceOverview, putServiceInstance,
} from '@/api/services'
import { listEnvironments } from '@/api/environments'
import { list as listAuths } from '@/api/auth_sessions'
import { useAuthStore } from '@/stores/auth'
import { confirmAction } from '@/utils/confirmAction'
import UsersCard from '@/components/composer/UsersCard.vue'
import type { ConfigView } from '@/types/plate'

// 服务引用解析端点 mock(执行环境横幅)
vi.mock('@/api/scenario-composer', () => ({
  getServiceResolution: vi.fn(),
}))
// 实例组合读模型 + 创建用例
vi.mock('@/api/services', () => ({
  listServiceInstanceOverview: vi.fn(),
  putServiceInstance: vi.fn(),
}))
vi.mock('@/api/environments', () => ({ listEnvironments: vi.fn() }))
// UsersCard 挂载即拉凭证池(空池即可)
vi.mock('@/api/auth_sessions', () => ({
  list: vi.fn(),
  create: vi.fn(),
}))
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))
vi.mock('@/api/service-aliases', () => ({
  createAlias: vi.fn(),
  patchAlias: vi.fn(),
}))
// 「去服务注册」深链:router/toast 模块规范 mock
const routerMocks = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>()
  return { ...actual, useRouter: () => ({ push: routerMocks.push }) }
})
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

function makeConfig(): ConfigView {
  return {
    setup: [],
    teardown: [],
    services: {},
    users: {},
    timePolicy: { kind: 'record' },
    retry: null,
    vars: {},
  } as ConfigView
}

/** 生产用法镜像:父持 config ref,子 v-model 双向绑定 */
function mountWithParent(initial: ConfigView) {
  const config = ref<ConfigView>(initial)
  const Parent = defineComponent({
    setup() {
      return () => h(CaseComposerConfig, {
        modelValue: config.value,
        scenarioId: 'sc-cfg-test',
        'onUpdate:modelValue': (v: ConfigView) => { config.value = v },
      })
    },
  })
  const w = mount(Parent, { global: { plugins: [activePinia] } })
  return { w, config }
}

const flush = () => new Promise((r) => setTimeout(r, 0))

let activePinia: ReturnType<typeof createPinia>

function overviewFixture() {
  return {
    services: [
      {
        name: 'fin-service', system: 'fin', kind: 'plate',
        instances: [{
          envId: 1, envName: '测试', groupId: 'g-fin', tags: ['测试'],
          baseUrl: 'https://dep', loginUrl: 'https://login',
          line: '1.0#1', note: '',
          identities: [{
            aliasName: 'fin-service-uat', refMode: 'default',
            refUsername: '', display: '',
          }],
        }],
      },
      { name: 'extra-svc', system: 'extra', kind: 'plate', instances: [] },
    ],
  } as any
}

beforeEach(() => {
  vi.clearAllMocks()
  activePinia = createPinia()
  setActivePinia(activePinia)
  vi.mocked(getServiceResolution).mockResolvedValue({
    environment: { envId: 1, source: 'identity', envName: '测试' },
    envMixed: null,
    services: [],
  })
  vi.mocked(listServiceInstanceOverview).mockResolvedValue(overviewFixture())
  vi.mocked(listEnvironments).mockResolvedValue([
    { id: 1, name: '测试', description: '', lines: {},
      owner_id: null, is_default: true },
  ] as any)
  vi.mocked(listAuths).mockResolvedValue({
    items: [], total: 0, page: 1, pageSize: 200, tokenTypeCounts: {},
  } as any)
  vi.mocked(putServiceInstance).mockResolvedValue({
    envId: 2, envName: 'qa', groupId: 'g-qa', tags: ['qa'],
    baseUrl: 'https://qa', loginUrl: '', line: '', note: '',
    identities: [],
  } as any)
})

function setCapabilities(caps: string[]) {
  useAuthStore().capabilities = caps
}

describe('CaseComposerConfig — 添加行与父级 v-model 共存', () => {
  it('点 + 添加变量后空行出现并保留', async () => {
    const { w } = mountWithParent(makeConfig())
    await w.findAll('button.c-add').filter((b) => b.text().includes('添加变量'))[0].trigger('click')
    await flush()
    // 空行仍在渲染(varsBySystem 空 key 落 common 组)
    const inputs = w.findAll('.c-kv-row input')
    expect(inputs.length).toBeGreaterThanOrEqual(2) // key + value 两个输入框
  })

  it.skip('点 + 添加服务后空行出现并保留(自由编辑已随架构终态退役)', async () => {
    const { w } = mountWithParent(makeConfig())
    await w.findAll('button.c-add').filter((b) => b.text().includes('添加服务'))[0].trigger('click')
    await flush()
    const inputs = w.findAll('.c-kv-row input')
    expect(inputs.length).toBeGreaterThanOrEqual(2)
  })

  it('+ 添加前置/后置同样不被回灌吞掉', async () => {
    const { w } = mountWithParent(makeConfig())
    await w.findAll('button.c-add').filter((b) => b.text().includes('添加前置'))[0].trigger('click')
    await flush()
    expect(w.findAll('.action-row').length).toBe(1)
  })

  it('编辑已有变量值能写回父 config(回灌修复不能砍掉正常同步)', async () => {
    const initial = makeConfig()
    initial.vars = { 'fin.call': 'old' }
    const { w, config } = mountWithParent(initial)
    const val = w.findAll('.c-kv-row input')[1] // 第 1 行 value
    await val.setValue('new')
    await flush()
    expect(config.value.vars['fin.call']).toBe('new')
  })
})

describe('CaseComposerConfig — 变量注册表已迁 Canvas(#11 摘除)', () => {
  it('渲染文本不再含"变量注册表"(配置步只管编辑,总览在步骤编辑页)', () => {
    const { w } = mountWithParent(makeConfig())
    expect(w.text()).not.toContain('变量注册表')
  })
})

describe('CaseComposerConfig — 凭证与调用身份卡(2c 双入口)', () => {
  it('UsersCard 挂载(新口径);存量 users 清空经 v-model 上抛父 config', async () => {
    const initial = makeConfig()
    initial.users = {
      qa1: { url: 'https://x', username: 'u', password: 'p', token_type: 'Bearer', expires_in: 3600 },
    }
    const { w, config } = mountWithParent(initial)
    // 2c:卡片改称「凭证与调用身份」(场景只存引用,users 不再是写面)
    expect(w.text()).toContain('凭证与调用身份')
    const card = w.findComponent(UsersCard)
    expect(card.exists()).toBe(true)
    // 显式清空存量明文 → 父 config.users = {}(旧场景 PUT 放行)
    card.vm.$emit('update:modelValue', {})
    await flush()
    expect(config.value.users).toEqual({})
  })
})

describe('断言管理纯展示列表(spec v3 §5)', () => {
  const ENTRIES = [
    { id: 'inj-1', name: '金额为负',
      path: { stepIndex: 0, source: 'body', jsonpath: '$.amount' }, value: -1, asserts: [] },
    { id: 'inj-old', name: '旧版条目',
      anchor: { stepIndex: 0, source: 'body', jsonpath: '$.amount' }, injection: [], asserts: [] },
    // v3 形状但悬空:仅经 deadEntryIds 判死(isLegacyEntry 不覆盖此路径)
    { id: 'inj-dangling', name: '悬空 v3 条目',
      path: { stepIndex: 9, source: 'body', jsonpath: '$.x' }, value: 1, asserts: [] },
  ] as any[]

  /** 生产用法镜像(同 mountWithParent)+ 展示列表 props + runEntry 监听 */
  function mountAreList(props: Record<string, unknown> = {}) {
    const config = ref<ConfigView>(makeConfig())
    const runEntry = vi.fn()
    const Parent = defineComponent({
      setup() {
        return () => h(CaseComposerConfig, {
          modelValue: config.value,
          'onUpdate:modelValue': (v: ConfigView) => { config.value = v },
          assertionEntries: ENTRIES,
          ...props,
          onRunEntry: runEntry,
        })
      },
    })
    return { w: mount(Parent, { global: { plugins: [] } }), runEntry }
  }

  it('CFG-ARE-1: 列表渲染(path 徽标/期望数)+ 旧版条目灰显不可执行', async () => {
    const { w } = mountAreList({ deadEntryIds: ['inj-old', 'inj-dangling'] })
    const rows = w.findAll('.are-row')
    expect(rows).toHaveLength(3)
    expect(rows[0].text()).toContain('步骤1 · $.amount')
    expect(rows[1].classes()).toContain('is-dead')
    expect(rows[1].text()).toContain('旧版条目,请重建')
    expect(rows[1].find('.are-run').exists()).toBe(false)   // 旧版无「加入本次执行」
    // v3 形状但悬空(deadEntryIds 判死 — legacy 分支不覆盖):同样无「加入本次执行」
    expect(rows[2].classes()).toContain('is-dead')
    expect(rows[2].find('.are-run').exists()).toBe(false)
  })

  it('CFG-ARE-2: 活条目「加入本次执行」→ emit runEntry(id)', async () => {
    const { w, runEntry } = mountAreList({ deadEntryIds: [] })
    await w.find('.are-run').trigger('click')
    expect(runEntry).toHaveBeenCalledWith('inj-1')
  })
})

describe('CaseComposerConfig — 变量锁(var-lock spec §2)', () => {
  const LOCKED_CFG = () => ({
    ...makeConfig(),
    vars: { 'fin.env': 'qa', 'fin.amount': 100 },
    var_locks: ['fin.env'],
  }) as ConfigView

  /** 行级锁按钮(c-kv-row 内;键输入框之前定位不可靠,按 class 找) */
  const lockBtns = (w: ReturnType<typeof mountWithParent>['w']) =>
    w.findAll('button.c-kv-lock')

  it('CFG-LOCK-1: 外部 config 带 var_locks → 对应行锁钮呈开态', async () => {
    const { w } = mountWithParent(LOCKED_CFG())
    await flush()
    const btns = lockBtns(w)
    expect(btns.length).toBe(2)                       // 一变量一钮
    expect(btns[0].classes()).toContain('is-on')      // fin.env(首行)
    expect(btns[1].classes()).not.toContain('is-on')  // fin.amount
  })

  it('CFG-LOCK-2: 点锁钮 → 父 config.var_locks 增/删该键', async () => {
    const initial = LOCKED_CFG()
    const { w, config } = mountWithParent(initial)
    await flush()
    // 锁上 fin.amount(第 2 行)
    await lockBtns(w)[1].trigger('click')
    await flush()
    expect(config.value.var_locks).toEqual(['fin.env', 'fin.amount'])
    // 再解锁 fin.env(第 1 行)
    await lockBtns(w)[0].trigger('click')
    await flush()
    expect(config.value.var_locks).toEqual(['fin.amount'])
  })

  it('CFG-LOCK-3: 全部解锁 → var_locks 键省略(非空数组),不残留空清单', async () => {
    const { w, config } = mountWithParent(LOCKED_CFG())
    await flush()
    await lockBtns(w)[0].trigger('click')
    await flush()
    expect(config.value.var_locks).toBeUndefined()
    expect('var_locks' in config.value).toBe(false)
  })

  it('CFG-LOCK-4: 锁状态不参与 vars 值折叠(锁不是值形状变化)', async () => {
    const { config } = mountWithParent(LOCKED_CFG())
    await flush()
    expect(config.value.vars).toEqual({ 'fin.env': 'qa', 'fin.amount': 100 })
  })
})

describe('CaseComposerConfig — 服务范围(实例层)', () => {
  /** 生产用法镜像 + 步骤键/saveState 透传(收敛输入)。 */
  function mountScope(
    initial: ConfigView, stepKeys: string[] = [],
    stubUsers = false, attach?: HTMLElement,
  ) {
    const config = ref<ConfigView>(initial)
    const saveState = ref<'clean' | 'dirty' | 'saving'>('clean')
    const Parent = defineComponent({
      setup() {
        return () => h(CaseComposerConfig, {
          modelValue: config.value,
          scenarioId: 'sc-cfg-test',
          stepServiceKeys: stepKeys,
          saveState: saveState.value,
          'onUpdate:modelValue': (v: ConfigView) => { config.value = v },
        })
      },
    })
    const w = mount(Parent, {
      global: {
        plugins: [activePinia],
        ...(stubUsers ? { stubs: { UsersCard: true } } : {}),
      },
      ...(attach ? { attachTo: attach } : {}),
    })
    return { w, config, saveState }
  }

  it('范围行:实例事实来自 overview;自动收敛把步骤键解析为实例引用', async () => {
    const { w, config } = mountScope(
      makeConfig(), ['fin-service-uat', 'fin-service'])
    await flush()
    // 身份键 → {service, envId};服务名不再构造服务级范围
    expect(config.value.service_scope).toEqual([
      { service: 'fin-service', envId: 1 },
    ])
    const instRow = w.find('[data-testid="cfg-svc-row-fin-service:g-fin"]')
    expect(instRow.exists()).toBe(true)
    expect(instRow.text()).toContain('fin-service')
    expect(instRow.text()).toContain('测试')
    expect(instRow.text()).toContain('https://dep')
    expect(instRow.text()).toContain('1 条')
    expect(w.get('[data-testid="cfg-svc-rm-fin-service:g-fin"]').attributes('disabled')).toBeDefined()
    const requirements = w.get('[data-testid="cfg-requirements"]')
    expect(requirements.text()).toContain('已有显式引用')
    expect(requirements.text()).toContain('第 1 步')
    await requirements.findAll('button')[1].trigger('click')
    expect(requirements.get('b').text()).toBe('fin-service-uat')
    expect(w.find('[data-testid="cfg-svc-row-fin-service:svc"]').exists())
      .toBe(false)
    w.unmount()
  })

  it('已收敛二次打开 no-op(不再上抛)', async () => {
    const initial = makeConfig()
    initial.service_scope = [{ service: 'fin-service', envId: 1 }]
    const { w, config } = mountScope(initial, ['fin-service-uat'])
    await flush()
    expect(config.value.service_scope).toEqual([
      { service: 'fin-service', envId: 1 }])
    w.unmount()
  })

  it('两层选择器:先服务、再实例;选入去重并置灰', async () => {
    const { w, config } = mountScope(makeConfig(), [], true, document.body)
    await flush()
    await w.find('[data-testid="cfg-svc-add"]').trigger('click')
    await flush()
    const q = (sel: string) => document.querySelector(sel) as HTMLElement | null
    // 第一层:服务
    expect(q('[data-testid="cfg-svc-open-fin-service"]')).toBeTruthy()
    q('[data-testid="cfg-svc-open-fin-service"]')!.click()
    await flush()
    // 第二层:实例(同 groupId 的环境聚合成一行,环境是 tag)
    expect(q('[data-testid="cfg-svc-inst-fin-service:g-fin"]')?.textContent)
      .toContain('https://dep')
    q('[data-testid="cfg-svc-pick-fin-service:g-fin"]')!.click()
    await flush()
    expect(config.value.service_scope)
      .toContainEqual({ service: 'fin-service', envId: 1 })
    expect(q('[data-testid="cfg-svc-pick-fin-service:g-fin"]')
      ?.hasAttribute('disabled')).toBe(true)
    w.unmount()
  })

  it('创建实例(Admin):直接表单(选服务+环境) → putServiceInstance + 加入范围', async () => {
    setCapabilities(['ops.write'])
    const { w, config } = mountScope(makeConfig(), [], true, document.body)
    await flush()
    await w.find('[data-testid="cfg-svc-create"]').trigger('click')
    await flush()
    const q = (sel: string) => document.querySelector(sel) as HTMLElement | null
    // 直接表单:服务选择器在场(不是两层选择器)
    expect(q('[data-testid="cfg-svc-create-service"]')).toBeTruthy()
    expect(q('[data-testid="cfg-svc-open-fin-service"]')).toBeNull()
    await new DOMWrapper(q('[data-testid="cfg-svc-create-baseurl"]')!)
      .setValue('https://qa')
    await new DOMWrapper(q('[data-testid="cfg-svc-create-alias"]')!)
      .setValue('fin-service-qa')
    q('[data-testid="cfg-svc-create-submit"]')!.click()
    await flush()
    expect(putServiceInstance).toHaveBeenCalledWith(
      'fin-service',
      expect.objectContaining({
        envId: 1,
        baseUrl: 'https://qa',
        identity: expect.objectContaining({ aliasName: 'fin-service-qa' }),
      }),
    )
    expect(config.value.service_scope)
      .toContainEqual({ service: 'fin-service', envId: 2 })
    w.unmount()
  })

  it('创建实例填了登录口、且该系统在这个标签上已有实例(别的服务先建过)→ 先确认并列全受影响的标签与服务;取消不写', async () => {
    setCapabilities(['ops.write'])
    // fin 系统两个服务:fin-service 在测试上已有实例(登录口 https://login)
    vi.mocked(listServiceInstanceOverview).mockResolvedValue({
      services: [
        ...(overviewFixture().services as any[]).filter((s) => s.name === 'fin-service'),
        { name: 'fin-report-service', system: 'fin', kind: 'plate', instances: [] },
      ],
    } as any)
    const confirm = vi.mocked(confirmAction).mockResolvedValue(false)
    const { w } = mountScope(makeConfig(), [], true, document.body)
    await flush()
    await w.find('[data-testid="cfg-svc-create"]').trigger('click')
    await flush()
    const q = (sel: string) => document.querySelector(sel) as HTMLElement | null
    await new DOMWrapper(q('[data-testid="cfg-svc-create-service"]')!).setValue('fin-report-service')
    await new DOMWrapper(q('[data-testid="cfg-svc-create-baseurl"]')!).setValue('https://qa')
    await new DOMWrapper(q('[data-testid="cfg-svc-create-login"]')!).setValue('https://login2')
    q('[data-testid="cfg-svc-create-submit"]')!.click()
    await flush()
    expect(confirm).toHaveBeenCalledTimes(1)
    const [message, title] = confirm.mock.calls[0] as unknown as [string, string]
    expect(title).toBe('修改共享登录入口')
    expect(message).toContain('「fin × 测试」')
    expect(message).toContain('同系统的 2 个服务(fin-service、fin-report-service)')
    expect(putServiceInstance).not.toHaveBeenCalled()
    w.unmount()
  })

  it('创建实例的登录口与那一格现有的相同、或那一格还没有实例(新建自己的组)→ 不问', async () => {
    setCapabilities(['ops.write'])
    vi.mocked(listServiceInstanceOverview).mockResolvedValue({
      services: [
        ...(overviewFixture().services as any[]).filter((s) => s.name === 'fin-service'),
        { name: 'fin-report-service', system: 'fin', kind: 'plate', instances: [] },
      ],
    } as any)
    const confirm = vi.mocked(confirmAction).mockResolvedValue(false)
    // ① 同系统别的服务在测试上已有实例,登录口填成一样的 → 不问,照常提交
    let r = mountScope(makeConfig(), [], true, document.body)
    await flush()
    await r.w.find('[data-testid="cfg-svc-create"]').trigger('click')
    await flush()
    let q = (sel: string) => document.querySelector(sel) as HTMLElement | null
    await new DOMWrapper(q('[data-testid="cfg-svc-create-service"]')!).setValue('fin-report-service')
    await new DOMWrapper(q('[data-testid="cfg-svc-create-baseurl"]')!).setValue('https://qa')
    await new DOMWrapper(q('[data-testid="cfg-svc-create-login"]')!).setValue('https://login')
    q('[data-testid="cfg-svc-create-submit"]')!.click()
    await flush()
    expect(confirm).not.toHaveBeenCalled()
    expect(putServiceInstance).toHaveBeenCalledTimes(1)
    r.w.unmount()
    vi.mocked(putServiceInstance).mockClear()
    // ② 新标签(还没有环境)→ 那一格没有实例,不问
    vi.mocked(listEnvironments).mockResolvedValue([
      { id: 1, name: '测试', description: '', lines: {}, owner_id: null, is_default: true },
      { id: 2, name: 'qa', description: '', lines: {}, owner_id: null, is_default: false },
    ] as any)
    r = mountScope(makeConfig(), [], true, document.body)
    await flush()
    await r.w.find('[data-testid="cfg-svc-create"]').trigger('click')
    await flush()
    q = (sel: string) => document.querySelector(sel) as HTMLElement | null
    await new DOMWrapper(q('[data-testid="cfg-svc-create-service"]')!).setValue('fin-report-service')
    // 环境选「qa」:fin 系统在 qa 上没有实例
    const envSel = q('[data-testid="cfg-svc-create-env"]') as HTMLSelectElement | null
    if (envSel) await new DOMWrapper(envSel).setValue('2')
    await new DOMWrapper(q('[data-testid="cfg-svc-create-baseurl"]')!).setValue('https://qa')
    await new DOMWrapper(q('[data-testid="cfg-svc-create-login"]')!).setValue('https://login2')
    q('[data-testid="cfg-svc-create-submit"]')!.click()
    await flush()
    expect(putServiceInstance).toHaveBeenCalledTimes(1)
    expect(confirm).not.toHaveBeenCalled()
    r.w.unmount()
  })

  it('非 Admin 不显示创建实例入口', async () => {
    setCapabilities([])
    const { w } = mountScope(makeConfig(), [], true, document.body)
    await flush()
    expect(w.find('[data-testid="cfg-svc-create"]').exists()).toBe(false)
    w.unmount()
  })

  it('移除:行即出范围(空则省键)', async () => {
    const initial = makeConfig()
    initial.service_scope = [{ service: 'fin-service', envId: 1 }]
    const { w, config } = mountScope(initial, [])
    await flush()
    await w.find('[data-testid="cfg-svc-rm-fin-service:g-fin"]').trigger('click')
    await flush()
    expect(w.find('[data-testid="cfg-svc-row-fin-service:g-fin"]').exists())
      .toBe(false)
    expect(config.value.service_scope).toBeUndefined()
    w.unmount()
  })

  it('缝 1:saveState saving→clean 重拉 overview + resolution', async () => {
    const { w, saveState } = mountScope(makeConfig(), ['fin-service-uat'])
    await flush()
    expect(listServiceInstanceOverview).toHaveBeenCalledTimes(1)
    expect(getServiceResolution).toHaveBeenCalledTimes(1)
    saveState.value = 'saving'
    await flush()
    saveState.value = 'clean'
    await flush()
    expect(listServiceInstanceOverview).toHaveBeenCalledTimes(2)
    expect(getServiceResolution).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('overview 失败 → 降级横幅 + 选择器降级(FE-02)', async () => {
    vi.mocked(listServiceInstanceOverview).mockRejectedValue(new Error('down'))
    const { w } = mountScope(makeConfig(), [], true, document.body)
    await flush()
    expect(w.find('[data-testid="cfg-svc-degraded"]').exists()).toBe(true)
    await w.find('[data-testid="cfg-svc-add"]').trigger('click')
    await flush()
    expect(document.querySelector(
      '[data-testid="cfg-svc-picker-failed"]')).toBeTruthy()
    w.unmount()
  })

  it('迁移面:存量 authored 声明只读列出 + 全部清除(v-model 上抛)', async () => {
    const initial = makeConfig()
    initial.services = { 'fin-service': 'https://declared' }
    const { w, config } = mountWithParent(initial)
    await flush()
    expect(w.find('[data-testid="cfg-svc-migrate"]').text())
      .toContain('待迁移')
    await w.find('[data-testid="cfg-svc-clear-all"]').trigger('click')
    await flush()
    expect(config.value.services).toEqual({})
    w.unmount()
  })
})

describe('CaseComposerConfig — 参与者(config.participants;映射来源第二步第二片)', () => {
  const CREATOR = { key: 'creator', display: '制单人', services: { 'fin.order': 'p-creator-fin-order' } }
  const AUDITOR = {
    key: 'auditor', display: '审核人',
    services: { 'fin.order': 'p-auditor-fin-order', 'fin.audit': 'p-auditor-fin-audit' },
  }
  /** 每步的身份引用(stepAuthRefs 透传):第 1 步用制单人,第 2、3 步用审核人在 fin.order 上的标签 */
  const REFS = [['p-creator-fin-order'], ['p-auditor-fin-order', 'qa1'], ['p-auditor-fin-order']]

  function mountParts(initial: ConfigView, stepKeys: string[] = [], stepRefs: string[][] = []) {
    const config = ref<ConfigView>(initial)
    const Parent = defineComponent({
      setup() {
        return () => h(CaseComposerConfig, {
          modelValue: config.value,
          scenarioId: 'sc-cfg-test',
          stepServiceKeys: stepKeys,
          stepAuthRefs: stepRefs,
          'onUpdate:modelValue': (v: ConfigView) => { config.value = v },
        })
      },
    })
    const w = mount(Parent, {
      global: { plugins: [activePinia], stubs: { UsersCard: true } },
      attachTo: document.body,
    })
    return { w, config }
  }
  const q = (sel: string) => document.querySelector(sel) as HTMLElement | null
  const click = async (sel: string) => {
    const el = q(sel)
    expect(el, `找不到 ${sel}`).toBeTruthy()
    el!.click()
    await flush()
  }
  const withParts = (...participants: unknown[]) =>
    ({ ...makeConfig(), participants }) as ConfigView
  // 本组挂到 document.body 上(Dialog 与确认框传送出去);哪条用例断言失败
  // 提前退出,留下的 DOM 会让下一条的 document.querySelector 命中旧实例
  afterEach(() => { document.body.innerHTML = '' })

  it('保真:接口建的参与者声明不随配置步的编辑被冲掉(此前 emitShape 不带这个键)', async () => {
    const { w, config } = mountParts(withParts(CREATOR, AUDITOR))
    await flush()
    await w.findAll('button.c-add').filter((b) => b.text().includes('添加前置'))[0].trigger('click')
    await flush()
    expect(config.value.participants).toEqual([CREATOR, AUDITOR])
    w.unmount()
  })

  it('外部变更(装载 / 切换场景)重建参与者行:没有 → 有 → 没有', async () => {
    // 父级整份换入 modelValue(loadScenario):行要跟着换,否则下一次 emit 把
    // 刚换进来的声明冲掉
    const { w, config } = mountParts(makeConfig())
    await flush()
    expect(q('[data-testid="cfg-part-row-creator"]')).toBeNull()
    config.value = withParts(CREATOR)
    await flush()
    expect(q('[data-testid="cfg-part-row-creator"]')).not.toBeNull()
    expect(q('[data-testid="cfg-part-svc-creator-fin.order"]')?.textContent).toContain('p-creator-fin-order')
    config.value = { ...makeConfig(), vars: { who: 'x' } } as ConfigView
    await flush()
    expect(q('[data-testid="cfg-part-row-creator"]')).toBeNull()
    expect('participants' in config.value).toBe(false)
    expect(config.value.vars).toEqual({ who: 'x' })
    w.unmount()
  })

  it('没有参与者时不带键;卡上给出去处', async () => {
    const { w, config } = mountParts(makeConfig())
    await flush()
    expect(w.find('[data-testid="cfg-participants"]').exists()).toBe(true)
    expect(w.find('[data-testid="cfg-part-empty"]').text()).toContain('执行人')
    expect('participants' in config.value).toBe(false)
    w.unmount()
  })

  it('列表:显示名 / 键 / 服务 × 标签 / 引用步骤数(按标签数步骤)', async () => {
    const { w } = mountParts(withParts(CREATOR, AUDITOR), ['fin.order', 'fin.order', 'fin.audit'], REFS)
    await flush()
    const creator = w.find('[data-testid="cfg-part-row-creator"]')
    expect(creator.exists()).toBe(true)
    const chip = creator.find('[data-testid="cfg-part-svc-creator-fin.order"]')
    expect(chip.text()).toContain('fin.order')
    expect(chip.text()).toContain('p-creator-fin-order')
    expect(creator.find('[data-testid="cfg-part-refs-creator"]').text()).toContain('1')
    const auditor = w.find('[data-testid="cfg-part-row-auditor"]')
    expect(auditor.findAll('.part-svc')).toHaveLength(2)
    expect(auditor.find('[data-testid="cfg-part-refs-auditor"]').text()).toContain('2')
    w.unmount()
  })

  it('改显示名写回父 config;键与标签不动;清空显示名原样上抛(后端按用键兜底)', async () => {
    const { w, config } = mountParts(withParts(CREATOR))
    await flush()
    await w.find('[data-testid="cfg-part-display-creator"]').setValue('制单员')
    await flush()
    expect(config.value.participants).toEqual([
      { key: 'creator', display: '制单员', services: { 'fin.order': 'p-creator-fin-order' } },
    ])
    await w.find('[data-testid="cfg-part-display-creator"]').setValue('')
    await flush()
    expect(config.value.participants![0].display).toBe('')
    expect(config.value.participants![0].key).toBe('creator')
    w.unmount()
  })

  it('添加参与者:键 + 显示名 + 服务(候选 = 步骤引用的服务键 ∪ 已登记服务)→ 生成标签', async () => {
    const { w, config } = mountParts(withParts(CREATOR), ['fin.order', 'fin-order-dev', 'fin.order'], [])
    await flush()
    await click('[data-testid="cfg-part-add"]')
    const svc = q('[data-testid="cfg-part-dlg-service"]') as HTMLSelectElement
    const options = [...svc.options].map((o) => o.value)
    expect(options).toContain('fin-order-dev')       // 步骤引用的键
    expect(options).toContain('fin-service')          // 已登记服务(实例总览)
    expect(options).toContain('fin.order')
    expect(options.filter((v) => v === 'fin.order')).toHaveLength(1)   // 去重
    await new DOMWrapper(q('[data-testid="cfg-part-dlg-key"]')!).setValue('auditor')
    await new DOMWrapper(q('[data-testid="cfg-part-dlg-display"]')!).setValue('审核人')
    await new DOMWrapper(svc).setValue('fin.order')
    await click('[data-testid="cfg-part-dlg-ok"]')
    expect(q('[data-testid="cfg-part-dlg"]')).toBeNull()
    expect(config.value.participants).toEqual([
      CREATOR,
      { key: 'auditor', display: '审核人', services: { 'fin.order': 'p-auditor-fin-order' } },
    ])
    w.unmount()
  })

  it('添加参与者的本地校验:键不合规 / 同一服务已声明 / 标签撞名 —— 都不写回', async () => {
    const { w, config } = mountParts(withParts(CREATOR), ['fin.order', 'fin-order'], [])
    await flush()
    const before = JSON.stringify(config.value.participants)
    await click('[data-testid="cfg-part-add"]')
    const key = q('[data-testid="cfg-part-dlg-key"]')!
    const svc = q('[data-testid="cfg-part-dlg-service"]') as HTMLSelectElement
    // 键带连字符
    await new DOMWrapper(key).setValue('order-creator')
    await new DOMWrapper(svc).setValue('fin.order')
    await click('[data-testid="cfg-part-dlg-ok"]')
    expect(q('[data-testid="cfg-part-dlg-err"]')!.textContent).toContain('不含连字符')
    // 已有参与者 + 它已有的服务
    await new DOMWrapper(key).setValue('creator')
    await click('[data-testid="cfg-part-dlg-ok"]')
    expect(q('[data-testid="cfg-part-dlg-err"]')!.textContent).toContain('已经声明过了')
    // 同一个键在 fin-order 上:与它在 fin.order 上的标签换算出同一个名字
    await new DOMWrapper(key).setValue('creator')
    await new DOMWrapper(svc).setValue('fin-order')
    await click('[data-testid="cfg-part-dlg-ok"]')
    expect(q('[data-testid="cfg-part-dlg-err"]')!.textContent).toContain('p-creator-fin-order')
    expect(q('[data-testid="cfg-part-dlg-err"]')!.textContent).toContain('在服务 fin.order 上的标签同名')
    expect(JSON.stringify(config.value.participants)).toBe(before)
    expect(q('[data-testid="cfg-part-dlg"]')).toBeTruthy()
    w.unmount()
  })

  it('给已有参与者加服务:标签按同一规则生成,别的服务不动', async () => {
    const { w, config } = mountParts(withParts(CREATOR), ['fin.order', 'fin.audit'], [])
    await flush()
    await click('[data-testid="cfg-part-addsvc-creator"]')
    await new DOMWrapper(q('[data-testid="cfg-part-dlg-service"]')!).setValue('fin.audit')
    await click('[data-testid="cfg-part-dlg-ok"]')
    expect(config.value.participants).toEqual([{
      key: 'creator', display: '制单人',
      services: { 'fin.order': 'p-creator-fin-order', 'fin.audit': 'p-creator-fin-audit' },
    }])
    w.unmount()
  })

  it('取消添加不写回', async () => {
    const { w, config } = mountParts(withParts(CREATOR), ['fin.order'], [])
    await flush()
    await click('[data-testid="cfg-part-add"]')
    await new DOMWrapper(q('[data-testid="cfg-part-dlg-key"]')!).setValue('auditor')
    await click('[data-testid="cfg-part-dlg-cancel"]')
    expect(config.value.participants).toEqual([CREATOR])
    w.unmount()
  })

  it('移除没被引用的服务 / 参与者:直接移除;最后一个参与者移除后键省略', async () => {
    const { w, config } = mountParts(withParts(CREATOR), [], [])
    await flush()
    await click('[data-testid="cfg-part-svc-rm-creator-fin.order"]')
    // 没有服务了 = 整条没了
    expect(w.find('[data-testid="cfg-part-row-creator"]').exists()).toBe(false)
    expect('participants' in config.value).toBe(false)
    w.unmount()
  })

  it('移除被步骤引用的:先确认,说清有几个步骤引用;取消则不动', async () => {
    const { w, config } = mountParts(withParts(CREATOR, AUDITOR), ['fin.order'], REFS)
    await flush()
    await click('[data-testid="cfg-part-rm-auditor"]')
    expect(q('[data-testid="cfg-part-confirm"]')!.textContent).toContain('2 个步骤')
    await click('[data-testid="cfg-part-confirm-cancel"]')
    expect(q('[data-testid="cfg-part-confirm"]')).toBeNull()
    expect(config.value.participants).toEqual([CREATOR, AUDITOR])
    // 确认 → 移除
    await click('[data-testid="cfg-part-rm-auditor"]')
    await click('[data-testid="cfg-part-confirm-ok"]')
    expect(config.value.participants).toEqual([CREATOR])
    w.unmount()
  })

  it('只移除被引用的那个服务也要确认;同一参与者没被引用的服务照常直接移除', async () => {
    const { w, config } = mountParts(withParts(AUDITOR), ['fin.order', 'fin.audit'], REFS)
    await flush()
    await click('[data-testid="cfg-part-svc-rm-auditor-fin.audit"]')
    expect(q('[data-testid="cfg-part-confirm"]')).toBeNull()      // fin.audit 没人引用
    expect(config.value.participants![0].services).toEqual({ 'fin.order': 'p-auditor-fin-order' })
    await click('[data-testid="cfg-part-svc-rm-auditor-fin.order"]')
    expect(q('[data-testid="cfg-part-confirm"]')!.textContent).toContain('2 个步骤')
    await click('[data-testid="cfg-part-confirm-ok"]')
    expect('participants' in config.value).toBe(false)
    w.unmount()
  })

  it('存量声明的键序与页面不同:编辑一次即按存储形态上抛,不递归', async () => {
    const odd = { ...makeConfig(), participants: [
      { display: '制单人', services: { 'fin.order': 'p-creator-fin-order' }, key: 'creator' },
    ] } as ConfigView
    const { w, config } = mountParts(odd)
    await flush()
    await w.find('[data-testid="cfg-part-display-creator"]').setValue('制单员')
    await flush()
    expect(config.value.participants).toEqual([
      { key: 'creator', display: '制单员', services: { 'fin.order': 'p-creator-fin-order' } },
    ])
    expect(Object.keys(config.value.participants![0])).toEqual(['key', 'display', 'services'])
    w.unmount()
  })
})

describe('CaseComposerConfig — 「执行资源」(改造计划 S08;收敛稿 §2.2 第 4 条;台账 §3.199)', () => {
  /** 生产用法镜像:父持 config;步骤键 / 每步身份引用透传;凭证卡打桩(这里只看它在不在高级区) */
  function mountExec(initial: ConfigView, stepKeys: string[] = [], stepAuthRefs: string[][] = []) {
    const config = ref<ConfigView>(initial)
    const Parent = defineComponent({
      setup() {
        return () => h(CaseComposerConfig, {
          modelValue: config.value,
          scenarioId: 'sc-cfg-test',
          stepServiceKeys: stepKeys,
          stepAuthRefs,
          'onUpdate:modelValue': (v: ConfigView) => { config.value = v },
        })
      },
    })
    return mount(Parent, { global: { plugins: [activePinia], stubs: { UsersCard: true } } })
  }
  const cardOf = (w: ReturnType<typeof mountExec>, sel: string) =>
    w.get(sel).element.closest('.c-card')

  it('一张卡「执行资源」:需求表与参与者在同一张卡里;卡头说清实际身份 / 账户 / 环境由执行配置决定', async () => {
    const w = mountExec(makeConfig(), ['fin-service'])
    await flush()
    const card = cardOf(w, '[data-testid="cfg-requirements"]')
    expect(card).not.toBeNull()
    expect(card).toBe(cardOf(w, '[data-testid="cfg-participants"]'))
    const head = (card as HTMLElement).querySelector('.c-card-head')?.textContent ?? ''
    expect(head).toContain('执行资源')
    expect(head).toContain('执行配置')
    expect(w.text()).not.toContain('服务与参与者')
    w.unmount()
  })

  it('高级区默认收起:手动服务范围(选入实例 / 创建实例 / 存量内嵌地址)与旧直引(凭证与调用身份卡)都在里面,写明「范围标签不决定实际环境」', async () => {
    const w = mountExec(makeConfig(), ['fin-service'])
    await flush()
    const adv = w.get('[data-testid="cfg-exec-advanced"]')
    expect(adv.element.tagName).toBe('DETAILS')
    expect(adv.attributes('open')).toBeUndefined()
    expect(adv.get('summary').text()).toContain('高级')
    expect(adv.text()).toContain('范围标签不决定实际环境')
    expect(adv.find('[data-testid="cfg-svc-add"]').exists()).toBe(true)
    expect(adv.findComponent(UsersCard).exists()).toBe(true)
    // 需求表与参与者区是主路径,不在高级区里
    expect(adv.find('[data-testid="cfg-requirements"]').exists()).toBe(false)
    expect(adv.find('[data-testid="cfg-participants"]').exists()).toBe(false)
    w.unmount()
  })

  it('有存量内嵌地址声明(保存会被拒)/ 执行标签混拼(派发会 409)时高级区默认展开 —— 要处理的事不藏在收起的面里', async () => {
    const legacy = makeConfig()
    legacy.services = { 'old-svc': 'https://old' }
    const w = mountExec(legacy)
    await flush()
    expect(w.get('[data-testid="cfg-exec-advanced"]').attributes('open')).toBeDefined()
    expect(w.get('[data-testid="cfg-svc-migrate"]').text()).toContain('全部清除')
    w.unmount()
    vi.mocked(getServiceResolution).mockResolvedValue({
      environment: null, envMixed: ['测试', 'uat'], services: [],
    } as any)
    const mixed = mountExec(makeConfig())
    await flush()
    expect(mixed.get('[data-testid="cfg-exec-advanced"]').attributes('open')).toBeDefined()
    expect(mixed.get('[data-testid="cfg-svc-env-mixed"]').text()).toContain('混拼')
    mixed.unmount()
  })

  it('仍被步骤引用的依赖不可直接删:范围行的 × 禁用并说明;只有手动加的可移', async () => {
    const initial = makeConfig()
    initial.service_scope = [{ service: 'extra-svc', envId: 3 }]
    const w = mountExec(initial, ['fin-service-uat', 'fin-service'])
    await flush()
    const required = w.get('[data-testid="cfg-svc-rm-fin-service:g-fin"]')
    expect(required.attributes('disabled')).toBeDefined()
    expect(required.attributes('title')).toContain('步骤仍在引用')
    w.unmount()
  })
})
