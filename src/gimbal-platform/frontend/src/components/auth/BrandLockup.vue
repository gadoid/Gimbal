<!-- BrandLockup.vue — 品牌锁排「图形 + Proof + 见证」(Proof Design V1.1 §3.2)。
     登录 / 官网 / 发布材料用三段锁排(md:整体宽 180px 档,图形 24px);
     窄屏登录壳收成 sm(图形 20px);应用侧栏 / 顶栏只用「图形 + Proof」,
     不走本组件(见 AppTopbar / CollapsedTopbar)。标准写法 Proof(展示性标题
     才用 PROOF),中文「见证」;分隔线 = 雪色 35%。颜色 currentColor,随父级。 -->
<template>
  <div class="brand-lockup" :class="size" role="img" aria-label="Proof · 见证" data-testid="brand-lockup">
    <BrandLogo :size="size" />
    <span class="lockup-name">Proof</span>
    <span class="lockup-divider" aria-hidden="true" />
    <span class="lockup-cn">见证</span>
  </div>
</template>

<script setup lang="ts">
import BrandLogo from '@/components/chrome/BrandLogo.vue'

withDefaults(defineProps<{ size?: 'sm' | 'md' }>(), { size: 'md' })
</script>

<style scoped>
.brand-lockup {
  display: inline-flex;
  align-items: center;
  width: max-content;
  color: inherit;
  line-height: 1;
  white-space: nowrap;
}
.lockup-name {
  font-weight: 600;
  letter-spacing: -0.01em;
}
.lockup-divider {
  width: 1px;
  align-self: stretch;
  background: currentColor;
  opacity: 0.35;
}
.lockup-cn {
  font-weight: 500;
  letter-spacing: 0.1em;
}
.md { gap: 0.75rem; }
.md .lockup-name { font-size: 1.5rem; }
.md .lockup-divider { height: 2.125rem; }
.md .lockup-cn { font-size: 1.125rem; }
.sm { gap: 0.5rem; }
.sm .lockup-name { font-size: 1.125rem; }
.sm .lockup-divider { height: 1.25rem; }
.sm .lockup-cn { font-size: 0.875rem; }
</style>
