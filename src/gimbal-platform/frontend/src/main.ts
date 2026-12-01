import { createApp } from 'vue'
import { createPinia } from 'pinia'
// Proof Design V1.1 色值真源(生成产物)—— 必须最先加载:其后每个样式表的
// 令牌都是 --proof-* 的别名
import './styles/proof/proof.tokens.css'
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
