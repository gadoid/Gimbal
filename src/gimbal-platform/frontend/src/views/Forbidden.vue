<!-- Forbidden.vue — 无权解释页(授权体系切片 2c;方案 §5.6)。
     此前路由守卫把无能力者静默送回 /home:点了「用户管理」只是回到首页,
     不知道发生了什么。现在落到 /403:说清缺哪个能力、想去的是哪个地址、
     怎么回去。
     入参 ?cap=<表 A 能力键>&from=<原目标 fullPath>;不带参数直接访问
     也渲染(只给通用说法与出口)。模块落位那一侧的说明在 ProjectLayout
     里,共用同一个说明块(ForbiddenState)。 -->
<template>
  <ListPage title="无权访问" icon="lock">
    <div class="mx-auto w-full max-w-[40rem] py-10">
      <ForbiddenState
        data-testid="forbidden-page"
        :title="pageTitle"
        :lines="lines"
      >
        <button type="button" class="na-btn" data-testid="forbidden-back" @click="goBack">
          返回上一页
        </button>
        <RouterLink to="/home" class="na-btn" data-testid="forbidden-home">回工作台</RouterLink>
      </ForbiddenState>
    </div>
  </ListPage>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import ListPage from '@/layouts/ListPage.vue'
import ForbiddenState from '@/components/chrome/ForbiddenState.vue'
import { capabilityText } from '@/utils/capabilityText'

const route = useRoute()
const router = useRouter()

const cap = computed(() => String(route.query.cap ?? ''))
const from = computed(() => String(route.query.from ?? ''))
const capText = computed(() => capabilityText(cap.value))

const pageTitle = computed(() => {
  const name = capText.value?.label ?? cap.value
  return name ? `当前账号没有「${name}」能力` : '当前账号打不开这个页面'
})

const lines = computed(() => {
  const out: string[] = []
  if (from.value) out.push(`想打开的地址:${from.value}`)
  if (capText.value) out.push(`这项能力${capText.value.holder}具备。`)
  out.push('平台能力随角色下发(用户 / 技术运营 / 超级管理员);如需开通,请联系超级管理员。')
  return out
})

/** 返回上一页;没有可返回的历史(直接打开 / 新标签)就回工作台。 */
function goBack(): void {
  if (window.history.length > 1) void router.back()
  else void router.push('/home')
}
</script>

<style scoped>
.na-btn {
  display: inline-flex;
  align-items: center;
  height: 2rem;
  padding: 0 0.875rem;
  font-size: 0.78125rem;
  color: var(--sl-accent);
  background: var(--c-surface);
  border: 1px solid var(--sl-accent);
  border-radius: 0.5rem;
  cursor: pointer;
  text-decoration: none;
}
.na-btn:hover { background: var(--sl-accent); color: var(--proof-on-primary); }
</style>
