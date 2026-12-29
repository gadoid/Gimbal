<!-- CredentialRefsSheet.vue — 「被引用」反查侧板,个人凭证页与项目凭证面板共用
     (2026-12-23 维护动线收尾片,页面稿 P02「查看引用」;此前内联在 Auths.vue)。
     数据怎么取各池自己定(个人池 GET /auths/{id}/references;项目池
     GET /projects/{id}/credentials/{cid}/references),回包同一个形状 —— 这里只管
     展示:身份条目按 ref 装载本账户(链到条目详情)→ 场景经条目取到凭据
     (链到场景详情,按 kind 标 模板 / 快照;快照不进计数);不可见的只计数、
     不显名。底部留给各池自己的提示(插槽 footer:个人池的「删除会被拦截」
     预警)。原型 H-auths-v2 = 右侧滑入面板:Sheet(side=right)。 -->
<template>
  <Sheet :open="open" @update:open="emit('update:open', $event)">
    <SheetContent
      side="right"
      class="flex w-[28.75rem] max-w-[92vw] flex-col gap-0 p-0 sm:max-w-[28.75rem]"
      data-testid="refs-sheet"
    >
      <SheetHeader class="border-b border-signal-line px-4 py-3">
        <SheetTitle class="text-left">{{ title }}</SheetTitle>
        <SheetDescription class="text-left">{{ description }}</SheetDescription>
      </SheetHeader>
      <div class="flex-1 overflow-y-auto px-4 py-3 text-caption">
        <p v-if="loading" class="m-0 py-4 text-center text-muted-foreground">扫描引用中…</p>
        <template v-else-if="data">
          <h4 class="m-0 mb-1.5 text-label font-semibold text-signal-ink">
            身份条目({{ data.identityRefs.length }})
          </h4>
          <div v-for="a in data.identityRefs" :key="a.aliasName" class="ref-row">
            <router-link
              :to="`/service-admin/${encodeURIComponent(a.aliasName)}?tab=credential`"
              class="mono link"
            >{{ a.aliasName }}</router-link>
            <span class="ref-dim">→ {{ a.baseService }} · {{ envName(a.envId) }} · {{ refModeText(a) }}</span>
          </div>
          <p v-if="!data.identityRefs.length" class="ref-dim m-0">无身份条目装载</p>

          <h4 class="m-0 mb-1.5 mt-4 text-label font-semibold text-signal-ink">
            场景引用(可见 {{ data.scenarioRefs.visible.length }})
          </h4>
          <div v-for="v in data.scenarioRefs.visible" :key="v.scenarioId" class="ref-row">
            <router-link :to="`/scenarios/${v.scenarioId}/detail`" class="link">
              {{ v.name }}
            </router-link>
            <span
              v-for="k in v.kinds"
              :key="k"
              class="svc-flag"
              :class="KIND_TONE[k] ?? 'ink'"
              :title="kindTitle(k)"
            >{{ kindLabel(k) }}</span>
          </div>
          <p v-if="!data.scenarioRefs.visible.length" class="ref-dim m-0">无可见场景引用</p>
          <p
            v-if="data.scenarioRefs.hidden_count"
            class="ref-dim m-0 mt-1"
            data-testid="refs-hidden-count"
          >另有 {{ data.scenarioRefs.hidden_count }} 条不可见(他人私有场景,仅计数不显名)</p>
          <slot name="footer" />
        </template>
      </div>
    </SheetContent>
  </Sheet>
</template>

<script setup lang="ts">
import type { AuthReferences, IdentityRefItem } from '@/api/auth_sessions'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'

withDefaults(defineProps<{
  open: boolean
  /** 侧板标题(各池自己拼:被引用 · 〈账户〉) */
  title: string
  loading: boolean
  data: AuthReferences | null
  /** 环境名(两页的 envs 同源;未命中各自回落) */
  envName: (envId: number | null) => string
  description?: string
}>(), {
  description: '身份条目按 ref 装载本账户;场景经条目取到凭据(§1.4)',
})

const emit = defineEmits<{ 'update:open': [open: boolean] }>()

/** 引用类型 → 徽标配色档:模板引用绿、快照(不拦截)灰、方案绑定蓝、执行配置琥珀、
 *  服务键默认命中紫。 */
const KIND_TONE: Record<string, string> = {
  template: 'green',
  snapshot: 'ink',
  scheme: 'blue',
  config: 'amber',
  service: 'violet',
}
const KIND_LABELS: Record<string, string> = {
  template: '模板', snapshot: '快照', scheme: '方案绑定', config: '执行配置',
  service: '服务键取用',
}
const KIND_TITLES: Record<string, string> = {
  template: 'steps 里的 ${auth.<条目名>.*} 模板 — 下次运行会用到',
  snapshot: 'config.users 的同名快照副本 — 自足,不随账户池轮换;不进列表的引用计数',
  scheme: '方案的绑定选了这个条目 — 按这个方案跑会用到',
  service: '步骤的服务键自己就是这个条目、没被绑定换名 — 运行时按服务键取用它;列表的引用计数与删除拦截都算它(都只看本人场景)',
  config: '执行配置的换用 / 参与者映射指到这个条目 — 项目默认行对未显式改选的运行生效;其余配置只在被方案固定时列得出(运行时显式选用的扫不到)',
}

function kindLabel(k: string): string {
  return KIND_LABELS[k] ?? k
}

function kindTitle(k: string): string {
  return KIND_TITLES[k] ?? k
}

function refModeText(a: IdentityRefItem): string {
  return a.refMode === 'username'
    ? `ref ${a.refUsername}`
    : 'ref 默认'
}
</script>

<style scoped>
.ref-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.1875rem 0;
  flex-wrap: wrap;
}

.ref-dim { font-size: 0.6875rem; color: var(--sl-ink-3); }

.link { color: var(--sl-accent); }
.link:hover { text-decoration: underline; }
</style>
