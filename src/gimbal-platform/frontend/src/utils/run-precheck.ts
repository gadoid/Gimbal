/**
 * run-precheck —— 预检入参、可跑判定与执行配置选择的纯函数(单源)。
 *
 * 执行器(Runner)的队列与编排页的运行弹窗共用:预检入参与发起请求取自
 * 同一份生效上下文(2026-12-15 第二轮评审 P1-03),入参里没有的东西后端按
 * schemeId 自己读(账户组合、数据集选择、注入条目、修复状态、方案固定的
 * 执行配置)—— 所以预检的去重指纹 = 入参 + 所选方案的内容指纹。
 *
 * 第三步第二片(Q04,台账 §3.141)起多两样:方案可固定执行配置;请求可带
 * execConfigMode=project_default 明确压过固定。「这次用哪份配置」的规则在
 * 后端解析器一处(请求显式 > 方案固定 > 项目默认),这里只负责把选择器
 * 的值翻译成请求键、把回传的来源翻译成文字。
 *
 * 第三步第三片(Q05,台账 §3.152):请求可带 participantOverrides —— 请求级
 * 的「参与者 → 身份条目」临时调整,预检入参与发起请求带同一份(指纹随之
 * 变,改了调整结论重算)。
 *
 * P06 检查矩阵(页面稿 v0.43,台账 §3.171):schemeId 的保留值 default +
 * 一格结论的四态归类(matrixState)。数据源仍是批量预检本身,这里不另立
 * 判据 —— 过不过以回包的 schemeValid 为准。
 */
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { ExecConfigRow } from '@/api/execConfigs'
import type { RunConfirmOpts } from '@/composables/useRunAssembly'
import { contractFields, type ProjectEntries } from '@/utils/exec-contract'

/** 执行配置选择器的值:'' = 跟随(方案固定了用固定的那一行,否则项目默认)
 *  —— 请求不带两个键;'project_default' = 明确跟随项目默认,压过方案固定;
 *  其余 = 配置行 id(十进制串,显式选定)。 */
export type ExecChoice = string

export const EXEC_CHOICE_FOLLOW: ExecChoice = ''
export const EXEC_CHOICE_PROJECT_DEFAULT: ExecChoice = 'project_default'

/** 这个方案是否保持它自己的条件(收敛稿 §3 第 3 条):旧兼容方案(读面
 *  compatKind = compat —— 带固定配置 / 组合 / 服务绑定)进入时默认保持原条件,
 *  当前用户的工作选择不得未经确认包装成请求里的显式选择;新方案才按工作选择来。
 *  读面没有这个键(旧后端)= 按 new 看。界面一侧(展示差异、确认)在 S11。 */
export function schemeKeepsOwnConfig(
  scheme: Pick<SchemeV2, 'compatKind'> | null | undefined,
): boolean {
  return scheme?.compatKind === 'compat'
}

/** 选择器的值 → 请求键(RunRequest / PrecheckItem / 预览请求 / 取数参数同名)。
 *  两个选择键互斥(同发后端 422),'' 两个都不带。认不出的值按「跟随」处理,
 *  不发坏请求。改造计划 S05 起这是四个请求面**唯一**的转换函数:新版交互
 *  契约的标记 execConfigContract 也在这里并入(由 utils/exec-contract 的开关
 *  控制 —— 关着 = 不带、无证据链;开着 = 跟随 / 显式 / project_default 都带),
 *  调用方不必各自记得。`entries` = 场景所属项目的新入口开放状态(S15,宿主从
 *  stores/project 的 entriesOf 读);不给 = 兜底开关(部署缺省关)。 */
export function execChoiceKeys(
  choice: ExecChoice,
): Pick<RunConfirmOpts, 'execConfigId' | 'execConfigMode'> {
  if (choice === EXEC_CHOICE_PROJECT_DEFAULT) return { execConfigMode: 'project_default' }
  if (choice !== EXEC_CHOICE_FOLLOW) {
    const id = Number(choice)
    if (Number.isInteger(id) && id > 0) return { execConfigId: id }
  }
  return {}
}

export function execChoiceToRequest(
  choice: ExecChoice,
  entries?: ProjectEntries | null,
): Pick<RunConfirmOpts, 'execConfigId' | 'execConfigMode' | 'execConfigContract'> {
  return { ...execChoiceKeys(choice), ...contractFields(entries) }
}

/** 切换执行配置前的试算入参(改造计划 S09 评审项;收敛稿 §2.3):现有的预检入参只换
 *  配置的两个键,其余(调整、绑定、凭证来源、版本对)原样 —— 试算与切换后的正式预检
 *  才是同一个方案、同一份输入。跟随 / 认不出的值 = 两个键都不带(execChoiceKeys
 *  同一条规则);入参不动。契约标记与原入参同一个来源:`entries` = 那个项目的开放
 *  状态(S15,宿主给;不给 = 兜底开关)。 */
export function withExecChoice(
  item: PrecheckItem, next: ExecChoice, entries?: ProjectEntries | null,
): PrecheckItem {
  const { execConfigId: _id, execConfigMode: _mode, execConfigContract: _contract, ...rest } = item
  return { ...rest, ...execChoiceToRequest(next, entries) }
}

/** 选择器的值写成一句(切换前的确认文案用;改造计划 S09 评审项):跟随 / 跟随项目
 *  默认 / 清单里的名字(查不到按 id 点名;认不出的值按跟随说,与 execChoiceToRequest
 *  同一条规则) */
export function execChoiceName(
  choice: ExecChoice, rows: ReadonlyArray<{ id: number; name: string }> = [],
): string {
  if (choice === EXEC_CHOICE_PROJECT_DEFAULT) return '跟随项目默认'
  const id = Number(choice)
  if (choice === EXEC_CHOICE_FOLLOW || !Number.isInteger(id) || id <= 0) {
    return '跟随(方案固定了用它的,否则项目默认)'
  }
  return rows.find((c) => c.id === id)?.name ?? `配置 #${choice}`
}

/** 方案的内容指纹。不只比 revision:不能假设每条写路径都推进它(修复
 *  状态、组合重绑各有各的写法);名字这类不影响执行的变化也算「改过」。
 *  repairReason 是读时按请求者投影的,不进指纹;方案固定的执行配置(Q04)
 *  进指纹 —— 换了固定的行,预检结论要重算。 */
export function schemeSig(s: SchemeV2): string {
  return JSON.stringify([
    s.schemeId, s.revision ?? null, s.schemeUid ?? null, s.name, s.isDefault,
    s.repairStatus ?? null, s.accountComboId ?? null, s.execConfigId ?? null,
    s.serviceBindings, s.dataSetSelection, s.injectionEntryIds, s.options,
  ])
}

/** 条上所选方案的版本 = 实体 + 修订(入队 / 开窗快照里的那个)。两样都有才
 *  带:后端要求成对(只带一样 422)—— 方案编号取最小未用、修订从 1 起,只比
 *  修订拦不住「删除后同号同版重建」(2026-12-17 第六份评审 P1-01)。方案表
 *  里没有它、或读面没带实体(旧后端)= 都不带(后端不校验,旧客户端兼容) */
export function selectedVersion(
  scheme: SchemeV2 | null | undefined,
): Pick<PrecheckItem, 'expectedRevision' | 'expectedSchemeUid'> {
  return typeof scheme?.revision === 'number' && scheme.schemeUid
    ? { expectedRevision: scheme.revision, expectedSchemeUid: scheme.schemeUid }
    : {}
}

/** 预检入参 = 发起请求的同一份生效上下文。绑定空也显式带 {}:与派发「只认
 *  请求」同款;不带(缺省)后端才会按方案原值预检。执行配置的两个键来自
 *  选择器(弹窗)或启动条整批共用的那个值(执行器);方案固定的那一行不在这里
 *  —— 后端按 schemeId 自己读。 */
export function buildPrecheckItem(args: {
  scenarioId: string
  schemeId: string
  opts: RunConfirmOpts
  scheme?: SchemeV2 | null
  execConfigId?: number | null
  execConfigMode?: 'project_default' | null
  /** 场景所属项目的新入口开放状态(S15):v2 开着才带标记;不给 = 兜底开关 */
  entries?: ProjectEntries | null
}): PrecheckItem {
  const { scenarioId, schemeId, opts, scheme } = args
  // 执行配置的两个键:调用方单独给(执行器启动条的值),或已经在 opts 里
  // (弹窗的载荷带着它们)—— 同一个值,谁有听谁的
  const execId = args.execConfigId ?? opts.execConfigId ?? null
  const execMode = args.execConfigMode ?? opts.execConfigMode ?? null
  return {
    scenarioId, schemeId,
    ...(execId != null ? { execConfigId: execId } : {}),
    ...(execMode ? { execConfigMode: execMode } : {}),
    // 新版交互契约的标记(改造计划 S05):与发起请求同一个 —— 预检带了它,
    // 回包才签发 inputCredential(本项目没开 = 不带)
    ...contractFields(args.entries),
    serviceBindings: opts.serviceBindings ?? {},
    // 凭证来源恒带(个人 = 'personal',与缺省同义):执行器的预检体一直是这样,
    // 弹窗沿用同一份形状
    credentialSource: opts.credentialSource === 'project' ? 'project' : 'personal',
    ...selectedVersion(scheme),
    // 请求级的临时调整(第三步第三片):与发起请求同一份,给了才带
    ...(opts.participantOverrides?.length
      ? { participantOverrides: opts.participantOverrides.map((o) => ({ ...o })) } : {}),
  }
}

/** 派发硬门会拒的信号(与后端 run_precheck.blocking_reasons 同一组里的
 *  地址 / 标签 / 凭证池几项;配置、上下文、方案自身的问题各有自己的行)。
 *  缺槽与歧义按所选凭证池判:选了项目凭证,个人池缺什么与这次执行无关 */
export function hasGateSignals(
  p: PrecheckResult, source: 'personal' | 'project',
): boolean {
  const missing = source === 'project' ? p.projectMissingAuths : p.missingAuths
  const ambiguous = source === 'project' ? p.projectAmbiguousAuths : p.ambiguousAuths
  return p.unboundServices.length > 0 || !!p.envMixed || !!p.envUnspecified
    || (missing?.length ?? 0) > 0 || (ambiguous?.length ?? 0) > 0
    || (p.loginMissing?.length ?? 0) > 0 || (p.notCircled?.length ?? 0) > 0
}

/** 这条结论算「通过」= 发起会被放行。后端 2026-12-16 起带着硬门会拒的
 *  信号时 schemeValid 就是 false;这里再自己看一遍信号,配着旧后端(软
 *  口径:schemeValid 仍为 true)时也按未过处理 —— 发起本来就会被 409 拒,
 *  「预检通过」是误导。预检没完成(checkError)后端恒置 schemeValid=false,
 *  不另判 */
export function isRunnableResult(
  p: PrecheckResult | null | undefined, source: 'personal' | 'project',
): boolean {
  return !!p && p.schemeValid && !hasGateSignals(p, source)
}

/** 批量预检里 schemeId 的保留值(与后端 run_precheck.DEFAULT_SCHEME_ID 是同一个
 *  字符串;真实方案编号是 rs-NNN,不会相撞):= 该场景的默认方案,回包的
 *  schemeId 换成真实编号。检查矩阵用它,不必逐场景先取方案表。 */
export const DEFAULT_SCHEME_ID = 'default'

/** 检查矩阵的四态(页面稿 P06,v0.43 定稿)。 */
export type MatrixState = 'ready' | 'resource' | 'scheme' | 'incomplete'

/** 方案自身的问题:方案失效 / 待修复 / 引用失效(数据集、注入条目)/ 参与者
 *  未映射 / 身份未圈定 / 生效配置或上下文不可用。配的是后端
 *  run_precheck.blocking_reasons 里「生效配置 / 上下文 → 方案引用」那一段 */
function hasSchemeProblem(p: PrecheckResult): boolean {
  return !p.schemeFound || !!p.repairBlocked
    || p.deadDatasetIds.length > 0 || p.danglingEntryIds.length > 0
    || (p.participantGaps?.length ?? 0) > 0 || (p.notCircled?.length ?? 0) > 0
    || !!p.execConfigError || !!p.contextError
}

/** 一格的结论归哪一态。就绪 = 发起会被放行(与运行弹窗同一个判定
 *  isRunnableResult;结构预检,不代表实际登录验证成功)。其余三类按信号归:
 *  没完成(没有结论 / 场景不可读 = 无权检查 / 所选凭证池对这位执行人不适用)
 *  优先于一切;方案问题先于资源缺失(方案坏了先修方案);认不出的阻断信号
 *  一律落「未完成检查」—— 后端加了新的阻断原因时这里最坏是归错类,不会把
 *  被拦的显示成就绪。 */
export function matrixState(
  p: PrecheckResult | null | undefined, source: 'personal' | 'project',
): MatrixState {
  if (!p || p.checkError || !p.found) return 'incomplete'
  if (p.contextError?.code === 'credential_source_invalid') return 'incomplete'
  if (isRunnableResult(p, source)) return 'ready'
  if (hasSchemeProblem(p)) return 'scheme'
  if (hasGateSignals(p, source)) return 'resource'
  return 'incomplete'
}

export type ExecConfigSource = NonNullable<PrecheckResult['execConfigSource']>

/** 项目工作选择的两份清单(个人面 + 场景所属项目;与选择器的两组同名)。 */
export interface WorkingChoiceRows {
  personal?: ExecConfigRow[]
  project?: ExecConfigRow[]
}

/** 工作选择的文字(改造计划 S06;收敛稿 §2.2):跟随 =「跟随项目默认 · 项目
 *  默认配置的名字」,项目没有默认配置时如实说;显式 =「我选的配置 · 配置的
 *  名字」,两份清单里都找不到按 id 点名(已删 / 无权查看,选择器里同样留
 *  「不在清单里」的占位)。认不出的值按跟随说 —— 与 execChoiceToRequest 同一个
 *  口径(跟随只看**项目**默认配置:我的配置有默认也不算,后端不按个人默认解析)。 */
export function workingChoiceLabel(choice: ExecChoice, rows: WorkingChoiceRows = {}): string {
  const personal = rows.personal ?? []
  const project = rows.project ?? []
  const id = Number(choice)
  const follow = (): string => {
    const d = project.find((c) => c.isDefault)
    return d ? `跟随项目默认 · ${d.name}` : '跟随项目默认(项目没有默认配置)'
  }
  if (choice === EXEC_CHOICE_FOLLOW || choice === EXEC_CHOICE_PROJECT_DEFAULT) return follow()
  if (!Number.isInteger(id) || id <= 0) return follow()
  const hit = personal.find((c) => c.id === id) ?? project.find((c) => c.id === id)
  return hit ? `我选的配置 · ${hit.name}` : `我选的配置 · 配置 #${id}(不在清单里,可能已删除或无权查看)`
}

/** 「这次生效的是哪份配置、由谁定」的文字(预检结果、生效预览同形):
 *  方案固定 · X / 我的配置 · X / 项目配置 · X / 跟随项目默认 · X;
 *  行名在两份清单里找(个人面 + 场景所属项目),找不到按 id 点名;
 *  project_default 没有行 = 项目没有默认配置;null = 不带执行配置。 */
export function effectiveConfigLabel(
  source: ExecConfigSource | null | undefined,
  id: number | null | undefined,
  rows: ExecConfigRow[] = [],
): string {
  const name = (rows.find((c) => c.id === id)?.name) ?? (id != null ? `配置 #${id}` : '')
  switch (source) {
    case 'scheme': return `方案固定 · ${name}`
    case 'personal': return `我的配置 · ${name}`
    case 'project': return `项目配置 · ${name}`
    case 'project_default': return name ? `跟随项目默认 · ${name}` : '跟随项目默认(项目没有默认配置)'
    default: return '不带执行配置'
  }
}
