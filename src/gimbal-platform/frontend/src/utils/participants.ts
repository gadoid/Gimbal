/**
 * participants.ts — 参与者声明的纯函数(映射来源第二步第二片,2026-12-20;
 * 后端 services/participants.py 的前端镜像,台账 §3.127)。
 *
 * 声明住在场景的 config.participants:
 *   [{ key: 'creator', display: '制单人', services: { 'fin.order': 'p-creator-fin-order' } }]
 * 键 = 人可读的稳定短名;标签 = 「参与者 × 服务」各一个,步骤的请求头里写
 * ${auth.<标签>.token};标签落到哪个身份条目由执行配置的参与者绑定决定。
 *
 * 这里只做本地形态校验与标签的预生成,规则与后端同一份 —— 保存面仍由后端
 * check_and_normalize 把关(场景内标签撞名、与登记的身份条目撞名、步骤与
 * 标签的服务对不上、数量上限),页面不替它放行,也不缓存它的结论。
 */
import type { ScenarioParticipant } from '@/types/plate'
import type { ParticipantOverride, PreviewParticipant } from '@/api/runs'
import type { SystemSubConfig } from '@/api/execConfigs'

/** 与后端 participants.KEY_RE 同式:字母开头,字母 / 数字 / 下划线,≤ 32,不含连字符
 *  (标签 p-<键>-<服务> 的第一个连字符之后就是服务,键里不能有连字符) */
export const PARTICIPANT_KEY_RE = /^[A-Za-z][A-Za-z0-9_]{0,31}$/
export const PARTICIPANTS_MAX = 32
export const PARTICIPANT_SERVICES_MAX = 32
export const PARTICIPANT_DISPLAY_MAX = 64
const LABEL_MAX = 64

export const PARTICIPANT_KEY_HINT =
  '参与者键须以字母开头,只含字母、数字、下划线,1～32 位(不含连字符)'

/** 标签 = p-<键>-<服务>:服务名里非字母 / 数字 / 下划线的字符换成连字符(标签
 *  不能带点),总长截到 64 —— 后端 participants.label_for 同式(替换按码位计,
 *  u 标志;Python 的 re 对 str 同样按码位)。页面显式带上它:步骤的模板引用
 *  当时就要有名字可写。 */
export function participantLabelFor(key: string, service: string): string {
  const slug = service.replace(/[^A-Za-z0-9_]/gu, '-')
  return `p-${key}-${slug}`.slice(0, LABEL_MAX)
}

/** 标签 → 所属的(键, 服务) */
export function labelOwners(
  list: ScenarioParticipant[] | null | undefined,
): Map<string, { key: string; service: string }> {
  const out = new Map<string, { key: string; service: string }>()
  for (const p of list ?? []) {
    for (const [service, label] of Object.entries(p.services ?? {})) {
      out.set(label, { key: p.key, service })
    }
  }
  return out
}

/** 在某个服务上声明了的参与者(执行人下拉的候选;保持声明顺序) */
export function participantsOnService(
  list: ScenarioParticipant[] | null | undefined,
  service: string | null | undefined,
): ScenarioParticipant[] {
  if (!service) return []
  return (list ?? []).filter((p) => service in (p.services ?? {}))
}

/** 待匹配的参与者点名:「显示名(键)× 服务」。执行器的预检行与生效预览
 *  弹层同一个写法 */
export function participantGapName(
  gap: { display: string; key: string; service: string },
): string {
  return `${gap.display}(${gap.key})× ${gap.service}`
}

/** 缺口行上带的原因(第四步第一片,2026-12-27;预检 participantGaps 与生效
 *  预览的参与者行同款):`override_orphaned` = 执行配置条目引用的参与者组合
 *  里已经没有这个参与者,而配置里对它的覆盖还在 —— 这一格不拿覆盖值顶上,
 *  按未匹配处理。没有这个原因的缺口不带这个键(旧后端恒不带)。 */
export type ParticipantGapReason = 'override_orphaned'

export function isOrphanGap(gap: { reason?: string | null }): boolean {
  return gap.reason === 'override_orphaned'
}

/** 孤立差异那句的正文(执行器的预检行与生效预览弹层同出这一份):点名
 *  「哪几格」由调用方拼,这里说清为什么、怎么办 —— 这一格不是没绑,
 *  「去执行配置里指定条目」对它不成立(引用条目在执行配置页只读) */
export function orphanGapNote(who: string): string {
  return `${who} 上配置里对它的覆盖已失效(引用的参与者组合里已经没有这个参与者)`
    + ':删掉对它的覆盖,或让组合加回这个参与者'
}

/** 生效预览参与者行的「用于」:步骤序号(从 1 起,与报错里的「第 N 步」同一个
 *  数)+ 前置 / 收尾;都没有 = 空串(调用方显示「—」)。生效预览弹层、运行
 *  弹窗的参与者明细与方案工作台同一个写法(此前前两处各有一份本地函数) */
export function participantUsedBy(
  p: Pick<PreviewParticipant, 'steps' | 'hooks'>,
): string {
  const parts: string[] = []
  if (p.steps?.length) parts.push(`第 ${p.steps.join('、')} 步`)
  if (p.hooks?.includes('setup')) parts.push('前置')
  if (p.hooks?.includes('teardown')) parts.push('收尾')
  return parts.join('、')
}

export interface ParticipantForm { key: string; display: string; service: string }

/** 新增「参与者 × 服务」之前的本地检查;'' = 可以加。与后端 normalize 同口径
 *  的子集:键的形态、显示名上限、数量上限、同一参与者已有该服务、场景内
 *  标签撞名(换了键或服务名才解得开)。与登记的身份条目撞名要查库,由页面
 *  另判、后端保存面兜底。 */
export function participantAddError(
  list: ScenarioParticipant[] | null | undefined,
  form: ParticipantForm,
): string {
  const key = form.key.trim()
  if (!PARTICIPANT_KEY_RE.test(key)) return PARTICIPANT_KEY_HINT
  if (form.display.trim().length > PARTICIPANT_DISPLAY_MAX) {
    return `显示名最多 ${PARTICIPANT_DISPLAY_MAX} 字`
  }
  if (!form.service) return '请选择服务'
  const cur = list ?? []
  const mine = cur.find((p) => p.key === key)
  if (!mine && cur.length >= PARTICIPANTS_MAX) {
    return `参与者最多 ${PARTICIPANTS_MAX} 个`
  }
  if (mine && Object.keys(mine.services ?? {}).length >= PARTICIPANT_SERVICES_MAX) {
    return `每个参与者最多声明 ${PARTICIPANT_SERVICES_MAX} 个服务`
  }
  if (mine && form.service in (mine.services ?? {})) {
    return `参与者「${mine.display}」在服务 ${form.service} 上已经声明过了`
  }
  const label = participantLabelFor(key, form.service)
  const taken = labelOwners(cur).get(label)
  if (taken) {
    return `生成的认证标签 ${label} 与参与者「${taken.key}」在服务 ${taken.service} 上的标签同名`
      + ' —— 换个键或服务名'
  }
  return ''
}

/** 新增参与者,或给已有参与者加一个服务:返回新数组,不改入参。调用前先过
 *  participantAddError。显示名空白 = 用键(后端 normalize 同样兜底)。 */
export function withParticipantService(
  list: ScenarioParticipant[] | null | undefined,
  form: ParticipantForm,
): ScenarioParticipant[] {
  const cur = list ?? []
  const key = form.key.trim()
  const label = participantLabelFor(key, form.service)
  const mine = cur.find((p) => p.key === key)
  if (!mine) {
    return [...cur, {
      key, display: form.display.trim() || key, services: { [form.service]: label },
    }]
  }
  return cur.map((p) => p.key === key
    ? { ...p, services: { ...p.services, [form.service]: label } }
    : p)
}

/** 去掉「参与者 × 服务」;参与者一个服务都不剩就整条移除。 */
export function withoutParticipantService(
  list: ScenarioParticipant[] | null | undefined,
  key: string,
  service: string,
): ScenarioParticipant[] {
  const out: ScenarioParticipant[] = []
  for (const p of list ?? []) {
    if (p.key !== key) { out.push(p); continue }
    const services = { ...(p.services ?? {}) }
    delete services[service]
    if (Object.keys(services).length) out.push({ ...p, services })
  }
  return out
}

export function withoutParticipant(
  list: ScenarioParticipant[] | null | undefined,
  key: string,
): ScenarioParticipant[] {
  return (list ?? []).filter((p) => p.key !== key)
}

// ── 另存为个人执行配置(第三步第三片的后续小件,2026-12-25;12-23 先定
//    不做、25 日改做,仅个人面)────────────────────────────────────────

/** 临时调整清单并入一格:同一「键 × 服务」只留最新一条,原有顺序稳定。 */
export function withParticipantOverride(
  list: ParticipantOverride[],
  one: ParticipantOverride,
): ParticipantOverride[] {
  return [...list.filter((o) => !(o.key === one.key && o.service === one.service)), one]
}

/** 引用模式的服务条目(第四步第一片):不直接写 participants,引用一份参与者
 *  组合、只存与组合的差异 overrides(生效映射 = 组合在该服务上的映射 ∪
 *  overrides,后端装载时展开)。直接配置不带 mode 键。 */
export function isReferenceEntry(s: Pick<SystemSubConfig, 'mode'>): boolean {
  return s.mode === 'reference'
}

function copySystemEntry(s: SystemSubConfig): SystemSubConfig {
  return {
    ...s,
    ...(s.aliases ? { aliases: [...s.aliases] } : {}),
    bindings: { ...s.bindings },
    carryOverrides: { ...s.carryOverrides },
    ...(s.carryRemovals ? { carryRemovals: [...s.carryRemovals] } : {}),
    ...(isReferenceEntry(s)
      // 引用条目不挂 participants(与直接映射在同一条件目上互斥);要写的是
      // overrides —— 有才复制,没有不凭空造一个空对象
      ? (s.overrides ? { overrides: { ...s.overrides } } : {})
      // 直接条目:participants 恒给一个新对象,下面要往里写(空对象 ≡ 没有键)
      : { participants: { ...(s.participants ?? {}) } }),
  }
}

/** 基础配置的 systems 深拷贝,把临时调整并进各服务的参与者映射 —— 这一格
 *  从此由配置的映射给出,不再是请求级的一次性。服务没有子配置就补一行最小的
 *  (只有 participants;bindings 空 = 不显式绑定,与手建配置同形)。基础配置的
 *  原行与原数组都不动(逐层新对象,数组浅键也复制)。
 *
 *  引用条目(第四步第一片)上,调整落进与组合的差异 overrides:引用与直接
 *  映射在同一条件目上互斥(后端 422 exec_config_reference_conflict),往
 *  participants 写等于建出一份必然被拒的配置;恢复继承 = 删掉这条差异。 */
export function systemsWithParticipantOverrides(
  systems: SystemSubConfig[],
  overrides: ParticipantOverride[],
): SystemSubConfig[] {
  const out: SystemSubConfig[] = systems.map(copySystemEntry)
  for (const o of overrides) {
    const row = out.find((s) => s.service === o.service)
    if (!row) {
      out.push({
        service: o.service, bindings: {}, carryOverrides: {},
        participants: { [o.key]: o.identity },
      })
    } else if (isReferenceEntry(row)) {
      row.overrides = { ...(row.overrides ?? {}), [o.key]: o.identity }
    } else {
      row.participants = { ...(row.participants ?? {}), [o.key]: o.identity }
    }
  }
  return out
}
