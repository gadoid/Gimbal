/**
 * ExecConfigPicker —— 执行配置选择器(执行器启动条与编排页运行弹窗共用;
 * 台账 §3.141)。纯展示:选项与值都由宿主给。这里核对的是「用户看到的
 * 那一项」与「发出去的那个值」对得上:
 * - 首项 = 跟随('' → 请求不带两个键);方案固定了执行配置时文案点名固定
 *   的那一行,并多出「跟随项目默认」(project_default,压过固定);
 * - 项目配置 / 我的配置分组;默认行带后缀;
 * - 选中的行不在清单里 → 留一个不可选的占位,值不被静默改写(否则「选着
 *   一个取不到的配置」会变成「跟随」,发起用的就不是用户选的那一套);
 * - 选了「跟随项目默认」之后换到没固定的方案:这一项还在(此时与「跟随」
 *   同义),下拉不显示空白;
 * - 宿主不接这次改选(切换执行配置前有确认,取消 = 保持原值;改造计划 S09 评审项):
 *   发过 update:modelValue 之后下拉的显示拨回宿主的值,宿主晚一点接了再跟过去。
 */
import { describe, it, expect } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import { EXEC_CHOICE_PROJECT_DEFAULT } from '@/utils/run-precheck'
import type { ExecConfigRow } from '@/api/execConfigs'

const row = (id: number, name: string, isDefault = false): ExecConfigRow =>
  ({ id, name, isDefault, revision: 0, systems: [] })

const PERSONAL = [row(5, '我的 SIT', true), row(6, '我的 UAT')]
const PROJECT = [row(1, '常设', true), row(2, '压测')]

function mountPicker(o: {
  modelValue?: string
  personal?: ExecConfigRow[]
  project?: ExecConfigRow[]
  pinned?: { id: number; name: string } | null
  followLabel?: string
  disabled?: boolean
  inputId?: string
} = {}) {
  let w: VueWrapper<InstanceType<typeof ExecConfigPicker>>
  w = mount(ExecConfigPicker, {
    props: {
      modelValue: o.modelValue ?? '',
      personal: o.personal ?? [],
      project: o.project ?? [],
      pinned: o.pinned ?? null,
      followLabel: o.followLabel,
      disabled: o.disabled,
      inputId: o.inputId,
      // 宿主回写 v-model(闭包在 mount 之后才拿到 w;首帧不发事件)
      'onUpdate:modelValue': (e: string) => { void w.setProps({ modelValue: e }) },
    },
  })
  return w
}
type PickerWrapper = ReturnType<typeof mountPicker>

/** 首项文案(跟随) */
function firstOptionText(w: PickerWrapper): string {
  return w.findAll('option')[0].text()
}

describe('ExecConfigPicker · 跟随项', () => {
  it('批 2:「跟随项目默认」项恒在(不依赖方案固定);首项 = followLabel', () => {
    const w = mountPicker({ personal: PERSONAL, project: PROJECT })
    const options = w.findAll('option')
    expect(options[0].attributes('value')).toBe('')
    expect(firstOptionText(w)).toBe('跟随项目默认')
    const opt = options.find((o) => o.attributes('value') === EXEC_CHOICE_PROJECT_DEFAULT)
    expect(opt?.text()).toBe('跟随项目默认')
    expect(w.get('select').element.value).toBe('')
  })

  it('宿主可改首项文案(执行器沿用「(默认链)」)', () => {
    const w = mountPicker({ followLabel: '(默认链)' })
    expect(firstOptionText(w)).toBe('(默认链)')
  })

  it('pinned prop(批 2:方案固定退役,恒 null):首项仍按 followLabel,「跟随项目默认」文案不随 pinned 变', () => {
    const w = mountPicker({ pinned: { id: 2, name: '压测' }, personal: PERSONAL, project: PROJECT })
    expect(firstOptionText(w)).toBe('跟随项目默认')
    const opt = w.findAll('option').find((o) => o.attributes('value') === EXEC_CHOICE_PROJECT_DEFAULT)
    expect(opt?.text()).toBe('跟随项目默认')
  })

  it('选了「跟随项目默认」之后换到没固定的方案:这一项还在,下拉不空白', async () => {
    const w = mountPicker({ modelValue: EXEC_CHOICE_PROJECT_DEFAULT, pinned: { id: 2, name: '压测' } })
    expect(w.get('select').element.value).toBe(EXEC_CHOICE_PROJECT_DEFAULT)
    await w.setProps({ pinned: null })
    const opt = w.findAll('option').find((o) => o.attributes('value') === EXEC_CHOICE_PROJECT_DEFAULT)
    expect(opt?.text()).toBe('跟随项目默认')
    expect(w.get('select').element.value).toBe(EXEC_CHOICE_PROJECT_DEFAULT)
  })
})

describe('ExecConfigPicker · 清单与分组', () => {
  it('项目配置 / 我的配置各一组;默认行带后缀;值是行 id', () => {
    const w = mountPicker({ personal: PERSONAL, project: PROJECT })
    const groups = w.findAll('optgroup')
    expect(groups.map((g) => g.attributes('label'))).toEqual(['项目配置', '我的配置'])
    expect(groups[0].findAll('option').map((o) => [o.attributes('value'), o.text()]))
      .toEqual([['1', '常设(项目默认)'], ['2', '压测']])
    expect(groups[1].findAll('option').map((o) => [o.attributes('value'), o.text()]))
      .toEqual([['5', '我的 SIT(默认)'], ['6', '我的 UAT']])
  })

  it('哪一份为空就不渲染哪一组', () => {
    const w = mountPicker({ personal: PERSONAL })
    expect(w.findAll('optgroup').map((g) => g.attributes('label'))).toEqual(['我的配置'])
    expect(w.findAll('option')).toHaveLength(4)   // 跟随 + 跟随项目默认 + 我的配置两行
  })
})

describe('ExecConfigPicker · 选值', () => {
  it('选某一行 → 发该行 id 的串;选「跟随项目默认」→ project_default;选首项 → ""', async () => {
    const w = mountPicker({ personal: PERSONAL, project: PROJECT, pinned: { id: 1, name: '常设' } })
    await w.get('select').setValue('6')
    expect(w.emitted('update:modelValue')?.[0]).toEqual(['6'])
    expect(w.props('modelValue')).toBe('6')
    await w.get('select').setValue(EXEC_CHOICE_PROJECT_DEFAULT)
    expect(w.emitted('update:modelValue')?.[1]).toEqual([EXEC_CHOICE_PROJECT_DEFAULT])
    await w.get('select').setValue('')
    expect(w.emitted('update:modelValue')?.[2]).toEqual([''])
    expect(w.props('modelValue')).toBe('')
  })

  it('选中的行不在清单里:不可选的占位点名它,值不被改写', () => {
    const w = mountPicker({ modelValue: '9', personal: PERSONAL, project: PROJECT })
    const ph = w.findAll('option').find((o) => o.attributes('value') === '9')
    expect(ph?.text()).toContain('配置 #9')
    expect(ph?.attributes('disabled')).toBeDefined()
    expect(w.get('select').element.value).toBe('9')
    expect(w.emitted('update:modelValue')).toBeUndefined()
  })
})

describe('ExecConfigPicker · 宿主不接这次改选(切换前的确认被取消;改造计划 S09 评审项)', () => {
  it('只发不收:发过 update:modelValue 之后显示拨回宿主的值;宿主晚一点接了 → 显示跟过去', async () => {
    const taken: string[] = []
    const w = mount(ExecConfigPicker, {
      props: {
        modelValue: '', personal: PERSONAL, project: PROJECT,
        // 宿主先不接(试算 / 确认中),只记下发了什么
        'onUpdate:modelValue': (e: string) => { taken.push(e) },
      },
    })
    await w.get('select').setValue('6')
    expect(taken).toEqual(['6'])
    expect(w.get('select').element.value).toBe('')
    expect(w.emitted('update:modelValue')).toEqual([['6']])       // 只发一次,不因拨回再发
    await w.setProps({ modelValue: '6' })
    expect(w.get('select').element.value).toBe('6')
  })

  it('宿主的值不是「跟随」:拨回的是宿主的那个值', async () => {
    const taken: string[] = []
    const w = mount(ExecConfigPicker, {
      props: {
        modelValue: '6', personal: PERSONAL, project: PROJECT,
        'onUpdate:modelValue': (e: string) => { taken.push(e) },
      },
    })
    await w.get('select').setValue('2')
    expect(taken).toEqual(['2'])
    expect(w.get('select').element.value).toBe('6')
  })
})

describe('ExecConfigPicker · 透传', () => {
  it('id / testid / disabled', () => {
    const w = mountPicker({ disabled: true, inputId: 'exec-config-picker' })
    const sel = w.get('select')
    expect(sel.attributes('id')).toBe('exec-config-picker')
    expect(sel.attributes('data-testid')).toBe('exec-config-picker')
    expect(sel.attributes('disabled')).toBeDefined()
    // id 与 testid 各自可指定(执行器启动条沿用 runner-exec-config)
    const w2 = mount(ExecConfigPicker, {
      props: { modelValue: '', inputId: 'runner-exec-config', testid: 'runner-exec-config' },
    })
    expect(w2.get('select').attributes('id')).toBe('runner-exec-config')
    expect(w2.get('select').attributes('data-testid')).toBe('runner-exec-config')
  })
})
