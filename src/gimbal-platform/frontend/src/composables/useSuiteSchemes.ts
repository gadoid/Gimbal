/**
 * useSuiteSchemes.ts — Suite 页共用的方案/数据集缓存(第 2 步)。
 *
 * 管理页单元设置(方案 chip、数据行选择)、画布检查器、多行方案标记
 * 都要读成员场景的方案与数据集行数;模块级缓存避免行内展开 / 检查器
 * 各自打一遍 N 个请求。resolve(id, true) 可强刷。
 *
 * 失败语义(§3.88 同款③,修前「失败静默返回空」):失败且有旧缓存 →
 * 沿用旧值(缓存的意义);失败且无缓存 → 返回 null,不当「无方案」
 * —— 消费方把「读不到」显性化(单元设置面板错误行 + 重试、方案名
 * chip 标「方案读取失败」),不再把「不知道」当成「没有」。
 * datasetOf 维持原语义:数据行清单是增强信息,失败跳过该行。
 */
import { listRunSchemes, getDataSet } from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { DataSet } from '@/types/scenario-composer'

const schemesCache = new Map<string, SchemeV2[]>()
const datasetsCache = new Map<string, DataSet>()

export function useSuiteSchemes() {
  /** null = 读不到(失败且无旧缓存可退);空数组 = 场景真没有方案。 */
  async function schemesOf(
    scenarioId: string, force = false,
  ): Promise<SchemeV2[] | null> {
    if (!force && schemesCache.has(scenarioId)) {
      return schemesCache.get(scenarioId) as SchemeV2[]
    }
    try {
      const list = await listRunSchemes(scenarioId)
      schemesCache.set(scenarioId, list)
      return list
    } catch {
      return schemesCache.get(scenarioId) ?? null
    }
  }

  async function datasetOf(datasetId: string, force = false): Promise<DataSet | null> {
    if (!force && datasetsCache.has(datasetId)) {
      return datasetsCache.get(datasetId) ?? null
    }
    try {
      const ds = await getDataSet(datasetId)
      datasetsCache.set(datasetId, ds)
      return ds
    } catch {
      return null
    }
  }

  /** 场景默认方案(null = 无方案,或读不到 —— 读不到的显性化由调用方做,
   *  与「真没有默认方案」不可区分,故本函数只用于不在乎这一区别的调用方)。 */
  async function defaultSchemeOf(scenarioId: string): Promise<SchemeV2 | null> {
    const list = await schemesOf(scenarioId)
    if (list === null) return null
    return list.find((s) => s.isDefault) ?? list[0] ?? null
  }

  return { schemesOf, datasetOf, defaultSchemeOf }
}
