<!-- UsersAdmin.vue — 用户管理(admin)。批次 2 迁移新栈:
     ListPage 骨架 + shadcn Table/Select/DropdownMenu/Dialog/RadioGroup;
     创建表单 = 定稿范式(useForm + zod + FormField);角色/状态用 Signal
     状态色 chip。功能面与迁移前逐条对齐:搜索/角色筛选/创建/编辑昵称/
     升降级(末位 admin 保护)/重置密码/启停/删除(输入用户名确认)。
     行操作只读后端下发的行能力位(授权体系切片 2d,utils/rowCaps 的
     userRowActions):末位在职超管的判定在后端、全平台一次计数 —— 此前按
     当前页的行数估,跨页会误判。
     审计 tab 已退役(与通知中心纯重复,通知中心为唯一入口);
     行/用户名可点 → 用户页 /admin/users/:id(概览 + 访问令牌…可扩展
     的按用户钻取面;原全局平铺令牌 tab 已退役),列表开 syncUrl 保证
     钻取返回不丢搜索/页码。 -->
<template>
  <ListPage title="用户管理" icon="gear" width="wide" frame card :reset-key="listPage" :meta="metaText">
    <template #actions>
      <Button variant="outline" size="sm" data-testid="announce-btn" @click="announceOpen = true">
        发布公告
      </Button>
      <Input
        v-model="searchQuery"
        class="w-[15rem] max-w-full"
        placeholder="搜索用户名 / 昵称"
        data-testid="user-search"
      />
      <Select v-model="roleFilter" class="w-[8.125rem]">
        <SelectTrigger data-testid="role-filter"><SelectValue /></SelectTrigger>
        <SelectContent>
          <SelectItem value="all">全部角色</SelectItem>
          <SelectItem value="super_admin">{{ PLATFORM_ROLE_LABEL.super_admin }}</SelectItem>
          <SelectItem value="admin">{{ PLATFORM_ROLE_LABEL.admin }}</SelectItem>
          <SelectItem value="user">{{ PLATFORM_ROLE_LABEL.user }}</SelectItem>
        </SelectContent>
      </Select>
      <Button data-testid="open-create" @click="openCreate">+ 创建用户</Button>
    </template>

    <Table v-if="visibleUsers.length" wrapper-class="overflow-visible">
      <TableHeader>
          <TableRow>
            <TableHead>用户名</TableHead>
            <TableHead>昵称</TableHead>
            <TableHead class="w-[5.625rem]">角色</TableHead>
            <TableHead class="w-[5.625rem]">状态</TableHead>
            <TableHead class="w-[6.875rem]">创建时间</TableHead>
            <TableHead class="w-[5.625rem] text-center">操作</TableHead>
          </TableRow>
        </TableHeader>
      <TableBody>
        <TableRow
          v-for="row in visibleUsers"
          :key="row.id"
          :data-testid="`user-row-${row.id}`"
          :class="rowClass(row)"
          class="cursor-pointer"
          :title="`查看 ${row.username} 的用户页`"
          @click="openDetail(row)"
        >
          <TableCell>
            <span class="avatar" :style="{ background: avatarColor(row.id) }">
              {{ row.username.charAt(0).toUpperCase() }}
            </span>
            <span class="username drill" :class="{ self: isSelf(row) }">{{ row.username }}</span>
            <span v-if="isSelf(row)" class="you-mark">你</span>
          </TableCell>
          <TableCell>
            <span :class="!row.display_name ? 'text-muted-foreground' : ''">
              {{ row.display_name || '—' }}
            </span>
          </TableCell>
          <TableCell>
            <span class="chip" :class="roleChipClass(roleOf(row))" :data-testid="`user-role-${row.id}`">
              {{ roleLabel(roleOf(row)) }}
            </span>
          </TableCell>
          <TableCell>
            <span class="chip" :class="row.is_active
              ? 'bg-signal-done/10 text-signal-done'
              : 'bg-muted text-muted-foreground'">
              {{ row.is_active ? '● 启用' : '○ 停用' }}
            </span>
          </TableCell>
          <TableCell class="font-mono text-caption text-muted-foreground">
            {{ formatDate(row.created_at) }}
          </TableCell>
          <TableCell class="text-center" @click.stop>
            <!-- 本人那一行不出管理菜单(个人资料页是自助入口);末位保护把本人
                 的角色挡下时,原因照后端给的 blockedReason 提示 -->
            <span
              v-if="isSelf(row)"
              class="text-caption text-muted-foreground"
              :title="row.blockedReason ?? undefined"
              :data-testid="`user-self-${row.id}`"
            >— 自助 —<span v-if="row.blockedReason" class="blocked-mark">⚠</span></span>
            <DropdownMenu v-else-if="acts(row).menu.length">
              <DropdownMenuTrigger
                class="more-button rounded-chip border border-signal-line bg-signal-card px-2.5 py-0.5 text-body text-muted-foreground transition-colors hover:border-signal hover:text-signal-ink"
                aria-label="更多操作"
                :data-testid="`user-more-${row.id}`"
              >⋯</DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <template v-for="(item, i) in acts(row).menu" :key="item.key">
                  <DropdownMenuSeparator v-if="item.key === 'delete' && i > 0" />
                  <DropdownMenuItem
                    :data-testid="menuItemTestId(item.key)"
                    :class="{ 'text-signal-failed focus:bg-signal-failed/10 focus:text-signal-failed': item.danger }"
                    @click="onMenuItem(item.key, row)"
                  >{{ item.label }}</DropdownMenuItem>
                </template>
              </DropdownMenuContent>
            </DropdownMenu>
            <!-- 行上没有能力位(旧后端)/ 没有可做的项:只读 -->
            <span
              v-else
              class="text-caption text-muted-foreground"
              :title="acts(row).blockedReason ?? undefined"
            >—</span>
          </TableCell>
        </TableRow>
    </TableBody>
    </Table>

    <div v-else-if="list.loading.value" class="slib-loading list-frame__state">
      加载中…
    </div>
    <!-- 空态 = 引导 CTA(Signal 规范),非虚线占位 -->
    <div v-else class="empty-cta list-frame__state" data-testid="users-empty">
      <p>暂无用户</p>
      <Button variant="outline" size="sm" @click="openCreate">创建第一个用户</Button>
    </div>

    <template #footer>
      <Pagination
        v-model:page="listPage"
        :page-size="listPageSize"
        :total="usersTotal"
        :page-sizes="[5, 20, 50, 100, 200]"
        bar
        show-page-size
        show-jump
        @update:page-size="list.setPageSize"
      />
    </template>


    <!-- ── 创建用户:定稿表单范式(useForm + zod)───────────────── -->
    <Dialog :open="createOpen" @update:open="createOpen = $event">
      <DialogContent class="max-w-[30rem]">
        <DialogHeader>
          <DialogTitle>+ 创建用户</DialogTitle>
        </DialogHeader>
        <form class="flex flex-col gap-3" @submit="onCreateSubmit">
          <FormField v-slot="{ componentField }" name="username">
            <FormItem>
              <FormLabel>用户名<span class="required-dot">*</span></FormLabel>
              <FormControl>
                <Input v-bind="componentField" placeholder="仅字母数字下划线，3-32 位" data-testid="create-username" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField v-slot="{ componentField }" name="display_name">
            <FormItem>
              <FormLabel>昵称</FormLabel>
              <FormControl>
                <Input v-bind="componentField" placeholder="可选，UI 显示用" data-testid="create-display" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField v-slot="{ componentField }" name="password">
            <FormItem>
              <FormLabel>初始密码<span class="required-dot">*</span></FormLabel>
              <div class="flex gap-1.5">
                <FormControl>
                  <Input v-bind="componentField" type="text" placeholder="至少 8 位含字母 + 数字" class="font-mono" />
                </FormControl>
                <Button type="button" variant="outline" @click="randomPassword">随机</Button>
              </div>
              <p class="m-0 text-caption text-muted-foreground">首登录后强制修改 · 至少 8 位含字母 + 数字</p>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField v-slot="{ componentField }" name="role">
            <FormItem>
              <FormLabel>角色</FormLabel>
              <FormControl>
                <RadioGroup v-bind="componentField" class="flex gap-5">
                  <label class="flex cursor-pointer items-center gap-1.5 text-body">
                    <RadioGroupItem value="user" /> {{ PLATFORM_ROLE_LABEL.user }}
                  </label>
                  <label class="flex cursor-pointer items-center gap-1.5 text-body">
                    <RadioGroupItem value="admin" /> {{ PLATFORM_ROLE_LABEL.admin }}
                  </label>
                  <label class="flex cursor-pointer items-center gap-1.5 text-body">
                    <RadioGroupItem value="super_admin" /> {{ PLATFORM_ROLE_LABEL.super_admin }}
                  </label>
                </RadioGroup>
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <DialogFooter class="mt-1">
            <Button type="button" variant="outline" @click="createOpen = false">取消</Button>
            <Button type="submit" :disabled="creating">{{ creating ? '创建中…' : '创建' }}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>

    <!-- ── 编辑昵称(单字段,无需校验真源,直受控)────────────────── -->
    <Dialog :open="announceOpen" @update:open="announceOpen = $event">
      <DialogContent class="w-[26.25rem]">
        <DialogHeader>
          <DialogTitle>发布公告</DialogTitle>
          <DialogDescription>
            面向全员的通知(权限方案 §3.2);到期的公告自动从列表消失。
          </DialogDescription>
        </DialogHeader>
        <div class="space-y-3">
          <div>
            <label class="mb-1 block text-caption text-muted-foreground">标题</label>
            <Input v-model="announceForm.title" data-testid="announce-title" placeholder="如:今晚 23:00 停服迁移" />
          </div>
          <div>
            <label class="mb-1 block text-caption text-muted-foreground">正文</label>
            <Input v-model="announceForm.body" data-testid="announce-body" placeholder="补充说明(可选)" />
          </div>
          <div>
            <label class="mb-1 block text-caption text-muted-foreground">有效期(小时,0 = 永久)</label>
            <Input v-model.number="announceForm.hours" type="number" min="0" data-testid="announce-hours" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" size="sm" @click="announceOpen = false">取消</Button>
          <Button size="sm" :disabled="!announceForm.title.trim() || announcing" data-testid="announce-submit" @click="submitAnnouncement">
            {{ announcing ? '发布中…' : '发布' }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <Dialog :open="editOpen" @update:open="editOpen = $event">
      <DialogContent class="max-w-[26.25rem]">
        <DialogHeader>
          <DialogTitle>编辑用户</DialogTitle>
        </DialogHeader>
        <div v-if="editTarget" class="flex flex-col gap-3">
          <div class="flex flex-col gap-1.5">
            <span class="text-label font-medium text-signal-ink">用户名</span>
            <Input :model-value="editTarget.username" disabled />
          </div>
          <div class="flex flex-col gap-1.5">
            <span class="text-label font-medium text-signal-ink">昵称</span>
            <Input v-model="editDisplayName" placeholder="可选" data-testid="edit-display" />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" @click="editOpen = false">取消</Button>
          <Button :disabled="editSubmitting" data-testid="edit-submit" @click="submitEdit">
            {{ editSubmitting ? '保存中…' : '保存' }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- ── 重置密码结果(仅显示一次)────────────────────────────── -->
    <Dialog :open="resetOpen" @update:open="resetOpen = $event">
      <DialogContent class="max-w-[26.25rem]">
        <DialogHeader>
          <DialogTitle>重置密码</DialogTitle>
        </DialogHeader>
        <div v-if="resetResult" class="flex flex-col items-center gap-2 text-center">
          <p class="m-0 text-body">新密码已生成（仅显示一次）：</p>
          <code class="rounded-field bg-signal-failed/10 px-4 py-2.5 font-mono text-[1rem] font-bold text-signal-failed" data-testid="reset-pw">
            {{ resetResult.new_password }}
          </code>
          <Button variant="outline" size="sm" @click="copyResetPw">复制</Button>
          <p class="m-0 mt-2 text-caption leading-relaxed text-muted-foreground">
            目标用户：<b>{{ resetResult.username }}</b>（{{ resetResult.user_id }}）<br>
            首登录后强制修改 · 安全起见请通过安全渠道告知本人
          </p>
        </div>
        <DialogFooter>
          <Button @click="resetOpen = false">关闭</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- ── 删除 + 资源处置三选一(P2-2,权限方案 §4.3)───────────── -->
    <Dialog :open="deleteOpen" @update:open="deleteOpen = $event">
      <DialogContent class="max-w-[35rem]">
        <DialogHeader>
          <DialogTitle>删除用户并处置资源</DialogTitle>
        </DialogHeader>
        <div v-if="deleteTarget" class="flex flex-col gap-3">
          <p class="m-0 text-body leading-relaxed">
            此操作不可撤销。用户 <code class="rounded-chip bg-signal-failed/10 px-1.5 font-mono text-signal-failed">{{ deleteTarget.username }}</code>
            的<b>执行台账恒保留</b>(归属展示为「已注销」);其 case 目录当场清扫。请选择其私有场景的处置方式:
          </p>
          <RadioGroup v-model="disposal" class="gap-2" data-testid="disposal-group">
            <label class="disposal-opt" :class="{ on: disposal === 'publicize' }">
              <RadioGroupItem value="publicize" data-testid="disposal-publicize" />
              <span class="flex flex-col gap-0.5">
                <span class="text-body font-medium">转为公共库(推荐)</span>
                <span class="m-0 text-caption text-muted-foreground">私有场景转为公共场景,署名保留原作者快照。</span>
              </span>
            </label>
            <label class="disposal-opt" :class="{ on: disposal === 'transfer' }">
              <RadioGroupItem value="transfer" data-testid="disposal-transfer" />
              <span class="flex flex-col gap-0.5">
                <span class="text-body font-medium">转让给指定成员</span>
                <span class="m-0 text-caption text-muted-foreground">场景归属改写(数据集/方案随场景走);个人别名转为团队共享;受让人收通知。</span>
              </span>
            </label>
            <label class="disposal-opt" :class="{ on: disposal === 'purge' }">
              <RadioGroupItem value="purge" data-testid="disposal-purge" />
              <span class="flex flex-col gap-0.5">
                <span class="text-body font-medium">一并删除</span>
                <span class="m-0 text-caption text-signal-failed">场景及其数据集/方案/收藏全部删除,不可恢复。</span>
              </span>
            </label>
          </RadioGroup>

          <label v-if="disposal === 'transfer'" class="flex flex-col gap-1">
            <span class="text-caption text-muted-foreground">受让成员</span>
            <Select v-model="transferTo">
              <SelectTrigger class="w-full" data-testid="transfer-to"><SelectValue placeholder="选择成员" /></SelectTrigger>
              <SelectContent>
                <SelectItem v-for="u in transferCandidates" :key="u.id" :value="String(u.id)">
                  {{ u.display_name || u.username }}({{ u.username }})
                </SelectItem>
              </SelectContent>
            </Select>
          </label>

          <p class="m-0 text-body">
            要继续请输入 <code class="font-mono">{{ deleteTarget.username }}</code> 确认
            <span v-if="disposal === 'purge'" class="text-signal-failed">(连带删除场景,请再次确认)</span>:
          </p>
          <Input v-model="deleteConfirmInput" :placeholder="`输入 ${deleteTarget.username} 以确认`" data-testid="delete-confirm" />
        </div>
        <DialogFooter>
          <Button variant="outline" @click="deleteOpen = false">取消</Button>
          <Button
            variant="destructive"
            :disabled="!deleteConfirmed || deleteSubmitting"
            data-testid="delete-submit"
            @click="submitDelete"
          >{{ deleteSubmitting ? '删除中…' : '确认删除' }}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </ListPage>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toTypedSchema } from '@/utils/zod-typed-schema'
import { z } from 'zod'
import { useForm } from 'vee-validate'
import { avatarColor } from '@/utils/avatarColor'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { useUsersStore } from '@/stores/users'
import * as notificationsApi from '@/api/notifications'
import { useAuthStore } from '@/stores/auth'
import * as usersApi from '@/api/users'
import { useServerList } from '@/composables/useServerList'
import { mediumDateTime } from '@/utils/datetime'
import { PLATFORM_ROLE_LABEL, platformRoleLabel, type PlatformRole } from '@/utils/platformRole'
import { userRowActions } from '@/utils/rowCaps'
import type { UserOut, ResetPasswordOut } from '@/api/users'
import ListPage from '@/layouts/ListPage.vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { FormField, FormItem, FormLabel, FormControl, FormMessage } from '@/components/ui/form'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { Pagination } from '@/components/ui/pagination'

const usersStore = useUsersStore()
const authStore = useAuthStore()

// ── filters & visible rows(M4:q/角色下推服务端,Page 信封)──────
// useServerList 观察 params 签名:搜索词/角色任一变化 → 防抖重拉 + 回页 1。
// syncUrl:钻取进「该用户的访问令牌」子页再返回时,q/page 由 URL 恢复
// (role 本页自持并入 query,syncUrl 的「其余既有 query 原样保留」会带它走)。
const route = useRoute()
const router = useRouter()
const searchQuery = ref(typeof route.query.q === 'string' ? route.query.q : '')
const roleFilter = ref<'all' | 'super_admin' | 'admin' | 'user'>(
  ['super_admin', 'admin', 'user'].includes(String(route.query.role))
    ? String(route.query.role) as 'super_admin' | 'admin' | 'user'
    : 'all')
const initialPage = Number.parseInt(String(route.query.page ?? '1'), 10)

watch(roleFilter, (r) => {
  void router.replace({ query: {
    ...route.query, role: r === 'all' ? undefined : r } })
})

const list = useServerList<UserOut, Record<string, string | number | boolean | undefined>>({
  fetch: (params) => usersApi.list(params),
  params: () => ({
    q: searchQuery.value.trim() || undefined,
    role: roleFilter.value === 'all' ? undefined : roleFilter.value,
  }),
  pageSize: 50,
  pagerKey: 'users',
  syncUrl: true,
  initialPage: Number.isFinite(initialPage) && initialPage >= 1 ? initialPage : 1,
})
const visibleUsers = computed(() => list.items.value)
const usersTotal = computed(() => list.total.value)
const listPage = list.page
const listPageSize = computed(() => list.pageSize.value)
async function reloadList(): Promise<void> {
  await list.reload()
}

const adminCount = computed(() => list.items.value.filter((u) => roleOf(u) === 'super_admin').length)
const activeCount = computed(() => list.items.value.filter((u) => u.is_active).length)

const metaText = computed(() => {
  return `${usersTotal.value} 个用户 · ${activeCount.value} 启用 · ${adminCount.value} 超级管理员`
})

// ── row helpers ─────────────────────────────────────────
function isSelf(row: UserOut): boolean {
  return row.id === authStore.currentUser?.id
}

/** authz W1 三级角色(user | admin | super_admin)。列表行来自后端实时
 * 响应,role 一定是新值(is_admin 派生位已停发)。文案单点
 * utils/platformRole.ts(D11 称谓统一)。 */
type Role = PlatformRole
function roleOf(u: UserOut): Role {
  const r = (u as { role?: Role }).role
  if (r === 'user' || r === 'admin' || r === 'super_admin') return r
  return 'user'
}
function roleLabel(r: Role): string { return platformRoleLabel(r) }
function roleChipClass(r: Role): string {
  return r === 'super_admin' ? 'bg-signal-failed/10 text-signal-failed'
    : r === 'admin' ? 'bg-info/10 text-info'
    : 'bg-signal-soft text-signal'
}

/** 行操作只读后端下发的能力位(utils/rowCaps 的纯适配;授权体系切片 2d)。
 *  末位在职超管的判定在后端(全平台一次计数)—— 此前这里按当前页的行数估,
 *  跨页会误判,且数的是全部超管而不是在职的。 */
function acts(row: UserOut) {
  return userRowActions(row)
}

/** 菜单项 → 既有 testid(用例按它找) */
const MENU_TESTID: Record<string, string> = {
  editProfile: 'act-edit',
  resetPassword: 'act-reset-pw',
  deactivate: 'act-toggle-active',
  activate: 'act-toggle-active',
  delete: 'act-delete',
}
function menuItemTestId(key: string): string {
  return key.startsWith('setRole:') ? `act-role-${key.slice('setRole:'.length)}` : MENU_TESTID[key]
}

async function onMenuItem(key: string, row: UserOut): Promise<void> {
  if (key === 'editProfile') openEdit(row)
  else if (key === 'resetPassword') await resetPassword(row)
  else if (key === 'deactivate') await setActive(row, false)
  else if (key === 'activate') await setActive(row, true)
  else if (key === 'delete') openDelete(row)
  else if (key.startsWith('setRole:')) await setRole(row, key.slice('setRole:'.length) as Role)
}

function rowClass(row: UserOut): string {
  return [
    isSelf(row) ? 'self-row' : '',
    !row.is_active ? 'inactive-row' : '',
  ].join(' ')
}

function formatDate(value: string): string {
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return mediumDateTime(d).slice(0, 10)
}

// ── 行钻取:点行 / 用户名进用户页(概览 + 访问令牌…,可扩展的按用户钻取面)──
function openDetail(row: UserOut): void {
  void router.push(`/admin/users/${row.id}`)
}

async function setRole(row: UserOut, target: Role): Promise<void> {
  try {
    await usersStore.patchUser(row.id, { role: target })
    void reloadList()
    toast.success(`${row.username} 已设为 ${platformRoleLabel(target)}`)
  } catch {
    showError('修改', undefined, usersStore.lastError)
  }
}

async function setActive(row: UserOut, active: boolean): Promise<void> {
  try {
    await usersStore.patchUser(row.id, { is_active: active })
    void reloadList()
    toast.success(`已${active ? '启用' : '停用'} ${row.username}`)
  } catch {
    showError('修改', undefined, usersStore.lastError)
  }
}

// ── reset password ──────────────────────────────────────
const resetOpen = ref(false)
const resetResult = ref<ResetPasswordOut | null>(null)

async function resetPassword(row: UserOut): Promise<void> {
  try {
    const out = await usersApi.resetPassword(row.id)
    resetResult.value = out
    resetOpen.value = true
  } catch {
    showError('修改', undefined, usersStore.lastError)
  }
}

async function copyResetPw() {
  if (!resetResult.value) return
  try {
    await navigator.clipboard.writeText(resetResult.value.new_password)
    toast.success('已复制到剪贴板')
  } catch {
    toast.warning('复制失败，请手动复制')
  }
}

// ── create user(定稿表单范式:useForm + zod)──────────────
const createOpen = ref(false)
const announceOpen = ref(false)
const announcing = ref(false)
const announceForm = ref({ title: '', body: '', hours: 0 })

async function submitAnnouncement(): Promise<void> {
  if (!announceForm.value.title.trim()) return
  announcing.value = true
  try {
    const out = await notificationsApi.postAnnouncement({
      title: announceForm.value.title.trim(),
      body: announceForm.value.body.trim(),
      hours: Number.isFinite(announceForm.value.hours) ? Math.max(0, announceForm.value.hours) : 0,
    })
    toast.success(`公告已发布(送达 ${out.delivered} 人)`)
    announceOpen.value = false
    announceForm.value = { title: '', body: '', hours: 0 }
  } catch (e) {
    showError('发布公告', e)
  } finally {
    announcing.value = false
  }
}
const creating = ref(false)

const createSchema = toTypedSchema(z.object({
  username: z.string()
    .min(1, '请输入用户名')
    .regex(/^[A-Za-z0-9_]{3,32}$/, '3-32 位字母数字下划线'),
  display_name: z.string().optional(),
  password: z.string()
    .min(1, '请输入初始密码')
    .refine((v) => v.length >= 8 && /[A-Za-z]/.test(v) && /\d/.test(v), '至少 8 位含字母 + 数字'),
  role: z.enum(['user', 'admin', 'super_admin']),
}))

const { handleSubmit, resetForm, setFieldValue } = useForm({
  validationSchema: createSchema,
  initialValues: { username: '', display_name: '', password: '', role: 'user' as const },
})

function randomString(len: number): string {
  const chars = 'abcdefghjkmnpqrstuvwxyz23456789'
  let s = ''
  for (let i = 0; i < len; i++) s += chars[Math.floor(Math.random() * chars.length)]
  return s
}

function randomPassword() {
  // 保证含字母 + 数字(只换密码字段,其余输入不动)
  let s = ''
  while (!(/[A-Za-z]/.test(s) && /\d/.test(s) && s.length >= 8)) {
    s = randomString(12)
  }
  setFieldValue('password', s)
}

const onCreateSubmit = handleSubmit(async (values) => {
  if (creating.value) return
  creating.value = true
  try {
    await usersStore.createUser({
      username: values.username,
      display_name: values.display_name || undefined,
      password: values.password,
      role: values.role,
    })
    toast.success(`已创建用户 ${values.username}`)
    createOpen.value = false
    void reloadList()
  } catch {
    showError('创建', undefined, usersStore.lastError)
  } finally {
    creating.value = false
  }
})

function openCreate() {
  resetForm({
    values: {
      username: '',
      display_name: '',
      password: randomString(12),
      role: 'user',
    },
  })
  createOpen.value = true
}

// ── edit user(单字段,无需 schema)─────────────────────────
const editOpen = ref(false)
const editSubmitting = ref(false)
const editTarget = ref<UserOut | null>(null)
const editDisplayName = ref('')

function openEdit(row: UserOut) {
  editTarget.value = row
  editDisplayName.value = row.display_name ?? ''
  editOpen.value = true
}

async function submitEdit() {
  if (!editTarget.value) return
  editSubmitting.value = true
  try {
    await usersStore.patchUser(editTarget.value.id, {
      display_name: editDisplayName.value,
    })
    toast.success(`已更新 ${editTarget.value.username}`)
    editOpen.value = false
    void reloadList()
  } catch {
    showError('保存', undefined, usersStore.lastError)
  } finally {
    editSubmitting.value = false
  }
}

// ── delete user(输入用户名硬确认)─────────────────────────
const deleteOpen = ref(false)
const deleteSubmitting = ref(false)
const deleteTarget = ref<UserOut | null>(null)
const deleteConfirmInput = ref('')

const deleteConfirmed = computed(() =>
  Boolean(deleteTarget.value && deleteConfirmInput.value === deleteTarget.value.username),
)
/** P2-2 处置三选一(默认转公共库);transfer 需受让人;purge 二次确认在文案。 */
const disposal = ref<'publicize' | 'transfer' | 'purge'>('publicize')
const transferTo = ref('')

const transferCandidates = computed(() =>
  list.items.value.filter((u) => u.id !== deleteTarget.value?.id && u.is_active),
)

function openDelete(row: UserOut) {
  deleteTarget.value = row
  deleteConfirmInput.value = ''
  disposal.value = 'publicize'
  transferTo.value = ''
  deleteOpen.value = true
}

async function submitDelete() {
  if (!deleteTarget.value || !deleteConfirmed.value) return
  if (disposal.value === 'transfer' && !transferTo.value) {
    toast.error('请选择受让成员')
    return
  }
  deleteSubmitting.value = true
  try {
    await usersStore.deleteUser(deleteTarget.value.id, {
      disposal: disposal.value,
      ...(disposal.value === 'transfer' ? { transfer_to: Number(transferTo.value) } : {}),
    })
    void reloadList()
    toast.success(`已删除 ${deleteTarget.value.username}(处置:${
      disposal.value === 'publicize' ? '转公共库' : disposal.value === 'transfer' ? '转让' : '一并删除'
    })`)
    deleteOpen.value = false
  } catch {
    showError('删除', undefined, usersStore.lastError)
  } finally {
    deleteSubmitting.value = false
  }
}

// ── init ────────────────────────────────────────────────
onMounted(async () => {
  try {
    await reloadList()
  } catch {
    // useServerList 默认 onError 已弹全局提示
  }
})
</script>

<style scoped>
.avatar {
  @apply mr-1.5 inline-flex h-[1.125rem] w-[1.125rem] items-center justify-center rounded-full text-[0.625rem] font-bold text-avatar-ink;
}

.username {
  @apply font-medium text-signal-ink;
}

/* 钻取入口:整行可点进用户页,用户名再给一道链接暗示 */
:deep(tr[data-testid^="user-row-"]:hover) td {
  background: color-mix(in srgb, var(--color-signal, var(--sl-accent)) 4%, transparent);
}

.username.drill:hover {
  text-decoration: underline;
}

.username.self {
  @apply font-semibold;
}

.you-mark {
  @apply ml-1 rounded-chip bg-signal-soft px-[0.3125rem] text-[0.59375rem] font-bold text-signal;
}

/* 末位保护等人话的提示记号(原因在 title 里,后端 blockedReason) */
.blocked-mark {
  @apply ml-1 text-signal-warn;
}

.chip {
  @apply inline-flex items-center rounded-chip px-2 py-0.5 text-[0.65625rem] font-semibold;
}

/* 自现行浅绿底;停用行淡红底 + 用户名/昵称划线 */
:deep(.self-row) {
  background: rgb(var(--proof-rgb-passed) / 0.05);
}

:deep(.inactive-row .username),
:deep(.inactive-row .muted) {
  text-decoration: line-through;
}

.empty-cta {
  @apply flex flex-col items-center gap-2.5 rounded-empty border border-signal-line bg-signal-card py-10 text-center;
}

.empty-cta p {
  @apply m-0 text-body text-muted-foreground;
}
</style>


<style scoped>
/* 处置三选一选项卡(审计 chip 样式随面板迁 AuditLogPanel) */
.disposal-opt {
  display: flex;
  gap: 0.625rem;
  padding: 0.625rem 0.75rem;
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  cursor: pointer;
}
.disposal-opt.on { border-color: var(--sl-accent); background: var(--proof-selected); }
</style>
