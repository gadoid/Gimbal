<!-- ProjectsView.vue — M2a S7.1:项目列表页(/projects,一级入口)。
     重塑:落全站 slib 设计系统(PageHead + slib-toolbar +
     卡片网格)。公共项目置顶,其余按创建先后;卡片 = 名称/角色 + 描述 +
     统计行(场景/场景集/集成任务,列表端点批量补齐)+ 默认环境名 +
     ⋯ 菜单(编辑信息/成员管理/删除);整卡可点进详情,菜单事件止冒泡。
     创建面收进 Dialog:一个「新建项目」入口,弹窗里勾「私有」建的是私有空间。

     私有空间与协作项目补全 · 切片 3:协作项目对全员可见 —— 成员的行是完整
     卡片,我不是成员的行是目录行(名称、描述、成员数)。两种卡片在同一个
     位置出徽章:成员是自己在这个项目里的角色;非成员的徽章就是入口,按显示
     优先级:项目可直接加入 →「加入」(旧申请一概不显);需申请 → 最新一条
     待审批「待审批」(底部可撤回)、其余「申请加入」(最新一条被驳回时上方
     给出理由)。目录卡片不可点进(详情对非成员 404),点徽章才动作;加入
     入口按后端锁内读到的设置走,返回的 outcome 为准。 -->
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
      <!-- 一个入口两种项目:弹窗里勾「私有」建的是私有空间(§4 每用户可多个,
           恰一个默认),不勾是协作项目(须 Admin+)。所有登录用户都看得到 -->
      <button
        type="button"
        class="slib-create"
        data-testid="prj-create"
        @click="openCreate"
      >+ 新建项目</button>
    </div>

    <!-- 骨架(列表页统一:卡位 shimmer,不再用一行文字) -->
    <div v-if="loading" class="proj-grid">
      <div v-for="i in 4" :key="i" class="proj-card skel" :data-testid="`prj-skel-${i}`" />
    </div>

    <div v-else-if="filtered.length" class="proj-grid">
      <template v-for="p in filtered" :key="p.id">
      <!-- 目录卡片(切片 3):我不是成员的普通项目。整卡不可点(详情对非成员
           404);徽章就是入口,与成员卡片的角色徽章同一个位置 ——
           可直接加入「加入」、需申请「申请加入」、等审批「待审批」 -->
      <div
        v-if="!isProjectOut(p)"
        class="proj-card catalog"
        :data-testid="`prj-catalog-${p.id}`"
      >
        <div class="pc-top">
          <span class="pc-name" :title="p.name">{{ p.name }}</span>
          <span
            v-if="catalogAction(p).kind === 'pending'"
            class="pc-badge wait" data-testid="prj-catalog-pending"
          >待审批</span>
          <button
            v-else
            type="button"
            class="pc-badge pc-join"
            data-testid="prj-catalog-join"
            :disabled="busyId === p.id"
            :title="CATALOG_ACTION_HINT[catalogAction(p).kind]"
            @click="joinCatalog(p)"
          >{{ CATALOG_ACTION_LABEL[catalogAction(p).kind] }}</button>
        </div>
        <p class="pc-desc">{{ p.description || '—' }}</p>
        <div class="pc-stats">
          <span class="pc-stat">成员 <b>{{ p.memberCount }}</b></span>
        </div>
        <p v-if="rejectReason(p)" class="pc-reject" data-testid="prj-catalog-reason">
          上次申请被驳回:{{ rejectReason(p) }}
        </p>
        <div class="pc-foot">
          <span class="pc-env">你不是成员</span>
          <span class="flex-1" />
          <Button
            v-if="catalogAction(p).kind === 'pending' && canWithdrawJoin(p)"
            variant="outline" size="sm" data-testid="prj-catalog-withdraw"
            :disabled="busyId === p.id" @click="withdrawJoin(p)"
          >撤回申请</Button>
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
          <!-- 已归档是资源事实(不是授权):卡片上标出来,⋯ 里的「恢复」才有落点 -->
          <span v-if="p.status === 'archived'" class="pc-badge wait" data-testid="prj-archived-badge">已归档</span>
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
                  v-if="canArchive(p)"
                  class="sl-menu-item" :data-testid="`prj-archive-${p.id}`"
                  @click="archiveCard(p)"
                >归档项目</DropdownMenuItem>
                <DropdownMenuItem
                  v-if="canRestore(p)"
                  class="sl-menu-item" :data-testid="`prj-restore-${p.id}`"
                  @click="restoreCard(p)"
                >恢复为活跃</DropdownMenuItem>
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

    <div v-else class="empty-state" data-testid="prj-empty">
      <p>{{ query.trim() || view !== 'all' ? '没有匹配的项目' : '暂无可见项目' }}</p>
      <Button v-if="!query.trim() && view === 'all'" variant="outline" size="sm" data-testid="prj-create-empty" @click="openCreate">+ 新建项目</Button>
    </div>

    <!-- ── 新建项目(一个弹窗:勾「私有」= 私有空间,所有登录用户可建;不勾 =
         协作项目,Admin+,须选首个项目管理员)────────────────────────── -->
    <Dialog :open="createOpen" @update:open="createOpen = $event">
      <DialogContent class="max-w-[30rem]">
        <DialogHeader>
          <DialogTitle>{{ createPrivate ? '新建私有空间' : '新建项目' }}</DialogTitle>
          <DialogDescription class="sr-only">{{ createPrivate ? '填写空间名称和描述。' : '填写项目名称、描述和首个项目管理员。' }}</DialogDescription>
        </DialogHeader>
        <form class="flex flex-col gap-3" @submit="onCreate">
          <!-- 私有:勾上建的是私有空间(只有自己可见、可用),不出首个项目管理员。
               协作项目须 Admin+:没有 ops.write 的人进来就是私有,选框不可改 -->
          <label class="kind-option" :class="{ locked: !canCreate }" data-testid="prj-create-kind">
            <input
              v-model="createPrivate"
              type="checkbox"
              data-testid="prj-create-private-check"
              :disabled="!canCreate"
              @change="setFieldError('adminId', undefined)"
            />
            <span>
              <b>私有</b>
              <span class="kind-desc">{{ canCreate
                ? '只有你自己可见、可用的空间;不勾是协作项目,由首个项目管理员管理成员。'
                : '你只能新建私有空间;协作项目须由平台 Admin 及以上创建。' }}</span>
            </span>
          </label>
          <FormField v-slot="{ componentField }" name="name">
            <FormItem>
              <FormLabel>名称<span class="required-dot">*</span></FormLabel>
              <FormControl>
                <Input v-bind="componentField" :placeholder="createPrivate ? '空间名(≤128 字)' : '项目名(≤128 字)'" data-testid="prj-name" />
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
          <FormField v-if="!createPrivate" v-slot="{ componentField }" name="adminId">
            <FormItem>
              <FormLabel>首个项目管理员<span class="required-dot">*</span></FormLabel>
              <FormControl>
                <Select v-bind="componentField">
                  <SelectTrigger data-testid="prj-admin"><SelectValue placeholder="选择用户…" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem
                      v-for="u in adminOptions" :key="u.id" :value="String(u.id)"
                      :data-testid="`prj-admin-opt-${u.id}`"
                    >{{ u.id === auth.currentUser?.id ? '我 · ' : '' }}{{ u.display_name }}({{ u.username }})</SelectItem>
                  </SelectContent>
                </Select>
              </FormControl>
              <FormDescription>默认是你自己;项目建好后由 TA 管理成员与配置,须为在职、非系统用户</FormDescription>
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
  archiveProject, createProject, deleteProject, isProjectOut, joinProject,
  listMyJoinRequests, listProjects, restoreProject, setDefaultSpace,
  withdrawJoinRequest,
  type ProjectCatalogEntry, type ProjectJoinRequest, type ProjectListItem,
  type ProjectOut,
} from '@/api/projects'
import { getRoster, type RosterItem } from '@/api/handoff'
import { refreshProjectNames } from '@/composables/useProjectNames'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { isProjectAdminRole, projectRoleLabel } from '@/utils/projectRole'
import { joinRequestActions } from '@/utils/rowCaps'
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

/** 「我管理 / 我参与」两个视角的角色位:只决定卡片落在哪一组,不当授权用
 *  (卡片 ⋯ 菜单的判权读列表下发的 behaviors;角色字面量住在
 *  utils/projectRole.ts —— 方案 §5.1「myRole 只用于展示和筛选文案」)。 */
const isManaging = (p: ProjectListItem) =>
  p.kind !== 'public' && isProjectAdminRole(p.myRole)
const isParticipating = (p: ProjectListItem) =>
  p.kind !== 'public' && !!p.myRole && !isProjectAdminRole(p.myRole)

const viewCounts = computed<Record<ViewKey, number>>(() => ({
  all: projects.value.length,
  managing: projects.value.filter(isManaging).length,
  mine: projects.value.filter(isParticipating).length,
  public: projects.value.filter((p) => p.kind === 'public').length,
  joining: projects.value.filter((p) => !isProjectOut(p)).length,
}))

/** 视角 + 搜索都在端上滤(项目量级小;后端序[公共置顶]保留)。目录行没有
 *  角色,自然落不进「我管理 / 我参与 / 公共」,只在「全部」与「可加入」里 */
const filtered = computed(() => {
  const kw = query.value.trim().toLowerCase()
  return projects.value.filter((p) => {
    if (view.value === 'joining' && isProjectOut(p)) return false
    if (view.value === 'managing' && !isManaging(p)) return false
    if (view.value === 'mine' && !isParticipating(p)) return false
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
    projects.value = byCreation(rows)
    myJoinRequests.value = requests
  } finally {
    loading.value = false
  }
}

/** 列表顺序:公共置顶,其余按创建先后 —— 成员行与目录行同一把尺子,一个项目
 *  在所有人的列表里落在同一个位置(后端把目录行接在成员行之后,这里合起来排) */
function byCreation(rows: ProjectListItem[]): ProjectListItem[] {
  return [...rows].sort((a, b) => Number(b.kind === 'public') - Number(a.kind === 'public')
    || a.id - b.id)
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
  join: '加入',
  pending: '待审批',
  // 被驳回后也是「申请加入」:理由在卡片上单列一行,徽章不换词
  reapply: '申请加入',
  apply: '申请加入',
}

/** 徽章的悬停说明(它就是入口,形状上仍是徽章:补一句点下去会发生什么) */
const CATALOG_ACTION_HINT: Record<CatalogAction['kind'], string> = {
  join: '点击直接加入,你将成为只读成员',
  pending: '等项目管理员审批',
  reapply: '上次申请被驳回,点击重新申请',
  apply: '点击提交加入申请,等项目管理员审批',
}

function latestRequestOf(projectId: number): ProjectJoinRequest | undefined {
  let latest: ProjectJoinRequest | undefined
  for (const r of myJoinRequests.value) {
    if (r.projectId === projectId && (latest === undefined || r.id > latest.id)) latest = r
  }
  return latest
}

/** 「撤回申请」读那条申请行上的能力位(授权体系切片 2c):「我的申请」里都是
 *  本人的行,撤回位 = 申请人本人 ∧ 待审批;缺位一律只读。 */
function canWithdrawJoin(p: ProjectCatalogEntry): boolean {
  const latest = latestRequestOf(p.id)
  return !!latest && joinRequestActions(latest.capabilities).withdraw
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

// ── 卡片 ⋯ 菜单(编辑 / 成员管理 / 设为默认 / 归档 / 恢复 / 删除):每一项读
//    列表下发的 behaviors(表 C 的项目级投影)里自己那一个键 —— 授权体系切片
//    1g 前是 canManage 合成位 + 平台能力。公共库整卡不出菜单:表 C 给平台
//    Admin+ 的公共库 member.manage 是「清理遗留行」的语义,不是成员管理入口 ──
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
/** 归档 / 恢复(梳理稿「新增 6」):资格各读自己那一个键。表 C 把生命周期档
 *  一并求进位 —— project.archive 仅活跃时为真、project.restore 仅归档时为真,
 *  所以两行不会同时出现;此前归档只能进设置页找,归档项目在列表上没有任何
 *  标记,恢复更没有入口。 */
function canArchive(p: ProjectOut): boolean {
  return p.behaviors['project.archive'] === true
}
function canRestore(p: ProjectOut): boolean {
  return p.behaviors['project.restore'] === true
}
function hasCardMenu(p: ProjectOut): boolean {
  return canEditInfo(p) || canManageMembers(p) || canDeleteProject(p) || canSetDefault(p)
    || canArchive(p) || canRestore(p)
}

async function archiveCard(p: ProjectOut): Promise<void> {
  const ok = await confirmAction(
    `归档项目「${p.name}」?归档后冻结新写入与执行,可随时恢复。`,
    '归档项目',
    { confirmButtonText: '归档' },
  )
  if (!ok) return
  try {
    await archiveProject(p.id)
    toast.success('项目已归档')
    void refreshProjectNames()
    await reload()
  } catch (e) {
    showError('归档项目', undefined, (e as Error).message)
  }
}

async function restoreCard(p: ProjectOut): Promise<void> {
  try {
    await restoreProject(p.id)
    toast.success('项目已恢复为活跃')
    void refreshProjectNames()
    await reload()
  } catch (e) {
    showError('恢复项目', undefined, (e as Error).message)
  }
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
    // 顶栏标签 / 面包屑读的是另一份项目名表:删掉的项目不在表里了
    void refreshProjectNames()
    await reload()
  } catch (e) {
    showError('删除项目', undefined, (e as Error).message)
  }
}

// ── 新建(一个入口:勾「私有」= 私有空间,所有登录用户可建;不勾 = 协作项目,
//    Admin+,须选首个项目管理员)──
const createOpen = ref(false)
const creating = ref(false)
const createPrivate = ref(false)
const roster = ref<RosterItem[]>([])

/** 首个项目管理员的候选:自己排第一、默认选中 —— 建项目的人通常就是这个项目的
 *  管理员,建完就是成员。`/users/roster` 是「选别人」的成员选择器,按设计不含
 *  自己(分发、转移空间都不该选自己),这里把自己补回来 */
const adminOptions = computed<RosterItem[]>(() => {
  const me = auth.currentUser
  if (!me || roster.value.some((u) => u.id === me.id)) return roster.value
  return [{ id: me.id, username: me.username, display_name: me.display_name ?? '' }, ...roster.value]
})

const schema = toTypedSchema(z.object({
  name: z.string().min(1, '请输入名称').max(128, '最多 128 字'),
  description: z.string().max(2000, '最多 2000 字'),
  // 管理员选值是字符串 id,提交时转 number。协作项目必填(提交时按是否勾「私有」
  // 补校验);私有空间不落成员行,没有这一项
  adminId: z.string().optional(),
}))

const { handleSubmit, resetForm, setFieldError } = useForm({
  validationSchema: schema,
  initialValues: { name: '', description: '', adminId: '' },
})

function openCreate(): void {
  // 没有 ops.write 的人建不了协作项目:进来就是私有,选框不可改
  createPrivate.value = !canCreate.value
  // 协作项目的首个项目管理员默认是自己(没登录态时留空,提交时字段下提示)
  resetForm({ values: {
    name: '', description: '', adminId: String(auth.currentUser?.id ?? ''),
  } })
  createOpen.value = true
}

function openCreateFromQuery(): void {
  if (route.query.create !== '1' || !canCreate.value) return
  openCreate()
  void router.replace({ path: '/projects', query: {} })
}

const onCreate = handleSubmit(async (values) => {
  if (creating.value) return
  const isPrivate = createPrivate.value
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
    // 顶栏标签 / 面包屑读的是另一份项目名表(每个身份只拉一次):新项目不在
    // 表里,不重拉的话点收藏钉到顶栏只能挂「项目 #id」
    void refreshProjectNames()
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
/* 非成员的徽章就是入口(一个 button):与「公共」徽章同一组强调色,补可点的
   手感;button 不继承字体,字号行高在这里钉回徽章的口径 */
.pc-badge.pc-join {
  background: var(--sl-accent-soft);
  color: var(--sl-accent);
  border-color: rgb(var(--proof-rgb-primary) / 30%);
  font-family: inherit;
  line-height: 1.25;
  cursor: pointer;
  transition: box-shadow 0.15s ease;
}
.pc-badge.pc-join:hover:not(:disabled) {
  box-shadow: 0 0 0 0.1875rem rgb(var(--proof-rgb-primary) / 12%);
}
.pc-badge.pc-join:focus-visible {
  outline: 2px solid var(--sl-accent);
  outline-offset: 2px;
}
.pc-badge.pc-join:disabled { cursor: default; opacity: 0.6; }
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

/* 新建弹窗的「私有」选框:与设置页「加入方式」的单选同一副样子 */
.kind-option {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  padding: 0.5rem 0.625rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  cursor: pointer;
}
.kind-option.locked { cursor: default; }
.kind-option:has(input:checked) {
  border-color: var(--sl-accent);
  background: var(--sl-accent-soft);
}
.kind-option input { margin-top: 0.1875rem; accent-color: var(--sl-accent); }
.kind-option b { font-size: 0.8125rem; color: var(--sl-ink); }
.kind-desc {
  display: block;
  margin: 0;
  font-size: 0.75rem;
  line-height: 1.5;
  color: var(--sl-ink-2);
}
</style>
