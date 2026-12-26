/**
 * Runner × RunConfigPanel 真实组件联动 —— 右栏的配置就是发起用的配置。
 *
 * 2026-12-15 评审 P1-01:右栏内嵌态没有确认键(`footer=false` 把面板唯一的
 * 确认键藏在页脚里,`applyPayload` 自执行器成页起从未被触发),面板里的
 * 方案 chip / 绑定 / 凭证来源 / 参数只进面板自己的生效预览;预检与发起
 * 用的是队列卡片上的方案与方案原值 —— 用户看到的是自建方案 + 项目凭证,
 * 真正发起的是默认方案 + 个人凭证。
 *
 * 这里不桩 RunConfigPanel(只桩生效预览弹窗与问号提示):要的就是两个真实
 * 组件之间的状态传递。`Runner.execconfig` / `Runner.precheck` 两份把面板
 * 桩掉,看不到这一层。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import type { Ref } from 'vue'
import { precheckRun, runScenario } from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'
import { useAuthStore } from '@/stores/auth'
import * as runs from '@/api/runs'
import * as authSessions from '@/api/auth_sessions'
import { mountAndQueue, settled, pc } from '@/test-utils/runner'

/** 两份方案:默认(基线)与自建(带数据集与参数)。vi.mock 的工厂是提升的,
 *  工厂里用到的值要一起提升。 */
const participants: Array<{ key: string; display: string; services: Record<string, string> }> = []
const SCHEMES = vi.hoisted((): SchemeV2[] => [
  {
    schemeId: 'default', name: '默认', isDefault: true,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {}, options: {},
  },
  {
    schemeId: 's-custom', name: '仓管员视角', isDefault: false,
    dataSetSelection: [{ datasetId: 'ds-9' }], injectionEntryIds: [],
    serviceBindings: {}, options: { n_runs: 2, parallel: 3 },
  },
])

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn().mockResolvedValue({
      items: [
        { scenarioId: 'sc-1', name: '场景一', visibility: 'private' },
        { scenarioId: 'sc-2', name: '场景二', visibility: 'private' },
      ],
      total: 2,
    }),
    listRunSchemes: vi.fn().mockResolvedValue(SCHEMES),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([{ id: 1, name: 'SIT' }]),
}))

/** 装配体桩:与真实组合式同形(loading 起落 → 右栏面板随选中条重新挂载),
 *  场景属我所在的普通项目 7 → 面板出「凭证来源」。 */
vi.mock('@/composables/useRunAssembly', async (importOriginal) => {
  // 只桩装配体本身;buildRunRequest(发起请求的拼装)用原模块的
  const orig = await importOriginal<typeof import('@/composables/useRunAssembly')>()
  const { ref } = await import('vue')
  return {
    ...orig,
    useRunAssembly: (sid: Ref<string | null>) => {
      const scenario = ref<Record<string, unknown> | null>(null)
      const schemes = ref<SchemeV2[]>([])
      const loading = ref(false)
      const loadError = ref('')
      const load = vi.fn(async () => {
        loading.value = true
        await Promise.resolve()
        scenario.value = {
          meta: { scenarioId: sid.value, name: '场景' },
          projectId: 7, stepCount: 2,
        }
        schemes.value = SCHEMES
        loading.value = false
      })
      // 真装配体的 invalidate(切回已装配的场景时作废在途的那次):这里没有
      // 在途场景,只需把 loading / 错误面回落
      const invalidate = vi.fn(() => {
        loading.value = false
        loadError.value = ''
      })
      return {
        load, invalidate, loading, loadError, scenario, schemes,
        draft: ref({ definition: { config: { participants: [...participants] } } }),
        dataSets: ref([]), registry: ref({ entries: [] }),
        serviceRows: ref([{ service: 'svc-a', declaredUrl: null }]),
        stepNames: ref(['登录', '下单']), surface: { deadIds: ref([]) },
      }
    },
  }
})

function lastRun() {
  const calls = vi.mocked(runScenario).mock.calls
  return calls[calls.length - 1]?.[0] as unknown as Record<string, unknown>
}

describe('Runner × RunConfigPanel 联动:右栏的配置就是发起用的配置', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    participants.length = 0
    vi.clearAllMocks()
  })

  it('参与者调整进入预检与发起，返回窗口重新检查，不自动拨测', async () => {
    participants.push({ key: 'maker', display: '制单人', services: { 'svc-a': 'maker' } })
    const candidates = vi.spyOn(runs, 'getParticipantCandidates').mockResolvedValue({ candidates: [], poolAccounts: [] } as never)
    const probe = vi.spyOn(authSessions, 'testConnection')
      .mockResolvedValue({ ok: true, message: '', status_code: 200 })
    const preview = vi.spyOn(runs, 'previewEffectiveConfig').mockResolvedValue({
      participants: [{ key: 'maker', display: '制单人', service: 'svc-a', label: 'maker',
        identity: 'qa', account: { id: 9, username: 'alice', envId: 2, isDefault: true } }],
    } as never)
    const w = await mountAndQueue('sc-1', () => pc({ resourceVersion: '4.1/-' }))
    expect(probe).not.toHaveBeenCalled()
    await w.get('.login-check button').trigger('click')
    await settled()
    expect(w.get('.login-check').text()).toContain('已验证登录')
    await w.get('[data-testid="run-participant-adjust-maker"]').trigger('click')
    const drawer = w.getComponent({ name: 'ParticipantAdjustDrawer' })
    expect(drawer.props('newTab')).toBe(true)
    drawer.vm.$emit('apply', 'bob')
    await settled()
    const overrides = [{ key: 'maker', service: 'svc-a', identity: 'bob' }]
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0].participantOverrides).toEqual(overrides)
    expect(preview.mock.calls.at(-1)?.[0].participantOverrides).toEqual(overrides)
    const count = vi.mocked(precheckRun).mock.calls.length
    // 没点过修复入口,只是切回窗口(点开开发工具又回来):不重检(第三十一轮
    // 评审整改 —— 此前窗口一拿到焦点就整队重检)
    window.dispatchEvent(new Event('focus'))
    await settled()
    expect(precheckRun).toHaveBeenCalledTimes(count)
    // 抽屉里的登记链接另开标签页(执行器队列只在当前页保留):从那里切回来重检。
    // 上一步「仅本次使用」已经把抽屉收起,重新打开它
    await w.get('[data-testid="run-participant-adjust-maker"]').trigger('click')
    // 抽屉内容传送到 body
    const register = document.body.querySelector('[data-testid="pad-link-register-credential"]') as HTMLElement | null
    expect(register, 'sanity: 抽屉里出了「去登记凭证」').not.toBeNull()
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    let opened: string[] = []
    try {
      register!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
      await settled()
      opened = open.mock.calls.map((c) => String(c[0]))
    } finally {
      open.mockRestore()
    }
    expect(opened).toEqual(['/profile/credentials'])   // 另开标签页,本页不动
    window.dispatchEvent(new Event('focus'))
    await settled()
    expect(precheckRun).toHaveBeenCalledTimes(count + 1)
    // 重检只重做读取:登录验证的结论留着,不重放拨测
    expect(w.get('.login-check').text()).toContain('已验证登录')
    expect(probe).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun()).toMatchObject({ participantOverrides: overrides, expectedResourceVersion: '4.1/-' })
    w.unmount()
    candidates.mockRestore()
    probe.mockRestore()
    preview.mockRestore()
  })

  it('右栏点自建方案 chip → 预检按这个方案重跑,发起也用它(不再发起默认方案)', async () => {
    const w = await mountAndQueue()
    // 预检入参与发起同源:绑定(空也显式带)与凭证来源一并下发(第二轮评审 P1-03)
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default',
      serviceBindings: {}, credentialSource: 'personal',
    }])

    await w.get('[data-testid="scheme-chip-s-custom"]').trigger('click')
    await settled()
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 's-custom',
      serviceBindings: {}, credentialSource: 'personal',
    }])
    // 卡片上的方案下拉与右栏 chip 说的是同一件事
    expect((w.get('[data-testid="queue-scheme"]').element as HTMLSelectElement).value)
      .toBe('s-custom')

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun().schemeId).toBe('s-custom')
    expect(lastRun().dataSetIds).toEqual(['ds-9'])
    expect(lastRun().runOptions).toEqual({ n_runs: 2, parallel: 3 })
    w.unmount()
  })

  it('右栏切「项目凭证」→ 发起带 credentialSource=project(此前恒为个人)', async () => {
    const w = await mountAndQueue()
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun().credentialSource).toBe('project')
    w.unmount()
  })

  it('右栏默认方案的绑定与参数随发起下发(此前发起的永远是方案原值)', async () => {
    const w = await mountAndQueue()
    await w.get('[data-testid="n-runs"]').setValue(3)
    await w.get('[data-testid="parallel"]').setValue(2)
    await w.get('[data-testid="step-to"]').setValue(1)
    await settled()

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun().schemeId).toBe('default')
    expect(lastRun().runOptions).toEqual({ step_to: 1, n_runs: 3, parallel: 2 })
    // 改过配置的条目带「已定制」标;没改过的不带
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(false)   // 已发起、移出队列
    w.unmount()
  })

  it('生效预览看到的方案与凭证来源 = 发起用的(同一份状态)', async () => {
    const w = await mountAndQueue()
    await w.get('[data-testid="scheme-chip-s-custom"]').trigger('click')
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    const preview = w.findComponent({ name: 'EffectivePreviewDialog' }).props()
    expect(preview.schemeId).toBe('s-custom')
    expect(preview.credentialSource).toBe('project')

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun().schemeId).toBe('s-custom')
    expect(lastRun().credentialSource).toBe('project')
    w.unmount()
  })

  it('卡片上的方案下拉换方案 → 右栏 chip 跟随(两边不再各说各话)', async () => {
    const w = await mountAndQueue()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    expect(w.get('[data-testid="scheme-chip-s-custom"]').classes()).toContain('active')
    expect(w.find('[data-testid="scheme-summary"]').exists()).toBe(true)
    w.unmount()
  })

  it('切到别的条目再切回来:右栏恢复这条已存的配置,不串到别的条上', async () => {
    const w = await mountAndQueue()
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()

    // 再入一条(它自动成为选中条):新条的右栏是干净的
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    expect(w.get('[data-testid="credential-source"]').element as HTMLSelectElement)
      .toHaveProperty('value', 'personal')

    // 点回第一条:它在右栏存过的「项目凭证」还在
    await w.get('[data-testid="queue-item-0"]').trigger('click')
    await settled()
    expect(w.get('[data-testid="credential-source"]').element as HTMLSelectElement)
      .toHaveProperty('value', 'project')

    // 发起:第一条带项目凭证,第二条不带
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const calls = vi.mocked(runScenario).mock.calls.map((c) => c[0])
    expect(calls.map((r) => r.scenarioId)).toEqual(['sc-1', 'sc-2'])
    expect(calls[0]!.credentialSource).toBe('project')
    expect(calls[1]!.credentialSource).toBeUndefined()
    w.unmount()
  })

  it('改回方案原值 → 「已定制」标撤掉;没动过右栏的条目从一开始就不带', async () => {
    const w = await mountAndQueue()
    expect(w.text()).not.toContain('已定制')
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('已定制')
    await w.get('[data-testid="n-runs"]').setValue(1)
    await settled()
    expect(w.get('[data-testid="queue-item-0"]').text()).not.toContain('已定制')
    w.unmount()
  })
})
