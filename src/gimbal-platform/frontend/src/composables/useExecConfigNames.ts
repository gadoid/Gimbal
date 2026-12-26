/**
 * useExecConfigNames —— 执行配置行的名字(「固定 · 某某」标识用;第三步第二片
 * 收尾,台账 §3.141)。
 *
 * 来源两份:本人的个人配置 + 场景所属项目的项目配置 —— 与「能被方案固定的
 * 范围」同口径。读不到、或行不在清单里(方案属主固定的是他自己的个人配置,
 * 别人看不到那个名字)一律按 id 点名(`配置 #id`),不隐藏标识 —— 它要说的
 * 是「这个方案固定了一套执行配置」,名字只是附带。取数失败静默:标识只是
 * 展示,不阻塞任何操作。换项目重取;迟到的那次按序号丢弃。`undefined` =
 * 「还不知道是哪个项目」(场景详情没回),不取 —— 等定了再取,免得先按「无项目」
 * 取一次、回头再取一次。
 */
import { ref, watch, type Ref } from 'vue'
import { listExecConfigs, listProjectExecConfigs, type ExecConfigRow } from '@/api/execConfigs'

export function useExecConfigNames(projectId: Ref<number | null | undefined>) {
  const names = ref(new Map<number, string>())
  /** 行 → 来自哪份清单(personal / project);工作台据此定「去维护执行配置」
   *  的去处(方案固定的是本人的个人配置 → 个人配置页)。 */
  const origins = ref(new Map<number, 'personal' | 'project'>())
  const personal = ref<ExecConfigRow[]>([])
  const project = ref<ExecConfigRow[]>([])
  const loaded = ref(false)
  let seq = 0

  async function load(id: number | null | undefined): Promise<void> {
    const my = ++seq
    loaded.value = false
    personal.value = []
    project.value = []
    names.value = new Map()
    origins.value = new Map()
    const next = new Map<number, string>()
    const nextOrigins = new Map<number, 'personal' | 'project'>()
    const collect = (rows: ExecConfigRow[], origin: 'personal' | 'project'): void => {
      if (my !== seq) return
      if (origin === 'personal') personal.value = rows
      else project.value = rows
      for (const c of rows) {
        next.set(c.id, c.name)
        if (!nextOrigins.has(c.id)) nextOrigins.set(c.id, origin)
      }
    }
    try { collect(await listExecConfigs(), 'personal') } catch { /* 个人面不可达 → 按 id 点名 */ }
    if (my !== seq) return
    if (id != null) {
      try { collect(await listProjectExecConfigs(id), 'project') } catch { /* 非成员 / 不可达 → 同上 */ }
      if (my !== seq) return
    }
    names.value = next
    origins.value = nextOrigins
    loaded.value = true
  }

  watch(projectId, (id) => { if (id !== undefined) void load(id) }, { immediate: true })

  /** 行名;清单里没有的按 id 点名 */
  const nameOf = (id: number): string => names.value.get(id) ?? `配置 #${id}`
  /** 行来自哪份清单;清单里没有的(别人固定的个人配置、还没取到)= null */
  const originOf = (id: number): 'personal' | 'project' | null => origins.value.get(id) ?? null
  return { loaded, nameOf, originOf, personal, project }
}
