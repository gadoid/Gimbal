<!-- ProjectsView.vue — M2a S7.1:项目列表页(/projects,一级入口)。
     重塑:落全站 slib 设计系统(PageHead + slib-toolbar +
     卡片网格)。公共项目置顶(后端排序保证);卡片 = 名称/角色 + 描述 +
     统计行(场景/场景集/集成任务,列表端点批量补齐)+ 默认环境名 +
     ⋯ 菜单(编辑信息/成员管理/删除);整卡可点进详情,菜单事件止冒泡。
     Admin+ 的创建面收进 Dialog(原内联表单退役)。

     私有空间与协作项目补全 · 切片 3:列表在成员行之后多一段**项目目录** ——
     我不是成员的、进行中的普通项目各一张目录卡片(名称、描述、成员数、
     加入方式)。目录卡片不可点进(详情对非成员 404),只出一个加入动作,按
     显示优先级:项目可直接加入 →「加入项目」(旧申请一概不显);需申请 →
     最新一条待审批「待审批 / 撤回」、最新一条被驳回「理由 + 重新申请」、
     没有或已撤回「申请加入」。加入入口按后端锁内读到的设置走,返回的
     outcome 为准。 -->
<template>
  <section class="slib">
    <PageHead
      icon="layers"
      title="项目"
      subtitle="公共项目置顶 —— 团队共享的场景与场景集都在其中;协作项目全员可见目录,成员才能进入内容。"
      :count="projects.length ? `${projects.length} 个项目` : undefined"
      :meta="metaText"
    />

    <div class="slib-toolbar">
      <input
        v-model="query"
        class="slib-search"
        placeholder="搜索项目名 / 描述"
        data-testid="prj-search"
      />
      <span class="svc-stats tight" data-testid="prj-view-group">
        <button
          v-for="v in VIEW_FILTERS"
          :key="v.key"
          type="button"
          class="svc-chip"
          :class="{ on: view === v.key }"
          :data-testid="`prj-view-${v.key}`"
          @click="view = v.key"
        >{{ v.label }}<span v-if="viewCounts[v.key]" class="n">{{ viewCounts[v.key] }}</span></button>
      </span>
      <button
        v-if="canCreate"
        type="button"
        class="slib-create"
        data-testid="prj-create"
        @click="openCreate"
      >+ 新建项目</button>
      <!-- 私有空间:所有登录用户可建(§4 每用户可多个,恰一个默认)。后端一直支持,
           此前界面只走协作项目那一条 -->
      <button
        type="button"
        class="slib-create"
        data-testid="prj-create-private"
        @click="openCreatePrivate"
      >+ 新建私有空间</button>
    </div>

    <!-- 骨架(列表页统一:卡位 shimmer,不再用一行文字) -->
    <div v-if="loading" class="proj-grid">
      <div v-for="i in 4" :key="i" class="proj-card skel" :data-testid="`prj-skel-${i}`" />
    </div>

    <div v-else-if="filtered.length" class="proj-grid">
      <template v-for="p in filtered" :key="p.id">
      <!-- 目录卡片(切片 3):我不是成员的普通项目。整卡不可点(详情对非成员
           404),只出一个加入动作 -->
      <div
        v-if="!isProjectOut(p)"
        class="proj-card catalog"
        :data-testid="`prj-catalog-${p.id}`"
      >
        <div class="pc-top">
          <span class="pc-name" :title="p.name">{{ p.name }}</span>
          <span class="pc-badge cat" data-testid="prj-catalog-badge">协作项目</span>
        </div>
        <p class="pc-desc">{{ p.description || '—' }}</p>
        <div class="pc-stats">
          <span class="pc-stat">成员 <b>{{ p.memberCount }}</b></span>
          <span class="pc-sep" />
          <span class="pc-stat">{{ joinModeLabel(p) }}</span>
        </div>
        <p v-if="rejectReason(p)" class="pc-reject" data-testid="prj-catalog-reason">
          上次申请被驳回:{{ rejectReason(p) }}
        </p>
        <div class="pc-foot">
          <span class="pc-env">你不是成员</span>
          <span class="flex-1" />
          <template v-if="catalogAction(p).kind === 'pending'">
            <span class="pc-badge wait" data-testid="prj-catalog-pending">待审批</span>
            <Button
              variant="outline" size="sm" data-testid="prj-catalog-withdraw"
              :disabled="busyId === p.id" @click="withdrawJoin(p)"
            >撤回申请</Button>
          </template>
          <Button
            v-else size="sm" data-testid="prj-catalog-join"
            :disabled="busyId === p.id" @click="joinCatalog(p)"
          >{{ CATALOG_ACTION_LABEL[catalogAction(p).kind] }}</Button>
        </div>
      </div>
      <div
        v-else
        class="proj-card"
        :data-testid="`prj-card-${p.id}`"
        @click="open(p)"
      >
        <div class="pc-top">
          <span class="pc-name" :title="p.name">{{ p.name }}</span>
          <span v-if="p.kind === 'public'" class="pc-badge pub" data-testid="prj-public-badge">公共</span>
          <!-- DP-05 文案单点:角色徽章与成员面板同表(项目管理员/开发者/只读成员) -->
          <span v-else-if="p.myRole" class="pc-badge">{{ projectRoleLabel(p.myRole) }}</span>
          <!-- 私有空间没有成员角色;默认位是资源事实,与切换器的「默认」徽标同源(isDefault) -->
          <span v-else-if="p.kind === 'private' && p.isDefault" class="pc-badge" data-testid="prj-default-badge">默认</span>
          <span class="flex-1" />
          <!-- 整卡可点;菜单区止冒泡,点菜单不进详情 -->
          <span v-if="hasCardMenu(p)" class="pc-menu" @click.stop>
            <DropdownMenu>
              <DropdownMenuTrigger class="more-btn" aria-label="项目操作" :data-testid="`prj-more-${p.id}`">⋯</DropdownMenuTrigger>
              <DropdownMenuContent align="end" class="sl-menu">
                <DropdownMenuItem
                  v-if="canEditInfo(p)"
                  class="sl-menu-item" :data-testid="`prj-edit-${p.id}`"
                  @click="openEdit(p)"
                >编辑信息</DropdownMenuItem>
                <DropdownMenuItem
                  v-if="canManageMembers(p)"
                  class="sl-menu-item" :data-testid="`prj-members-${p.id}`"
                  @click="openMembers(p)"
                >成员管理</DropdownMenuItem>
                <DropdownMenuItem
                  v-if="canSetDefault(p)"
                  class="sl-menu-item" :data-testid="`prj-default-${p.id}`"
                  @click="makeDefault(p)"
                >设为默认空间</DropdownMenuItem>
                <DropdownMenuItem
                  v-if="canDeleteProject(p)"
                  class="sl-menu-item danger" :data-testid="`prj-del-${p.id}`"
                  @click="removeProject(p)"
                >删除项目</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </span>
        </div>
        <p class="pc-desc">{{ p.description || '—' }}</p>
        <div class="pc-stats">
          <span class="pc-stat"><b>{{ p.scenarioCount ?? '—' }}</b>场景</span>
          <span class="pc-sep" />
          <span class="pc-stat"><b>{{ p.suiteCount ?? '—' }}</b>场景集</span>
          <span class="pc-sep" />
          <span class="pc-stat"><b>{{ p.taskCount ?? '—' }}</b>集成任务</span>
        </div>
        <div class="pc-foot">
          <span class="pc-env">默认环境 {{ p.defaultEnvironmentName || '未设置' }}</span>
          <span class="flex-1" />
          <span class="pc-members">{{ p.memberCount }} 名成员</span>
        </div>
      </div>
      </template>
    </div>

    <div v-else class="empty-cta" data-testid="prj-empty">
      <p>{{ query.trim() || view !== 'all' ? '没有匹配的项目' : '暂无可见项目' }}</p>
      <Button v-if="canCreate && !query.trim() && view === 'all'" variant="outline" size="sm" @click="openCreate">+ 新建项目</Button>
      <Button v-if="!query.trim() && view === 'all'" variant="outline" size="sm" data-testid="prj-create-private-empty" @click="openCreatePrivate">+ 新建私有空间</Button>
    </div>

    <!-- ── 新建项目(Admin+;Dialog + 字段级校验)────────────────── -->
    <Dialog :open="createOpen" @update:open="createOpen = $event">
      <DialogContent class="max-w-[30rem]">
        <DialogHeader>
          <DialogTitle>{{ createMode === 'private' ? '新建私有空间' : '新建项目' }}</DialogTitle>
          <DialogDescription class="sr-only">{{ createMode === 'private' ? '填写空间名称和描述。' : '填写项目名称、描述和首个项目管理员。' }}</DialogDescription>
        </DialogHeader>
        <form class="flex flex-col gap-3" @submit="onCreate">
          <FormField v-slot="{ componentField }" name="name">
            <FormItem>
              <FormLabel>名称<span class="required-dot">*</span></FormLabel>
              <FormControl>
                <Input v-bind="componentField" :placeholder="createMode === 'private' ? '空间名(≤128 字)' : '项目名(≤128 字)'" data-testid="prj-name" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField v-slot="{ componentField }" name="description">
            <FormItem>
              <FormLabel>描述</FormLabel>
              <FormControl>
                <Textarea v-bind="componentField" rows="3" placeholder="一句话说明项目的用途(可空)"
                  data-testid="prj-desc" class="resize-none" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <!-- 首个项目管理员:协作项目专属(私有空间不落成员行,属主即治理者) -->
          <FormField v-if="createMode === 'normal'" v-slot="{ componentField }" name="adminId">
            <FormItem>
              <FormLabel>首个项目管理员<span class="required-dot">*</span></FormLabel>
              <FormControl>
                <Select v-bind="componentField">
                  <SelectTrigger data-testid="prj-admin"><SelectValue placeholder="选择用户…" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem v-for="u in roster" :key="u.id" :value="String(u.id)">
                      {{ u.display_name }}({{ u.username }})
                    </SelectItem>
                  </SelectContent>
                </Select>
              </FormControl>
              <FormDescription>项目建好后由 TA 管理成员与配置;须为在职、非系统用户</FormDescription>
              <FormMessage />
            </FormItem>
          </FormField>

          <DialogFooter class="mt-1">
            <Button type="button" variant="outline" @click="createOpen = false">取消</Button>
            <Button type="submit" :disabled="creating" data-testid="prj-save">
              {{ creating ? '创建中…' : '创建' }}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>

    <!-- 编辑信息(与详情页头共用件) -->
    <ProjectEditDialog
      :open="editOpen"
      :project="editing"
      @update:open="editOpen = $event"
      @saved="reload"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toTypedSchema } from '@/utils/zod-typed-schema'
import { z } from 'zod'
import { useForm } from 'vee-validate'
import {
  createProject, deleteProject, isProjectOut, joinProject, listMyJoinRequests,
  listProjects, setDefaultSpace, withdrawJoinRequest,
  type ProjectCatalogEntry, type ProjectJoinRequest, type ProjectListItem,
  type ProjectOut,
} from '@/api/projects'
import { getRoster } from '@/api/handoff'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { projectRoleLabel } from '@/utils/projectRole'
import { confirmAction } from '@/utils/confirmAction'
import PageHead from '@/components/scenario-lib/PageHead.vue'
import ProjectEditDialog from '@/components/project/ProjectEditDialog.vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { FormField, FormItem, FormLabel, FormControl, FormMessage, FormDescription } from '@/components/ui/form'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const canCreate = computed(() => auth.can('ops.write'))

const projects = ref<ProjectListItem[]>([])
const loading = ref(true)

// ── 工具条:搜索(客户端)+ 视角 chips ──────────────────────────
const query = ref('')
type ViewKey = 'all' | 'managing' | 'mine' | 'public' | 'joining'
const VIEW_FILTERS: Array<{ key: ViewKey; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'managing', label: '我管理' },
  { key: 'mine', label: '我参与' },
  { key: 'public', label: '公共' },
  // 切片 3:只看项目目录(我不是成员的普通项目)
  { key: 'joining', label: '可加入' },
]
const view = ref<ViewKey>('all')

const viewCounts = computed<Record<ViewKey, number>>(() => ({
  all: projects.value.length,
  managing: projects.value.filter((p) => p.kind !== 'public' && p.myRole === 'admin').length,
  mine: projects.value.filter((p) => p.kind !== 'public' && p.myRole && p.myRole !== 'admin').length,
  public: projects.value.filter((p) => p.kind === 'public').length,
  joining: projects.value.filter((p) => !isProjectOut(p)).length,
}))

/** 视角 + 搜索都在端上滤(项目量级小;后端序[公共置顶]保留)。目录行没有
 *  角色,自然落不进「我管理 / 我参与 / 公共」,只在「全部」与「可加入」里 */
const filtered = computed(() => {
  const kw = query.value.trim().toLowerCase()
  return projects.value.filter((p) => {
    if (view.value === 'joining' && isProjectOut(p)) return false
    if (view.value === 'managing' && !(p.kind !== 'public' && p.myRole === 'admin')) return false
    if (view.value === 'mine' && !(p.kind !== 'public' && p.myRole && p.myRole !== 'admin')) return false
    if (view.value === 'public' && p.kind !== 'public') return false
    if (kw && !(`${p.name}${p.description ?? ''}`.toLowerCase().includes(kw))) return false
    return true
  })
})

const metaText = computed(() => {
  if (!projects.value.length) return undefined
  const c = viewCounts.value
  return `${c.managing} 个我管理 · ${c.mine} 个我参与 · ${c.public} 个公共 · ${c.joining} 个可加入`
})

// ── 项目目录(切片 3):我的申请每项目最新一条(后端按 id 倒序),目录卡片的
//    加入动作读它。取不到按「没有申请」处理 ──
const myJoinRequests = ref<ProjectJoinRequest[]>([])

async function loadMyJoinRequests(): Promise<ProjectJoinRequest[]> {
  try {
    return await listMyJoinRequests()
  } catch {
    return []
  }
}

async function reload(): Promise<void> {
  loading.value = true
  try {
    const [rows, requests] = await Promise.all([listProjects(), loadMyJoinRequests()])
    projects.value = rows
    myJoinRequests.value = requests
  } finally {
    loading.value = false
  }
}

function open(p: ProjectOut): void {
  void router.push(`/projects/${p.id}`)
}

// ── 目录卡片(切片 3):显示优先级 ──────────────────────────────────
type CatalogAction =
  | { kind: 'join' }                        // 项目可直接加入:一律「加入项目」
  | { kind: 'pending'; requestId: number }  // 需申请,最新一条待审批
  | { kind: 'reapply'; reason: string }     // 需申请,最新一条被驳回
  | { kind: 'apply' }                       // 需申请,没有或已撤回

const CATALOG_ACTION_LABEL: Record<CatalogAction['kind'], string> = {
  join: '加入项目',
  pending: '待审批',
  reapply: '重新申请',
  apply: '申请加入',
}

function joinModeLabel(p: ProjectCatalogEntry): string {
  // 旧后端的目录行不带 joinMode:按默认的「需申请」显示
  return (p.joinMode ?? 'apply') === 'direct' ? '可直接加入' : '需申请'
}

function latestRequestOf(projectId: number): ProjectJoinRequest | undefined {
  let latest: ProjectJoinRequest | undefined
  for (const r of myJoinRequests.value) {
    if (r.projectId === projectId && (latest === undefined || r.id > latest.id)) latest = r
  }
  return latest
}

function catalogAction(p: ProjectCatalogEntry): CatalogAction {
  if ((p.joinMode ?? 'apply') === 'direct') return { kind: 'join' }
  // 每个项目只看最新的一条(id 最大):重新申请后不再显示旧的驳回理由
  const latest = latestRequestOf(p.id)
  if (latest?.status === 'pending') return { kind: 'pending', requestId: latest.id }
  if (latest?.status === 'rejected') return { kind: 'reapply', reason: latest.reason }
  return { kind: 'apply' }
}

/** 最新一条是被驳回时的理由;其余情况空串(重新申请后不再显示旧的驳回理由) */
function rejectReason(p: ProjectCatalogEntry): string {
  const act = catalogAction(p)
  return act.kind === 'reapply' ? act.reason : ''
}

const busyId = ref<number | null>(null)

/** 目录卡片上唯一的加入入口:可直接加入 → 确认后成为只读成员;需申请 →
 *  提交申请。以返回的 outcome 为准(页面可能停在旧的加入方式上)。 */
async function joinCatalog(p: ProjectCatalogEntry): Promise<void> {
  const act = catalogAction(p)
  if (act.kind === 'pending') return
  if (act.kind === 'join') {
    // 自助退出不在本切片范围:加入了不能由自己退出,先确认
    const ok = await confirmAction(
      `加入项目「${p.name}」?你将成为只读成员:可以查看与执行,不能修改内容。`,
      '加入项目',
      { confirmButtonText: '加入' },
    )
    if (!ok) return
  }
  busyId.value = p.id
  try {
    const { outcome } = await joinProject(p.id)
    if (outcome === 'joined') {
      toast.success(`已加入项目「${p.name}」,你是只读成员`)
      // 切换器、侧栏读「我所在的项目」(/auth/me)
      void auth.fetchMe()
    } else {
      toast.success(`加入申请已提交,等「${p.name}」的项目管理员审批`)
    }
    await reload()
  } catch (e) {
    showError(CATALOG_ACTION_LABEL[act.kind], undefined, (e as Error).message)
    // 状态可能在我看到之后变了(比如申请刚被批准):重取一次
    void reload()
  } finally {
    busyId.value = null
  }
}

async function withdrawJoin(p: ProjectCatalogEntry): Promise<void> {
  const act = catalogAction(p)
  if (act.kind !== 'pending') return
  busyId.value = p.id
  try {
    await withdrawJoinRequest(act.requestId)
    toast.success(`已撤回加入「${p.name}」的申请`)
    await reload()
  } catch (e) {
    showError('撤回申请', undefined, (e as Error).message)
    void reload()
  } finally {
    busyId.value = null
  }
}

// ── 卡片 ⋯ 菜单(编辑 / 成员管理 / 删除):每一项读列表下发的 behaviors(表 C
//    的项目级投影)里自己那一个键 —— 授权体系切片 1g 前是 canManage 合成位 +
//    平台能力。公共库整卡不出菜单:表 C 给平台 Admin+ 的公共库 member.manage
//    是「清理遗留行」的语义,不是成员管理入口 ─────────────────────────────
function canEditInfo(p: ProjectOut): boolean {
  return p.behaviors['project.update'] === true
}
function canManageMembers(p: ProjectOut): boolean {
  return p.kind !== 'public' && p.behaviors['member.manage'] === true
}
function canDeleteProject(p: ProjectOut): boolean {
  // 默认空间不可删是资源约束(端点另判 409 default_space_protected),表 C 的
  // project.delete 只回答「有没有资格」—— 不出必然失败的入口
  return p.behaviors['project.delete'] === true && !p.isDefault
}
/** 设为默认空间:私有空间专属(§4 每用户恰一个默认)。资格读表 C 的
 *  project.update(set-default 端点同键);「已是默认」「已归档」是资源约束,
 *  不进权限位 —— 不出必然失败的入口。 */
function canSetDefault(p: ProjectOut): boolean {
  return p.kind === 'private' && !p.isDefault && p.status === 'active'
    && p.behaviors['project.update'] === true
}
function hasCardMenu(p: ProjectOut): boolean {
  return canEditInfo(p) || canManageMembers(p) || canDeleteProject(p) || canSetDefault(p)
}

async function makeDefault(p: ProjectOut): Promise<void> {
  const ok = await confirmAction(
    `把「${p.name}」设为默认私有空间?之后未显式指定归属的新建内容会落在这里。`,
    '设为默认空间',
    { confirmButtonText: '设为默认' },
  )
  if (!ok) return
  try {
    await setDefaultSpace(p.id)
    toast.success(`默认空间已切换:${p.name}`)
    await reload()
  } catch (e) {
    showError('设为默认空间', undefined, (e as Error).message)
  }
}

const editOpen = ref(false)
const editing = ref<ProjectOut | null>(null)

function openEdit(p: ProjectOut): void {
  editing.value = p
  editOpen.value = true
}

function openMembers(p: ProjectOut): void {
  void router.push(`/projects/${p.id}/access?tab=members`)
}

async function removeProject(p: ProjectOut): Promise<void> {
  const ok = await confirmAction(
    `删除项目「${p.name}」?成员关系随项目消失;项目内有场景 / 场景集 / 集成任务时会被拒绝,须先清空或迁走。`,
    '删除项目',
    { danger: true, confirmButtonText: '删除' },
  )
  if (!ok) return
  try {
    await deleteProject(p.id)
    toast.success(`项目已删除:${p.name}`)
    await reload()
  } catch (e) {
    showError('删除项目', undefined, (e as Error).message)
  }
}

// ── 新建(协作项目 = Admin+;私有空间 = 所有登录用户;同一个弹窗两种模式)──
const createOpen = ref(false)
const creating = ref(false)
const createMode = ref<'normal' | 'private'>('normal')
const roster = ref<Array<{ id: number; username: string; display_name: string }>>([])

const schema = toTypedSchema(z.object({
  name: z.string().min(1, '请输入名称').max(128, '最多 128 字'),
  description: z.string().max(2000, '最多 2000 字'),
  // 管理员选值是字符串 id,提交时转 number。协作项目必填(提交时按模式补校验);
  // 私有空间不落成员行,没有这一项
  adminId: z.string().optional(),
}))

const { handleSubmit, resetForm, setFieldError } = useForm({
  validationSchema: schema,
  initialValues: { name: '', description: '', adminId: '' },
})

function openCreate(): void {
  createMode.value = 'normal'
  resetForm({ values: { name: '', description: '', adminId: '' } })
  createOpen.value = true
}

function openCreatePrivate(): void {
  createMode.value = 'private'
  resetForm({ values: { name: '', description: '', adminId: '' } })
  createOpen.value = true
}

function openCreateFromQuery(): void {
  if (route.query.create !== '1' || !canCreate.value) return
  openCreate()
  void router.replace({ path: '/projects', query: {} })
}

const onCreate = handleSubmit(async (values) => {
  if (creating.value) return
  const isPrivate = createMode.value === 'private'
  if (!isPrivate && !values.adminId) {
    setFieldError('adminId', '请选择首个项目管理员')
    return
  }
  creating.value = true
  try {
    const created = isPrivate
      ? await createProject({ name: values.name, description: values.description, kind: 'private' })
      : await createProject({
          name: values.name,
          description: values.description,
          firstAdminUserId: Number(values.adminId),
        })
    createOpen.value = false
    toast.success(isPrivate ? `私有空间已创建:${created.name}` : `项目已创建:${created.name}`)
    // 协作项目落到成员页签(首个管理员在那里继续加人);私有空间没有成员,落概览
    await router.push(isPrivate
      ? `/projects/${created.id}/overview`
      : `/projects/${created.id}/access?tab=members`)
  } catch (e) {
    showError(isPrivate ? '创建私有空间' : '创建项目', undefined, (e as Error).message)
  } finally {
    creating.value = false
  }
})

onMounted(async () => {
  await reload()
  if (canCreate.value) {
    try { roster.value = (await getRoster()).items } catch { roster.value = [] }
  }
  openCreateFromQuery()
})
watch(() => route.query.create, (value) => {
  if (value === '1') openCreateFromQuery()
})
</script>

<style scoped>
/* ── 项目卡片网格(信息密度升级:统计行 + 底栏,整卡可点)────────── */
.proj-grid {
  display: grid;
  gap: 0.75rem;
  grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr));
  align-items: stretch;
}
.proj-card {
  display: flex;
  flex-direction: column;
  gap: 0.4375rem;
  padding: 0.75rem 0.875rem 0.625rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  box-shadow: 0 1px 2px rgba(16, 21, 28, 0.04);
  cursor: pointer;
  min-width: 0;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.proj-card:hover {
  border-color: var(--sl-accent);
  box-shadow: 0 2px 6px rgba(16, 21, 28, 0.08);
}
.proj-card.skel {
  height: 8.75rem;
  cursor: default;
  background: linear-gradient(
    100deg,
    var(--sl-canvas) 40%,
    var(--surface-raised) 50%,
    var(--sl-canvas) 60%
  );
  background-size: 200% 100%;
  animation: skel-slide 1.2s ease-in-out infinite;
}
@keyframes skel-slide { to { background-position: -200% 0; } }

.pc-top { display: flex; align-items: center; gap: 0.375rem; min-width: 0; }
.pc-name {
  font-size: 0.875rem;
  font-weight: 700;
  color: var(--sl-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pc-badge {
  flex: none;
  font-size: 0.6875rem;
  font-weight: 600;
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  background: var(--soft-neutral-bg);
  color: var(--color-text-strong);
  border: 1px solid var(--sl-line);
}
.pc-badge.pub {
  background: var(--sl-accent-soft);
  color: var(--sl-accent);
  border-color: rgb(var(--proof-rgb-primary) / 30%);
}
.pc-badge.cat { color: var(--sl-ink-2); }
.pc-badge.wait { color: var(--sl-warn, var(--sl-ink-2)); }

/* 目录卡片:不可点进,去掉指针与悬停抬升 */
.proj-card.catalog { cursor: default; }
.proj-card.catalog:hover {
  border-color: var(--sl-line);
  box-shadow: 0 1px 2px rgba(16, 21, 28, 0.04);
}
.pc-reject {
  margin: 0;
  font-size: 0.75rem;
  line-height: 1.5;
  color: var(--sl-bad);
}
.pc-menu { flex: none; display: inline-flex; }

.pc-desc {
  margin: 0;
  font-size: 0.75rem;
  color: var(--sl-ink-2);
  line-height: 1.5;
  min-height: 2.25rem;                 /* 空描述也占两行,统计行对齐 */
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.pc-stats { display: flex; align-items: center; gap: 0.5rem; }
.pc-stat { font-size: 0.6875rem; color: var(--sl-ink-3); white-space: nowrap; }
.pc-stat b {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.75rem;
  font-weight: 700;
  color: var(--sl-ink);
  margin-right: 0.25rem;
}
.pc-sep { width: 0.0625rem; height: 0.75rem; background: var(--sl-divider); }

.pc-foot {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-top: auto;
  padding-top: 0.375rem;
  border-top: 1px solid var(--sl-divider);
  font-size: 0.6875rem;
  color: var(--sl-ink-3);
}
.pc-members { white-space: nowrap; }

.required-dot {
  @apply ml-1 font-bold text-signal-failed;
}
</style>
