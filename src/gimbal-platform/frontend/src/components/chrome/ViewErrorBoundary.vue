<!-- ViewErrorBoundary.vue — 内容区视图的错误边界(壳层件)。
     背景:App.vue 的 RouterView 走 page-fade(out-in),目标视图挂载/渲染
     抛错时旧页已被移走、新页进不来 → 内容区一片空白,只剩面包屑随路由
     更新,用户看到的就是「没有跳转」。本组件接住子视图错误,原地渲染
     「页面加载失败」卡(错误摘要 + 重试 + 回工作台),不再静默空白。
     结构(两条刻意的防坑):
     · v-if/v-else 两支是**不同组件**(ErrorCard / InnerView),不是同标签
       div 对 div —— 子视图在 patch 半途崩溃后,原地补丁(同标签、class /
       children 就地更新)实测会得到错乱的混合树;异型组件切换走整树
       卸载 + 挂载,没有该失败模式;
     · 恒定单根(veb-root)—— 根元素两次渲染间类型不变,对 Transition
       (page-fade)是合法单根子。
     - onErrorCaptured 返回 false:就地兜住,不向 app 冒泡(避免同错重复
       上报);「重试」= 清错 + 换渲染键强制重挂子树(重新走 setup / 取数)。 -->
<template>
  <div class="veb-root">
    <ViewErrorCard v-if="error" :message="error" @retry="retry" @home="goHome" />
    <InnerView v-else :key="renderKey">
      <slot />
    </InnerView>
  </div>
</template>

<script setup lang="ts">
import { defineComponent, h, onErrorCaptured, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

/** 错误卡(独立组件:与 InnerView 异型,切换 = 整树换) */
const ViewErrorCard = defineComponent({
  name: 'ViewErrorCard',
  props: { message: { type: String, required: true } },
  emits: ['retry', 'home'],
  setup(props, { emit }) {
    return () => h('div', { class: 'veb mx-auto w-full max-w-[57.5rem] px-4 pt-14', 'data-testid': 'view-error-boundary' }, [
      h('h1', { class: 'm-0 text-display font-semibold text-signal-ink' }, '页面加载失败'),
      h('p', { class: 'mt-2 text-body text-muted-foreground' },
        '目标页在渲染时出错,内容未能呈现;其余区域(顶栏 / 侧栏)不受影响。'),
      h('p', { class: 'mono mt-1 break-all text-caption text-muted-foreground', 'data-testid': 'view-error-detail' }, props.message),
      h('div', { class: 'mt-4 flex gap-2' }, [
        h('button', {
          type: 'button',
          class: 'cursor-pointer rounded-md bg-primary px-3 py-1.5 text-body font-medium text-primary-foreground transition-colors hover:bg-primary/90',
          'data-testid': 'view-error-retry',
          onClick: () => emit('retry'),
        }, '重试'),
        h('button', {
          type: 'button',
          class: 'cursor-pointer rounded-md border border-border px-3 py-1.5 text-body text-foreground transition-colors hover:bg-muted',
          'data-testid': 'view-error-home',
          onClick: () => emit('home'),
        }, '回工作台'),
      ]),
    ])
  },
})

/** 视图槽的桥接组件(独立组件:换 key = 槽子树整体重挂) */
const InnerView = defineComponent({
  name: 'ViewErrorBoundaryInner',
  setup(_, { slots }) {
    return () => h('div', { class: 'veb-inner' }, slots.default?.() ?? [])
  },
})

const router = useRouter()

const error = ref('')
const renderKey = ref(0)

// 同一布局级 viewKey 内导航(如项目内切模块 / 个人设置切页签)时自动清掉上一页的错误态
watch(() => router?.currentRoute?.value?.fullPath, () => {
  if (error.value) error.value = ''
})

onErrorCaptured((err) => {
  error.value = err instanceof Error ? err.message : String(err)
  return false
})

function retry(): void {
  error.value = ''
  renderKey.value += 1
}

function goHome(): void {
  error.value = ''
  void router.push('/home')
}
</script>
