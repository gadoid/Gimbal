// AuditLogPanel.test.ts — 审计面板专项(2026-10-20 分页修复批次)。
// 钉住的回归:此前 page 只是 Pagination 的 v-model、没有任何 watcher,
// 点页码只改本地状态不重拉 → 「翻页没反应」。这里第一条用例就是那颗钉子。
// 另钉:筛选下拉按域 optgroup(替代逐动作 chip 行)、每页行数走
// usePagerSize('audit-logs') → 服务端偏好键 pager.sizes、越界页回末页。
// 授权体系第 3 期(授权看板第 ④ 块「授权变更流水」)再钉:类别 / 操作者 /
// 受影响的人 / 项目 / 时间段五个筛选、预设筛选与同步、CSV 导出。
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AuditLogPanel from '../AuditLogPanel.vue'
import * as adminApi from '@/api/admin'
import * as prefApi from '@/api/preferences'
import * as downloadApi from '@/utils/download'
import {
  PREFERENCE_PUT_DEBOUNCE_MS, resetUserPreferencesForTest,
} from '@/composables/useUserPreferences'
import { useAuthStore } from '@/stores/auth'
import type { AuditLogPage, AuditLogRow } from '@/api/admin'

vi.mock('@/api/admin', () => ({ listAuditLogs: vi.fn(), exportAuditLogs: vi.fn() }))
vi.mock('@/utils/download', () => ({ downloadBlob: vi.fn(), downloadFile: vi.fn() }))
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))

const VOCAB = ['user.create', 'user.delete', 'suite.admin_publish']

function row(id: number): AuditLogRow {
  return {
    id, actorId: 1, actorName: '管理员', action: VOCAB[id % VOCAB.length]!,
    resourceType: 'user', resourceId: String(id), detail: { resource_name: `u${id}` },
    createdAt: '2026-10-20T10:00:00Z',
  }
}

/** 按请求参数切页的应答器:total 条、每页 pageSize 条,页码越界给空页;
 *  带 action 过滤时命中数骤减(模拟「该动作只有几条」)。 */
function envByParams(total: number): (p?: {
  action?: string; page?: number; page_size?: number
}) => Promise<AuditLogPage> {
  return (p) => {
    const size = p?.page_size ?? 20
    const pageNo = p?.page ?? 1
    const filtered = !p?.action ? total : Math.max(0, total - 40)
    const start = (pageNo - 1) * size
    const items = start < filtered
      ? Array.from({ length: Math.min(size, filtered - start) }, (_, i) => row(start + i + 1))
      : []
    return Promise.resolve({
      items, total: filtered, page: pageNo, pageSize: size, actions: VOCAB,
    })
  }
}

function calls() {
  return vi.mocked(adminApi.listAuditLogs).mock.calls.map((c) => c[0])
}

async function putLanded() {
  await new Promise((r) => setTimeout(r, PREFERENCE_PUT_DEBOUNCE_MS + 60))
}

describe('AuditLogPanel — 审计面板', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    resetUserPreferencesForTest()
    vi.mocked(prefApi.getPreferences).mockResolvedValue({ } as never)
    vi.mocked(prefApi.putPreference).mockClear()
    useAuthStore().currentUser = {
      id: 1, username: 'alice', display_name: 'alice',
    } as never
    vi.mocked(adminApi.listAuditLogs).mockReset()
    vi.mocked(adminApi.exportAuditLogs).mockReset()
    vi.mocked(downloadApi.downloadBlob).mockReset()
  })

  it('翻页会重拉(回归:此前点页码不触发请求)且渲染新页数据', async () => {
    vi.mocked(adminApi.listAuditLogs).mockImplementation(envByParams(45))
    const w = mount(AuditLogPanel)
    await flushPromises()
    expect(w.findAll('[data-testid^="audit-row-"]')).toHaveLength(20)

    await w.find('button[aria-label="第 2 页"]').trigger('click')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ page: 2, page_size: 20 })
    // 第 2 页首行是 21 号(新→旧流水分页的第 21 条)
    expect(w.findAll('[data-testid^="audit-row-"]')).toHaveLength(20)
    expect(w.find('[data-testid="audit-row-21"]').exists()).toBe(true)
    w.unmount()
  })

  it('动作筛选是单个下拉:按域 optgroup 分组,选中重拉、选回「全部」清过滤', async () => {
    vi.mocked(adminApi.listAuditLogs).mockImplementation(envByParams(45))
    const w = mount(AuditLogPanel)
    await flushPromises()

    // 词表 3 键 → user/suite 两个组;不再渲染逐动作 chip 行
    const sel = w.find('[data-testid="audit-action-filter"]')
    expect(sel.exists()).toBe(true)
    const groups = w.findAll('optgroup')
    expect(groups.map((g) => (g.element as HTMLOptGroupElement).label))
      .toEqual(['用户', '套件'])
    expect(groups[0]!.findAll('option').map((o) => o.attributes('value')))
      .toEqual(['user.create', 'user.delete'])
    expect(w.find('option[value=""]').text()).toBe('全部动作')

    await sel.setValue('user.delete')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ action: 'user.delete', page: 1 })

    await sel.setValue('')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ action: undefined })
    w.unmount()
  })

  it('在高页码上收紧筛选 → 归回第 1 页只发一次请求', async () => {
    vi.mocked(adminApi.listAuditLogs).mockImplementation(envByParams(45))
    const w = mount(AuditLogPanel)
    await flushPromises()
    await w.find('button[aria-label="第 3 页"]').trigger('click')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ page: 3 })
    const before = calls().length

    await w.find('[data-testid="audit-action-filter"]').setValue('user.delete')
    await flushPromises()
    expect(calls().length).toBe(before + 1)   // page 3→1 由 watcher 拉,不双发
    expect(calls().at(-1)).toMatchObject({ action: 'user.delete', page: 1 })
    w.unmount()
  })

  it('每页行数:改行数重拉并按用户偏好落库(pager.sizes);镜像存档决定首帧行数', async () => {
    localStorage.setItem('pager-sizes:alice', JSON.stringify({ 'audit-logs': 10 }))
    vi.mocked(adminApi.listAuditLogs).mockImplementation(envByParams(45))
    let w = mount(AuditLogPanel)
    await flushPromises()
    expect(calls()[0]).toMatchObject({ page_size: 10 })   // 镜像首帧,不等网络
    w.unmount()

    localStorage.clear()
    resetUserPreferencesForTest()
    vi.mocked(adminApi.listAuditLogs).mockClear()
    w = mount(AuditLogPanel)
    await flushPromises()
    expect(calls()[0]).toMatchObject({ page_size: 20 })   // 无存档 → fallback

    await w.find('[data-testid="pager-size"]').setValue('50')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ page: 1, page_size: 50 })
    await putLanded()
    expect(prefApi.putPreference).toHaveBeenCalledWith(
      'pager.sizes', { sizes: { 'audit-logs': 50 } })
    w.unmount()
  })

  it('越界页回退:停在空页刷新 → 回末页重取一次', async () => {
    vi.mocked(adminApi.listAuditLogs).mockImplementation(envByParams(45))
    const w = mount(AuditLogPanel)
    await flushPromises()
    await w.find('button[aria-label="第 3 页"]').trigger('click')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ page: 3 })

    // 记录被清到只剩 5 条:第 3 页成了空页 → 应回第 1 页重拉
    vi.mocked(adminApi.listAuditLogs).mockImplementation(envByParams(5))
    await w.find('[data-testid="audit-refresh"]').trigger('click')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ page: 1 })
    expect(w.findAll('[data-testid^="audit-row-"]')).toHaveLength(5)
    w.unmount()
  })
})

// ── 授权体系第 3 期:授权变更流水的筛选、预设与导出 ─────────────────
describe('AuditLogPanel — 筛选与导出(授权看板第 ④ 块)', () => {
  const AUTHZ = ['user.create', 'token.revoke']

  /** 带两份词表的应答器:全部动作 = VOCAB,授权变更类 = AUTHZ */
  function envWith(): () => Promise<AuditLogPage> {
    return () => Promise.resolve({
      items: [row(1)], total: 1, page: 1, pageSize: 20,
      actions: VOCAB, authzActions: AUTHZ,
    })
  }

  function groups(w: ReturnType<typeof mount>) {
    return w.findAll('optgroup').map((g) => (g.element as HTMLOptGroupElement).label)
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    resetUserPreferencesForTest()
    useAuthStore().currentUser = { id: 1, username: 'alice', display_name: 'alice' } as never
    vi.mocked(adminApi.listAuditLogs).mockReset()
    vi.mocked(adminApi.exportAuditLogs).mockReset()
    vi.mocked(downloadApi.downloadBlob).mockReset()
    vi.mocked(adminApi.listAuditLogs).mockImplementation(envWith())
  })

  it('类别:选「仅授权变更」带 category,动作下拉的词表收窄到授权变更类动作;选回全部恢复', async () => {
    const w = mount(AuditLogPanel)
    await flushPromises()
    expect(groups(w)).toEqual(['用户', '套件'])

    await w.find('[data-testid="audit-category-filter"]').setValue('authz')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ category: 'authz', page: 1 })
    expect(groups(w)).toEqual(['用户', '访问令牌'])
    expect(w.find('[data-testid="audit-clear"]').exists()).toBe(true)

    await w.find('[data-testid="audit-category-filter"]').setValue('')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ category: undefined })
    expect(groups(w)).toEqual(['用户', '套件'])
    expect(w.find('[data-testid="audit-clear"]').exists()).toBe(false)
    w.unmount()
  })

  it('换了类别,原先选的动作不在这一类的词表里 → 一并清掉', async () => {
    const w = mount(AuditLogPanel)
    await flushPromises()
    await w.find('[data-testid="audit-action-filter"]').setValue('suite.admin_publish')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ action: 'suite.admin_publish' })

    await w.find('[data-testid="audit-category-filter"]').setValue('authz')
    await flushPromises()
    expect(calls().at(-1)).toEqual({ category: 'authz', page: 1, page_size: 20 })
    w.unmount()
  })

  it('操作者 / 受影响的人 / 项目给数字,时间段给 ISO 时间;清除筛选归零', async () => {
    const w = mount(AuditLogPanel)
    await flushPromises()

    await w.find('[data-testid="audit-actor-filter"]').setValue('3')
    await w.find('[data-testid="audit-user-filter"]').setValue('7')
    await w.find('[data-testid="audit-project-filter"]').setValue('12')
    await w.find('[data-testid="audit-since"]').setValue('2026-12-01T08:30')
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({
      actor_id: 3, user_id: 7, project_id: 12,
      since: new Date('2026-12-01T08:30').toISOString(),
    })

    await w.find('[data-testid="audit-clear"]').trigger('click')
    await flushPromises()
    expect(calls().at(-1)).toEqual({ page: 1, page_size: 20 })
    expect((w.find('[data-testid="audit-user-filter"]').element as HTMLInputElement).value).toBe('')
    w.unmount()
  })

  it('预设筛选:带 filters 挂载,首次请求就带;属性换了整份换上重拉;同一份内容不重拉', async () => {
    const w = mount(AuditLogPanel, { props: { filters: { category: 'authz', user_id: 7 } } })
    await flushPromises()
    expect(calls()[0]).toMatchObject({ category: 'authz', user_id: 7 })
    expect(groups(w)).toEqual(['用户', '访问令牌'])

    await w.setProps({ filters: { category: 'authz', project_id: 4 } })
    await flushPromises()
    expect(calls().at(-1)).toEqual({ category: 'authz', project_id: 4, page: 1, page_size: 20 })

    // 宿主把面板自己改的写回地址栏再传回来:键序不同、内容相同 → 不重拉
    const before = calls().length
    await w.setProps({ filters: { project_id: 4, category: 'authz' } })
    await flushPromises()
    expect(calls().length).toBe(before)
    w.unmount()
  })

  it('面板里改筛选发 update:filters(宿主回写地址栏);宿主换上来的不回发', async () => {
    const w = mount(AuditLogPanel)
    await flushPromises()
    await w.find('[data-testid="audit-project-filter"]').setValue('4')
    await flushPromises()
    expect(w.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ project_id: 4 })
    const sent = w.emitted('update:filters')!.length

    // 宿主把它写回地址栏、再原样传回来(新对象,键序还不同):内容没变,不重拉
    const loads = calls().length
    await w.setProps({ filters: { project_id: 4 } })
    await flushPromises()
    expect(calls().length).toBe(loads)
    expect(w.emitted('update:filters')!.length).toBe(sent)

    await w.setProps({ filters: { project_id: 9 } })
    await flushPromises()
    expect(calls().at(-1)).toMatchObject({ project_id: 9 })
    expect(w.emitted('update:filters')!.length).toBe(sent)
    w.unmount()
  })

  it('导出:按当前筛选(不带分页)导出,后端的流原样落盘;没截断不出提示', async () => {
    const blob = new Blob(['id,时间\n1,x\n'])
    vi.mocked(adminApi.exportAuditLogs).mockResolvedValue({ blob, truncated: false })
    const w = mount(AuditLogPanel)
    await flushPromises()
    await w.find('[data-testid="audit-project-filter"]').setValue('4')
    await flushPromises()

    await w.find('[data-testid="audit-export"]').trigger('click')
    await flushPromises()
    expect(adminApi.exportAuditLogs).toHaveBeenCalledTimes(1)
    const [params] = vi.mocked(adminApi.exportAuditLogs).mock.calls[0]!
    expect(params).toMatchObject({ project_id: 4 })
    expect(params).not.toHaveProperty('page')
    // 原样落盘:交给下载的就是响应里那一个实例 —— 不经文本解码再编码
    // (Blob.text() 会剥掉开头的 BOM,Excel 就不认中文了;值相等证明不了这一点,
    // 所以断言同一个实例)
    expect(downloadApi.downloadBlob).toHaveBeenCalledTimes(1)
    const [filename, saved] = vi.mocked(downloadApi.downloadBlob).mock.calls[0]!
    expect(filename).toMatch(/^audit-logs-\d{4}-\d{2}-\d{2}T.*\.csv$/)
    expect(saved).toBe(blob)
    expect(w.find('[data-testid="audit-export-note"]').exists()).toBe(false)
    w.unmount()
  })

  it('导出被截断 / 导出失败:各给一句提示,不静默', async () => {
    vi.mocked(adminApi.exportAuditLogs).mockResolvedValue({ blob: new Blob(['x']), truncated: true })
    let w = mount(AuditLogPanel)
    await flushPromises()
    await w.find('[data-testid="audit-export"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="audit-export-note"]').text()).toContain('一万条')
    w.unmount()

    vi.mocked(downloadApi.downloadBlob).mockClear()
    vi.mocked(adminApi.exportAuditLogs).mockRejectedValue(new Error('boom'))
    w = mount(AuditLogPanel)
    await flushPromises()
    await w.find('[data-testid="audit-export"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="audit-export-note"]').text()).toContain('导出失败')
    expect(downloadApi.downloadBlob).not.toHaveBeenCalled()
    w.unmount()
  })
})
