import { createApp } from 'vue'
import { createPinia } from 'pinia'
// Proof Design V1.1 色值真源(生成产物)—— 必须最先加载:其后每个样式表的
// 令牌都是 --proof-* 的别名
import './styles/proof/proof.tokens.css'
// 规范 §5 字体:自托管 woff2(@font-face;Inter / JetBrains Mono 各一个拉丁变量字体,
// Noto Sans SC 按 unicode-range 分片)—— 栈序见 theme.css --font-sans / --font-mono
import './styles/fonts.css'
import './styles/fonts-cjk.css'
import './styles/theme.css'
import './styles/page-scale.css'
import './styles/dual-theme.css'
import './styles/composer.css'
import './styles/scenario-lib.css'
import './styles/service-area.css'
import './styles/tailwind.css'

import App from './App.vue'
import router from './router'

const app = createApp(App)

app.use(createPinia())
app.use(router)

app.mount('#app')
