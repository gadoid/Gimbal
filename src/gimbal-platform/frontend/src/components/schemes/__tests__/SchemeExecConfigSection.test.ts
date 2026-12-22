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
import type { ExecConfigRow } from '@/api/execConfigs'

const row = (id: number, name: string, isDefault = false): ExecConfigRow =>
  ({ id, name, isDefault, revision: 0, systems: [] })
const PERSONAL = [row(5, '我的 SIT', true), row(6, '我的 UAT')]
const PROJECT = [row(1, '常设', true), row(2, '压测')]

function mountSection(props: { modelValue?: number | null; projectId?: number | null; disabled?: boolean } = {}) {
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
