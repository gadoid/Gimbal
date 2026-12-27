/**
 * SchemeExecConfigSection —— 方案工作台的「固定执行配置」(第三步第二片 Q04;
 * 台账 §3.141)。核对「看到的选项」与「写进方案的值」对得上:
 * - 首项「不固定（跟项目默认）」= null;没有「压过固定」那一项(那是运行时的事);
 * - 清单 = 本人的个人配置 + 场景所属项目的项目配置;没有项目只列个人配置;
 * - 选中的行不在清单里 → 占位点名、值不被改写(清单没取到也不能把固定弄丢);
 * - 清单取不到不炸(占位按 id 点名)。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SchemeExecConfigSection from '@/components/schemes/SchemeExecConfigSection.vue'
import * as execConfigs from '@/api/execConfigs'
import * as projectsApi from '@/api/projects'
import type { ExecConfigRow } from '@/api/execConfigs'

const row = (id: number, name: string, isDefault = false): ExecConfigRow =>
  ({ id, name, isDefault, revision: 0, systems: [] })
const PERSONAL = [row(5, '我的 SIT', true), row(6, '我的 UAT')]
const PROJECT = [row(1, '常设', true), row(2, '压测')]

function mountSection(props: {
  modelValue?: number | null; projectId?: number | null
  shared?: boolean; disabled?: boolean
} = {}) {
  return mount(SchemeExecConfigSection, {
    props: { modelValue: null, ...props },
  })
}
const select = (w: ReturnType<typeof mount>) =>
  w.get('[data-testid="scheme-exec-config"]')
const selectEl = (w: ReturnType<typeof mount>) => select(w).element as HTMLSelectElement

beforeEach(() => {
  vi.spyOn(execConfigs, 'listExecConfigs').mockReset()
  vi.spyOn(execConfigs, 'listProjectExecConfigs').mockReset()
  vi.spyOn(execConfigs, 'listExecConfigs').mockResolvedValue(PERSONAL)
  vi.spyOn(execConfigs, 'listProjectExecConfigs').mockResolvedValue(PROJECT)
})

describe('SchemeExecConfigSection · 选项与取数', () => {
  it('首项「不固定（跟项目默认）」;清单 = 个人配置 + 本项目的项目配置;两份各取一次', async () => {
    const w = mountSection({ modelValue: null, projectId: 7 })
    await flushPromises()
    const options = w.findAll('option')
    expect(options[0].text()).toBe('不固定（跟项目默认）')
    expect(selectEl(w).value).toBe('')
    expect(w.findAll('optgroup').map((g) => g.attributes('label'))).toEqual(['项目配置', '我的配置'])
    expect(w.text()).not.toContain('不用方案固定的配置')       // 压过固定是运行弹窗的事
    expect(execConfigs.listExecConfigs).toHaveBeenCalledTimes(1)
    expect(execConfigs.listProjectExecConfigs).toHaveBeenCalledTimes(1)
    expect(execConfigs.listProjectExecConfigs).toHaveBeenCalledWith(7)
  })

  it('没有项目(私有场景):只列个人配置,不调项目面', async () => {
    const w = mountSection({ modelValue: null, projectId: null })
    await flushPromises()
    expect(w.findAll('optgroup').map((g) => g.attributes('label'))).toEqual(['我的配置'])
    expect(execConfigs.listProjectExecConfigs).not.toHaveBeenCalled()
  })

  it('清单取不到:不炸,固定的那一行按 id 点名(值不丢)', async () => {
    vi.mocked(execConfigs.listExecConfigs).mockRejectedValue(new Error('network'))
    vi.mocked(execConfigs.listProjectExecConfigs).mockRejectedValue(new Error('403'))
    const w = mountSection({ modelValue: 9, projectId: 7 })
    await flushPromises()
    const ph = w.findAll('option').find((o) => o.attributes('value') === '9')
    expect(ph?.text()).toContain('配置 #9')
    expect(selectEl(w).value).toBe('9')
    expect(w.emitted('update:modelValue')).toBeUndefined()
  })

  it('换项目 → 重取清单', async () => {
    const w = mountSection({ modelValue: null, projectId: 7 })
    await flushPromises()
    await w.setProps({ projectId: 8 })
    await flushPromises()
    expect(execConfigs.listProjectExecConfigs).toHaveBeenLastCalledWith(8)
    expect(execConfigs.listProjectExecConfigs).toHaveBeenCalledTimes(2)
  })
})

describe('SchemeExecConfigSection · 写回方案的值', () => {
  it('选一行 → 发该行 id;选回首项 → 发 null(= 取消固定)', async () => {
    const w = mountSection({ modelValue: null, projectId: 7 })
    await flushPromises()
    await select(w).setValue('2')
    expect(w.emitted('update:modelValue')?.at(-1)).toEqual([2])
    await w.setProps({ modelValue: 2 })
    expect(selectEl(w).value).toBe('2')
    await select(w).setValue('')
    expect(w.emitted('update:modelValue')?.at(-1)).toEqual([null])
  })

  it('方案已固定:起初就选在那一行', async () => {
    const w = mountSection({ modelValue: 5, projectId: 7 })
    await flushPromises()
    expect(selectEl(w).value).toBe('5')
    expect(w.emitted('update:modelValue')).toBeUndefined()        // 没动过不发(不把方案弄脏)
  })

  it('disabled 透传(只读态)', async () => {
    const w = mountSection({ modelValue: null, disabled: true })
    await flushPromises()
    expect(select(w).attributes('disabled')).toBeDefined()
  })
})

describe('SchemeExecConfigSection · 共享方案固定个人配置的提示(Q05 v0.43 ⑤,P05 切片一)', () => {
  it('方案属项目且固定的是个人行:提示「其他执行人可能无法使用」并给出项目档路径', async () => {
    const w = mountSection({ modelValue: 5, projectId: 7, shared: true })   // 5 = PERSONAL 的「我的 SIT」
    await flushPromises()
    const warn = w.find('[data-testid="scheme-pin-personal-warn"]')
    expect(warn.exists()).toBe(true)
    // 与后端行为一致(评审整改 P2-05):固定的个人配置对别的执行人按不存在
    // 处理 —— 预检与派发都拒(exec_config_not_found),不是「各自落到自己的默认」
    expect(warn.text()).toContain('会被拒绝')
    expect(warn.text()).toContain('另存为项目配置')
    expect(warn.text()).not.toContain('落到自己的默认')
    w.unmount()
  })

  it('固定的是项目行 / 没有项目 / 不固定:都不提示', async () => {
    const a = mountSection({ modelValue: 1, projectId: 7, shared: true })   // 1 = PROJECT 的行
    await flushPromises()
    expect(a.find('[data-testid="scheme-pin-personal-warn"]').exists()).toBe(false)
    a.unmount()

    const b = mountSection({ modelValue: 5, projectId: null }) // 没有项目:只有自己用
    await flushPromises()
    expect(b.find('[data-testid="scheme-pin-personal-warn"]').exists()).toBe(false)
    b.unmount()

    const c = mountSection({ modelValue: null, projectId: 7 }) // 不固定
    await flushPromises()
    expect(c.find('[data-testid="scheme-pin-personal-warn"]').exists()).toBe(false)
    c.unmount()
  })
})

describe('SchemeExecConfigSection · 「共享」由宿主按项目种类传入(自评审整改,台账 §3.169)', () => {
  it('不共享(私有空间 —— 个人场景的缺省归属):固定个人配置是常态,不提示', async () => {
    const w = mountSection({ modelValue: 5, projectId: 7, shared: false })
    await flushPromises()
    expect(w.find('[data-testid="scheme-pin-personal-warn"]').exists()).toBe(false)
    w.unmount()
  })

  it('宿主还没传(shared 缺省):不提示;也不自己发请求取项目种类', async () => {
    const getCtx = vi.spyOn(projectsApi, 'getProjectContext')
    const w = mountSection({ modelValue: 5, projectId: 7 })
    await flushPromises()
    expect(w.find('[data-testid="scheme-pin-personal-warn"]').exists()).toBe(false)
    // 种类由宿主的工作台上下文传下来(它已取过一次);这里再取会重复请求,
    // 还会吃掉「上下文晚回来」那类一次性桩
    expect(getCtx).not.toHaveBeenCalled()
    w.unmount()
  })
})
