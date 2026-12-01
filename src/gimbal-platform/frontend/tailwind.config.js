/** @type {import('tailwindcss').Config} */
// ESM 导出:package.json 是 "type": "module"
import tailwindcssAnimate from 'tailwindcss-animate'
/*
 * 视觉体系 Tailwind 配置(重构方案 Phase 0 立;2026-12-01 换 Proof 调色板)。
 *
 * Phase 3 起 preflight 已复位(双栈期结束,reset 全局生效)。
 *
 * 色值真源 = Proof Design V1.1(src/styles/proof/proof.tokens.json → 生成
 * proof.tokens.css,规范 §10 三层:Primitive → Semantic → Component)。本文件
 * **不写 hex**:每个颜色都是 --proof-* 语义令牌的引用,深浅主题由
 * html[data-theme="dark"] 自动翻转,这里没有 dark: 分支。
 *
 * 调用面保持三类既有类名,业务组件零改动:
 *  - signal.*   :Signal 原子层(表面 / 线 / 主色 / 状态经 --sig-* RGB 通道别名,
 *                 <alpha-value> 保住 /NN 修饰 —— text-signal-ink/60 这类大量在用);
 *  - shadcn 语义类:bg-background / text-muted-foreground / border-input /
 *                 bg-primary / ring-ring …(ui/ 注册表组件消费);
 *  - 状态语义类:text-passed / bg-failed-bg / text-warning …(规范 §4.3 执行与
 *                 断言状态;带文字标签,不靠颜色单传状态)。
 * nav.* = 常暗 chrome(侧栏 / 顶栏两套主题都是深底):取 --proof-dark-* 深色
 * 稳定名,与当前主题无关。
 * 字号 / 圆角 / 间距 / 阴影沿用 E-scale,不随换肤改动。
 */
export default {
  content: ['./index.html', './src/**/*.{vue,ts}'],
  theme: {
    extend: {
      colors: {
        // ── Signal 原子层:RGB 通道别名 --sig-* 在 dual-theme.css(→ --proof-rgb-*)──
        signal: {
          // 常暗 chrome 底(规范 nav:浅 #1F2A33 岩夜 / 深 #11191F)
          sidebar: 'var(--proof-nav)',
          ink: 'rgb(var(--sig-ink) / <alpha-value>)',
          canvas: 'rgb(var(--sig-canvas) / <alpha-value>)',
          card: 'rgb(var(--sig-card) / <alpha-value>)',
          line: 'rgb(var(--sig-line) / <alpha-value>)',
          // 主色(远山)
          DEFAULT: 'rgb(var(--sig-accent) / <alpha-value>)',
          soft: 'rgb(var(--sig-soft) / <alpha-value>)',
          // 服务在线点(常暗 chrome 上 → 深色稳定名 passed)
          dot: 'var(--proof-dark-passed)',
          // 状态色
          done: 'rgb(var(--sig-done) / <alpha-value>)',
          failed: 'rgb(var(--sig-failed) / <alpha-value>)',
          star: 'rgb(var(--sig-star) / <alpha-value>)',
          // 文字层级:规范只定义 text / muted 两级,faint 并入 muted
          muted: 'rgb(var(--proof-rgb-muted) / <alpha-value>)',
          faint: 'rgb(var(--proof-rgb-muted) / <alpha-value>)',
          // 分隔线 / 嵌套底
          hairline: 'var(--proof-subtle)',
          // 表头三件套
          thbg: 'var(--proof-subtle)',
          think: 'var(--proof-text)',
          thrule: 'var(--proof-control-border)',
          // 待办 / 前置(琥珀 → warning)
          warn: 'rgb(var(--proof-rgb-warning) / <alpha-value>)',
          warnsoft: 'rgb(var(--proof-rgb-warning-bg) / <alpha-value>)',
          // 通过底(与 done 前景配对)
          passsoft: 'rgb(var(--proof-rgb-passed-bg) / <alpha-value>)',
          // 内容面青(数据集列 / 变量):规范无青,归 info(远山)
          cyan: 'rgb(var(--proof-rgb-info) / <alpha-value>)',
          cyansoft: 'rgb(var(--proof-rgb-info-bg) / <alpha-value>)',
          // 服务级紫底(注入层·服务级)→ blocked 档
          svcsoft: 'rgb(var(--proof-rgb-blocked-bg) / <alpha-value>)',
        },
        // 业务域 chip 分类色板:规范 chart_1..5(§4.5 分类序列;chip 恒带文字
        // 标签,分类色不得被解读为通过 / 失败)。三处域色(SystemChip /
        // composer .c-ns-sys / 本表)自此同源。
        domain: {
          fin: 'var(--proof-chart-4)',
          logi: 'var(--proof-chart-1)',
          wms: 'var(--proof-chart-3)',
          mall: 'var(--proof-chart-5)',
          common: 'var(--proof-pending)',
        },
        // ── Proof 状态语义(规范 §4.3):DEFAULT = 前景(随主题)/ bg = 软底(随主题)/
        //    bright = 深色主题档(深底上的亮字,与主题无关)/ light = 浅色主题档
        //    (实色底 + 硬编码白字的按钮 / 徽标在深色主题下仍要深底)。支持 /NN 透明度 ──
        passed: { DEFAULT: 'rgb(var(--proof-rgb-passed) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-passed-bg) / <alpha-value>)', bright: 'var(--proof-dark-passed)', light: 'var(--proof-light-passed)' },
        failed: { DEFAULT: 'rgb(var(--proof-rgb-failed) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-failed-bg) / <alpha-value>)', bright: 'var(--proof-dark-failed)', light: 'var(--proof-light-failed)' },
        running: { DEFAULT: 'rgb(var(--proof-rgb-running) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-running-bg) / <alpha-value>)', bright: 'var(--proof-dark-running)', light: 'var(--proof-light-running)' },
        warning: { DEFAULT: 'rgb(var(--proof-rgb-warning) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-warning-bg) / <alpha-value>)', bright: 'var(--proof-dark-warning)', light: 'var(--proof-light-warning)' },
        blocked: { DEFAULT: 'rgb(var(--proof-rgb-blocked) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-blocked-bg) / <alpha-value>)', bright: 'var(--proof-dark-blocked)', light: 'var(--proof-light-blocked)' },
        pending: { DEFAULT: 'rgb(var(--proof-rgb-pending) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-pending-bg) / <alpha-value>)', bright: 'var(--proof-dark-pending)', light: 'var(--proof-light-pending)' },
        skipped: { DEFAULT: 'rgb(var(--proof-rgb-skipped) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-skipped-bg) / <alpha-value>)', bright: 'var(--proof-dark-skipped)', light: 'var(--proof-light-skipped)' },
        info: { DEFAULT: 'rgb(var(--proof-rgb-info) / <alpha-value>)', bg: 'rgb(var(--proof-rgb-info-bg) / <alpha-value>)', bright: 'var(--proof-dark-info)', light: 'var(--proof-light-info)' },
        // ── 常暗 chrome(侧栏 / 顶栏):深色稳定名,不随主题翻转 ──
        nav: {
          DEFAULT: 'var(--proof-nav)',
          text: 'rgb(var(--proof-rgb-nav-text) / <alpha-value>)',
          muted: 'rgb(var(--proof-dark-rgb-muted) / <alpha-value>)',
          primary: 'var(--proof-dark-primary)',
          'on-primary': 'var(--proof-dark-on-primary)',
          // chrome 上的选中底(规范 §4.4 选中 = selected;常暗面取深色稳定名)
          selected: 'var(--proof-dark-selected)',
          passed: 'var(--proof-dark-passed)',
          warning: 'var(--proof-dark-warning)',
          failed: 'var(--proof-dark-failed)',
        },
        // 首字圆徽上的字(分类色板随主题深浅翻转,字色随之反相)
        'avatar-ink': 'var(--avatar-ink)',
        // ── shadcn-vue 语义层:直接引用 Proof 语义令牌(规范 §4.4 组件状态)──
        border: 'var(--proof-border)',
        input: 'var(--proof-control-border)',
        ring: 'var(--proof-focus)',
        background: 'var(--proof-bg)',
        foreground: 'var(--proof-text)',
        primary: {
          DEFAULT: 'var(--proof-primary)',
          foreground: 'var(--proof-on-primary)',
          bright: 'var(--proof-dark-primary)',
          light: 'var(--proof-light-primary)',
        },
        secondary: {
          DEFAULT: 'var(--proof-selected)',
          foreground: 'var(--proof-text)',
        },
        destructive: {
          DEFAULT: 'var(--proof-failed)',
          foreground: 'var(--proof-on-primary)',
        },
        muted: {
          DEFAULT: 'var(--proof-subtle)',
          foreground: 'var(--proof-muted)',
        },
        accent: {
          DEFAULT: 'var(--proof-selected)',
          foreground: 'var(--proof-text)',
        },
        popover: {
          DEFAULT: 'var(--proof-surface)',
          foreground: 'var(--proof-text)',
        },
        card: {
          DEFAULT: 'var(--proof-surface)',
          foreground: 'var(--proof-text)',
        },
      },
      fontFamily: {
        // 与 theme.css --font-sans/--font-mono 同源(规范 §5:Inter 居首 → Noto Sans SC
        // → 系统栈;自托管 @font-face 见 src/styles/fonts*.css);接入后 font-sans/
        // font-mono utility 与 token 联动。scoped CSS 层仍走 var(--font-mono, monospace)。
        sans: ['"Inter"', '"Noto Sans SC"', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto',
          '"Helvetica Neue"', 'Arial', '"Noto Sans"', '"Noto Sans CJK SC"',
          '"PingFang SC"', '"Microsoft YaHei"', 'sans-serif'],
        mono: ['var(--font-mono, monospace)'],
      },
      fontSize: {
        // E-scale 字号阶:字号/字重/行高(label/caption 同取 16 使 chip/pill
        // 基线对齐;micro 收编 10px 徽标档,字重 500,确需 400 显式 font-normal)
        'display-lg': ['1.625rem', { fontWeight: '700', lineHeight: '2.125rem' }],
        display: ['1.375rem', { fontWeight: '600', lineHeight: '1.875rem' }],
        heading: ['0.875rem', { fontWeight: '600', lineHeight: '1.25rem' }],
        body: ['0.8125rem', { fontWeight: '400', lineHeight: '1.125rem' }],
        label: ['0.75rem', { fontWeight: '500', lineHeight: '1rem' }],
        caption: ['0.6875rem', { fontWeight: '400', lineHeight: '1rem' }],
        micro: ['0.625rem', { fontWeight: '500', lineHeight: '0.875rem' }],
      },
      borderRadius: {
        // E-scale 圆角阶:3 卡片/代码 · 4 chip/徽标 · 6 表单/表格 · 8 空状态 · 10 主卡片
        none: '0',
        sm: '0.1875rem',
        chip: '0.25rem',
        field: '0.375rem',
        empty: '0.5rem',
        card: '0.625rem',
        full: '624.9375rem',
        // shadcn-vue 组件消费的语义圆角(lg=8/md=6/sm=4,由 --sd-radius 推导)
        lg: 'var(--sd-radius)',
        md: 'calc(var(--sd-radius) - 0.125rem)',
        DEFAULT: 'calc(var(--sd-radius) - 0.125rem)',
      },
      // 间距沿用 Tailwind 默认 4px 网格(4/8/12/.../32),与 E-scale 一致,不重录
      boxShadow: {
        // 双阴影语义;数值 E-scale 未标,暂定值,组件走查(G-chrome)时定稿
        'sig-hover': '0 1px 2px rgba(16, 21, 28, 0.06)',
        'sig-float': '0 8px 24px rgba(16, 21, 28, 0.12)',
      },
    },
  },
  plugins: [tailwindcssAnimate],
}
