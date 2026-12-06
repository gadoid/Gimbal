/**
 * 列表骨架里独占一块的状态块居中(空态 / 加载态 / 错误态)。
 *
 * 垂直居中一直由 .list-frame__state 的 margin-block 负责;水平居中在同一个
 * 规则里。此前项目里场景 / 场景集 / 集成任务 / 账户组合 / 成员等页签的空态块
 * 只挂了不带排版的类(empty-cta / empty-note / hint),文案贴左,而个人中心
 * 同一类空态早已居中。自带排版的状态块(带图标列的 Alert)不跟着居中。
 *
 * jsdom 不套样式:这里钉的是样式源码,以及各页签的空态块确实挂在
 * .list-frame__state 上(摘掉这个类就回到贴左)。
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const here = path.dirname(fileURLToPath(import.meta.url))
const frontend = path.resolve(here, '../../..')
const read = (rel: string) => readFileSync(path.resolve(frontend, rel), 'utf8')

const lib = read('src/styles/scenario-lib.css')

describe('.list-frame__state:滑轨体内独占的状态块两个方向都居中', () => {
  const rule = lib.match(/\n\.list-frame__state \{([^}]*)\}/)?.[1] ?? ''

  it('规则里同时有垂直居中(margin-block)与水平居中(text-align)', () => {
    expect(rule).toContain('margin-block: auto')
    expect(rule).toContain('text-align: center')
  })

  it('带图标列的 Alert 不跟着居中', () => {
    expect(lib).toMatch(/\.list-frame__state\[role="alert"\] \{ text-align: left; \}/)
  })
})

describe('项目内各页签的空态块都挂在 .list-frame__state 上', () => {
  it.each([
    ['场景', 'src/components/project/ProjectScenariosTab.vue'],
    ['场景集', 'src/components/project/modules/SuitesModule.vue'],
    ['集成任务', 'src/components/project/modules/IntegrationsModule.vue'],
    ['账户组合', 'src/components/project/modules/AccountCombosModule.vue'],
    ['成员', 'src/components/project/ProjectMembersPanel.vue'],
    ['令牌', 'src/components/project/ProjectTokensPanel.vue'],
    ['加入申请(晋升)', 'src/components/project/PromotionsPanel.vue'],
  ])('%s', (_label, file) => {
    expect(read(file)).toContain('list-frame__state')
  })

  it('执行配置不在列表骨架里:空态块自带居中(xc-state)', () => {
    const src = read('src/components/project/modules/ExecConfigsModule.vue')
    expect(src).toMatch(/class="hint xc-state" data-testid="prj-xc-empty"/)
    expect(src).toMatch(/\.xc-state \{[^}]*text-align: center/)
  })
})
