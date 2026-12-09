// rowActions.ts — 行菜单纯适配器:能力位 → 四段菜单项(⋯ 菜单单源)。
//
// 口径:菜单项只由后端下发的行级能力位决定(类型开关 ∧ 表 B 授权谓词 ∧
// 行状态),组件里不出现 kind / visibility / projectId 的授权性比较。
// 「复制…」只看源侧的 copy 位:复制到哪个项目由目标项目的创建门另判
// (弹窗按目标项目的 content.create 列候选)。资源态禁用(套件草稿、方案
// 未加载)走 disabled + hint,不删项。集成模板也是四段菜单
// (integrationTaskRowActions,行上与详情页头共用);其余各类行(项目令牌、
// 项目凭证、执行配置、账户组合……)的适配同此范式,在 utils/rowCaps.ts(授权
// 体系切片 2c)。
import type { IntegrationTaskCapabilities } from '@/api/integration'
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
const NO_INTEGRATION: IntegrationTaskCapabilities = {
  edit: false, unbind: false, delete: false, run: false, subscribe: false,
  fork: false, platformize: false, transfer: false, pause: false,
  unsubscribe: false, resume: false,
}

/** 能力位缺失(全局聚合列表 / 旧缓存)= 只读:仅查看类入口。 */
export function scenarioCaps(c: Partial<ScenarioCapabilities> | null | undefined): ScenarioCapabilities {
  return { ...NO_SCENARIO, ...(c ?? {}) } as ScenarioCapabilities
}
export function suiteCaps(c: Partial<SuiteCapabilities> | null | undefined): SuiteCapabilities {
  return { ...NO_SUITE, ...(c ?? {}) } as SuiteCapabilities
}
export function integrationCaps(
  c: Partial<IntegrationTaskCapabilities> | null | undefined,
): IntegrationTaskCapabilities {
  return { ...NO_INTEGRATION, ...(c ?? {}) } as IntegrationTaskCapabilities
}

/** 场景集外显的复制按钮文案(列表与详情页;菜单项同一句)。目标在弹窗里选
 *  —— 本项目、我的空间、我有创建权的协作项目 —— 所以不叫「复制到我的」:
 *  那会让人以为一定落到自己的空间,而弹窗默认选中的可能是本项目。 */
export const SUITE_COPY_LABEL = '复制…'

function publishLabel(hasPublicCopy: boolean): string {
  return hasPublicCopy ? '更新公共版' : '发布到公共库'
}

/** 「按方案导出」的方案清单状态(列表与详情页打开菜单时预取)。失败不
 *  缓存成空:失败就是失败,菜单给重试项;没有方案才说没有。 */
export interface SchemeListOptions {
  status: 'loading' | 'error' | 'ready'
  items: RowActionChild[]
}

export interface ScenarioRowActionOptions {
  hasPublicCopy: boolean
  /** 按方案导出的方案清单(打开行菜单时预取);未取到 / 加载中 / 加载失败 /
   *  没有方案 = 置灰说明 */
  schemes?: SchemeListOptions | null
}

/** 重试项的 key:方案清单加载失败时出现在「按方案导出」下面 */
export const EXPORT_SCHEME_RETRY = 'exportBySchemeRetry'

export function scenarioRowActions(
  caps: Partial<ScenarioCapabilities> | null | undefined,
  opts: ScenarioRowActionOptions,
): RowActionGroup[] {
  const c = scenarioCaps(caps)
  const schemeList = opts.schemes ?? null
  const schemeHint = !schemeList || schemeList.status === 'loading'
    ? '方案加载中…'
    : schemeList.status === 'error'
      ? '方案加载失败'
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
        // 三个运行入口说清下一步:这一下不经任何选择,直接以全部数据集发起
        // 一次验证执行(会落执行记录);要选方案 / 凭证来源去详情页的
        // 「配置运行…」,场景集的执行先过「运行前检查…」
        c.run && {
          key: 'run', label: '用全部数据集执行',
          hint: '不选方案与数据集,直接发起一次验证执行',
        },
        c.export && { key: 'export', label: '导出 JSON' },
        c.exportByScheme && {
          key: 'exportByScheme', label: '按方案导出',
          disabled: schemeHint !== undefined, hint: schemeHint,
          children: schemeHint === undefined ? schemeList!.items : undefined,
        },
        c.exportByScheme && schemeList?.status === 'error' && {
          key: EXPORT_SCHEME_RETRY, label: '重试加载方案',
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
  /** 空场景集(没有成员):运行是资源约束,置灰说明 —— 与外显按钮同一口径 */
  isEmpty?: boolean
}

/** 「运行前检查」的文案:场景集的执行先打开预检(查依赖 / 凭证 / 在途
 *  冲突),确认之后才发起;省略号表示还有下一步。 */
export const SUITE_RUN_LABEL = '运行前检查…'

export const SUITE_EMPTY_HINT = '空场景集无可执行成员'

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
        c.run && {
          key: 'run', label: SUITE_RUN_LABEL,
          disabled: !!opts.isEmpty,
          hint: opts.isEmpty ? SUITE_EMPTY_HINT : undefined,
        },
        c.copy && { key: 'copy', label: SUITE_COPY_LABEL },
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

export interface IntegrationRowActionOptions {
  /** 实例已暂停:运行段给「恢复」,否则给「暂停」—— 暂停 / 启动是两个位
   *  (上界不同),按实例状态取其一 */
  paused: boolean
  /** 本人已有一份订阅(资源态):已订阅且无须重新确认时没有「订阅」这个对象 */
  subscribed: boolean
  /** 实例停在「内容已变更 / 已转私有 · 待确认」:订阅项叫「重新确认」 */
  reconfirm: boolean
  /** 模板上绑着注册令牌:没绑就没有「解绑」这个对象(与详情页头的外显按钮
   *  同一条件)—— 只看 unbind 位的话,没绑令牌的行会多出一个点了没用的项 */
  tokenBound: boolean
  /** 本行有一项管理动作在途(暂停 / 退订 / 解绑 / 删除):这几项置灰并说明,
   *  与动作平铺在行上时的置灰同一口径;不删项 */
  busy?: boolean
}

/** 集成任务外显的复制按钮文案(公共库的行)。与场景集同一句:目标在弹窗里选。 */
export const INTEGRATION_COPY_LABEL = '复制…'

/** 管理动作在途时 ⋯ 里那几项的置灰说明 */
export const INTEGRATION_BUSY_HINT = '本行有操作进行中,稍候再试'

/** 集成模板的 ⋯ 菜单(行上与详情页头同一份登记)。四个订阅面的位说的是
 *  「我的那份订阅」;复制 / 转为平台模板 / 转移维护者只对公共模板成立;
 *  编辑是模板管理。已订阅且无须重新确认时不出「订阅」(资源态,两处的菜单
 *  同一规则)。宿主用 withoutExternal 去掉本页已外显的动作:列表行外显执行 /
 *  详情(公共库的行另把复制外显),详情页头外显执行 / 暂停 / 解绑 / 删除。 */
export function integrationTaskRowActions(
  caps: Partial<IntegrationTaskCapabilities> | null | undefined,
  opts: IntegrationRowActionOptions,
): RowActionGroup[] {
  const c = integrationCaps(caps)
  /** 管理动作在途:置灰 + 说明(授权与资源态都没变,只是这一刻不能点) */
  const gated = (item: RowActionItem): RowActionItem =>
    opts.busy ? { ...item, disabled: true, hint: INTEGRATION_BUSY_HINT } : item
  return groups(
    {
      key: 'browse',
      items: compact([
        { key: 'detail', label: '查看详情' },
        c.edit && { key: 'edit', label: '编辑…' },
      ]),
    },
    {
      key: 'reuse',
      items: compact([
        c.run && { key: 'run', label: '立即执行' },
        c.subscribe && (!opts.subscribed || opts.reconfirm) && {
          key: 'subscribe', label: opts.reconfirm ? '重新确认' : '订阅',
        },
        (c.pause || c.resume) && gated({ key: 'togglePause', label: opts.paused ? '恢复' : '暂停' }),
        c.unsubscribe && gated({ key: 'unsubscribe', label: '退订' }),
        c.fork && { key: 'copy', label: INTEGRATION_COPY_LABEL },
      ]),
    },
    {
      key: 'flow',
      items: compact([
        c.unbind && opts.tokenBound && gated({ key: 'unbind', label: '解绑令牌' }),
        c.platformize && { key: 'platformize', label: '转为平台模板' },
        c.transfer && { key: 'transfer', label: '转移维护者…' },
      ]),
    },
    {
      key: 'danger',
      items: compact([
        c.delete && gated({ key: 'delete', label: '删除', danger: true }),
      ]),
    },
  )
}

/** 菜单里去掉本页已经外显的同一动作:外显按钮与 ⋯ 不重复给同一件事;空段
 *  随之剔除,一项不剩宿主就不渲染 ⋯。 */
export function withoutExternal(
  gs: RowActionGroup[], external: string[],
): RowActionGroup[] {
  const shown = new Set(external)
  return gs
    .map((g) => ({ ...g, items: g.items.filter((i) => !shown.has(i.key)) }))
    .filter((g) => g.items.length > 0)
}

/** 菜单是否只剩「查看」一项(整段无权时 ⋯ 仍可点,只给查看)。 */
export function onlyDetail(gs: RowActionGroup[]): boolean {
  return gs.length === 1 && gs[0].items.length === 1 && gs[0].items[0].key === 'detail'
}
