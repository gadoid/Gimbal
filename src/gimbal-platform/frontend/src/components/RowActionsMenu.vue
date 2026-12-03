<!-- RowActionsMenu.vue — 行操作「⋯」菜单(场景 / 场景集列表与详情页共用)。
     菜单项由 utils/rowActions 的纯适配器按行级能力位生成,四段分隔
     (浏览与编辑 / 执行与复用 / 协作与流转 / 危险区),整段无项即隐藏、
     分隔线随之收起;危险区红字。资源约束置灰并带 hint,不删项。 -->
<template>
  <!-- 整表无项(宿主已把全部动作外显)→ 不给空 ⋯ -->
  <DropdownMenu v-if="groups.length">
    <DropdownMenuTrigger
      class="more-btn"
      :data-testid="triggerTestId"
      @click.stop="emit('open')"
    >⋯</DropdownMenuTrigger>
    <DropdownMenuContent align="end" class="sl-menu" :data-testid="`${triggerTestId}-menu`">
      <template v-for="(g, gi) in groups" :key="g.key">
        <DropdownMenuSeparator v-if="gi > 0" />
        <template v-for="item in g.items" :key="item.key">
          <DropdownMenuSub v-if="item.children">
            <DropdownMenuSubTrigger
              class="sl-menu-item"
              :data-testid="itemTestId(item.key)"
            >{{ item.label }}</DropdownMenuSubTrigger>
            <DropdownMenuSubContent class="sl-menu">
              <DropdownMenuItem
                v-for="ch in item.children"
                :key="ch.key"
                class="sl-menu-item"
                :disabled="ch.disabled"
                :data-testid="childTestId(item.key, ch.key)"
                @click="emit('select', item.key, ch.key)"
              >{{ ch.label }}</DropdownMenuItem>
            </DropdownMenuSubContent>
          </DropdownMenuSub>
          <DropdownMenuItem
            v-else
            class="sl-menu-item"
            :class="{ danger: item.danger }"
            :disabled="item.disabled"
            :data-testid="itemTestId(item.key)"
            :title="item.hint"
            @click="emit('select', item.key)"
          >{{ item.label }}</DropdownMenuItem>
        </template>
      </template>
    </DropdownMenuContent>
  </DropdownMenu>
</template>

<script setup lang="ts">
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator,
  DropdownMenuSub, DropdownMenuSubContent, DropdownMenuSubTrigger, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import type { RowActionGroup } from '@/utils/rowActions'

withDefaults(defineProps<{
  /** 适配器产物(utils/rowActions);空段已在适配器剔除 */
  groups: RowActionGroup[]
  triggerTestId: string
  /** 菜单项 testid(宿主定名,既有 testid 不变) */
  itemTestId: (key: string) => string
  childTestId?: (key: string, childKey: string) => string
}>(), {
  childTestId: (key, childKey) => `${key}-${childKey}`,
})

const emit = defineEmits<{
  /** 触发器被点(宿主借此预取,如按方案导出的方案清单) */
  open: []
  /** 一级项:其 key;二级项(按方案导出):父 key + 子 key */
  select: [key: string, childKey?: string]
}>()
</script>
