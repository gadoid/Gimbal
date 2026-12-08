<!-- AuthzUserProfile.vue — 授权看板第 ② 块:用户授权画像(授权体系第 3 期;
     行为稿 §8.3)。另一个人口:用户管理 → 用户页的「项目与授权」页签。
     一个人在平台上的授权:平台角色与能力、所在普通项目与角色(标出他是不是
     某个项目唯一有效的项目管理员 —— 停用或删除他之前要知道的事)、私有
     空间**计数**、令牌概要、落到他身上的授权变更。
     不越过数据面(行为稿 §8.4):私有空间只给计数,不给名称;令牌只给名称、
     状态与提示码。回包里没有别的,这里也就显示不出别的。
     只读:所有写操作回到用户管理与项目里去做。查看他人的画像会留一条审计。 -->
<template>
  <div class="authz-profile" data-testid="authz-user-profile">
    <p v-if="loading" class="slib-loading">加载中…</p>
    <p v-else-if="missing" class="slib-empty" data-testid="authz-user-missing">
      找不到该用户(不存在,或是系统账号)。
    </p>
    <p v-else-if="failed" class="slib-empty" role="alert" data-testid="authz-user-failed">
      读取授权画像失败,稍后再试。
    </p>

    <template v-else-if="profile">
      <header class="authz-id">
        <h2 class="authz-name" data-testid="authz-user-name">
          {{ profile.displayName || profile.username }}
          <span class="authz-key">@{{ profile.username }}</span>
        </h2>
        <span class="authz-pill">{{ platformRoleLabel(profile.role) }}</span>
        <span class="authz-pill" :class="profile.isActive ? 'is-on' : 'is-off'">
          {{ profile.isActive ? '● 启用' : '○ 停用' }}
        </span>
      </header>

      <dl class="authz-facts">
        <div>
          <dt>平台能力</dt>
          <dd data-testid="authz-user-caps">
            <span v-for="cap in profile.capabilities" :key="cap" class="authz-chip">{{ capabilityLabel(cap) }}</span>
            <span v-if="!profile.capabilities.length" class="muted">无(自有内容的读写不靠平台能力)</span>
          </dd>
        </div>
        <div>
          <dt>私有空间</dt>
          <dd data-testid="authz-user-spaces">{{ profile.privateSpaceCount }} 个(只给计数,不列名称与内容)</dd>
        </div>
        <div>
          <dt>创建时间</dt>
          <dd>{{ mediumDateTime(profile.createdAt) }}</dd>
        </div>
      </dl>

      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          所在项目
          <span class="authz-count">{{ profile.memberships.length }}</span>
          <QTip text="只列普通项目。点一行去看那个项目的授权画像;「唯一有效项目管理员」= 这个项目眼下只有他一名在职的项目管理员,停用或删除他之前要先交接" />
        </h3>
        <table v-if="profile.memberships.length" class="slib-table" data-testid="authz-user-memberships">
          <thead>
            <tr>
              <th>项目</th>
              <th>状态</th>
              <th>角色</th>
              <th>备注</th>
              <th>加入时间</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="m in profile.memberships"
              :key="m.projectId"
              class="slib-row"
              :data-testid="`authz-membership-${m.projectId}`"
              @click="emit('openProject', m.projectId)"
            >
              <td>{{ m.projectName }}</td>
              <td>{{ PROJECT_STATUS_LABEL[m.status] ?? m.status }}</td>
              <td>{{ projectRoleLabel(m.role) }}</td>
              <td>
                <span
                  v-if="m.soleAdmin"
                  class="authz-flag"
                  data-testid="authz-sole-admin"
                >唯一有效项目管理员</span>
              </td>
              <td class="muted">{{ mediumDateTime(m.addedAt ?? undefined) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="authz-empty">不是任何普通项目的成员。</p>
      </section>

      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          访问令牌
          <span class="authz-count">{{ tokenRows.length }}</span>
          <QTip text="只有名称、状态与提示码 —— 明文与哈希不在这里。「待确认接任」= 别人把项目令牌的负责人换成他,等他确认" />
        </h3>
        <table v-if="tokenRows.length" class="slib-table" data-testid="authz-user-tokens">
          <thead>
            <tr>
              <th>哪一类</th>
              <th>名称</th>
              <th>状态</th>
              <th>提示码</th>
              <th>到期</th>
              <th>最近使用</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in tokenRows" :key="`${t.where}-${t.id}`" :data-testid="`authz-token-${t.id}`">
              <td>{{ t.where }}</td>
              <td>{{ t.name || '（未命名）' }}</td>
              <td>{{ TOKEN_STATUS_LABEL[t.status] ?? t.status }}</td>
              <td class="authz-key">{{ t.hint || '—' }}</td>
              <td class="muted">{{ mediumDateTime(t.expiresAt ?? undefined) }}</td>
              <td class="muted">{{ t.lastUsedAt ? mediumDateTime(t.lastUsedAt) : '从未' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="authz-empty">名下没有令牌。</p>
      </section>

      <section class="lib-card authz-sec">
        <div class="authz-h-row">
          <h3 class="authz-h">
            授权变更
            <span class="authz-count">{{ profile.trailTotal }}</span>
            <QTip text="落到他身上的授权变更:人事、令牌、成员增删改角色、加入申请的裁决。这里只带最近一页,全量去变更流水里按人筛" />
          </h3>
          <Button
            variant="outline" size="sm"
            data-testid="authz-user-open-trail"
            @click="emit('openTrail', { category: 'authz', user_id: profile.id })"
          >在变更流水里查看全部</Button>
        </div>
        <AuthzTrailRows :rows="profile.trail" empty="没有落到他身上的授权变更。" />
      </section>

      <p class="authz-note">查看他人的授权画像会留一条审计(超级管理员对超级管理员也留);这里是只读的,要改角色、停用或处置令牌,回用户管理。</p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { httpStatusOf } from '@/api/http'
import type { AuditLogFilters } from '@/api/admin'
import { getAuthzUserProfile, type AuthzUserProfile } from '@/api/adminAuthz'
import { Button } from '@/components/ui/button'
import QTip from '@/components/scenario-lib/QTip.vue'
import { mediumDateTime } from '@/utils/datetime'
import { platformRoleLabel } from '@/utils/platformRole'
import { projectRoleLabel } from '@/utils/projectRole'
import { PROJECT_STATUS_LABEL, TOKEN_STATUS_LABEL, capabilityLabel } from '../authzText'
import AuthzTrailRows from './AuthzTrailRows.vue'

const props = defineProps<{ userId: number }>()

const emit = defineEmits<{
  /** 点了所在项目的一行 → 换成那个项目的授权画像 */
  openProject: [projectId: number]
  /** 去变更流水里按人看全量 */
  openTrail: [filters: AuditLogFilters]
}>()

const profile = ref<AuthzUserProfile | null>(null)
const loading = ref(true)
const missing = ref(false)
const failed = ref(false)
/** 请求序号:换了人之后,先前那次迟到的回应不作数 */
let request = 0

const tokenRows = computed(() => {
  const p = profile.value
  if (!p) return []
  return [
    ...p.personalTokens.map((t) => ({ ...t, where: '个人令牌' })),
    ...p.projectTokens.map((t) => ({ ...t, where: `负责「${t.projectName}」的令牌` })),
    ...p.pendingTokens.map((t) => ({ ...t, where: `待确认接任「${t.projectName}」的令牌` })),
  ]
})

async function load(): Promise<void> {
  const mine = ++request
  loading.value = true
  missing.value = false
  failed.value = false
  profile.value = null
  try {
    const got = await getAuthzUserProfile(props.userId)
    if (mine === request) profile.value = got
  } catch (e) {
    if (mine !== request) return
    if (httpStatusOf(e) === 404) missing.value = true
    else failed.value = true
  } finally {
    if (mine === request) loading.value = false
  }
}

watch(() => props.userId, () => { void load() }, { immediate: true })
</script>

<style scoped>
.authz-profile { display: flex; flex-direction: column; gap: 0.75rem; padding: 0.25rem; }
.authz-id { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
.authz-name { margin: 0; font-size: 1.0625rem; font-weight: 600; display: flex; align-items: baseline; gap: 0.375rem; }
.authz-key {
  font-family: ui-monospace, monospace; font-size: 0.71875rem;
  color: var(--color-text-tertiary); font-weight: 400;
}
.authz-pill {
  font-size: 0.6875rem; font-weight: 600; padding: 0.125rem 0.5rem;
  border-radius: 62.4375rem; white-space: nowrap;
  background: var(--color-signal-soft, var(--soft-accent-bg));
  color: var(--color-signal, var(--proof-hover));
}
.authz-pill.is-on { background: var(--proof-passed-bg); color: var(--sl-ok); }
.authz-pill.is-off { background: var(--proof-subtle); color: var(--proof-muted); }
.authz-facts {
  display: flex; flex-wrap: wrap; gap: 0.25rem 2rem;
  margin: 0; font-size: 0.8125rem;
}
.authz-facts dt {
  font-size: 0.6875rem; color: var(--color-text-tertiary); margin-bottom: 0.125rem;
}
.authz-facts dd { margin: 0; }
.authz-sec { padding: 0.875rem 1rem; }
.authz-h { margin: 0 0 0.625rem; font-size: 0.875rem; font-weight: 600; display: flex; align-items: center; gap: 0.375rem; }
.authz-h-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem; }
.authz-h-row .authz-h { margin: 0 0 0.625rem; }
.authz-count {
  font-size: 0.6875rem; font-weight: 500; color: var(--proof-muted);
  background: var(--soft-neutral-bg); border-radius: 62.4375rem; padding: 0 0.5rem;
}
.authz-chip {
  display: inline-block; margin-right: 0.375rem;
  padding: 0.0625rem 0.5rem; border-radius: 62.4375rem;
  font-size: 0.71875rem;
  border: 1px solid var(--color-border-tertiary, var(--sl-line));
  background: var(--soft-neutral-bg);
}
.authz-flag {
  color: var(--sl-accent); font-weight: 600; font-size: 0.75rem; white-space: nowrap;
}
.authz-empty { margin: 0; font-size: 0.8125rem; color: var(--color-text-secondary); }
.authz-note { margin: 0; font-size: 0.71875rem; color: var(--color-text-tertiary); }
.muted { color: var(--color-text-secondary); }
</style>
