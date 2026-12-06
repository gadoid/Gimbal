<!-- ProjectMembersPanel.vue — 项目成员管理面板(从 ProjectsAdmin 抽出;
     全体成员可看,管理动作(添加 / 改角色 / 移除)由父级按表 C 的
     member.manage 守门(canManage;授权体系切片 1g 起成员列表页签对全体
     成员开放,管不了的只看徽章);末位项目管理员保护由
     后端 409 兜底,错误内联展示)。重塑:落 slib 表格 + 添加
     成员收进 Dialog(角色三选带说明);角色仍为行内原生 Select(高频
     快路径);移除走 confirmAction;新增「加入时间」列(addedAt 一直
     有数据未展示)。
     按 stitch 原型重排:顶部四张统计卡(总成员/管理员/
     开发者/只读 —— 成员列表客户端聚合)+ 角色筛选 Tab + 搜索(纯前端
     过滤);表格列面:成员(头像字 + 姓名 + 用户名)/ 角色徽章 / 加入
     时间 / 操作。原型的工号/部门/负责资产数量/最近活跃/CSV 导出/用户
     组批量导入/四级角色后端无字段,不渲染(排期见
     docs/project-detail-stitch-plan.md)。
     私有空间与协作项目补全 · 切片 3:顶部多一条「待处理的加入申请」——
     项目页上非成员提交的申请在这里批准或驳回(只有管得了成员的人看得到;
     批准的角色默认只读成员,与手动添加同一白名单)。 -->
<template>
  <div class="panel list-frame__fill" data-testid="prj-members-panel">
    <!-- ══ 原型 _5 · 成员统计卡(客户端聚合)═══════════════════ -->
    <div class="mem-stats" data-testid="prj-mem-stats">
      <div class="mem-stat">
        <span class="k">项目总成员</span>
        <span class="v">{{ members.length }}</span>
        <span class="d">位协作成员</span>
      </div>
      <div class="mem-stat">
        <span class="k">{{ PROJECT_ROLE_LABEL.admin }}</span>
        <span class="v">{{ roleCount('admin') }}</span>
        <span class="d">成员与配置全量管辖</span>
      </div>
      <div class="mem-stat">
        <span class="k">{{ PROJECT_ROLE_LABEL.member }}</span>
        <span class="v">{{ roleCount('member') }}</span>
        <span class="d">场景构建与调试</span>
      </div>
      <div class="mem-stat">
        <span class="k">{{ PROJECT_ROLE_LABEL.user }}</span>
        <span class="d">查看与执行</span>
        <span class="v">{{ roleCount('user') }}</span>
      </div>
    </div>

    <!-- ══ 待处理的加入申请(切片 3):先来先审;批准为下拉里的角色 ─═══ -->
    <div
      v-if="canManage && pendingJoin.length" class="join-strip"
      data-testid="prj-join-requests"
    >
      <div class="join-title">
        待处理的加入申请<b data-testid="prj-join-count">{{ pendingJoin.length }}</b>
      </div>
      <div
        v-for="r in pendingJoin" :key="r.id" class="join-row"
        :data-testid="`prj-join-${r.id}`"
      >
        <span class="m-cell">
          <span class="m-avatar" aria-hidden="true">{{ joinInitial(r) }}</span>
          <span>
            <span class="m-name">{{ r.displayName || r.username }}</span>
            <span class="m-user mono">{{ r.username }}</span>
          </span>
        </span>
        <span class="muted join-time">
          申请于 {{ r.createdAt ? shortDateTime(r.createdAt) : '—' }}
        </span>
        <span class="flex-1" />
        <label class="join-role">
          批准为
          <select
            v-model="approveRoles[r.id]" class="role-select"
            :data-testid="`prj-join-role-${r.id}`" :disabled="decidingId === r.id"
          >
            <option v-for="role in ROLES" :key="role" :value="role">{{ PROJECT_ROLE_LABEL[role] }}</option>
          </select>
        </label>
        <Button
          size="sm" :data-testid="`prj-join-approve-${r.id}`"
          :disabled="decidingId === r.id" @click="approveJoin(r)"
        >批准</Button>
        <Button
          variant="outline" size="sm" :data-testid="`prj-join-reject-${r.id}`"
          :disabled="decidingId === r.id" @click="rejectJoin(r)"
        >驳回</Button>
      </div>
      <p v-if="joinError" class="err" data-testid="prj-join-merr">{{ joinError }}</p>
    </div>

    <div class="panel-head">
      <div class="role-tabs" data-testid="prj-mem-role-tabs">
        <button
          v-for="r in roleFilters"
          :key="r.key"
          type="button"
          class="rtab"
          :class="{ on: roleFilter === r.key }"
          :data-testid="`prj-mem-filter-${r.key}`"
          @click="roleFilter = r.key"
        >{{ r.label }}<span class="rtn">{{ r.key ? roleCount(r.key as ProjectRole) : members.length }}</span></button>
      </div>
      <input
        v-model="q"
        class="mem-search"
        placeholder="按姓名 / 用户名搜索"
        data-testid="prj-mem-q"
      />
      <span class="flex-1" />
      <!-- 权限清单 CSV(全量成员,不受前端筛选影响;
           papaparse unparse + BOM,Excel 打开中文不乱码) -->
      <Button v-if="members.length" variant="outline" size="sm" data-testid="prj-mem-export"
              @click="exportCsv">导出 CSV</Button>
      <Button v-if="canManage" size="sm" data-testid="prj-add-open" @click="openAdd">+ 添加成员</Button>
    </div>

    <!-- 列表体:固定骨架的滑轨体(卡底 / 表头钉顶);筛选结果客户端分页 -->
    <ListBody card :reset-key="`${page}|${roleFilter}|${q}`">
    <div v-if="loadError" class="empty-note list-frame__state" data-testid="prj-mem-error">
      成员列表加载失败:{{ loadError }}
      <button type="button" class="svc-link" @click="reload">重试</button>
    </div>
    <div v-else-if="!members.length" class="empty-note list-frame__state">还没有成员。</div>
    <div v-else-if="!shownMembers.length" class="empty-note list-frame__state">没有匹配的成员 — 换个关键词或角色筛选。</div>
    <table v-else class="slib-table">
      <thead>
        <tr>
          <th>成员</th>
          <th style="width:9.375rem">项目角色</th>
          <!-- 负责资产数:owner 归属聚合 -->
          <th style="width:5.625rem" class="c-center">场景数</th>
          <th style="width:5.625rem" class="c-center">场景集数</th>
          <th style="width:8.75rem">加入时间</th>
          <th v-if="canManage" style="width:5rem" />
        </tr>
      </thead>
      <tbody>
        <tr v-for="m in paged" :key="m.userId" :data-testid="`prj-member-${m.userId}`">
          <td>
            <div class="m-cell">
              <span class="m-avatar" aria-hidden="true">{{ memberInitial(m) }}</span>
              <span>
                <span class="m-name">{{ m.displayName || m.username }}</span>
                <span class="m-user mono">{{ m.username }}</span>
              </span>
            </div>
          </td>
          <td>
            <!-- 行内改角色 = 快路径(末位管理员保护由后端 409 兜底);
                 管不了成员的只看徽章 -->
            <span class="role-badge" :class="m.role" :data-testid="`prj-role-badge-${m.userId}`">
              {{ projectRoleLabel(m.role) }}
            </span>
            <select v-if="canManage" :value="m.role" class="role-select" :data-testid="`prj-role-${m.userId}`"
                    aria-label="改角色" @change="changeRole(m, $event)">
              <option v-for="r in ROLES" :key="r" :value="r">{{ PROJECT_ROLE_LABEL[r] }}</option>
            </select>
          </td>
          <td class="c-center">
            <span class="muted" :data-testid="`prj-mem-scen-${m.userId}`">{{ m.scenarioCount ?? 0 }}</span>
          </td>
          <td class="c-center">
            <span class="muted" :data-testid="`prj-mem-suite-${m.userId}`">{{ m.suiteCount ?? 0 }}</span>
          </td>
          <td><span class="muted">{{ m.addedAt ? shortDateTime(m.addedAt) : '—' }}</span></td>
          <td>
            <button v-if="canManage" type="button" class="rm-btn" :data-testid="`prj-rm-${m.userId}`" @click="rm(m)">移除</button>
          </td>
        </tr>
      </tbody>
    </table>
    </ListBody>
    <div class="list-frame__foot">
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="shownMembers.length"
        bar
        show-page-size
        show-jump
      />
    </div>
    <p v-if="mError" class="err" data-testid="prj-merr">{{ mError }}</p>

    <!-- 添加成员:用户 + 角色(带职责说明);原型 _5 的部门多选/通知
         开关后端无部门与通知配置,不做(排期) -->
    <Dialog :open="addOpen" @update:open="addOpen = $event">
      <DialogContent class="max-w-[27.5rem]">
        <DialogHeader>
          <DialogTitle>添加成员</DialogTitle>
        </DialogHeader>
        <div class="form">
          <label class="field">
            <span class="field-label">用户</span>
            <select v-model="addUserId" class="role-select w-full" data-testid="prj-add-user">
              <option value="0" disabled>选择用户…</option>
              <option v-for="u in roster" :key="u.id" :value="u.id">
                {{ u.display_name }}({{ u.username }})
              </option>
            </select>
          </label>
          <div class="field">
            <span class="field-label">角色</span>
            <label v-for="r in ROLES" :key="r" class="role-option">
              <input
                type="radio" name="prj-add-role" :value="r"
                :checked="addRole === r" :data-testid="`prj-add-role-${r}`"
                @change="addRole = r"
              />
              <span>
                <b>{{ PROJECT_ROLE_LABEL[r] }}</b>
                <span class="muted role-desc">{{ ROLE_DESC[r] }}</span>
              </span>
            </label>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" @click="addOpen = false">取消</Button>
          <Button :disabled="!addUserId || adding" data-testid="prj-add" @click="add">
            {{ adding ? '添加中…' : '添加' }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import Papa from 'papaparse'
import {
  listMembers, addMember, patchMember, removeMember,
  approveJoinRequest, listProjectJoinRequests, rejectJoinRequest,
  type ProjectJoinRequestWithApplicant, type ProjectMember, type ProjectRole,
} from '@/api/projects'
import { PROJECT_ROLE_LABEL, projectRoleLabel } from '@/utils/projectRole'
import { getRoster } from '@/api/handoff'
import { shortDateTime } from '@/utils/datetime'
import { confirmAction, promptAction } from '@/utils/confirmAction'
import { downloadFile } from '@/utils/download'
import { toast } from '@/utils/toast'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import { useClientPager } from '@/composables/useClientPager'

const props = defineProps<{
  projectId: number
  projectName: string
  /** 能否管理成员(表 C member.manage;归档起为假):false = 只读列表,
   *  不出添加 / 改角色 / 移除 */
  canManage?: boolean
}>()
const emit = defineEmits<{ changed: [] }>()

const members = ref<ProjectMember[]>([])
const roster = ref<{ id: number; username: string; display_name: string }[]>([])
const mError = ref('')

// M2b Q1:项目用户 = 只读 + 执行(不能新建 / 修改 / 提升)
const ROLES: ProjectRole[] = ['admin', 'member', 'user']
const ROLE_DESC: Record<ProjectRole, string> = {
  admin: '管理成员与配置、签发项目令牌',
  member: '在项目内新建与修改内容',
  user: '只读 + 执行(不能改内容)',
}

// ── 原型 _5:角色筛选 + 搜索(纯前端过滤)────────────────────────
const roleFilter = ref('')
const q = ref('')
const roleFilters = [
  { key: '', label: '全部' },
  // DP-05 文案单点:Tab 标签与徽章/下拉/CSV 同表,不再第二份角色文案
  { key: 'admin', label: PROJECT_ROLE_LABEL.admin },
  { key: 'member', label: PROJECT_ROLE_LABEL.member },
  { key: 'user', label: PROJECT_ROLE_LABEL.user },
]

function roleCount(role: ProjectRole): number {
  return members.value.filter((m) => m.role === role).length
}

const shownMembers = computed(() => {
  let out = members.value
  if (roleFilter.value) out = out.filter((m) => m.role === roleFilter.value)
  const kw = q.value.trim().toLowerCase()
  if (kw) {
    out = out.filter((m) =>
      (m.displayName || '').toLowerCase().includes(kw)
      || m.username.toLowerCase().includes(kw))
  }
  return out
})
/** 筛选结果客户端分页(成员一次拉全,切片在端上);换筛选回首页。 */
const { page, pageSize, paged } = useClientPager(
  () => shownMembers.value, 20, 'prj-members', () => `${roleFilter.value}|${q.value}`)

function memberInitial(m: ProjectMember): string {
  return (m.displayName || m.username || '?').trim().slice(0, 1).toUpperCase()
}

// ── 待处理的加入申请(切片 3):读门与写门都是 member.manage(端点同键),
//    管不了成员的人不出这一条。批准的角色默认只读成员;驳回的理由申请人
//    看得到,可不填。并发裁决的后到一方 409,文案原样给出 ──
const pendingJoin = ref<ProjectJoinRequestWithApplicant[]>([])
const approveRoles = reactive<Record<number, ProjectRole>>({})
const decidingId = ref<number | null>(null)
const joinError = ref('')

async function loadJoinRequests(): Promise<void> {
  if (!props.canManage) {
    pendingJoin.value = []
    return
  }
  try {
    pendingJoin.value = await listProjectJoinRequests(props.projectId)
    for (const r of pendingJoin.value) approveRoles[r.id] ??= 'user'
  } catch {
    pendingJoin.value = []      // 读不到按没有处理;后端闸照旧
  }
}

function joinInitial(r: ProjectJoinRequestWithApplicant): string {
  return (r.displayName || r.username || '?').trim().slice(0, 1).toUpperCase()
}

async function decideJoin(
  r: ProjectJoinRequestWithApplicant, run: () => Promise<unknown>, done: string,
): Promise<void> {
  joinError.value = ''
  decidingId.value = r.id
  try {
    await run()
    toast.success(done)
    await Promise.all([load(), loadJoinRequests()])
    emit('changed')
  } catch (e) {
    joinError.value = String((e as Error)?.message ?? e)
  } finally {
    decidingId.value = null
  }
}

function approveJoin(r: ProjectJoinRequestWithApplicant): Promise<void> {
  return decideJoin(
    r,
    () => approveJoinRequest(props.projectId, r.id, approveRoles[r.id] ?? 'user'),
    `${r.displayName || r.username} 已加入项目`,
  )
}

async function rejectJoin(r: ProjectJoinRequestWithApplicant): Promise<void> {
  const reason = await promptAction(
    `驳回 ${r.displayName || r.username}(${r.username})的加入申请?理由申请人看得到,TA 之后可以重新申请。`,
    '驳回加入申请',
    { placeholder: '驳回理由(可不填)' },
  )
  if (reason === null) return
  await decideJoin(
    r,
    () => rejectJoinRequest(props.projectId, r.id, reason.trim()),
    `已驳回 ${r.displayName || r.username} 的加入申请`,
  )
}

const addOpen = ref(false)
const addUserId = ref(0)
const addRole = ref<ProjectRole>('member')
const adding = ref(false)

function openAdd(): void {
  addUserId.value = 0
  addRole.value = 'member'
  mError.value = ''
  addOpen.value = true
}

/** 首载/刷新:失败显式呈现(此前裸 await → unhandled rejection +
 *  「还没有成员」假空态,403/网络错与真空池不可区分) */
const loadError = ref('')

async function load(): Promise<void> {
  try {
    members.value = await listMembers(props.projectId)
    loadError.value = ''
  } catch (e) {
    loadError.value = String((e as Error)?.message ?? e)
  }
}

async function reload(): Promise<void> {
  await load()
}

/** CSV 公式注入防护:以 = + - @ 或制表符/回车开头的单元格前缀单引号
 *  (Excel/Sheets 会把这类值当公式执行;姓名/用户名是用户可控串) */
function csvSafe(v: string): string {
  return /^[=+\-@\t\r]/.test(v) ? `'${v}` : v
}

/** 权限清单 CSV:导出全量成员(不受前端角色/
 *  搜索筛选影响 —— 筛选是浏览态,清单是台账);BOM 头保 Excel 中文。 */
function exportCsv(): void {
  const rows = members.value.map((m) => ({
    姓名: csvSafe(m.displayName || m.username),
    用户名: csvSafe(m.username),
    项目角色: projectRoleLabel(m.role) || m.role,
    场景数: m.scenarioCount ?? 0,
    场景集数: m.suiteCount ?? 0,
    加入时间: m.addedAt ? shortDateTime(m.addedAt) : '',
  }))
  const csv = '\uFEFF' + Papa.unparse(rows)
  const date = new Date().toISOString().slice(0, 10)
  const safeName = props.projectName.replace(/[\\/:*?"<>|]/g, '_')
  downloadFile(`项目成员权限清单-${safeName}-${date}.csv`, csv,
    'text/csv;charset=utf-8')
  toast.success(`已导出 ${rows.length} 位成员的权限清单`)
}

async function add(): Promise<void> {
  if (!addUserId.value) return
  mError.value = ''
  adding.value = true
  try {
    await addMember(props.projectId, { userId: addUserId.value, role: addRole.value })
    addUserId.value = 0
    addOpen.value = false
    toast.success('成员已添加')
    await load()
    emit('changed')
  } catch (e) {
    mError.value = String((e as Error)?.message ?? e)
  } finally {
    adding.value = false
  }
}

async function changeRole(m: ProjectMember, ev: Event): Promise<void> {
  mError.value = ''
  const role = (ev.target as HTMLSelectElement).value as ProjectRole
  try {
    await patchMember(props.projectId, m.userId, role)
    m.role = role
    toast.success(`${m.displayName || m.username} 已改为${PROJECT_ROLE_LABEL[role]}`)
    emit('changed')
  } catch {
    mError.value = '改角色失败(末位项目管理员不能降级?)'
  }
}

async function rm(m: ProjectMember): Promise<void> {
  mError.value = ''
  const ok = await confirmAction(
    `将 ${m.displayName || m.username}(${m.username})移出项目?TA 将失去项目内容的访问权(可重新添加)。`,
    '移除成员',
    { danger: true, confirmButtonText: '移除' },
  )
  if (!ok) return
  try {
    await removeMember(props.projectId, m.userId)
    toast.success(`已移除 ${m.displayName || m.username}`)
    await load()
    emit('changed')
  } catch {
    mError.value = '移除失败(末位项目管理员不能移除?)'
  }
}

async function loadAll(): Promise<void> {
  await Promise.all([load(), loadJoinRequests()])
  try {
    roster.value = (await getRoster()).items
  } catch { roster.value = [] }
}

onMounted(loadAll)
// 跨项目直达(同路由复用组件,如浏览器回退 /projects/1?tab=members →
// /projects/2)→ 重载,不再展示上一项目的成员/名册
watch(() => props.projectId, () => void loadAll())
</script>

<style scoped>
.panel { display: flex; flex-direction: column; gap: 0.875rem; }
/* 筛选行与成员表之间的呼吸间距:0.875(容器 gap) + 0.375 = 1.25rem */
.list-frame__body { margin-top: 0.375rem; }

/* ── 原型 _5 · 统计卡 ─────────────────────────────────────────── */
.mem-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(11.25rem, 1fr));
  gap: 0.75rem;
}
.mem-stat {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  padding: 0.75rem 1rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
}
.mem-stat .k { font-size: 0.71875rem; color: var(--sl-ink-3); }
.mem-stat .v { font-size: 1.375rem; font-weight: 600; color: var(--sl-ink); font-variant-numeric: tabular-nums; }
.mem-stat .d { font-size: 0.6875rem; color: var(--sl-ink-3); }

/* ── 待处理的加入申请(切片 3)───────────────────────────────────── */
.join-strip {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0.75rem 1rem;
  background: var(--sl-accent-soft);
  border: 1px solid var(--sl-accent-soft-border, var(--sl-accent));
  border-radius: 0.625rem;
}
.join-title { font-size: 0.8125rem; font-weight: 600; color: var(--sl-ink); }
.join-title b {
  margin-left: 0.375rem;
  font-variant-numeric: tabular-nums;
  color: var(--sl-accent);
}
.join-row {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
  padding: 0.5rem 0.625rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
}
.join-time { font-size: 0.75rem; }
.join-role {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  font-size: 0.78125rem;
  color: var(--sl-ink-2);
}

/* ── 工具条:角色筛选 Tab + 搜索 ───────────────────────────────── */
.panel-head { display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap; }
.role-tabs {
  display: flex;
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  overflow: hidden;
}
.rtab {
  padding: 0.375rem 0.6875rem;
  font-size: 0.78125rem;
  cursor: pointer;
  border: none;
  background: transparent;
  color: var(--sl-ink-2);
  border-right: 1px solid var(--sl-line);
  white-space: nowrap;
}
.rtab:last-child { border-right: none; }
.rtab:hover { color: var(--sl-ink); }
.rtab.on { background: var(--sl-accent-soft); color: var(--sl-accent); font-weight: 600; }
.rtn {
  margin-left: 0.25rem;
  font-size: 0.6875rem;
  color: var(--sl-ink-3);
  font-variant-numeric: tabular-nums;
}
.rtab.on .rtn { color: var(--sl-accent); }
.mem-search {
  width: 14.375rem;
  padding: 0.4375rem 0.625rem;
  font-size: 0.78125rem;
  border-radius: 0.5rem;
  border: 1px solid var(--sl-line);
  background: transparent;
  color: inherit;
}
.mem-search:focus { outline: none; border-color: var(--sl-accent); }

/* ── 成员表 ────────────────────────────────────────────────────── */
.m-cell { display: flex; align-items: center; gap: 0.5rem; }
.m-avatar {
  flex: none;
  width: 1.875rem; height: 1.875rem;
  display: flex; align-items: center; justify-content: center;
  font-size: 0.75rem; font-weight: 600; color: var(--sl-accent);
  background: var(--sl-accent-soft);
  border-radius: 50%;
}
.m-name { display: block; font-weight: 600; font-size: 0.8125rem; color: var(--sl-ink); }
.m-user { display: block; font-size: 0.6875rem; color: var(--sl-ink-3); }
.muted { color: var(--sl-ink-3); }

.role-badge {
  display: inline-block;
  margin-right: 0.375rem;
  font-size: 0.71875rem;
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  border: 1px solid var(--sl-line);
  background: var(--soft-neutral-bg);
  color: var(--sl-ink-2);
}
.role-badge.admin { color: var(--sl-accent); border-color: var(--sl-accent-soft-border, var(--sl-accent)); background: var(--sl-accent-soft); }
.role-badge.member { color: var(--sl-ok); border-color: var(--sl-ok); background: var(--sl-ok-soft); }

.role-select {
  padding: 0.25rem 0.5rem;
  font-size: 0.78125rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  cursor: pointer;
}
.role-select:focus { border-color: var(--sl-accent); outline: none; }

.rm-btn {
  padding: 0.1875rem 0.625rem;
  font-size: 0.75rem;
  color: var(--sl-bad);
  background: none;
  border: 1px solid var(--sv-bad-line, var(--sl-bad));
  border-radius: 0.375rem;
  cursor: pointer;
}
.rm-btn:hover { background: var(--sl-bad-soft); }

.err { color: var(--sl-bad); font-size: 0.8125rem; margin: 0; }
.empty-note { color: var(--sl-ink-3); font-size: 0.8125rem; }

.form { display: flex; flex-direction: column; gap: 0.875rem; }
.field { display: flex; flex-direction: column; gap: 0.375rem; }
.field-label { font-size: 0.78125rem; font-weight: 600; color: var(--sl-ink); }
.role-option {
  display: flex; align-items: flex-start; gap: 0.5rem;
  padding: 0.4375rem 0.5625rem;
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  cursor: pointer;
}
.role-option:has(input:checked) { border-color: var(--sl-accent); background: var(--sl-accent-soft); }
.role-option input { margin-top: 0.1875rem; accent-color: var(--sl-accent); }
.role-option b { font-size: 0.78125rem; color: var(--sl-ink); }
.role-desc { display: block; font-size: 0.6875rem; }
</style>
