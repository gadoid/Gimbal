// rowActions.ts — 行菜单纯适配器:能力位 → 四段菜单项(⋯ 菜单单源)。
//
// 口径:菜单项只由后端下发的行级能力位决定(类型开关 ∧ 表 B 授权谓词 ∧
// 行状态),组件里不出现 kind / visibility / projectId 的授权性比较。
// 「复制…」只看源侧的 copy 位:复制到哪个项目由目标项目的创建门另判
// (弹窗按目标项目的 content.create 列候选)。资源态禁用(套件草稿、方案
// 未加载)走 disabled + hint,不删项。其余各类行(项目令牌、项目凭证、
// 执行配置、账户组合……)的适配同此范式,在 utils/rowCaps.ts(授权体系
// 切片 2c)。
import type { SuiteCapabilities } from '@/api/suites'
import type { ScenarioCapabilities } from '@/types/scenario-composer'

export type ProjectKind = 'private' | 'normal' | 'public'

export interface RowActionChild {
  key: string
  label: string
  disabled?: boolean
}

export interface RowActionItem {
  key: string
  label: string
  /** 危险区红字 */
  danger?: boolean
  /** 资源约束置灰(授权为真、对象态不满足);hint 说明原因 */
  disabled?: boolean
  hint?: string
  /** 子菜单(按方案导出):有即渲染为二级;置灰时 hint 说明 */
  children?: RowActionChild[]
}

export interface RowActionGroup {
  key: 'browse' | 'reuse' | 'flow' | 'danger'
  items: RowActionItem[]
}

export function compact<T>(xs: (T | false | undefined)[]): T[] {
  return xs.filter((x): x is T => !!x)
}

function groups(...gs: RowActionGroup[]): RowActionGroup[] {
  return gs.filter((g) => g.items.length > 0)
}

const NO_SCENARIO: ScenarioCapabilities = {
  edit: false, schemes: false, run: false, export: false, exportByScheme: false,
  copy: false, share: false, promote: false, publish: false,
  unpublish: false, transfer: false, delete: false,
}
const NO_SUITE: SuiteCapabilities = {
  edit: false, run: false, copy: false, share: false, promote: false,
  publish: false, unpublish: false, transfer: false, delete: false,
}

/** 能力位缺失(全局聚合列表 / 旧缓存)= 只读:仅查看类入口。 */
export function scenarioCaps(c: Partial<ScenarioCapabilities> | null | undefined): ScenarioCapabilities {
  return { ...NO_SCENARIO, ...(c ?? {}) } as ScenarioCapabilities
}
export function suiteCaps(c: Partial<SuiteCapabilities> | null | undefined): SuiteCapabilities {
  return { ...NO_SUITE, ...(c ?? {}) } as SuiteCapabilities
}

/** 列表上外显的快捷复制按钮文案;菜单里的「复制…」带目标选择,文案不分 kind */
export const COPY_LABEL: Record<ProjectKind, string> = {
  private: '创建副本',
  normal: '复制到我的',
  public: '复制到我的',
}

function publishLabel(hasPublicCopy: boolean): string {
  return hasPublicCopy ? '更新公共版' : '发布到公共库'
}

export interface ScenarioRowActionOptions {
  hasPublicCopy: boolean
  /** 按方案导出的方案清单(打开行菜单时预取);未取到 / 加载中 = 置灰说明 */
  schemes?: { loading: boolean; items: RowActionChild[] } | null
}

export function scenarioRowActions(
  caps: Partial<ScenarioCapabilities> | null | undefined,
  opts: ScenarioRowActionOptions,
): RowActionGroup[] {
  const c = scenarioCaps(caps)
  const schemeList = opts.schemes ?? null
  const schemeHint = !schemeList
    ? '方案加载中…'
    : schemeList.loading
      ? '方案加载中…'
      : schemeList.items.length === 0 ? '该场景暂无方案' : undefined
  return groups(
    {
      key: 'browse',
      items: compact([
        { key: 'detail', label: '查看详情' },
        c.edit && { key: 'edit', label: '编辑场景' },
        c.edit && { key: 'rename', label: '重命名' },
        c.schemes && { key: 'schemes', label: '方案管理' },
      ]),
    },
    {
      key: 'reuse',
      items: compact([
        c.run && { key: 'run', label: '执行' },
        c.export && { key: 'export', label: '导出 JSON' },
        c.exportByScheme && {
          key: 'exportByScheme', label: '按方案导出',
          disabled: schemeHint !== undefined, hint: schemeHint,
          children: schemeHint === undefined ? schemeList!.items : undefined,
        },
        c.copy && { key: 'copy', label: '复制…' },
      ]),
    },
    {
      key: 'flow',
      items: compact([
        c.share && { key: 'share', label: '分享…' },
        c.promote && { key: 'promote', label: '引入到项目…' },
        c.publish && {
          key: 'publish', label: publishLabel(opts.hasPublicCopy),
        },
        c.unpublish && { key: 'unpublish', label: '下架公共版' },
        c.transfer && { key: 'transfer', label: '转移维护者…' },
      ]),
    },
    {
      key: 'danger',
      items: compact([
        c.delete && { key: 'delete', label: '删除', danger: true },
      ]),
    },
  )
}

export interface SuiteRowActionOptions {
  hasPublicCopy: boolean
  /** 草稿(画布拖入创建的占位):发布 / 分享是资源约束,置灰说明 */
  isDraft: boolean
}

export function suiteRowActions(
  caps: Partial<SuiteCapabilities> | null | undefined,
  opts: SuiteRowActionOptions,
): RowActionGroup[] {
  const c = suiteCaps(caps)
  return groups(
    {
      key: 'browse',
      items: compact([
        { key: 'detail', label: '查看 / 管理' },
        c.edit && { key: 'edit', label: '进入画布编排' },
        c.edit && { key: 'rename', label: '重命名' },
      ]),
    },
    {
      key: 'reuse',
      items: compact([
        c.run && { key: 'run', label: '执行' },
        c.copy && { key: 'copy', label: '复制…' },
      ]),
    },
    {
      key: 'flow',
      items: compact([
        c.share && {
          key: 'share', label: '分享…',
          disabled: opts.isDraft, hint: opts.isDraft ? '草稿不可分享(完成编排后可分享)' : undefined,
        },
        c.promote && {
          key: 'promote', label: '引入到项目…',
          disabled: opts.isDraft, hint: opts.isDraft ? '草稿不可引入项目(完成编排后再引入)' : undefined,
        },
        c.publish && {
          key: 'publish', label: publishLabel(opts.hasPublicCopy),
          disabled: opts.isDraft, hint: opts.isDraft ? '草稿不可发布(完成编排后可发布)' : undefined,
        },
        c.unpublish && { key: 'unpublish', label: '下架公共版' },
        c.transfer && { key: 'transfer', label: '转移维护者…' },
      ]),
    },
    {
      key: 'danger',
      items: compact([
        c.delete && { key: 'delete', label: '删除', danger: true },
      ]),
    },
  )
}

/** 菜单是否只剩「查看」一项(整段无权时 ⋯ 仍可点,只给查看)。 */
export function onlyDetail(gs: RowActionGroup[]): boolean {
  return gs.length === 1 && gs[0].items.length === 1 && gs[0].items[0].key === 'detail'
}
