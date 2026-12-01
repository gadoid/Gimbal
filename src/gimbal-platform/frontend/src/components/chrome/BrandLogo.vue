<!-- BrandLogo.vue — Proof 标志(取景框 + 山峰 / 地平线)的应用内联版本。
     规范:Proof Design V1.1 §3 —— 单色几何形态,不依赖渐变或照片;
     24×24 viewBox,取景框 x/y=2–22、角线长 5、线宽 1.8、圆角端点,
     山峰轮廓 x=5–19 / y=10–17。山峰实心单色(概念板的渐变仅展示效果)。
     颜色走 currentColor:放在岩夜顶栏 / 品牌面上即反白,放在浅底即单黑,
     母版文件见 public/brand/(proof-logo.svg / -reverse.svg)。
     使用:顶栏与收拢顶条「图形 + Proof」(图形 24px 档,顶栏 3rem 高取
     1.25rem);登录 / 注册 / 改密页走 AuthShell 的「图形 + Proof + 见证」锁排。
     无障碍:纯装饰,aria-hidden;品牌文字由紧随的 .brand-text 承载。 -->
<template>
  <svg
    class="brand-logo shrink-0"
    :class="sizeClass"
    viewBox="0 0 24 24"
    fill="none"
    aria-hidden="true"
    focusable="false"
    data-testid="brand-logo"
  >
    <g stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
      <path d="M2 7V3.6Q2 2 3.6 2H7M17 2h3.4Q22 2 22 3.6V7M22 17v3.4Q22 22 20.4 22H17M7 22H3.6Q2 22 2 20.4V17" />
      <path d="M4.6 17h14.8" />
      <path fill="currentColor" d="M6.4 17l4.4-6.8 2.1 4.1 2.3-2.5 3.4 5.2z" />
    </g>
  </svg>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  /** 'sm' = 顶栏 / 折叠侧栏(20px);'md' = 品牌锁排(24px);'lg' = 登录页锁排(44px)。 */
  size?: 'sm' | 'md' | 'lg'
}>(), { size: 'sm' })

const sizeClass = computed(() => ({
  sm: 'h-5 w-5',
  md: 'h-6 w-6',
  lg: 'h-11 w-11',
}[props.size]))
</script>
