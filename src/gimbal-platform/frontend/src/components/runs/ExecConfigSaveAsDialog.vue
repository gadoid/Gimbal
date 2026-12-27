<!-- ExecConfigSaveAsDialog.vue — 「另存为执行配置」(第三步第三片的后续
     小件,2026-12-25;P05 切片一 2026-12-26 加项目面 —— Q05 定稿的共享
     持久化路径:临时调整 → 有权限时另存**项目**执行配置 → 方案固定)。

     就地补齐 / 临时调整抽屉(ParticipantAdjustDrawer)的配套:把**当前这套
     条件**固化成一份新的执行配置 —— 取一份基础配置的当前内容(get 单行,
     不用页面清单里可能过期的副本),按格并入当前的临时调整(参与者 → 身份
     条目),新建后恒非默认。场景属**共享的**项目(协作 / 公共)且持
     exec_config.manage 时,可选「另存为项目配置」(成员执行时可用;基础
     配置的全部内容随之进入项目共享行,说明里告知);否则只有个人面。
     种类与权限读项目 context(打开时现取;读不到按不共享处理 —— 私有空间
     是个人场景的缺省归属,也带 projectId,但那里没有别的执行人,不出项目档;
     后端写门仍是真拦截)。

     另存不改变这次执行的任何选择 —— 顶部选择器仍要自己切过去(与方案卡
     「刷新方案」的默认提示同一精神:自动跟随会静默盖掉已做好的选择)。

     命令式接口:宿主模板里挂一份,经 ref 调 open({ baseId, baseName,
     overrides, projectId?, baseScope? });回包经 saved 事件交给宿主(按
     回包行的 scope 刷新对应清单)。

     底可能是项目配置(跟随项目默认 / 显式选了项目配置 / 方案固定):项目行在
     个人入口按不存在处理,弹窗按 baseScope、或个人入口 404 且场景属某个项目
     时走项目入口读。

     底本含引用条目(服务条目 mode: reference,跟随一份项目内的参与者组合
     —— 第四步第一片定的契约、第三片开的编辑入口):另存为**个人**配置时展开
     成直接配置 —— 个人配置不能引用(组合归属于项目),另存 = 冻结一份独立
     副本,内容取当前生效映射;组合不可用的算不出映射,拦下指路。另存为
     **项目**配置照旧跟随组合(这次的调整并进它的 overrides)。 -->
<template>
  <Dialog :open="open" @update:open="onOpenChange">
    <DialogContent class="max-w-[30rem]">
      <DialogHeader>
        <DialogTitle>{{ sharedProject ? '另存为执行配置' : '另存为个人执行配置' }}</DialogTitle>
        <DialogDescription>
          把当前生效的执行配置连同这次调整过的参与者映射,固化成一份新的执行配置。
        </DialogDescription>
      </DialogHeader>
      <form class="flex flex-col gap-3" @submit.prevent="submit">
        <div>
          <p class="ecsa-label">另存的内容</p>
          <dl class="ecsa-items" data-testid="ecsa-items">
            <dt>基础配置</dt>
            <dd data-testid="ecsa-item-base">{{ plan?.baseName ?? '—' }}</dd>
            <dt>参与者映射调整</dt>
            <dd data-testid="ecsa-item-overrides">
              {{ overridesText }}
            </dd>
          </dl>
        </div>

        <!-- Q05 共享路径(v0.43 ⑤):场景属**共享的**项目(normal / public)→
             个人 / 项目两档;私有空间不出这一档。项目档要 exec_config.manage,
             没有就说明并禁用 -->
        <div v-if="sharedProject" class="ecsa-scopes" data-testid="ecsa-scopes">
          <p class="ecsa-label">另存为</p>
          <label class="ecsa-scope">
            <input type="radio" value="personal" v-model="scope" data-testid="ecsa-scope-personal"
                   :disabled="busy" />
            个人配置(只有你能选用)
          </label>
          <label class="ecsa-scope" :class="{ off: !canSaveProject }">
            <input
              type="radio" value="project" v-model="scope"
              data-testid="ecsa-scope-project" :disabled="busy || !canSaveProject"
            />
            项目配置(项目成员执行时可用)
          </label>
          <p
            v-if="!canSaveProject" class="ecsa-note"
            data-testid="ecsa-scope-deny"
          >你没有这个项目的执行配置管理权 —— 要共享这份调整,请让项目管理员代存。</p>
        </div>

        <label class="ecsa-label" for="ecsa-name">新配置名</label>
        <Input
          id="ecsa-name" v-model="name" data-testid="ecsa-name" :disabled="busy"
          :placeholder="scope === 'project' ? '配置名(与现有项目配置重名会被拒)' : '配置名(与现有个人配置重名会被拒)'"
        />
        <p v-if="error" class="ecsa-error" data-testid="ecsa-error">{{ error }}</p>
        <p class="ecsa-note" data-testid="ecsa-note">
          {{ scope === 'project'
            ? '基础配置的全部内容(换用、carry 覆盖值、参与者映射)连同这次的调整都会进入项目配置,项目成员可读;新配置恒非默认、不影响当前这次执行。'
            : '新配置恒非默认、不影响当前这次执行;要在执行里长期用上,到顶部的执行配置选择器里选它。' }}
        </p>

        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" data-testid="ecsa-cancel" @click="close">取消</Button>
          <Button type="submit" :disabled="busy || !name.trim()" data-testid="ecsa-confirm">
            {{ busy ? '保存中…' : '另存' }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { ApiError } from '@/api/httpError'
import { listAccountCombos, type ParticipantComboRow } from '@/api/accountCombos'
import {
  createExecConfig, createProjectExecConfig, getExecConfig, getProjectExecConfig,
  type ExecConfigRow, type SystemSubConfig,
} from '@/api/execConfigs'
import { getProjectContext } from '@/api/projects'
import type { ParticipantOverride } from '@/api/runs'
import { systemsWithParticipantOverrides } from '@/utils/participants'
import { expandReferenceEntries } from '@/utils/exec-config-reference'
import { toast } from '@/utils/toast'

/** 宿主交给弹窗的另存计划:基础配置 id(解析出来的那一套)+ 展示名 + 要
 *  并进去的调整清单(含抽屉里刚选的这一格 —— 宿主先 withParticipantOverride) */
export interface SaveAsPlan {
  baseId: number
  baseName: string
  overrides: ParticipantOverride[]
  /** 场景所属的普通项目(没有 = null / 不传):底是项目行时走它的入口读 */
  projectId?: number | null
  /** 宿主已经知道底是项目配置时传 'project';不知道就不传,先按个人读 */
  baseScope?: 'project'
}

const emit = defineEmits<{
  /** 另存成功(回包 = 新建的那一行,scope 标明个人 / 项目);宿主按 scope
   *  刷新对应清单 */
  saved: [row: ExecConfigRow]
}>()

const open = ref(false)
const busy = ref(false)
const error = ref('')
const name = ref('')
const plan = ref<SaveAsPlan | null>(null)
/** 另存档次(Q05 共享路径):缺省个人;项目档只在场景属**共享的**项目
 *  (normal / public)且持 exec_config.manage 时可选。个人行/无项目场景恒 personal。 */
const scope = ref<'personal' | 'project'>('personal')
const canSaveProject = ref(false)
/** 场景所属项目是不是共享的:个人场景的缺省归属是本人的私有空间(也带
 *  projectId),那里没有别的执行人,不出项目档;种类读不到按不共享处理 */
const sharedProject = ref(false)
/** 计划代数:关闭或换成另一份计划就推进。在途的那次另存读完底发现换了计划,
 *  就不再按旧的底去建 —— 此前关了抽屉再对另一格点另存,晚到的底会建出一份
 *  混了两格调整的配置 */
let planSeq = 0

const overridesText = computed(() => {
  const os = plan.value?.overrides ?? []
  return os.length
    ? os.map((o) => `${o.key} × ${o.service} → ${o.identity}`).join(';')
    : '无(仅复制基础配置)'
})

/** 宿主命令式开:错误自清、名称给一个可改的起点(基础名 · 另存)。
 *  场景属普通项目时现取项目 context 判项目档可不可选(打开时取一次,
 *  不缓存 —— 权限随时会变,后端写门才是真拦截)。 */
function openWith(p: SaveAsPlan): void {
  planSeq += 1
  plan.value = p
  name.value = `${p.baseName} · 另存`
  scope.value = 'personal'
  error.value = ''
  busy.value = false
  canSaveProject.value = false
  sharedProject.value = false
  open.value = true
  if (p.projectId != null) {
    const my = planSeq
    getProjectContext(p.projectId)
      .then((ctx) => {
        if (my !== planSeq) return
        // 共享 = 协作项目 / 公共项目;私有空间(kind private)里「项目配置」
        // 只有自己用,不出这一档(此前只看 projectId,个人场景都会多出一档)
        sharedProject.value = ctx.kind !== 'private'
        canSaveProject.value = sharedProject.value
          && ctx.effectivePermissions['exec_config.manage'] === true
      })
      .catch(() => { /* 种类读不到:按不共享处理,只有个人面 */ })
  }
}
defineExpose({ open: openWith })

function onOpenChange(o: boolean): void {
  if (!o) planSeq += 1   // 关了:在途的那次另存作废
  open.value = o
  if (!o) { busy.value = false }
}

/** 取消键:与 Dialog 自己发的关闭走同一条路 —— 推进计划代数、让在途的那次
 *  另存作废。此前按钮直接改 open,绕过了失效处理:读基础配置期间点取消,
 *  读完照样建(2026-12-26 评审 P1-01)。 */
function close(): void {
  onOpenChange(false)
}

/** 基础内容现取一份(页面清单可能是早先读的旧版;另存以当下为准)。底是项目
 *  行时个人入口 404 —— 场景属某个项目就走项目入口再读一次 */
async function loadBase(p: SaveAsPlan): Promise<ExecConfigRow> {
  if (p.baseScope === 'project' && p.projectId != null) {
    return getProjectExecConfig(p.projectId, p.baseId)
  }
  try {
    return await getExecConfig(p.baseId)
  } catch (e) {
    if (e instanceof ApiError && e.status === 404 && p.projectId != null) {
      return getProjectExecConfig(p.projectId, p.baseId)
    }
    throw e
  }
}

/** 这次的临时调整按服务归并(展开引用条目时:组合里没声明的参与者也留得住) */
function adjustByService(overrides: ParticipantOverride[]): Record<string, Record<string, string>> {
  const out: Record<string, Record<string, string>> = {}
  for (const o of overrides) {
    (out[o.service] ??= {})[o.key] = o.identity
  }
  return out
}

/** 个人档的 systems:引用条目展开成直接配置。组合清单取一次(项目行才会
 *  有引用条目,所以 projectId 在);清单读不到、或组合不可用 → 抛给弹窗报错,
 *  不建半套 */
async function expandForPersonal(
  systems: SystemSubConfig[], projectId: number | null,
  adjust: Record<string, Record<string, string>>,
) {
  let combos: ParticipantComboRow[] = []
  if (projectId != null) {
    try {
      combos = await listAccountCombos(projectId, 'participant')
    } catch (e) {
      throw new Error(`读取项目的参与者组合失败,没法把引用条目展开成直接配置(${
        e instanceof Error ? e.message : String(e)})`)
    }
  }
  const expanded = expandReferenceEntries(systems, combos, adjust)
  if (expanded.unusable.length) {
    // 项目档可选时才提它:没有那一档的场景,指过去只是空话
    const toProject = sharedProject.value && canSaveProject.value
      ? ';或改选「项目配置」(项目配置可以照旧引用组合)'
      : ''
    throw new Error(expanded.unusable
      .map((u) => `服务 ${u.service} 引用的参与者组合「${u.comboName}」不可用`
        + '(已删除,或已没有这个服务的参与者映射),算不出生效映射')
      .join(';')
      + ` —— 要另存为个人配置,请先到项目执行配置里解除这一条的引用(转为直接配置)${toProject}`)
  }
  return expanded.systems
}

async function submit(): Promise<void> {
  const p = plan.value
  if (!p || busy.value) return
  // 冻结:名称、归属、要并入的调整、项目,都取点「另存」这一刻的 —— 读基础配置
  // 是异步的,期间关弹窗 / 换归属 / 改名字都不改这一次要建的东西。此前读完
  // 才取 scope 与名称:在途时切到项目档,个人内容(含 carry 覆盖里的字面值)
  // 会被建成项目共享配置(2026-12-26 评审 P1-01)
  const want = name.value.trim()
  if (!want) return
  const my = planSeq
  const asProject = scope.value === 'project' && sharedProject.value
    && canSaveProject.value
  const overrides = p.overrides.map((o) => ({ ...o }))
  const projectId = p.projectId ?? null
  busy.value = true
  error.value = ''
  try {
    const base = await loadBase(p)
    if (my !== planSeq) return   // 换了计划 / 取消了:不按旧的底建
    let systems = systemsWithParticipantOverrides(base.systems, overrides)
    if (!asProject && systems.some((s) => s.mode === 'reference')) {
      // 另存为个人配置:个人配置不能引用参与者组合(组合归属于项目),原样
      // 提交会被后端 422 exec_config_reference_scope 拒 —— 没有管理权的成员
      // 就此自救不了。另存 = 冻结一份独立副本:引用条目展开成直接配置(当前
      // 生效映射);组合不可用的算不出生效映射,拦下指路。另存为项目配置
      // 照旧跟随组合(调整并进 overrides,上面已并好)
      // 组合里没声明的参与者(这一格运行时靠调整补上):个人配置留得住
      systems = await expandForPersonal(systems, projectId, adjustByService(overrides))
      if (my !== planSeq) return   // 取组合清单期间换了计划 / 取消了
    }
    const made = asProject
      ? await createProjectExecConfig(projectId!, { name: want, systems })
      : await createExecConfig({ name: want, systems })
    // 建配置的请求已经发出去:期间关了弹窗也不吞结果,照常告知、交给宿主,
    // 只是不去关一个可能已经装着新计划的弹窗
    if (my === planSeq) open.value = false
    toast.success(asProject
      ? `已另存为项目执行配置「${made.name}」(项目成员执行时可用)`
      : `已另存为个人执行配置「${made.name}」`)
    emit('saved', made)
  } catch (e) {
    if (my !== planSeq) return   // 旧计划的错不写进新计划的弹窗
    error.value = e instanceof Error ? e.message : String(e)
    // 另存为项目配置:调整里有组合没声明的参与者 → 引用条目留不住(后端 422
    // exec_config_override_orphaned)。后端的话说了「覆盖只能针对组合里声明的
    // 参与者」,去处在这里补(自评审整改;台账 §3.182)
    if (asProject && e instanceof ApiError && e.code === 'exec_config_override_orphaned') {
      error.value += ' —— 这次另存要并入的临时调整里有组合没声明的参与者,项目配置的引用条目留不住:'
        + '改选「个人配置」(直接配置,留得住),或先让组合加上这些参与者再另存'
    }
  } finally {
    // 只解锁自己这一次:取消后重开的另一次可能正在途,旧请求的 finally 不得
    // 把它的锁解开(2026-12-26 第二轮评审 P3-02)。过代的这一次在关闭 / 重开
    // 时已经解锁(onOpenChange / openWith)
    if (my === planSeq) busy.value = false
  }
}
</script>

<style scoped>
.ecsa-label { margin: 0; font-size: 0.75rem; color: var(--sl-ink-3); }
.ecsa-items {
  margin: 0.375rem 0 0; display: grid; grid-template-columns: 6.5rem 1fr;
  gap: 0.25rem 0.75rem; font-size: 0.75rem;
}
.ecsa-items dt { color: var(--sl-ink-3); }
.ecsa-items dd { margin: 0; font-family: ui-monospace, monospace; word-break: break-all; }
.ecsa-error {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: var(--proof-failed-bg); border: 1px solid rgb(var(--proof-rgb-failed) / 40%);
  color: var(--proof-failed);
}
.ecsa-note { margin: 0; font-size: 0.71875rem; color: var(--sl-ink-3); }
.ecsa-scopes { display: flex; flex-direction: column; gap: 0.25rem; }
.ecsa-scope {
  display: flex; align-items: center; gap: 0.375rem;
  font-size: 0.75rem; color: var(--sl-ink-1);
}
.ecsa-scope.off { color: var(--sl-ink-3); }
</style>
