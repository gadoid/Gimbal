<!-- BrandScene.vue — 登录 / 注册 / 改密页品牌面的「北境暮色」场景(原创矢量)。
     规范 §6:摄影主题 = 远山、地平线、雪原、暮色与生命痕迹,低饱和自然光、
     轻微颗粒;照片只用于登录页 / 官网 / 空白欢迎页。这里不引外部照片
     (素材授权未核;规范要求"生成影像不得宣称真实纪实"),改为按品牌色阶
     (styles/proof 生成的 --proof-brand-*)绘制的原创矢量场景:暮色天空自岩夜
     沉到远山,地平线处一抹晨光,远山三层递进,雪原上一行足迹走向山口。
     场景恒为暮色(深底),两套主题下都衬雪色文字;全部取色走品牌色阶令牌,
     不写 hex。作为绝对定位背景层铺满父容器(slice 裁切)。 -->
<template>
  <svg
    class="brand-scene"
    viewBox="0 0 900 1200"
    preserveAspectRatio="xMidYMid slice"
    aria-hidden="true"
    focusable="false"
    data-testid="brand-scene"
  >
    <defs>
      <linearGradient id="bs-sky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="var(--proof-brand-ink-900)" />
        <stop offset="0.42" stop-color="var(--proof-brand-mountain-900)" />
        <stop offset="0.72" stop-color="var(--proof-brand-mountain-700)" />
        <stop offset="1" stop-color="var(--proof-brand-dawn-700)" />
      </linearGradient>
      <radialGradient id="bs-glow" cx="0.62" cy="0.66" r="0.42">
        <stop offset="0" stop-color="var(--proof-brand-dawn-500)" stop-opacity="0.62" />
        <stop offset="0.5" stop-color="var(--proof-brand-dawn-500)" stop-opacity="0.18" />
        <stop offset="1" stop-color="var(--proof-brand-dawn-500)" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="bs-snow" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="var(--proof-brand-mist-100)" />
        <stop offset="0.35" stop-color="var(--proof-brand-snow-300)" />
        <stop offset="1" stop-color="var(--proof-brand-mist-300)" />
      </linearGradient>
      <!-- 轻微颗粒(规范 §6):噪点只做 alpha 叠加,不动色相 -->
      <filter id="bs-grain" x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" stitchTiles="stitch" result="n" />
        <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.6 0" />
      </filter>
    </defs>

    <!-- 天空 + 地平线晨光 -->
    <rect width="900" height="1200" fill="url(#bs-sky)" />
    <rect width="900" height="1200" fill="url(#bs-glow)" />

    <!-- 初现的星(高处,极淡) -->
    <g fill="var(--proof-brand-snow-500)">
      <circle cx="120" cy="96" r="1.3" opacity="0.55" />
      <circle cx="310" cy="150" r="1" opacity="0.4" />
      <circle cx="520" cy="70" r="1.2" opacity="0.5" />
      <circle cx="700" cy="180" r="1" opacity="0.38" />
      <circle cx="820" cy="110" r="1.3" opacity="0.5" />
      <circle cx="210" cy="250" r="0.9" opacity="0.3" />
      <circle cx="640" cy="300" r="0.9" opacity="0.16" />
    </g>

    <!-- 远山(雾中,最淡一层) -->
    <path
      d="M0 700 L90 640 L170 690 L260 600 L350 680 L430 610 L520 690 L610 620 L700 680 L780 640 L900 700 L900 900 L0 900 Z"
      fill="var(--proof-brand-mountain-700)" opacity="0.55"
    />
    <!-- 中景山脊(主峰在左,向右渐低) -->
    <path
      d="M0 760 L120 690 L230 745 L330 560 L420 640 L470 600 L560 720 L650 670 L760 735 L900 700 L900 900 L0 900 Z"
      fill="var(--proof-brand-ink-700)" opacity="0.92"
    />
    <!-- 受光面:朝向地平线晨光的一侧略亮(远山色 500 低透明) -->
    <path d="M330 560 L420 640 L470 600 L400 720 L330 700 Z" fill="var(--proof-brand-mountain-500)" opacity="0.16" />
    <path d="M120 690 L230 745 L170 760 Z" fill="var(--proof-brand-mountain-500)" opacity="0.14" />

    <!-- 近景:低山脊 + 针叶林线(岩夜剪影) -->
    <path
      d="M0 880 L60 850 L110 870 L160 835 L200 866 L250 846 L300 872 L360 850 L420 876 L480 858 L540 880 L600 864 L660 884 L720 868 L790 886 L850 872 L900 884 L900 960 L0 960 Z"
      fill="var(--proof-brand-ink-900)"
    />
    <g fill="var(--proof-brand-ink-900)">
      <path d="M58 870 L66 838 L74 870 Z M72 872 L80 828 L88 872 Z M86 868 L94 842 L102 868 Z" />
      <path d="M232 868 L240 834 L248 868 Z M246 870 L256 824 L266 870 Z M262 866 L270 840 L278 866 Z" />
      <path d="M392 878 L400 846 L408 878 Z M406 880 L416 836 L426 880 Z" />
      <path d="M612 872 L620 840 L628 872 Z M626 874 L636 830 L646 874 Z M642 870 L650 846 L658 870 Z" />
      <path d="M760 878 L768 848 L776 878 Z M774 880 L784 838 L794 880 Z" />
    </g>

    <!-- 雪原(自地平线铺到底) -->
    <rect x="0" y="900" width="900" height="300" fill="url(#bs-snow)" />
    <!-- 地平线:测量参考(规范 §2) -->
    <rect x="0" y="899" width="900" height="1.2" fill="var(--proof-brand-ink-900)" opacity="0.55" />
    <!-- 雪原起伏的淡影 -->
    <path d="M0 980 Q220 950 450 985 T900 970 L900 1200 L0 1200 Z" fill="var(--proof-brand-mist-300)" opacity="0.16" />

    <!-- 雪地足迹(生命痕迹):一行走向山口 -->
    <g fill="var(--proof-brand-mist-700)" opacity="0.55">
      <ellipse cx="560" cy="1150" rx="9" ry="3.4" transform="rotate(-18 560 1150)" />
      <ellipse cx="548" cy="1128" rx="8" ry="3.1" transform="rotate(-22 548 1128)" />
      <ellipse cx="556" cy="1106" rx="7.5" ry="2.9" transform="rotate(-20 556 1106)" />
      <ellipse cx="545" cy="1086" rx="7" ry="2.7" transform="rotate(-24 545 1086)" />
      <ellipse cx="552" cy="1068" rx="6.4" ry="2.5" transform="rotate(-22 552 1068)" />
      <ellipse cx="543" cy="1052" rx="5.8" ry="2.3" transform="rotate(-26 543 1052)" />
      <ellipse cx="549" cy="1037" rx="5.2" ry="2.1" transform="rotate(-24 549 1037)" />
      <ellipse cx="541" cy="1024" rx="4.6" ry="1.9" transform="rotate(-28 541 1024)" />
      <ellipse cx="546" cy="1012" rx="4" ry="1.7" transform="rotate(-26 546 1012)" />
      <ellipse cx="539" cy="1002" rx="3.4" ry="1.5" transform="rotate(-30 539 1002)" />
    </g>

    <!-- 颗粒 -->
    <rect width="900" height="1200" filter="url(#bs-grain)" opacity="0.07" style="mix-blend-mode: soft-light" />
  </svg>
</template>

<style scoped>
.brand-scene {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
}
</style>
