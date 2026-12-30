/**
 * ParticipantsSourceBlock.test.ts — 执行配置条目「参与者映射来源」写面的钉
 * (第四步第三片;台账 §3.180;页面稿 P05 操作表)。
 *
 *  · 来源二选一;个人变体「引用」禁用并说明;
 *  · 选组合:候选只列含本服务的;没有可比的直接切,有映射的先出对比表
 *    (相同 / 冲突 / 仅本配置 / 仅组合),确认才切,取消不变;
 *  · 继承行只读、覆盖与恢复继承、孤立覆盖标红可删;
 *  · 组合不可用 / 没有本服务 / 清单读取失败 / 加载中 各自的提示;
 *  · 解除引用二选一:转为直接配置(生效映射)/ 清空重配;组合不可用只能清空。
 */
import { describe, it, expect } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import ParticipantsSourceBlock from '@/components/exec-configs/ParticipantsSourceBlock.vue'
import type { ParticipantComboRow } from '@/api/accountCombos'

function comboOf(id: number, over: Partial<ParticipantComboRow> = {}): ParticipantComboRow {
  return {
    id, projectId: 7, name: `组合${id}`, description: '', isDefault: false,
    revision: 1, kind: 'participant', system: 'Fin',
    entries: [{ service: 'fin-service', participants: { maker: 'fin-qa1', auditor: 'fin-prod' } }],
    referenceCount: 0, configReferenceCount: 0,
    ...over,
  }
}
const COMBOS = [
  comboOf(1, { name: '标准组', revision: 6 }),
  comboOf(2, { name: '仓管组', entries: [{ service: 'wms', participants: { keeper: 'w-k' } }] }),
]
const GROUPS = [{ env: 'SIT', items: [{ aliasName: 'fin-qa1' }, { aliasName: 'fin-qa2' }] }]
const KNOWN = ['fin-qa1', 'fin-qa2', 'fin-prod']

type Props = Partial<InstanceType<typeof ParticipantsSourceBlock>['$props']>

/** 装载;``overrides`` 是覆盖行的初值(行态经 v-model:overrides 交回父级 —— 每次增删改
 *  换成新数组;断言看 holder.overrides)。holder 得是响应式的 —— 真实父级把它放在
 *  sysRows(ref)里,这里用 reactive 等价 */
function mountBlock(props: Props = {}, overrides: Array<{ key: string; target: string }> = []) {
  const holder = reactive({ overrides })
  const w = mount(ParticipantsSourceBlock, {
    props: {
      node: 0, projectId: 7, service: 'fin-service', isReference: false, comboId: 0,
      directRows: [], combos: COMBOS, combosState: 'ready',
      targetGroups: GROUPS as never, targetKnown: (t: string) => KNOWN.includes(t),
      canReference: true, canExtract: false,
      ...props,
      overrides: holder.overrides,
      'onUpdate:overrides': (rows: Array<{ key: string; target: string }>) => {
        holder.overrides = rows
        // 真实父级 v-model 收到事件后重渲染、把新数组传下来;静态 props 不会,照着做
        void w.setProps({ overrides: rows })
      },
    } as never,
    slots: { direct: '<div data-testid="direct-slot">直接配置的行</div>' },
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :data-path="to.path" :data-query="JSON.stringify(to.query ?? null)"><slot /></a>' },
      },
    },
  })
  return { w, holder }
}

function tid(w: ReturnType<typeof mount>, id: string) {
  const el = w.find(`[data-testid="${id}"]`)
  if (!el.exists()) throw new Error(`找不到 data-testid="${id}"`)
  return el
}

describe('参与者映射来源 —— 写面', () => {
  it('缺省直接配置:那一档亮、行编辑(插槽)在场;有完整绑定且在项目里才给「提取为组合」', () => {
    const { w } = mountBlock()
    expect(tid(w, 'ec-src-direct').attributes('aria-pressed')).toBe('true')
    expect(tid(w, 'direct-slot').exists()).toBe(true)
    expect(w.find('[data-testid="ec-extract"]').exists()).toBe(false)

    const x = mountBlock({ canExtract: true })
    tid(x.w, 'ec-extract').trigger('click')
    expect(x.w.emitted('extract')).toHaveLength(1)
  })

  it('个人变体:「引用参与者组合」禁用并说明(后端原话),点不发事件;没有「编辑共享组合」', () => {
    const { w } = mountBlock({ canReference: false, projectId: null })
    expect(tid(w, 'ec-src-reference').attributes('disabled')).toBeDefined()
    expect(tid(w, 'ec-src-note').text()).toContain('个人配置不能引用参与者组合')
    tid(w, 'ec-src-reference').trigger('click')
    expect(w.emitted('pick-mode')).toBeUndefined()
  })

  it('选「引用」= 只报来源(还没选组合,由父级切);引用态下候选只列含本服务的组合', async () => {
    const { w } = mountBlock()
    await tid(w, 'ec-src-reference').trigger('click')
    expect(w.emitted('pick-mode')?.[0]).toEqual(['reference'])

    const r = mountBlock({ isReference: true }).w
    expect(tid(r, 'ec-src-reference').attributes('aria-pressed')).toBe('true')
    expect(r.find('[data-testid="direct-slot"]').exists()).toBe(false)
    expect(r.findAll('[data-testid="ec-ref-combo"] option').map((o) => o.text()))
      .toEqual(['— 选择参与者组合 —', '标准组 · r6'])
    expect(r.find('[data-testid="ec-ref-detach"]').exists()).toBe(true)
    // 「编辑共享组合 ↗」去执行配置中心的「账户组合」页签(改造计划 S06:账户组合并入)
    expect(tid(r, 'ec-ref-open-combos').attributes('data-path')).toBe('/projects/7/exec-configs')
    expect(tid(r, 'ec-ref-open-combos').attributes('data-query')).toBe('{"tab":"combos"}')
  })

  it('新条目选组合(没有可比的映射)→ 直接报切换,不带覆盖', async () => {
    const { w } = mountBlock({ isReference: true })
    await tid(w, 'ec-ref-combo').setValue(1)
    expect(w.emitted('to-reference')?.[0]).toEqual([{ comboId: 1, overrides: [] }])
    expect(w.find('[data-testid="ec-ref-compare"]').exists()).toBe(false)
  })

  it('条目上已有直接映射时选组合 → 先出对比表(四种行);取消不变;确认才切、覆盖只含冲突项', async () => {
    const { w } = mountBlock({
      isReference: true,
      directRows: [
        { key: 'maker', target: 'fin-qa1' },      // 与组合相同
        { key: 'auditor', target: 'fin-qa2' },    // 冲突 → 留作覆盖
        { key: 'clerk', target: 'fin-qa1' },      // 仅本配置 → 留不住
      ],
    })
    await tid(w, 'ec-ref-combo').setValue(1)
    const cmp = tid(w, 'ec-ref-compare')
    expect(cmp.exists()).toBe(true)
    expect(tid(w, 'ec-ref-cmp-maker').text()).toContain('相同(继承)')
    expect(tid(w, 'ec-ref-cmp-auditor').text()).toContain('fin-qa2')
    expect(tid(w, 'ec-ref-cmp-auditor').text()).toContain('冲突 → 留作本配置的覆盖')
    expect(tid(w, 'ec-ref-cmp-clerk').text()).toContain('仅本配置 → 留不住')
    expect(w.find('[data-testid="ec-ref-cmp-finance"]').exists()).toBe(false)   // 两边都没有的键不出行
    expect(tid(w, 'ec-ref-compare-lost').text()).toContain('clerk')
    expect(w.emitted('to-reference')).toBeUndefined()

    // 对比期间下拉显示要切过去的那一份;取消后回到原值
    expect((tid(w, 'ec-ref-combo').element as HTMLSelectElement).value).toBe('1')
    await tid(w, 'ec-ref-switch-cancel').trigger('click')
    expect(w.find('[data-testid="ec-ref-compare"]').exists()).toBe(false)
    expect((tid(w, 'ec-ref-combo').element as HTMLSelectElement).value).toBe('')
    expect(w.emitted('to-reference')).toBeUndefined()

    await tid(w, 'ec-ref-combo').setValue(1)
    await tid(w, 'ec-ref-switch').trigger('click')
    expect(w.emitted('to-reference')?.[0])
      .toEqual([{ comboId: 1, overrides: [{ key: 'auditor', target: 'fin-qa2' }] }])
  })

  it('继承 × 覆盖:继承行只读;点「覆盖」选目标即写入;「恢复继承」删掉差异;孤立覆盖标红可删', async () => {
    const { w, holder } = mountBlock({ isReference: true, comboId: 1 })
    expect(tid(w, 'ec-ref-item-maker').text()).toContain('fin-qa1')
    expect(tid(w, 'ec-ref-item-maker').text()).toContain('继承')
    expect(tid(w, 'ec-ref-item-auditor').text()).toContain('fin-prod')

    await tid(w, 'ec-ref-override-auditor').trigger('click')
    await tid(w, 'ec-ref-target-auditor').setValue('fin-qa2')
    expect(holder.overrides).toEqual([{ key: 'auditor', target: 'fin-qa2' }])
    await flush(w)
    const row = tid(w, 'ec-ref-item-auditor').text()
    expect(row).toContain('fin-prod')      // 原值与当前值并排
    expect(row).toContain('fin-qa2')
    expect(row).toContain('本配置覆盖')
    await tid(w, 'ec-ref-restore-auditor').trigger('click')
    expect(holder.overrides).toEqual([])

    // 孤立:组合里没有的参与者上有覆盖
    holder.overrides.push({ key: 'ghost', target: 'fin-qa1' })
    await flush(w)
    expect(tid(w, 'ec-ref-item-ghost').text()).toContain('覆盖已失效')
    await tid(w, 'ec-ref-drop-ghost').trigger('click')
    expect(holder.overrides).toEqual([])
  })

  it('组合不可用 / 没有本服务 / 清单读取失败 / 加载中,各自的提示;读取失败可重试', () => {
    const gone = mountBlock({ isReference: true, comboId: 9 }).w
    expect(tid(gone, 'ec-ref-missing').text()).toContain('#9 不存在')
    expect(gone.findAll('[data-testid="ec-ref-combo"] option').map((o) => o.text()))
      .toContain('参与者组合 #9(不可用:已删除或不是本项目的组合)')

    const noSvc = mountBlock({ isReference: true, comboId: 2 }).w
    expect(tid(noSvc, 'ec-ref-no-service').text()).toContain('仓管组')
    expect(tid(noSvc, 'ec-ref-no-service').text()).toContain('全部落缺口')

    const failed = mountBlock({ isReference: true, combosState: 'error' }).w
    expect(tid(failed, 'ec-ref-combos-err').text()).toContain('读取失败')
    // 没取到清单 = 什么都不判:既不说不可用,也不冒出「组合没有参与者映射」那句
    expect(failed.text()).not.toContain('上没有参与者映射')
    tid(failed, 'ec-ref-combos-retry').trigger('click')
    expect(failed.emitted('refresh-combos')).toHaveLength(1)
    expect(tid(failed, 'ec-ref-combo').attributes('disabled')).toBeDefined()

    const loading = mountBlock({ isReference: true, combosState: 'loading' }).w
    expect(loading.find('[data-testid="ec-ref-missing"]').exists()).toBe(false)   // 没取到不判不可用
    expect(loading.text()).not.toContain('上没有参与者映射')
    expect(tid(loading, 'ec-ref-combo').attributes('disabled')).toBeDefined()
  })

  it('解除引用:转为直接配置 = 当前生效映射(组合映射 ∪ 覆盖);清空重配 = null;先列依赖', async () => {
    const { w, holder } = mountBlock({ isReference: true, comboId: 1 })
    holder.overrides.push({ key: 'auditor', target: 'fin-qa2' })
    await flush(w)
    await tid(w, 'ec-ref-detach').trigger('click')
    const box = tid(w, 'ec-ref-detach-box').text()
    expect(box).toContain('组合「标准组」')
    expect(box).toContain('继承 2 个参与者,本配置覆盖 1 个')
    expect((tid(w, 'ec-ref-detach-keep').element as HTMLInputElement).checked).toBe(true)
    await tid(w, 'ec-ref-detach-ok').trigger('click')
    expect(w.emitted('to-direct')?.[0]).toEqual([[
      { key: 'maker', target: 'fin-qa1' }, { key: 'auditor', target: 'fin-qa2' },
    ]])

    const c = mountBlock({ isReference: true, comboId: 1 }).w
    await tid(c, 'ec-ref-detach').trigger('click')
    await tid(c, 'ec-ref-detach-clear').setValue(true)
    await tid(c, 'ec-ref-detach-ok').trigger('click')
    expect(c.emitted('to-direct')?.[0]).toEqual([null])
  })

  it('组合不可用时只能清空重配(算不出生效映射);还没选组合就退回直接配置 = 只报来源', async () => {
    const gone = mountBlock({ isReference: true, comboId: 9 }).w
    await tid(gone, 'ec-ref-detach').trigger('click')
    expect(tid(gone, 'ec-ref-detach-keep').attributes('disabled')).toBeDefined()
    expect(tid(gone, 'ec-ref-detach-nokeep').text()).toContain('只能清空重配')
    expect((tid(gone, 'ec-ref-detach-clear').element as HTMLInputElement).checked).toBe(true)

    const fresh = mountBlock({ isReference: true })
    await tid(fresh.w, 'ec-src-direct').trigger('click')      // 还没选组合:直接退回
    expect(fresh.w.emitted('pick-mode')?.[0]).toEqual(['direct'])

    const bound = mountBlock({ isReference: true, comboId: 1 })
    await tid(bound.w, 'ec-src-direct').trigger('click')      // 已引用:走解除引用
    expect(bound.w.find('[data-testid="ec-ref-detach-box"]').exists()).toBe(true)
    expect(bound.w.emitted('pick-mode')).toBeUndefined()
  })

  it('已是引用、要换组合:对比表拿当前生效映射作「本条现在」', async () => {
    const { w, holder } = mountBlock({ isReference: true, comboId: 1 })
    holder.overrides.push({ key: 'maker', target: 'fin-qa2' })
    await flush(w)
    const other = comboOf(3, { name: '审核组', entries: [
      { service: 'fin-service', participants: { maker: 'fin-qa1', clerk: 'fin-qa1' } },
    ] })
    await w.setProps({ combos: [...COMBOS, other] })
    await tid(w, 'ec-ref-combo').setValue(3)
    // maker:本条现在 = 覆盖值 fin-qa2(不是组合里的 fin-qa1)→ 冲突留作覆盖;auditor 仅本配置 → 留不住;clerk 新增
    expect(tid(w, 'ec-ref-cmp-maker').text()).toContain('fin-qa2')
    expect(tid(w, 'ec-ref-cmp-maker').text()).toContain('冲突')
    expect(tid(w, 'ec-ref-cmp-auditor').text()).toContain('仅本配置')
    expect(tid(w, 'ec-ref-cmp-clerk').text()).toContain('仅组合')
    await tid(w, 'ec-ref-switch').trigger('click')
    expect(w.emitted('to-reference')?.[0])
      .toEqual([{ comboId: 3, overrides: [{ key: 'maker', target: 'fin-qa2' }] }])
  })

  it('横幅:提取后尚未关联 / 组合修订变过', () => {
    const { w } = mountBlock({
      isReference: true, comboId: 1,
      pendingNote: '组合「标准组」已创建,尚未关联 —— 保存本配置后生效',
      comboRevNote: '组合「标准组」已更新(r5 → r6)…',
    })
    expect(tid(w, 'ec-ref-pending').text()).toContain('尚未关联')
    expect(tid(w, 'ec-ref-rev-note').text()).toContain('r5 → r6')
  })
})

async function flush(w: ReturnType<typeof mount>): Promise<void> {
  await flushPromises()          // v-model 回传 → setProps → 重渲染
  await w.vm.$nextTick()
}
