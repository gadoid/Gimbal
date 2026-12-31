<script setup lang="ts">
/** 方案工作台左栏:列表(默认置顶)、选中、新建、重命名/另存为方案/删除。
 *  readonly(父场景能力位 edit=false):只看可选,不显新建与行操作。
 *  固定了执行配置的方案在概要行出「固定 · 某某」(名字由宿主给;Q04)。
 *  第三步第四片(P10):待修复的方案出「待修复」标识,引用了账户组合的
 *  出「组合 · 某某」。 */
import type { SchemeV2 } from '@/api/scenario-composer'
import { schemeIsCompat } from '@/utils/scheme-workbench'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

defineProps<{
  schemes: SchemeV2[]          // default 已置顶(后端保证)
  selectedId: string | null
  loading?: boolean
  readonly?: boolean
  /** 执行配置行 → 名字(「固定 · 某某」标识);不给 = 不出标识 */
  execConfigNameOf?: (id: number) => string
  /** 账户组合行 → 名字(「组合 · 某某」标识);不给 = 不出标识 */
  comboNameOf?: (id: number) => string
}>()
defineEmits<{
  select: [schemeId: string]
  create: []
  rename: [scheme: SchemeV2]
  duplicate: [scheme: SchemeV2]
  delete: [scheme: SchemeV2]
}>()
</script>

<template>
  <aside class="scheme-list">
    <header class="zone-head">
      <span class="zone-name">方案</span>
      <span class="zone-count">{{ schemes.length }}</span>
    </header>
    <ul class="scheme-items">
      <li
        v-for="s in schemes"
        :key="s.schemeId"
        class="scheme-item"
        :class="{ selected: s.schemeId === selectedId }"
        data-testid="scheme-item"
        @click="$emit('select', s.schemeId)"
      >
        <div class="scheme-main">
          <span class="scheme-name">{{ s.name }}</span>
          <span v-if="!readonly" class="scheme-ops" @click.stop>
            <DropdownMenu>
              <DropdownMenuTrigger class="more-btn" title="更多操作">⋯</DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem v-if="!s.isDefault" @click="$emit('rename', s)">重命名</DropdownMenuItem>
                <!-- 另存为方案(原「复制派生」;页面稿 P10):宿主开弹窗列字段 -->
                <DropdownMenuItem @click="$emit('duplicate', s)">另存为方案…</DropdownMenuItem>
                <DropdownMenuItem
                  v-if="!s.isDefault"
                  class="text-signal-failed focus:bg-signal-failed/10 focus:text-signal-failed"
                  @click="$emit('delete', s)"
                >删除</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </span>
        </div>
        <div class="scheme-meta">
          <span v-if="s.isDefault" class="tag-default">默认</span>
          <!-- 待修复(组合依赖失效):不能运行 —— 标识置前,一眼看见 -->
          <span
            v-if="s.repairStatus === 'blocked'"
            class="badge badge-blocked"
            title="方案待修复(组合依赖失效):发起会被拒绝,选中后在编辑区修复"
            data-testid="scheme-item-blocked"
          >待修复</span>
          <!-- 旧兼容方案(改造计划 S11):带固定配置 / 直绑组合 / 服务绑定,按方案自己的
               条件运行 —— 与新方案分开显示;选中后编辑区有兼容区 -->
          <span
            v-if="schemeIsCompat(s)"
            class="badge badge-compat"
            title="旧兼容方案:自带固定执行配置 / 账户组合 / 服务绑定,按方案自己的条件运行;工作选择不自动套到它上面"
            data-testid="scheme-item-compat"
          >兼容</span>
          <span
            v-if="s.execConfigId != null && execConfigNameOf"
            class="badge badge-pin"
            :title="`固定了执行配置「${execConfigNameOf(s.execConfigId)}」:按这个方案运行都用这一套`"
            data-testid="scheme-item-pin"
          >固定 · {{ execConfigNameOf(s.execConfigId) }}</span>
          <span
            v-if="s.accountComboId != null && comboNameOf"
            class="badge"
            :title="`引用了账户组合「${comboNameOf(s.accountComboId)}」(旧模式:组合条目垫在方案自带的绑定之下)`"
            data-testid="scheme-item-combo"
          >组合 · {{ comboNameOf(s.accountComboId) }}</span>
          <span v-if="s.dataSetSelection.length" class="badge">{{ s.dataSetSelection.length }} 数据集</span>
          <span v-if="s.injectionEntryIds.length" class="badge">{{ s.injectionEntryIds.length }} 注入</span>
        </div>
      </li>
    </ul>
    <div v-if="!schemes.length" class="empty-state">
      <p>还没有方案 — 默认方案始终全量基线执行,可复制派生微调。</p>
      <Button v-if="!readonly" size="sm" variant="outline" @click="$emit('create')">+ 新建方案</Button>
    </div>
    <footer v-if="!readonly" class="list-footer">
      <Button size="sm" @click="$emit('create')">+ 新建方案</Button>
    </footer>
  </aside>
</template>

<style scoped>
/* zone-head 体系(CaseDataSetsList 同款):左竖线标题 + 计数徽标 */
.scheme-list { display: flex; flex-direction: column; gap: 0.625rem; min-height: 0; }
.zone-head { display: flex; align-items: center; gap: 0.625rem; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--color-text-primary);
  padding-left: 0.625rem; border-left: 3px solid var(--accent);
}
.zone-count {
  padding: 0.0625rem 0.375rem; font-size: 0.6875rem; font-weight: 600;
  color: var(--color-text-secondary); background: var(--soft-neutral-bg); border-radius: 0.1875rem;
}

/* 列表项:两层信息(名 + 操作 / 概要徽标行),卡片 + hover/选中态
   (平台行交互语言:hover 描边微光,选中 = 浅底 + 左侧 accent 竖条) */
.scheme-items { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.scheme-item {
  display: flex; flex-direction: column; gap: 0.375rem;
  padding: 0.625rem 0.75rem; background: var(--c-surface);
  border: 1px solid var(--color-border-tertiary); border-radius: 0.5rem; cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background 0.15s ease;
}
.scheme-item:hover {
  border-color: var(--accent);
  box-shadow: 0 1px 6px rgb(var(--proof-rgb-primary) / 0.12);
}
.scheme-item.selected {
  border-color: var(--accent-soft-border); background: var(--proof-selected);
  box-shadow: inset 2px 0 0 var(--accent);
}
.scheme-main { display: flex; align-items: center; gap: 0.375rem; }
.scheme-name {
  flex: 1; min-width: 0; font-weight: 600; font-size: 0.8125rem;
  color: var(--color-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.scheme-ops { flex: none; display: inline-flex; }
/* 「⋯」触达区:24px 方形热区,hover 反白(AssertionRegistryEditor .are-del 同款) */
.more-btn {
  width: 1.5rem; height: 1.5rem; display: inline-flex; align-items: center; justify-content: center;
  border: none; background: transparent; border-radius: 0.25rem; cursor: pointer;
  color: var(--color-text-secondary); font-size: 0.875rem; line-height: 1;
}
.more-btn:hover { background: var(--accent-soft); color: var(--accent); }

/* 概要徽标行:平台 tag 体系(10px/600/var(--soft-neutral-bg) 底);系统徽标 = 绿 tag */
.scheme-meta { display: flex; align-items: center; gap: 0.25rem; flex-wrap: wrap; }
.tag-default {
  font-size: 0.625rem; font-weight: 600; padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  color: var(--proof-passed); background: var(--proof-passed-bg); white-space: nowrap;
}
.badge {
  font-size: 0.625rem; font-weight: 600; padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  color: var(--color-text-secondary); background: var(--soft-neutral-bg); white-space: nowrap;
}
/* 待修复标识:平台 warn tag(amber)—— 与编辑头的「待修复」同色 */
.badge-blocked { color: var(--sl-warn); background: var(--proof-warning-bg); }
.badge-compat { color: var(--color-text-secondary); background: var(--soft-neutral-bg); border: 1px dashed var(--color-border-secondary); }

/* 空态(三处统一形状:dashed 框 + muted 文案 + 引导按钮) */
.empty-state {
  display: flex; flex-direction: column; align-items: center; gap: 0.625rem;
  padding: 1.125rem 1rem; text-align: center;
  border: 1px dashed var(--color-border-tertiary); border-radius: 0.5rem;
}
.empty-state p { margin: 0; font-size: 0.75rem; color: var(--color-text-tertiary); }

.list-footer { display: flex; padding-top: 0.125rem; }
</style>
