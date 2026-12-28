/** consentBlocks — 订阅比对组块小抄 → 人话(页面稿 P14;迁移 0085)。
 *  钉住:十二个组块各压成一行;只记摘要的三块不猜值;null 那一侧给「—」;
 *  四种结论的文案与配色;「变了」一行两侧并列;整份比对的结论一句话分
 *  算不出 / 变了 / 一致 / 旧订阅未记录四路。 */
import { describe, expect, it } from 'vitest'
import {
  CONSENT_DIGEST_ONLY_KEYS, CONSENT_STATE_TEXT,
  consentChangeLine, consentHeadline, describeConsentBlock,
} from '@/utils/consentBlocks'

describe('describeConsentBlock — 组块小抄压成一行', () => {
  it('场景内容:版本标注 + 步数;没标注版本也说清楚', () => {
    expect(describeConsentBlock('scenario', { steps: 3, plate: { jira: '1.0#1', erp: '2.3#7' } }))
      .toBe('jira 1.0#1、erp 2.3#7 · 3 步')
    expect(describeConsentBlock('scenario', { steps: 1, plate: {} })).toBe('未标注版本 · 1 步')
  })

  it('方案内容:服务绑定 + 数据集;都没有 = 按场景声明;绑定对象取 alias', () => {
    expect(describeConsentBlock('scheme', {
      serviceBindings: { erp: { alias: 'erp-uat' }, jira: 'jira-svc' },
      dataSetIds: ['ds-1', 'ds-2'], dataSetSelection: [],
    })).toBe('绑定 erp→erp-uat、jira→jira-svc · 数据集 ds-1、ds-2')
    expect(describeConsentBlock('scheme', { serviceBindings: {}, dataSetIds: [] }))
      .toBe('按场景声明')
  })

  it('方案身份:uid 取前 8 位 + 修订 + 组合溯源;空 = 无方案', () => {
    expect(describeConsentBlock('scheme_identity', {
      schemeUid: '0f0e0d0c-0b0a-4909-8807-060504030201', schemeRevision: 2,
      combo: { id: 4, name: '财务组合', revision: 3 },
    })).toBe('方案 0f0e0d0c · 修订 v2 · 组合 财务组合 v3')
    expect(describeConsentBlock('scheme_identity', {
      schemeUid: '0f0e0d0c-0b0a-4909-8807-060504030201', schemeRevision: 0, combo: null,
    })).toBe('方案 0f0e0d0c · 修订 v0')
    expect(describeConsentBlock('scheme_identity', { schemeUid: null, schemeRevision: null, combo: null }))
      .toBe('无方案')
  })

  it('目标与模板版本:模板行 id + 内容版本', () => {
    expect(describeConsentBlock('target', {
      projectId: 3, projectUid: 'p-3', templateId: 20, templateVersion: 4,
    })).toBe('模板 #20 v4')
    expect(describeConsentBlock('target', { templateId: 20, templateVersion: null }))
      .toBe('模板 #20')
  })

  it('确认输入:结果策略说人话;非默认的方案选择带上', () => {
    expect(describeConsentBlock('confirmation', {
      triggerCron: '*/5 * * * *', resultPolicy: 'latest', schemeChoice: 'default', schemeId: null,
    })).toBe('结果 每次覆盖')
    expect(describeConsentBlock('confirmation', {
      resultPolicy: 'on_change', schemeChoice: 'explicit', schemeId: 'sch-1',
    })).toBe('结果 变化才写 · 方案 explicit')
  })

  it('执行配置:名 + 版本;没有 = 未绑定', () => {
    expect(describeConsentBlock('exec_config', { id: 12, name: '回归配置', revision: 4 }))
      .toBe('回归配置 v4')
    expect(describeConsentBlock('exec_config', { id: null, name: null, revision: 0 })).toBe('未绑定')
  })

  it('参与者映射 / 服务地址 / 触发周期', () => {
    expect(describeConsentBlock('participants', { maker: 'maker-zhang', checker: 'checker' }))
      .toBe('maker→maker-zhang、checker→checker')
    expect(describeConsentBlock('base_urls', { 'jira-svc': 'https://jira.example' }))
      .toBe('jira-svc→https://jira.example')
    expect(describeConsentBlock('cron', '*/5 * * * *')).toBe('*/5 * * * *')
  })

  it('只记摘要的三块:有值也不猜,一律「只记摘要」;其他组块 null = 「—」', () => {
    expect([...CONSENT_DIGEST_ONLY_KEYS].sort()).toEqual(['alias_creds', 'dataset_row', 'slot_bindings'])
    for (const key of CONSENT_DIGEST_ONLY_KEYS) {
      expect(describeConsentBlock(key, null)).toBe('只记摘要')
      expect(describeConsentBlock(key, { 'jira-svc': 'jira-reader' })).toBe('只记摘要')
    }
    expect(describeConsentBlock('scenario', null)).toBe('—')
    expect(describeConsentBlock('cron', null)).toBe('—')
    // 以后新增的组块(这里不认识):也不猜值
    expect(describeConsentBlock('new_block', { a: 1 })).toBe('只记摘要')
  })
})

describe('结论文案与「变了」一行', () => {
  it('四种结论各有文案与配色类', () => {
    expect(Object.keys(CONSENT_STATE_TEXT).sort())
      .toEqual(['changed', 'same', 'unrecorded', 'unresolved'])
    expect(CONSENT_STATE_TEXT.changed).toEqual({ text: '变了', cls: 'ip-bad' })
    expect(CONSENT_STATE_TEXT.same.text).toBe('一致')
    expect(CONSENT_STATE_TEXT.unrecorded.text).toBe('未记录')
    expect(CONSENT_STATE_TEXT.unresolved.text).toBe('算不出')
  })

  it('变了的一行:标签 + 两侧短句', () => {
    expect(consentChangeLine(
      { label: '场景内容', confirmed: { steps: 3, plate: { jira: '1.0#1' } },
        current: { steps: 3, plate: { jira: '1.0#2' } } }, 'scenario'))
      .toBe('场景内容:jira 1.0#1 · 3 步 → jira 1.0#2 · 3 步')
    // 新出现的组块:已确认那一侧没有
    expect(consentChangeLine(
      { label: '参与者映射', confirmed: null, current: { maker: 'maker-zhang' } }, 'participants'))
      .toBe('参与者映射:— → maker→maker-zhang')
  })

  it('整份结论一句话:算不出 / 变了(计数)/ 一致 / 旧订阅未记录', () => {
    const base = { recorded: true, matches: false, current: { resolvable: true },
      blocks: [{ state: 'changed' }, { state: 'same' }, { state: 'changed' }] }
    expect(consentHeadline({ ...base, current: { resolvable: false }, blocks: [] }))
      .toBe('当前条件算不出来(场景缺失或装载故障),稍后再看')
    expect(consentHeadline({ ...base, current: null })).toContain('算不出来')
    expect(consentHeadline(base)).toBe('与上次确认相比有 2 项变了,重新确认后才继续执行')
    // 指纹不一致但没有哪一块说「变了」(例如新出现的组块按未记录处理):不说「一致」
    expect(consentHeadline({ ...base, blocks: [{ state: 'unrecorded' }] }))
      .toBe('当前条件与上次确认不一致,重新确认后才继续执行')
    expect(consentHeadline({ ...base, matches: true, blocks: [{ state: 'same' }] }))
      .toBe('当前条件与你确认的一致')
    expect(consentHeadline({ ...base, matches: true, recorded: false, blocks: [{ state: 'unrecorded' }] }))
      .toBe('与上次确认一致;这条订阅是旧版本确认的,没有分项记录,重新确认一次后会逐项记录')
  })
})
