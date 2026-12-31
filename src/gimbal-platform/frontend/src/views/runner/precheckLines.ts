/**
 * precheckLines —— 预检结论的展示文字(纯函数,不持状态)。执行器的队列
 * 卡片与编排页的运行弹窗(第三步第二片)同一个结论条两处同文:文字里不点
 * 「右栏」—— 绑定与凭证来源在两处都是运行面板里的那一节。
 * 输入是队列条(或弹窗按面板状态现拼的同形输入)与预检结论,外加三个视图
 * 侧的出处(经 ctx 传入):这条是不是选中条、选中条的场景属哪个普通项目、
 * 执行配置行名单。次序与后端排查的先后一致(见 buildBlockingLines 的注释)。
 * 队列条上的一行事实(生效配置 / 凭证池 / 问题数,页面稿 P12)也在这里
 * (queueRowMeta),同样只读预检结论。
 */
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { ExecConfigRow } from '@/api/execConfigs'
import type { DataSetSelection } from '@/api/scenario-composer'
import type { RunConfirmOpts } from '@/composables/useRunAssembly'
import { isOrphanGap, orphanGapNote, participantGapName } from '@/utils/participants'
import { projectCredentialsUrl, scenarioSchemesUrl } from '@/utils/links'
import { effectiveConfigLabel, isRunnableResult } from '@/utils/run-precheck'

/** 文字与去处需要的那几样(执行器的队列条满足它;编排页的运行弹窗按面板
 *  状态现拼一个 —— 第三步第二片,同一个结论条两处同文)。payload 非空 =
 *  绑定是运行面板里临时改的(面板里就能解决),空 = 方案自带的;precheckCfgId =
 *  这份结论所带的显式执行配置('' = 没带)。 */
export interface PrecheckLineItem {
  scenarioId: string
  schemeId: string
  /** compatKind(改造计划 S11)可选:队列条与运行弹窗给的是整行;旧后端没有 = 按新方案看 */
  schemes: Array<Pick<SchemeV2, 'schemeId' | 'isDefault'> & Partial<Pick<SchemeV2, 'compatKind'>>>
  precheck: PrecheckResult | null
  precheckCfgId: string
  credentialSource: 'personal' | 'project'
  payload: { selection: DataSetSelection[]; opts: RunConfirmOpts } | null
}

/** 展示文字的一行(卡片上「预检未过」逐行的原因;href = 去处的链接;
 *  action = 页内动作 —— fill-participants = 打开参与者「补齐」抽屉(第三步
 *  第三片,运行弹窗里才有;链接由宿主渲染成按钮) */
export interface BlockLine {
  key: string
  text: string
  testid?: string
  href?: string | null
  link?: string
  action?: 'fill-participants'
}

/** 视图侧的三个出处:链接只指当前视图里可达的地方 */
export interface RunnerLineCtx {
  /** 这条是不是当前选中条(项目凭证登记的链接只给选中条) */
  isSelected: (item: PrecheckLineItem) => boolean
  /** 选中条的场景所属普通项目(项目凭证登记页的去处) */
  runProjectId: () => number | null
  /** 执行配置行(参与者缺口那行点名当时预检所带的配置) */
  execConfigs: () => ExecConfigRow[]
  /** 运行弹窗里带了参与者明细表(第三步第三片,可就地补齐):参与者缺口的
   *  去处先给「就地补齐」(仅本次使用),去执行配置另作长久之计。执行器的
   *  右栏没有这张表(队列条不带临时调整),不给 */
  canAdjustParticipants?: () => boolean
  /** 就地补齐是哪一种(第三步第三片):缺省 = 运行弹窗的「仅本次使用」;
   *  'debug' = 画布顶部调试条的「调试期间使用」(当前场景编辑期间保留)——
   *  同一个动作,话不一样 */
  adjustMode?: 'submission' | 'debug'
}

/** 这条选的是自建方案(右栏对它只给只读摘要:绑定与参数都改不了,
 *  能改的只有凭证来源);默认方案才可在右栏临时换绑 */
export function hasReadonlyScheme(item: PrecheckLineItem): boolean {
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  return !!scheme && !scheme.isDefault
}

/** 执行配置不可用(后端 execConfigError,码同派发面 404
 *  exec_config_not_found):这条不可跑的原因在配置不在方案。文案按当时
 *  预检所带的配置分两种 —— 显式选定的那套不可用 / 没选时项目默认行不可用
 *  (默认行没有使用权限同样拒绝,不降为无配置)。 */
export function execConfigErrorText(item: PrecheckLineItem): string {
  // 方案固定的那一行不可用(Q04):后端的话已说明原因,这里补去处 —— 重新固定
  // 或取消固定在方案工作台;弹窗里也可以直接选「跟随项目默认」绕过
  if (/方案固定/.test(item.precheck?.execConfigError?.message ?? '')) {
    return '方案固定的执行配置不可用(已不存在,或你无权使用)— 发起会被同样拒绝;去方案工作台重新固定或取消固定,或在执行配置里选「跟随项目默认」'
  }
  // 旧兼容方案(带固定 / 组合 / 服务绑定的;读面 compatKind = compat)在执行器里不套
  // 启动条的执行配置、预检不带配置键(改造计划 S11):配置不可用说的是它自己解析到的
  // 那一行(没固定 = 项目默认行)—— 既不是「选定的那套」,也不能靠在这里改选解决
  const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
  if (scheme?.compatKind === 'compat' && !item.precheckCfgId) {
    return '这条旧兼容方案按自己的条件运行,解析到的执行配置不可用(不存在或你无权使用)— 发起会被同样拒绝;去方案工作台在「兼容区」给它固定一套你有权使用的配置,或另存转为新方案(新方案才按这里选的配置解析)'
  }
  return item.precheckCfgId
    ? '选定的执行配置不可用(不存在或你无权使用)— 发起会被同样拒绝;换一套配置或改回「(默认链)」即可'
    : '项目默认执行配置不可用(你无权使用)— 发起会被同样拒绝;显式选一套你有权使用的配置即可'
}

/** 参与者待匹配(映射来源第一步起后端就在预检里带 participantGaps;执行器
 *  此前没有专门的行,落进兜底的「换一个方案就能跑」并指去方案工作台 ——
 *  第七份评审 P2-01):逐个点名「参与者 × 服务」,去处是执行配置。说法按
 *  这次生效的是哪一套分三种(Q04 后多一种)—— 显式选定的:在那套里绑;
 *  方案固定的:去工作台改固定,或显式选一套绑好了的;没选 = 项目默认配置在
 *  生效(个人默认不参与后端解析):显式选一套绑好了的,或新建一套并绑定。
 *  生效的那一行优先取预检回传的 execConfigId(后端按方案固定解析后的结果;
 *  旧后端没有这个键,退回入参里的那一行)。
 *  孤立差异(第四步第一片):缺口行带 reason = override_orphaned 的,那一格不是
 *  没绑 —— 执行配置条目引用的参与者组合里已经没有这个参与者,配置里对它的
 *  覆盖还在。「去执行配置里为「参与者 × 服务」指定条目」对它不成立(引用条目
 *  在执行配置页只读),改说怎么办;缺口全是这种时整句换成它,混着时接在
 *  后面;没有这种原因的缺口,文字与此前一字不差。 */
function participantGapLine(
  item: PrecheckLineItem, p: PrecheckResult, rejected: string, ctx: RunnerLineCtx,
): BlockLine {
  const gaps = p.participantGaps ?? []
  const who = gaps.map(participantGapName).join('、')
  const orphans = gaps.filter(isOrphanGap)
  const allOrphans = gaps.length > 0 && orphans.length === gaps.length
  const note = orphans.length
    ? orphanGapNote(orphans.map(participantGapName).join('、')) : ''
  const effectiveId = p.execConfigId != null ? p.execConfigId
    : (item.precheckCfgId ? Number(item.precheckCfgId) : null)
  const mine = effectiveId != null
    ? ctx.execConfigs().find((c) => c.id === effectiveId)?.name ?? ''
    : ''
  const byScheme = p.execConfigSource === 'scheme'
  // 运行弹窗里能就地补齐(第三步第三片):先给页内动作 —— 「仅本次使用」顶上,
  // 长久的绑定仍去执行配置(去处的链接照旧给)
  const where = byScheme ? scenarioSchemesUrl(item.scenarioId, item.schemeId) : '/profile/exec-configs'
  const goLabel = byScheme ? '去方案工作台改固定 ↗'
    : (mine ? '去这套配置里绑定 ↗' : '去我的执行配置 ↗')
  if (ctx.canAdjustParticipants?.()) {
    const adjust = ctx.adjustMode === 'debug'
      ? '就地补齐(调试期间使用,不改执行配置、不写入场景)'
      : '在「参与者」里就地补齐(仅本次使用,不改执行配置)'
    const longTerm = '或去执行配置里为「参与者 × 服务」指定条目'
    return {
      key: 'participants', testid: 'runner-participant-gaps',
      text: allOrphans
        ? `${gaps.length} 个参与者还没有匹配身份条目:${who}${rejected} —— ${adjust};${note}`
        : `${gaps.length} 个参与者还没有匹配身份条目:${who}${rejected} —— ${adjust},${longTerm}`
          + (note ? `;${note}` : ''),
      href: where, link: goLabel, action: 'fill-participants',
    }
  }
  const head = mine && byScheme
    ? `${gaps.length} 个参与者在方案固定的执行配置「${mine}」里还没有匹配身份条目:${who}${rejected}`
    : mine
      ? `${gaps.length} 个参与者在执行配置「${mine}」里还没有匹配身份条目:${who}${rejected}`
      : `${gaps.length} 个参与者还没有匹配身份条目:${who}${rejected}`
  const tail = mine && byScheme
    ? '去方案工作台改固定(或取消固定),或显式选一套绑好了的执行配置'
    : mine
      ? '在这套配置里为「参与者 × 服务」指定条目'
      : '没显式选配置时用的是项目默认配置 —— 显式选一套绑好了的执行配置,或新建一套并绑定(项目默认配置要项目管理员改)'
  return {
    key: 'participants', testid: 'runner-participant-gaps',
    text: allOrphans
      ? `${head};${note}`
      : `${head};${tail}${note ? `;${note}` : ''}`,
    href: where, link: goLabel,
  }
}

/** 生效上下文不可用(预检 contextError,码同派发面 409):按码说清是哪一处的
 *  选择不成立、去哪改 —— 都不是「方案跑不了」。后端 message 只点名到哪个
 *  别名 / 哪条规则,去处由这里补。绑定分两种:payload 为空 = 绑定是方案
 *  自带的(读方案不洗已删的别名条目,只剥退役字段),右栏临时改绑能发起,
 *  要改方案本身得去方案工作台;payload 非空 = 右栏临时换的,改右栏。 */
export function contextErrorText(item: PrecheckLineItem): string {
  const err = item.precheck?.contextError
  if (!err) return ''
  const rejected = ' — 发起会被同样拒绝'
  if (err.code === 'binding_alias_unknown' || err.code === 'binding_alias_mismatch') {
    const what = err.message ?? `服务 ${err.service} 的别名 ${err.alias}`
    return item.payload
      ? `这里改的绑定无效:${what}${rejected};在「用户与服务」改绑,或改回「用服务键本身」`
      : `方案里的绑定已失效:${what}${rejected};在「用户与服务」临时改绑即可发起,要改方案本身去方案工作台`
  }
  if (err.code === 'identity_combo_missing') {
    return `方案绑定的账户组合已不存在${rejected};去方案工作台重新绑定组合`
  }
  if (err.code === 'credential_source_invalid') {
    return `项目凭证用不了:${err.message ?? '执行人不是场景所属普通项目的成员'}${rejected};把凭证来源改回「个人凭证」`
  }
  if (err.code === 'participant_label_conflict' || err.code === 'participant_binding_stale') {
    // 后端的话已经说清是哪个标签 / 哪条绑定、该改名还是重新绑定(participants
    // .clash_message / stale_message);这里只补「发起会被同样拒绝」,去处见
    // contextErrorFixHref(绑定失效 → 执行配置;撞名两边都可改,不给链接)
    const fallback = err.code === 'participant_label_conflict'
      ? `参与者标签与登记的身份条目同名:${err.labels?.join('、') ?? ''}`
      : '执行配置里的参与者绑定已失效'
    return `${err.message ?? fallback}${rejected}`
  }
  if (err.code === 'participant_override_invalid') {
    // 请求级的临时调整不合法(第三步第三片):后端的话点名了是哪一项、哪一条
    // (participants.override_message 等);这里补「怎么办」—— 恢复这一项,或换
    // 一个条目。场景在选完之后被改过(声明变了 / 步骤不再引用)也落在这里
    const what: Record<string, string> = {
      undeclared: '这一项临时调整对不上场景里的参与者(场景可能改过)',
      duplicate: '同一个参与者临时调整了两次、指向不同的条目',
      unreferenced: '调整的参与者没有被任何步骤引用,调整不生效(场景可能改过)',
      target: '临时指定的身份条目不可用',
    }
    return `${what[err.reason ?? ''] ?? '临时调整不合法'}:${err.message ?? ''}${rejected}`
      + ';换一个身份条目,或恢复为执行配置的映射'
  }
  if (err.code === 'exec_config_combo_unusable') {
    // 执行配置条目引用的参与者组合用不了(第四步第一片):后端的话点名了哪套
    // 配置、哪个服务、哪份组合、为什么、怎么办;这里只补「发起会被同样拒绝」
    // —— 这不是绑定 / 凭证来源的事,不接那句尾巴。去处见 contextErrorFixHref
    return `${err.message ?? '执行配置引用的参与者组合用不了'}${rejected}`
  }
  if (err.code === 'scheme_revision_conflict') {
    // 面板手里的方案是打开时的那一份(执行器 = 入队时的快照,弹窗 = 开窗时
    // 取的表):两处都有「刷新方案」键,文字不点「入队」
    if (err.schemeRecreated) {
      return '方案被删除后重建了(编号相同,不是你看到的那个方案)—— 手里这份是重建前的,发起会被同样拒绝;点「刷新方案」换成重建后的再启动'
    }
    const versions = err.expectedRevision != null && err.currentRevision != null
      ? `(你看到的是第 ${err.expectedRevision} 版,现在是第 ${err.currentRevision} 版)` : ''
    return `方案在别处改过${versions} —— 手里这份是改前的,发起会被同样拒绝;点「刷新方案」换成最新的再启动`
  }
  return `生效执行上下文不可用:${err.message ?? err.code}${rejected};检查绑定与凭证来源`
}

/** 上下文不可用时那条链接的落点与文字(运行面板里能改的不给):组合缺失 → 该
 *  场景的方案工作台;方案自带的绑定失效 → 直达这个方案;参与者绑定失效 /
 *  条目引用的参与者组合用不了 → 执行配置(个人配置页;项目默认配置的绑定要
 *  项目管理员改,那里进不去,实际的做法是显式选 / 新建一套自己的配置);临时
 *  调整不合法 → 页内「恢复」(contextErrorRestoresOverrides) */
export function contextErrorFixHref(item: PrecheckLineItem): string | null {
  const err = item.precheck?.contextError
  if (!err) return null
  if (err.code === 'identity_combo_missing') return scenarioSchemesUrl(item.scenarioId)
  if (err.code === 'participant_binding_stale' || err.code === 'exec_config_combo_unusable') {
    return '/profile/exec-configs'
  }
  // 临时调整不合法:页内动作(恢复),不给外链
  if (err.code === 'participant_override_invalid') return null
  const binding = err.code === 'binding_alias_unknown' || err.code === 'binding_alias_mismatch'
  return binding && !item.payload ? scenarioSchemesUrl(item.scenarioId, item.schemeId) : null
}

export function contextErrorFixLabel(item: PrecheckLineItem): string {
  const code = item.precheck?.contextError?.code
  if (code === 'identity_combo_missing') return '去方案工作台重新绑定组合 ↗'
  if (code === 'participant_binding_stale') return '去执行配置里重新绑定 ↗'
  if (code === 'exec_config_combo_unusable') return '去执行配置里改这一条 ↗'
  return '去方案工作台改方案的绑定 ↗'
}

/** 临时调整不合法那一行的页内动作:恢复全部临时调整(运行弹窗里有调整时
 *  面板据此渲染按钮;与 contextErrorFixHref 互斥 —— 这个码不给外链) */
export function contextErrorRestoresOverrides(item: PrecheckLineItem): boolean {
  return item.precheck?.contextError?.code === 'participant_override_invalid'
}

/** 未过原因逐行(上下文 / 配置两类错误另有专门的两行,不在这里)。次序与
 *  后端排查的先后一致:场景与方案本体 → 方案引用 → 地址 → 凭证池 → 标签 */
export function buildBlockingLines(item: PrecheckLineItem, ctx: RunnerLineCtx): BlockLine[] {
  const p = item.precheck
  if (!p) return []
  const project = item.credentialSource === 'project'
  const rejected = ' — 发起会被拦(409)'
  const fix = '去方案工作台修复 ↗'
  const out: BlockLine[] = []
  if (!p.found) out.push({ key: 'found', text: '场景不可读或已不存在。' })
  if (!p.schemeFound) out.push({ key: 'scheme-gone', text: '方案已被删除。' })
  if (p.repairBlocked) {
    out.push({
      key: 'repair', text: `方案待修复:${p.repairReason ?? '组合依赖受阻'}${rejected};`,
      href: scenarioSchemesUrl(item.scenarioId, item.schemeId), link: fix,
    })
  }
  if (p.deadDatasetIds.length) {
    out.push({
      key: 'dead-ds', text: `数据集 ${p.deadDatasetIds.join('、')} 已删除;换一个方案就能跑`,
      href: scenarioSchemesUrl(item.scenarioId), link: fix,
    })
  }
  if (p.danglingEntryIds.length) {
    out.push({
      key: 'dangling', text: `${p.danglingEntryIds.length} 条注入条目悬空;换一个方案就能跑`,
      href: scenarioSchemesUrl(item.scenarioId), link: fix,
    })
  }
  if (p.unboundServices.length) {
    // 去处按方案类型分:自建方案的绑定在运行面板里是只读摘要,要改得去
    // 方案工作台;默认方案才能在面板里选条目。地址由部署表按标签给出
    const readonly = hasReadonlyScheme(item)
    out.push({
      key: 'unbound', testid: 'runner-unbound',
      text: `${p.unboundServices.length} 条服务的地址未落点:${p.unboundServices.join('、')}(没绑身份条目,或该标签没有部署地址)${rejected};`
        + (readonly
          ? '自建方案的绑定只读:去方案工作台给方案绑身份条目,或换回默认方案临时绑'
          : '在「用户与服务」给服务选一个身份条目')
        + ',或去服务注册补部署地址',
      href: readonly ? scenarioSchemesUrl(item.scenarioId, item.schemeId) : null,
      link: readonly ? '方案工作台 ↗' : undefined,
    })
  }
  const missing = (project ? p.projectMissingAuths : p.missingAuths) ?? []
  if (missing.length) {
    out.push({
      key: project ? 'project-missing' : 'missing',
      testid: project ? 'runner-project-missing' : 'runner-missing-auths',
      text: (project
        ? `项目凭证池未登记:${missing.join('、')}${rejected};请项目管理员登记,或把凭证来源改回个人`
        : `凭证条目未装载:${missing.join('、')}${rejected};`
          + (p.projectMissingAuths != null && !p.projectMissingAuths.length
            ? '项目凭证已覆盖 — 在右侧切「项目凭证」即可' : '去「我的凭证」登记账户')
          + (p.envUnspecified ? ';若全数未装载,根因多是标签不可解析(见下)' : '')),
      href: project && ctx.isSelected(item) && ctx.runProjectId() != null
        ? projectCredentialsUrl(ctx.runProjectId()!) : null,
      link: '去项目凭证登记 ↗',
    })
  }
  const ambiguous = (project ? p.projectAmbiguousAuths : p.ambiguousAuths) ?? []
  if (ambiguous.length) {
    out.push({
      key: 'ambiguous', testid: 'runner-ambiguous-auths',
      text: `身份条目命中多候选账户(同引用多行且无同标签唯一命中):${ambiguous.join('、')}${rejected};请调整条目环境标签或清理同名账户;`,
    })
  }
  if (p.loginMissing?.length) {
    out.push({
      key: 'login', testid: 'runner-login-missing',
      text: `账户已装载,但所属「系统 × 标签」的实例未配登录口:${p.loginMissing.map((m) => `${m.alias}(系统 ${m.system} × 标签#${m.envId})`).join('、')}${rejected};去实例配置维护登录地址`,
    })
  }
  if (p.notCircled?.length) {
    out.push({
      key: 'not-circled', testid: 'runner-not-circled',
      text: `身份条目不在执行配置的圈定范围里:${p.notCircled.join('、')}${rejected};换一套执行配置,或去改配置的圈定`,
    })
  }
  if (p.participantGaps?.length) out.push(participantGapLine(item, p, rejected, ctx))
  if (p.envMixed) {
    // 冲突定位(P06 第一片):带坐标就逐条点名 条目(系统) → 标签;
    // 环境名查无(envName=null)回退 标签#id —— 一行说清谁和谁不一致
    const detail = (p.envConflicts ?? []).map((c) =>
      `${c.alias}${c.system ? `(${c.system})` : ''} → ${c.envName ?? `标签#${c.envId}`}`,
    ).join('、')
    out.push({
      key: 'env-mixed', testid: 'runner-env-mixed',
      text: `身份条目的环境标签不一致(混拼)${detail ? `:${detail}` : ''} — 发起会被拦(409);`,
      href: '/service-admin', link: '去「服务注册」统一条目标签 ↗',
    })
  }
  if (p.envUnspecified) {
    out.push({
      key: 'env-unspecified', testid: 'runner-env-unspecified',
      text: '执行标签不可解析:条目标签 > 项目默认 > 平台默认 均未命中 — 发起会被拦(409);给身份条目设置标签,或建/设默认环境',
    })
  }
  return out
}

/** 生效的是本项目的执行配置行(项目默认 / 显式的项目配置)时,参与者有关的
 *  去处改成直达那一行的编辑器 —— 共用编辑器的项目变体(P05 切片二),项目
 *  管理员在那里就能补「参与者 × 服务」的映射。其余来源(方案固定 / 个人
 *  配置 / 没有行)与不在项目里的场合返回 null,调用方保持原来的去处。 */
export function projectExecConfigHref(
  item: PrecheckLineItem, projectId: number | null,
): string | null {
  const p = item.precheck
  const id = p?.execConfigId
  if (projectId == null || id == null) return null
  const src = p?.execConfigSource
  if (src !== 'project_default' && src !== 'project') return null
  return `/profile/exec-configs?projectId=${projectId}&configId=${id}`
}

/** 一条结论的全部原因,逐行(检查矩阵的格子展开用,P06;台账 §3.171)。与
 *  执行器卡片、运行弹窗同文同去处:没完成 / 上下文 / 配置三类各有专门的一行
 *  (Runner.vue 里是模板里的三分支,这里收成一份),其余与 buildBlockingLines
 *  逐行相同。矩阵没有页内动作(就地补齐参与者 / 选执行配置):配置不可用的
 *  去处是执行配置页,参与者有关的两处在生效配置属于本项目时直达那一行
 *  (projectExecConfigHref)。未过却一行都列不出时给执行器那句兜底,不留
 *  空白的格子。 */
export function precheckReasonLines(item: PrecheckLineItem, ctx: RunnerLineCtx): BlockLine[] {
  const p = item.precheck
  if (!p) return [{ key: 'no-result', text: '还没有结论 —— 重新检查。' }]
  if (p.checkError) {
    return [{
      key: 'check-error', testid: 'reason-check-error',
      text: `预检没完成:${p.checkError.message ?? '部署地址查询失败'} —— 没有结论;不是配置问题,稍后重新检查`,
    }]
  }
  if (!p.found) {
    return [{
      key: 'found', testid: 'reason-not-found',
      text: '场景不可读或已不存在 —— 你没有权限检查这个场景(或它已被移走)。',
    }]
  }
  const projectCfg = projectExecConfigHref(item, ctx.runProjectId())
  const goProjectCfg = '去项目的这套配置里绑定 ↗'
  if (p.contextError) {
    // 矩阵里没有「凭证来源」选择器:这一格按「没完成」说,不给「改回个人凭证」
    if (p.contextError.code === 'credential_source_invalid') {
      return [{
        key: 'credential-source', testid: 'reason-credential-source',
        text: `项目凭证对这位执行人不适用:${p.contextError.message ?? '执行人不是场景所属普通项目的成员'} —— 这一格没有结论`,
      }]
    }
    // 绑定失效 / 条目引用的参与者组合用不了:要改的都是执行配置里这一行 ——
    // 生效配置属于本项目时直达那一行
    const stale = p.contextError.code === 'participant_binding_stale'
    const comboBad = p.contextError.code === 'exec_config_combo_unusable'
    return [{
      key: 'context', testid: 'reason-context-error',
      text: contextErrorText(item),
      href: (stale || comboBad) && projectCfg ? projectCfg : contextErrorFixHref(item),
      link: (stale || comboBad) && projectCfg
        ? (comboBad ? '去这套配置里改这一条 ↗' : goProjectCfg) : contextErrorFixLabel(item),
    }]
  }
  if (p.execConfigError) {
    return [{
      key: 'exec-config', testid: 'reason-exec-config-error',
      text: execConfigErrorText(item), href: '/profile/exec-configs', link: '去执行配置 ↗',
    }]
  }
  const lines = buildBlockingLines(item, ctx)
  if (!lines.length) {
    return [{
      key: 'fallback', text: '这个方案跑不了,换一个方案就能跑。',
      href: scenarioSchemesUrl(item.scenarioId), link: '去方案工作台修复 ↗',
    }]
  }
  return lines.map((line) => line.key === 'participants' && projectCfg
    ? { ...line, href: projectCfg, link: goProjectCfg }
    : line)
}

/** 队列条上的一行事实(页面稿 P12;第五步 5-4):生效配置、实际凭证池、问题数 */
export interface QueueRowMeta {
  /** 这条实际生效的那一行、由谁定(effectiveConfigLabel 的写法);
   *  '—' = 还没有结论;'不可用' = 配置加载不了(execConfigError) */
  config: string
  /** 这次的凭证来源(执行级的选择,在右栏改) */
  pool: '个人' | '项目'
  /** 阻断这条发起的原因行数,能跑 = 0;null = 没有结论 */
  problems: number | null
}

/** 队列条上的一行事实(页面稿 P12「队列每行显示生效配置、实际池和问题数」)。
 *  数据都是这条的批量预检结果里已有的,不另发请求 —— 整批共用的执行配置下拉
 *  留在启动条,每行回显这一条实际生效的那一行:后端回传的「哪一行、由谁定」
 *  (方案固定 / 我的 / 项目 / 跟随项目默认),行名在两份清单里找。
 *  问题数 = 阻断这条发起的原因行数(与检查矩阵的 precheckReasonLines 同一份),
 *  能跑 = 0;没有结论(预检中 / 没应答 / 没完成 / 场景不可读)不是「问题」:
 *  没有结论的两样都写「—」;场景不可读时其余字段无意义,配置也写「—」。
 *  配置不可用时后端不带行与来源 —— 如实写「不可用」,不落成「不带执行配置」。 */
export function queueRowMeta(
  item: PrecheckLineItem & { prechecking: boolean }, ctx: RunnerLineCtx,
): QueueRowMeta {
  const p = item.precheck
  // 没有结论:预检中 / 没应答;没完成(checkError)= 有回包但没有结论
  const noResult = item.prechecking || !p || !!p.checkError
  // 场景不可读:其余字段无意义(后端的约定)
  const notFound = !!p && !p.found
  let config = '—'
  if (p && !noResult && !notFound) {
    config = p.execConfigError
      ? '不可用'
      : effectiveConfigLabel(p.execConfigSource, p.execConfigId, ctx.execConfigs())
  }
  return {
    config,
    pool: item.credentialSource === 'project' ? '项目' : '个人',
    problems: noResult
      ? null
      : isRunnableResult(p, item.credentialSource) ? 0 : precheckReasonLines(item, ctx).length,
  }
}
