<!-- NotificationBell.vue — 通知铃铛(P1b/M2.5,权限方案 §3.3)。
     挂点:顶栏右端操作区第三颗图标钮(回到工作台 / 配色方案 / 通知 —— 三颗
     同一规格紧凑排;经 UserBadge 挂载),其后是身份下拉。
     面板横向范围 = 铃铛左缘 → 顶栏内容右缘(「铃铛这一列到最右边」):
     align=start 贴铃铛左缘向右铺,宽度 = 打开时量出的这段跨度(铃铛右边
     还有身份下拉,宽度随用户名长短浮动,不是定值);开着时随 resize 重量。
     原侧栏底部落点(anchor-rail:锚整条侧栏、面板弹到侧栏右侧的隐形锚点)
     随「用户区迁入顶栏」退役。
     30s 轮询 unread-count(不上长连接:活跃执行页已有 1s 轮询先例,
     为一个铃铛引入 WebSocket/SSE 不划算);顺带比对 roleVersion,
     变了 → refetch me(localStorage 角色快照的收敛钩子,§1.3 第六轮)。
     下拉:最近通知(未读优先)+ 全部已读;底部「查看全部」→ 通知中心、
     「管理通知类型」→ 个人设置 #notify(弹层内嵌按 type
     开关退役 —— 偏好管理收口到个人设置,弹层只管流水)。 -->
<template>
  <Popover v-model:open="open">
    <!-- 顶栏图标钮统一规格(与回到工作台 / 配色方案同一串):
         32×32、rounded-md、无边框、hover 白 5% 底;图标 16px。 -->
    <PopoverTrigger as-child>
      <button
        ref="bellEl"
        type="button"
        class="relative flex h-8 w-8 cursor-pointer items-center justify-center rounded-md text-nav-muted transition-colors duration-150 hover:bg-nav-text/5 hover:text-nav-text"
        data-testid="notification-bell"
        aria-label="通知"
        @click="onOpen"
      >
        <BellIcon class="h-4 w-4" />
        <span
          v-if="count > 0"
          class="absolute -right-1 -top-1 flex h-3.5 min-w-3.5 items-center justify-center rounded-full bg-nav-failed px-0.5 text-[0.5625rem] font-semibold text-nav-on-primary"
          data-testid="notification-badge"
        >{{ count > 99 ? '99+' : count }}</span>
      </button>
    </PopoverTrigger>
    <!-- portal 到 body = 根层叠上下文:默认 z-50 压不过侧栏 z-[1000] /
         顶栏 z-[1001] → 菜单档 1200(Toast 3000 之下)。宽度不定值:
         外层 w-auto 抱住内层按跨度量出的宽。 -->
    <PopoverContent side="bottom" align="start" :side-offset="6" class="z-[1200] w-auto p-0">
      <div class="bell-panel" :style="{ width: `${panelWidth}px` }">
        <div class="flex items-center justify-between border-b px-3 py-2">
          <span class="text-sm font-medium">通知</span>
          <button
            class="text-caption text-muted-foreground hover:text-primary"
            data-testid="notification-read-all"
            @click="onReadAll"
          >全部已读</button>
        </div>

        <div class="max-h-72 overflow-y-auto">
          <div v-if="loading" class="px-3 py-4 text-caption text-muted-foreground">加载中…</div>
          <div v-else-if="!items.length" class="px-3 py-4 text-caption text-muted-foreground">
            暂无通知
          </div>
          <button
            v-for="n in items"
            :key="n.id"
            class="block w-full border-b border-border px-3 py-2 text-left transition-colors last:border-0 hover:bg-muted"
            :class="{ 'bg-primary/10': !n.readAt }"
            :data-testid="`notification-item-${n.id}`"
            @click="onClickItem(n)"
          >
            <div class="flex items-center gap-1.5">
              <span v-if="!n.readAt" class="size-1.5 shrink-0 rounded-full bg-signal" />
              <span class="truncate text-body font-medium">{{ n.title }}</span>
            </div>
            <div class="mt-0.5 line-clamp-2 text-caption text-muted-foreground">{{ n.body }}</div>
            <div class="mt-0.5 text-[0.625rem] text-muted-foreground">{{ relTime(n.createdAt) }}</div>
          </button>
        </div>

        <!-- 弹层只留 30 条滚动,整页视图走通知中心 -->
        <button
          type="button"
          class="block w-full border-t px-3 py-2 text-center text-caption text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          data-testid="bell-view-all"
          @click="open = false; router.push('/notifications')"
        >查看全部 →</button>

        <!-- 类型开关的管理收口到个人设置:弹层不再内嵌
             按 type 开关 —— 偏好是低频设置,混在通知流水里既挤占弹层
             又让人误以为在这里调;个人设置 #notify 已有同一份偏好的
             开关面板(身份卡「通知偏好」同锚点)。 -->
        <button
          type="button"
          class="block w-full border-t px-3 py-2 text-center text-caption text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          data-testid="bell-manage"
          @click="open = false; router.push('/profile/account#notify')"
        >管理通知类型 →</button>
      </div>
    </PopoverContent>
  </Popover>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { BellIcon } from '@radix-icons/vue'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import * as api from '@/api/notifications'
import type { NotificationItem } from '@/api/notifications'
import { useAuthStore } from '@/stores/auth'
import { relTime } from '@/utils/datetime'

const POLL_MS = 30_000

const auth = useAuthStore()
const router = useRouter()
const open = ref(false)
const loading = ref(false)
const count = ref(0)
const items = ref<NotificationItem[]>([])
let timer: ReturnType<typeof setInterval> | null = null

const bellEl = ref<HTMLElement | null>(null)
/** 面板宽(px)= 顶栏内容右缘 − 铃铛左缘:点铃铛时量一次,开着时随 resize 重量。 */
const panelWidth = ref(0)

function measurePanel(): void {
  const bell = bellEl.value
  // 铃铛所在顶栏(<header>):其内容右缘 = 边框盒右缘 − 右内距
  const bar = bell?.closest('header')
  if (!bell || !bar) return
  const inset = parseFloat(getComputedStyle(bar).paddingRight) || 0
  panelWidth.value = bar.getBoundingClientRect().right - inset - bell.getBoundingClientRect().left
}

async function poll() {
  // authz W6 只能改密门:强制改密期间其余接口一律 403 —— 轮询停摆
  // (评审 R4),改密成功后下一个 tick 自然恢复。
  if (auth.mustChangePassword) return
  try {
    const out = await api.unreadCount()
    count.value = out.count
    // 角色版本比对:变了 → refetch me(localStorage 快照收敛)
    const me = auth.currentUser
    if (out.roleVersion && me) {
      const localVer = (me as { updated_at?: string }).updated_at ?? ''
      if (localVer && out.roleVersion !== localVer) {
        void auth.fetchMe()
      }
    }
  } catch {
    /* 轮询软失败:下次再试 */
  }
}

async function loadList() {
  if (auth.mustChangePassword) return
  loading.value = true
  try {
    const out = await api.list({ page: 1, pageSize: 30 })
    items.value = out.items
    count.value = out.unread
  } finally {
    loading.value = false
  }
}

function onOpen() {
  // 几何先量(与 open 无关):面板随本次点击挂载时宽度即已就位
  measurePanel()
  if (!open.value) return
  void loadList()
}

async function onReadAll() {
  await api.markRead(null)
  await loadList()
  await poll()
}

async function onClickItem(n: NotificationItem) {
  if (!n.readAt) {
    await api.markRead([n.id]).catch(() => undefined)
    n.readAt = new Date().toISOString()
    count.value = Math.max(0, count.value - 1)
  }
  if (n.link) {
    open.value = false
    void router.push(n.link)
  }
}

// 开着时窗口变了,面板右缘跟顶栏走
watch(open, (isOpen) => {
  if (isOpen) window.addEventListener('resize', measurePanel)
  else window.removeEventListener('resize', measurePanel)
})

onMounted(() => {
  void poll()
  timer = setInterval(poll, POLL_MS)
})
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
  window.removeEventListener('resize', measurePanel)
})
</script>
