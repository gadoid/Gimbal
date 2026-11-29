/**
 * stores/scenario-draft.ts — 平台侧共享的"进行中"场景草稿
 *
 * 目的: 让 CaseComposer 在编辑过程中随时把当前 definition/orchestration
 *       同步到这里,任何其他视图(顶栏导出菜单等)都能读取并导出。
 *
 * 设计:
 * - 模块级单例 (Pinia store): 跨组件、跨路由保持同一份草稿。
 * - 单一 setDraft() 入口: CaseComposer 每次变更整体覆盖,避免字段漂移。
 * - fetchConverted() 封装 plate /convert → download / copy。
 *
 * 调用方:
 *   CaseComposer.vue   → watch 同步 (definition/orchestration)
 *   ScenarioExportMenu → 顶栏触发
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as yaml from 'js-yaml'
import { previewPlateDraft } from '@/api/scenario-composer'
import { copyText } from '@/utils/clipboard'
import { downloadFile } from '@/utils/download'
import { exportTimestamp } from '@/utils/datetime'
import { toast } from '@/utils/toast'
import type { ScenarioDraft, Orchestration } from '@/types/scenario-composer'
import type { ScenarioView } from '@/types/plate'
import type { AssertionRegistry } from '@/types/assertion-registry'
import type { RunOverlay, ServiceBinding } from '@/api/scenario-composer'

interface DraftSnapshot {
  definition: ScenarioView
  orchestration: Orchestration
  /** 断言管理注册表(spec v2 §3);缺省 = 空(旧场景/旧客户端) */
  assertion_registry?: AssertionRegistry
  /** 编辑中场景的 id (新建时为 null) — 决定导出文件名 */
  scenarioId: string | null
}

/** SchemeV2(方案工作台新 CRUD 形状)→ 导出 overlay(spec §8):只带
 *  serviceBindings — dataSetIds 有意不带(导出是场景级产物,行级展开
 *  是非目标)。 */
export function schemeToOverlay(
  s: { serviceBindings: Record<string, ServiceBinding> },
): RunOverlay {
  return { serviceBindings: s.serviceBindings }
}

/** 草稿 → plate /convert → 纯可执行结构(store 无关,列表页行级导出复用)。
 *  overlay(按方案导出)不传 → 凭证/服务绑定零注入;carry 物化无条件
 *  (spec §4.3 勘误:默认导出与按方案导出同源)。
 *  working 声明提示(R2/P8 收口):本函数是全部导出路径的统一汇合点,
 *  预览态场景提示先钉修订 —— 不改写声明,可继续导出(导入侧有黄条兜底)。 */
export async function convertDraftToExecutable(
  draft: ScenarioDraft, overlay?: RunOverlay,
): Promise<Record<string, any>> {
  const plate = ((draft.definition as Record<string, any>)?.meta as
    { plate?: Record<string, string> } | undefined)?.plate || {}
  if (Object.values(plate).some((r) => r === 'working')) {
    toast.warning('预览态场景(声明 working)——建议先钉修订再导出,文件将按 working 原样携带')
  }
  const res = await previewPlateDraft(draft, overlay)
  if (!res.ok) {
    const errMsg = res.errors?.length
      ? res.errors.map((e) => `${e.path}: ${e.message}`).join('; ')
      : 'plate 拒绝该草稿'
    throw new Error(`plate 转换失败 — ${errMsg}`)
  }
  if (!res.converted) {
    throw new Error('plate 未返回转换结果')
  }
  return res.converted
}

export const useScenarioDraftStore = defineStore('scenario-draft', () => {
  // ── 平台侧始终持有的进行中对象 ────────────────────────────────
  const draft = ref<DraftSnapshot | null>(null)
  /** 草稿归属项目(UPC M4 切片 10):项目级失效按归属定点清理
   *  (stores/project.ts 的 invalidateProject → clearFor),身份变化
   *  全清走 clearAll。null = 无归属(个人空间草稿等):项目级失效
   *  不清,身份变化清。既有调用方不传归属,行为零变化。 */
  const draftProjectId = ref<number | null>(null)

  function setDraft(snapshot: DraftSnapshot, projectId?: number) {
    draft.value = snapshot
    draftProjectId.value = projectId ?? null
  }

  /** 项目级失效的定点清理:只清归属该项目的草稿。 */
  function clearFor(projectId: number) {
    if (draftProjectId.value !== projectId) return
    draft.value = null
    draftProjectId.value = null
  }

  /** 身份变化(guest / 换用户)的全清:与项目 context 同一触发源。 */
  function clearAll() {
    draft.value = null
    draftProjectId.value = null
  }

  /** 平台 → Plate /convert (consumer="gimbal") → 返回纯可执行结构
   *
   * 后端 plate_client.convert() 默认 consumer="gimbal",走
   * GimbalScenarioExporter.to_dict(),Plate 内部 model_dump(exclude=...)
   * 已经把 endpoints / navigation / config_summary 等平台视图扩展字段
   * 过滤掉,我们直接用 converted 即可。
   */
  async function fetchConverted(overlay?: RunOverlay): Promise<Record<string, any>> {
    if (!draft.value) {
      throw new Error('当前没有可导出的草稿')
    }
    // 容器形:definition 原样透传 plate /convert;orchestration 不进 plate。
    const { definition, orchestration } = draft.value
    return convertDraftToExecutable({ definition, orchestration }, overlay)
  }

  function fileBase(): string {
    const id = draft.value?.scenarioId
      || draft.value?.definition?.scenarioId
      || 'scenario'
    const ts = exportTimestamp()
    return `${id}-${ts}`
  }

  /** overlay(按方案导出,spec §8)不传 → 不注入凭证/绑定;carry 仍物化
   *  (spec §4.3 勘误:导出与执行产物不再系统性漂移)。 */
  async function exportJson(overlay?: RunOverlay): Promise<void> {
    const converted = await fetchConverted(overlay)
    const base = fileBase()
    downloadFile(`${base}.json`, JSON.stringify(converted, null, 2), 'application/json')
    toast.success(`已导出 ${base}.json (plate 转换后)`)
  }

  async function exportYaml(overlay?: RunOverlay): Promise<void> {
    const converted = await fetchConverted(overlay)
    const base = fileBase()
    const content = yaml.dump(converted, { lineWidth: 120, noRefs: true })
    downloadFile(`${base}.yaml`, content, 'application/x-yaml')
    toast.success(`已导出 ${base}.yaml (plate 转换后)`)
  }

  async function copyJson(): Promise<void> {
    const converted = await fetchConverted()
    const ok = await copyText(JSON.stringify(converted, null, 2))
    if (ok) toast.success('plate 转换后的 JSON 已复制到剪贴板')
    else toast.error('复制失败 — 请手动复制')
  }

  return {
    draft,
    draftProjectId,
    setDraft,
    clearFor,
    clearAll,
    fetchConverted,
    exportJson,
    exportYaml,
    copyJson,
  }
})