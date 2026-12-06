/**
 * ProjectEditDialog — 保存项目信息之后项目名表重拉。
 *
 * 顶栏标签 / 面包屑读的是 useProjectNames 那份表(每个身份只拉一次):改了名
 * 不重拉,钉在顶栏的项目一直显示旧名,直到刷新页面。钉住:改名保存成功 →
 * 调 PATCH、重拉项目名表、关弹窗并通知调用方;没改字段直接关、保存失败,
 * 都不重拉。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import ProjectEditDialog from '@/components/project/ProjectEditDialog.vue'
import * as projectsApi from '@/api/projects'
import { refreshProjectNames } from '@/composables/useProjectNames'
import { showError } from '@/utils/errorFallback'

vi.mock('@/api/projects', () => ({ patchProject: vi.fn() }))
vi.mock('@/composables/useProjectNames', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/composables/useProjectNames')>(),
  refreshProjectNames: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))

const PROJECT = { id: 26, name: '旧名字', kind: 'private', description: '' }

/** 弹窗走 Teleport 落在 body:按 test-id 取出来操作 */
const inBody = (tid: string) =>
  document.body.querySelector(`[data-testid="${tid}"]`) as HTMLInputElement

async function mountOpen() {
  const w = mount(ProjectEditDialog, { props: { open: false, project: PROJECT as never } })
  await w.setProps({ open: true })              // 打开时回填
  await flushPromises()
  return w
}

async function renameTo(value: string): Promise<void> {
  const name = inBody('prj-edit-name')
  name.value = value
  name.dispatchEvent(new Event('input'))
  await flushPromises()
}

function save(): void {
  ;(inBody('prj-edit-save') as HTMLButtonElement).click()
}

beforeEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

describe('ProjectEditDialog — 保存之后项目名表重拉', () => {
  it('改了名保存成功 → 调 PATCH、重拉项目名表、关弹窗并通知调用方', async () => {
    vi.mocked(projectsApi.patchProject).mockResolvedValue({ ...PROJECT, name: '新名字' } as never)
    const w = await mountOpen()
    expect(inBody('prj-edit-name').value).toBe('旧名字')
    await renameTo('新名字')
    save()
    await vi.waitFor(() =>
      expect(projectsApi.patchProject).toHaveBeenCalledWith(26, { name: '新名字' }))
    expect(refreshProjectNames).toHaveBeenCalledTimes(1)
    expect(w.emitted('update:open')?.at(-1)).toEqual([false])
    expect(w.emitted('saved')).toHaveLength(1)
    w.unmount()
  })

  it('没改任何字段:直接关,不调接口、不重拉', async () => {
    const w = await mountOpen()
    save()
    // 提交 = 异步校验 + 回调:等到弹窗发出关闭为止再断言
    await vi.waitFor(() => expect(w.emitted('update:open')?.at(-1)).toEqual([false]))
    expect(projectsApi.patchProject).not.toHaveBeenCalled()
    expect(refreshProjectNames).not.toHaveBeenCalled()
    w.unmount()
  })

  it('保存失败:错误走 showError,弹窗不关、不重拉', async () => {
    vi.mocked(projectsApi.patchProject).mockRejectedValue(new Error('重名'))
    const w = await mountOpen()
    await renameTo('新名字')
    save()
    await vi.waitFor(() => expect(projectsApi.patchProject).toHaveBeenCalled())
    await vi.waitFor(() =>
      expect(showError).toHaveBeenCalledWith('保存项目信息', undefined, '重名'))
    expect(refreshProjectNames).not.toHaveBeenCalled()
    expect(w.emitted('update:open')).toBeUndefined()
    w.unmount()
  })
})
