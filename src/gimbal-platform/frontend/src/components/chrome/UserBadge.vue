<!-- UserBadge.vue — 全站唯一顶栏(Topbar)右端的用户区(归一前贯通顶栏与收拢顶条
     两态共用同一颗:账号入口不随 chrome 态在「侧栏底部 ↔ 右上角」
     之间换位)。
     横排单行 = 铃铛(NotificationBell)+ 身份下拉(用户名 + 用户类型):
     个人设置 / 访问令牌 / 登出。
     原侧栏底部 footer 两行(用户名行 → 个人设置、铃铛 + 登出行)与折叠态
     纵排图标随「用户区迁入顶栏」退役:侧栏只剩折叠钮 + 项目身份区 + 导航。
     深色 chrome 专用。 -->
<template>
  <div class="flex shrink-0 items-center gap-3">
    <NotificationBell />
    <DropdownMenu>
      <DropdownMenuTrigger as-child>
        <button
          type="button"
          class="identity-trigger flex cursor-pointer items-center gap-1 rounded-chip border border-transparent px-1.5 py-0.5 transition-colors hover:border-nav-text/20"
          aria-label="账号菜单"
          data-testid="user-badge-trigger"
        >
          <span v-if="auth.currentUser" class="flex items-center gap-1">
            <span class="username max-w-24 truncate text-body font-medium text-nav-text">
              {{ auth.currentUser.display_name || auth.currentUser.username }}
            </span>
            <span class="role-chip" :class="role === 'super_admin' ? 'role-chip--super' : ''">{{ roleLabel }}</span>
            <span
              v-if="pendingTokens" class="token-dot" aria-label="有令牌即将到期或已失效"
            ></span>
          </span>
          <ChevronDownIcon class="h-3 w-3 text-nav-muted" />
        </button>
      </DropdownMenuTrigger>
      <!-- portal 到 body = 根层叠上下文:默认 z-50 压不过侧栏 z-[1000] /
           顶栏 z-[1001],窄屏菜单左侧伸进侧栏区会被盖住 → 提到菜单档 1200
           (与切换器菜单同档,Toast 3000 之下)。 -->
      <DropdownMenuContent align="end" class="z-[1200] w-44">
        <div class="px-2 py-1.5">
          <p class="text-body font-medium">{{ auth.currentUser?.username }}</p>
          <p class="text-caption text-muted-foreground">{{ roleLabel }} · 个人设置在此管理账号</p>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem data-testid="user-badge-profile-item" @click="goProfile">
          <GearIcon class="h-3.5 w-3.5" /> 个人设置
        </DropdownMenuItem>
        <DropdownMenuItem data-testid="user-badge-tokens-item" @click="goTokens">
          <LockClosedIcon class="h-3.5 w-3.5" />
          <span class="flex-1">访问令牌</span>
          <span v-if="pendingTokens" class="pending-chip">{{ pendingTokens }} 待处理</span>
        </DropdownMenuItem>
        <DropdownMenuItem class="text-signal-failed" data-testid="user-badge-logout" @click="onLogout">
          <ExitIcon class="h-3.5 w-3.5" /> 登出
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ChevronDownIcon, ExitIcon, GearIcon, LockClosedIcon } from '@radix-icons/vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import NotificationBell from '@/components/chrome/NotificationBell.vue'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { listAccessTokens } from '@/api/access-tokens'

const auth = useAuthStore()
const router = useRouter()

// 文案①:补 super_admin(三级角色 authz W1)—— 缺位时徽章显示原始串
const ROLE_LABELS: Record<string, string> = {
  user: '用户', member: '成员', admin: '管理员', super_admin: '超级管理员',
}
const role = computed(() => auth.role)
const roleLabel = computed(() => ROLE_LABELS[auth.role] ?? auth.role)

function goProfile() {
  router.push('/profile')
}

function goTokens() {
  router.push('/profile/tokens')
}

// webhook v4 §8:用户区的待处理数口径 = 7 天内到期 + 已失效(个人令牌)。
const pendingTokens = ref(0)

onMounted(async () => {
  // authz W5:个人令牌开放至全体用户 —— 角色门删除,人人可有待处理角标
  try {
    const env = await listAccessTokens('personal')
    pendingTokens.value = env.items.filter((t) =>
      t.status === 'invalidated' || (t.status === 'active' && t.expiresAt
        && new Date(t.expiresAt).getTime() - Date.now() < 7 * 86400e3)).length
  } catch { /* 不可达时不出角标 */ }
})

async function onLogout() {
  await auth.logout()
  router.push('/login')
}
</script>

<style scoped>
.token-dot {
  width: 0.375rem;
  height: 0.375rem;
  border-radius: 62.4375rem;
  background: var(--proof-dark-warning);
}
.pending-chip {
  font-size: 0.625rem;
  font-weight: 700;
  padding: 0 0.375rem;
  border-radius: 62.4375rem;
  background: var(--proof-warning-bg);
  color: var(--proof-warning);
}
.role-chip {
  padding: 0 0.375rem;
  border-radius: 62.4375rem;
  font-size: 0.625rem;
  background: rgb(var(--proof-rgb-nav-text) / 12%);
  /* 恒亮色:role-chip 常驻深色 chrome —— 取雪色通道,不随主题令牌翻转 */
  color: rgb(var(--proof-rgb-nav-text) / 72%);
}
/* super_admin 专属高亮:品牌点缀晨光(规范 accent;两主题恒定 —— chrome 恒暗) */
.role-chip--super {
  background: rgb(var(--proof-rgb-accent) / 16%);
  color: var(--proof-accent);
  box-shadow: inset 0 0 0 1px rgb(var(--proof-rgb-accent) / 40%);
}
</style>
