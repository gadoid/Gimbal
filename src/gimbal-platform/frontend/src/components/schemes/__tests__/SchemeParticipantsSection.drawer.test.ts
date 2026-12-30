/**
 * SchemeParticipantsSection · 抽屉不因条件变化而收起(第三十一轮评审整改,
 * 2026-12-25)。此前入参一变(凭证来源 / 临时执行配置)load() 第一行就把抽屉
 * 卸了:抽屉里切不了项目凭证,切了执行配置它也悄悄没了。现在只有换了方案、
 * 或这一格在新结论里不存在了才收起;抽屉开着时指到新结论里的同一格。
 *
 * 装载与 mock 模式复制自 SchemeParticipantsSection.test.ts。
 */
import { describe, it, expect, vi, afterEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import * as runs from '@/api/runs'
import type { EffectiveConfigPreview } from '@/api/runs'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ScenarioParticipant } from '@/types/plate'
import SchemeParticipantsSection from '@/components/schemes/SchemeParticipantsSection.vue'

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    useRouter: () => ({ push: vi.fn() }),
    useRoute: () => ({ query: {} }),
  }
})

const tid = (id: string) => `[data-testid="${id}"]`
const preview = () => vi.spyOn(runs, 'previewEffectiveConfig')

const SCHEME: SchemeV2 = {
  schemeId: 'rs-002', schemeUid: 'uid-2', name: '冒烟', isDefault: false, revision: 4,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [],
  serviceBindings: { 'svc-a': { alias: 'a-uat' } },
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const DECLS: ScenarioParticipant[] = [
  { key: 'ops', display: '运维', services: { 'svc-a': 'ops' } },
]
/** 一行缺口(identity 为 null)→ 行上出「补齐」 */
const GAP_ROW = {
  key: 'ops', display: '运维', service: 'svc-a', label: 'ops', identity: null,
  steps: [1], source: 'exec_config' as const, account: null,
}
const CFG: EffectiveConfigPreview = {
  env: null, services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  execConfigId: 2, execConfigSource: 'project_default',
  participants: [GAP_ROW],
}

function mountSection() {
  const w = mount(SchemeParticipantsSection, {
    props: {
      scenarioId: 'sc-1', scheme: SCHEME, participantDecls: DECLS,
      execConfigNameOf: (id: number) => `配置${id}`,
      projectId: 7, canAdjust: true,
      credentialSource: 'personal' as const,
      // 受控 v-model 回环(与宿主一致:子发射、父回填才会重取)
      'onUpdate:credentialSource': (v: 'personal' | 'project') => {
        void w.setProps({ credentialSource: v })
      },
    },
    global: { plugins: [createPinia()] },
  })
  return w
}

afterEach(() => { vi.restoreAllMocks(); document.body.innerHTML = '' })

describe('SchemeParticipantsSection · 条件变化不收抽屉(第三十一轮评审整改)', () => {
  it('抽屉开着时改凭证来源:抽屉仍开着,候选按新来源重取', async () => {
    preview().mockResolvedValue(CFG)
    const candidates = vi.spyOn(runs, 'getParticipantCandidates')
      .mockResolvedValue({ candidates: [], poolAccounts: [] } as never)
    const w = mountSection()
    await flushPromises()

    // sanity:缺口行的「补齐」在且可点
    const adjust = w.get(tid('scheme-adjust-ops'))
    expect((adjust.element as HTMLButtonElement).disabled).toBe(false)
    expect(txtOf(adjust.text())).toBe('补齐')

    // 打开抽屉
    await adjust.trigger('click')
    await flushPromises()
    const drawer = () => w.findComponent({ name: 'ParticipantAdjustDrawer' })
    expect(drawer().exists()).toBe(true)                       // sanity:抽屉已渲染
    expect(candidates).toHaveBeenCalledTimes(1)                // sanity:抽屉在按条件取候选

    // 抽屉开着时改凭证来源(参与者区头部的那个 select)
    await w.get(tid('scheme-credential-source')).setValue('project')
    await flushPromises()
    await flushPromises()

    expect(drawer().exists()).toBe(true)
    expect(drawer().props('credentialSource')).toBe('project')
    expect(candidates).toHaveBeenCalledTimes(2)              // 按新来源重取了一次
    w.unmount()
  })

  it('换了方案:抽屉收起(它针对的是上一个方案的那一格)', async () => {
    preview().mockResolvedValue(CFG)
    vi.spyOn(runs, 'getParticipantCandidates').mockResolvedValue({ candidates: [], poolAccounts: [] } as never)
    const w = mountSection()
    await flushPromises()
    await w.get(tid('scheme-adjust-ops')).trigger('click')
    await flushPromises()
    expect(w.findComponent({ name: 'ParticipantAdjustDrawer' }).exists()).toBe(true)
    await w.setProps({ scheme: { ...SCHEME, schemeId: 'rs-003', schemeUid: 'uid-3' } })
    await flushPromises()
    expect(w.findComponent({ name: 'ParticipantAdjustDrawer' }).exists()).toBe(false)
    w.unmount()
  })
})

const txtOf = (t: string): string => t.replace(/\s+/g, ' ').trim()
describe('SchemeParticipantsSection · 抽屉带这次生效的配置选择(改造计划 S09;台账 §3.201)', () => {
  it('候选请求带方案号与配置选择键(跟随时不带两个键、方案固定由后端取;临时改选带那一套),「现状」带这一格的账户', async () => {
    preview().mockResolvedValue({ ...CFG, participants: [{ ...GAP_ROW, identity: 'ops-a', source: 'exec_config',
      account: { id: 11, username: 'ops01', envId: 3, isDefault: false } }] })
    const candidates = vi.spyOn(runs, 'getParticipantCandidates')
      .mockResolvedValue({ candidates: [], poolAccounts: [] } as never)
    const w = mountSection()
    await flushPromises()
    await w.get(tid('scheme-adjust-ops')).trigger('click')
    await flushPromises()
    // 跟随:不带配置键,方案号给后端(方案固定了配置就按它的圈定)
    expect(candidates).toHaveBeenLastCalledWith(expect.objectContaining({ schemeId: 'rs-002' }))
    expect(candidates.mock.calls.at(-1)![0]).not.toHaveProperty('execConfigId')
    expect(w.findComponent({ name: 'ParticipantAdjustDrawer' }).props('current'))
      .toMatchObject({ identity: 'ops-a', account: { username: 'ops01', envId: 3 } })
    // 临时改选了一套:候选请求带那一套
    await w.setProps({ execChoice: '9' })
    await flushPromises()
    expect(candidates.mock.calls.at(-1)![0]).toMatchObject({ execConfigId: 9, schemeId: 'rs-002' })
    w.unmount()
  })
})
