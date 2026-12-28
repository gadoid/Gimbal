<!-- ProfileTokens.vue — 个人设置 · 访问令牌(原型 Tokens.html)。
     独立子页(不再是 #tokens 锚点);内容复用 TokensSection(个人视角)。
     深链 /profile/tokens?checkCall=<id|pick>&scenarioId=&schemeId=&kind=(第五步 5-2,
     方案工作台反向进入「检查调用」)读成 prop 交给区块。 -->
<template>
  <TokensSection variant="personal" :check-call-initial="checkCallInitial" />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import TokensSection from '@/components/profile/TokensSection.vue'

const route = useRoute()

/** ``checkCall`` 给了才进这条链:数字 = 令牌 id;其余(pick)= 到那边选一枚。
 *  场景 / 方案 / 种类只认字符串;种类不在三种里读作没带。 */
type CheckCallInitial = {
  tokenId: number | null
  scenarioId: string | null
  schemeId: string | null
  kind: 'standard' | 'raw' | 'adhoc' | null
}
const checkCallInitial = computed<CheckCallInitial | null>(() => {
  const raw = route.query.checkCall
  if (raw == null || Array.isArray(raw)) return null
  const num = Number(raw)
  const kind = route.query.kind
  return {
    tokenId: raw !== '' && Number.isInteger(num) && num > 0 ? num : null,
    scenarioId: typeof route.query.scenarioId === 'string' ? route.query.scenarioId : null,
    schemeId: typeof route.query.schemeId === 'string' ? route.query.schemeId : null,
    kind: kind === 'standard' || kind === 'raw' || kind === 'adhoc' ? kind : null,
  }
})
</script>
