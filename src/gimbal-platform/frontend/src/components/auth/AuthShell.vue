<!-- AuthShell.vue — 登录 / 注册 / 改密页共用壳(Proof Design V1.1 §7「登录」:
     左侧品牌影像与标语,右侧清晰表单;错误就地反馈由各页面的 Alert 承担)。
     左品牌面(≥ 64rem):BrandScene 暮色场景铺底 + 顶部锁排「图形 + Proof + 求索」
     (规范 §3.2:登录 / 官网 / 发布材料用三段锁排,整体宽 180px 档;应用
     侧栏只用 Proof)+ 标语「Observe. Explore. Verify. / 于未知中探索,于实践中
     求证。」+ 页脚 Powered by Gimbal / AI-Native Testing & Verification
     Platform(规范 §1:Powered by Gimbal 只在登录页和关于页)。
     右表单面:页面把原 auth-card 放进默认插槽;壳只给底色、居中与内距。
     < 64rem:品牌面收成表单上方的锁排(图形 + Proof + 求索),影像不显示 ——
     窄屏优先保证表单可读(规范 §7 响应式口径)。断点走媒体查询(随真实
     视口求值,page-scale 的 rem 缩放不影响),零 JS、无首帧闪动。
     场景恒暮色深底 → 文字用 nav-text(雪),两套主题对比度一致;表单面随
     --proof-* 翻转(bg / surface / text)。 -->
<template>
  <div class="auth-shell" data-testid="auth-shell">
    <aside class="auth-brand text-nav-text" aria-label="Proof · 求索">
      <BrandScene />
      <!-- 上下 scrim:叠字区局部遮罩,保证文字对比度(规范 §6) -->
      <div class="auth-brand-scrim" aria-hidden="true" />
      <div class="auth-brand-content">
        <BrandLockup size="md" class="auth-lockup" />
        <div class="auth-brand-message">
          <p class="auth-slogan-en">Observe. Explore. Verify.</p>
          <p class="auth-slogan-cn">于未知中探索，于实践中求证。</p>
        </div>
        <footer class="auth-brand-footer">
          <span class="auth-powered">Powered by Gimbal</span>
          <span class="auth-tagline">AI-Native Testing &amp; Verification Platform</span>
        </footer>
      </div>
    </aside>

    <main class="auth-main">
      <div class="auth-main-inner">
        <BrandLockup size="sm" class="auth-compact-lockup" data-testid="auth-compact-lockup" />
        <slot />
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import BrandScene from '@/components/auth/BrandScene.vue'
import BrandLockup from '@/components/auth/BrandLockup.vue'
</script>

<style scoped>
.auth-shell {
  display: grid;
  grid-template-columns: minmax(0, 46%) minmax(0, 1fr);
  min-height: 100vh;
  background: var(--proof-bg);
  color: var(--proof-text);
}
.auth-brand {
  position: relative;
  overflow: hidden;
  min-height: 100vh;
  border-right: 1px solid var(--proof-border);
}
.auth-brand-scrim {
  position: absolute;
  inset: 0;
  background:
    linear-gradient(180deg, rgb(var(--proof-brand-rgb-ink-900) / 66%) 0%, transparent 36%),
    linear-gradient(0deg, rgb(var(--proof-brand-rgb-ink-900) / 74%) 0%, transparent 48%);
  pointer-events: none;
}
.auth-brand-content {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  padding: 2.5rem 2.75rem 2rem;
  box-sizing: border-box;
}
.auth-brand-message {
  margin-top: auto;
  margin-bottom: 1.5rem;
}
.auth-slogan-en {
  margin: 0;
  font-size: 1.125rem;
  font-weight: 500;
  letter-spacing: 0.16em;
  line-height: 1.4;
}
.auth-slogan-cn {
  margin: 0.5rem 0 0;
  font-size: 0.9375rem;
  letter-spacing: 0.08em;
  color: rgb(var(--proof-rgb-nav-text) / 82%);
}
.auth-brand-footer {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding-top: 1rem;
  border-top: 1px solid rgb(var(--proof-rgb-nav-text) / 14%);
  font-size: 0.75rem;
  line-height: 1.4;
}
.auth-powered { font-weight: 600; letter-spacing: 0.02em; }
.auth-tagline { color: rgb(var(--proof-rgb-nav-text) / 64%); }

.auth-main {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: 2rem 1.5rem;
  box-sizing: border-box;
}
.auth-main-inner {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 100%;
}
.auth-compact-lockup {
  display: none;
  margin-bottom: 1.5rem;
  color: var(--proof-text);
}

@media (max-width: 63.98rem) {
  .auth-shell { grid-template-columns: minmax(0, 1fr); }
  .auth-brand { display: none; }
  .auth-compact-lockup { display: inline-flex; }
}
</style>
