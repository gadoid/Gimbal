<!-- AuthzProjectProfile.vue — 授权看板第 ③ 块:项目授权画像(授权体系第 3 期;
     行为稿 §8.3)。一个普通项目的授权现状:成员与角色(标出唯一有效的项目
     管理员)、待审批的加入申请、待裁决的内容加入申请、项目令牌与负责人、
     这类项目的能力开关与行级功能开关。
     仅普通项目:私有空间与公共库一律按不存在回答(后端 404,不泄露名称)。
     不含任何内容数据 —— 场景、套件、执行、凭证口令都不在这里。
     只读:所有写操作回项目里去做。 -->
<template>
  <div class="authz-profile" data-testid="authz-project-profile">
    <p v-if="loading" class="slib-loading">加载中…</p>
    <p v-else-if="missing" class="slib-empty" data-testid="authz-project-missing">
      找不到这个项目 —— 授权画像只对普通项目开放;私有空间与公共库不在此列。
    </p>
    <p v-else-if="failed" class="slib-empty" role="alert" data-testid="authz-project-failed">
      读取授权画像失败,稍后再试。
    </p>

    <template v-else-if="profile">
      <header class="authz-id">
        <h2 class="authz-name" data-testid="authz-project-name">{{ profile.name }}</h2>
        <span class="authz-pill" :class="profile.status === 'active' ? 'is-on' : 'is-off'">
          {{ PROJECT_STATUS_LABEL[profile.status] ?? profile.status }}
        </span>
        <span class="authz-pill">加入方式:{{ joinModeText }}</span>
      </header>
      <p class="authz-note">
        创建于 {{ mediumDateTime(profile.createdAt) }} · 项目 #{{ profile.id }}
      </p>

      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          成员
          <span class="authz-count">{{ profile.members.length }}</span>
          <QTip text="含已停用的账号(看得见,才知道要处置)。「唯一有效项目管理员」= 这个项目眼下只有他一名在职的项目管理员;点一行去看那个人的授权画像" />
        </h3>
        <table v-if="profile.members.length" class="slib-table" data-testid="authz-project-members">
          <thead>
            <tr>
              <th>用户</th>
              <th>账号</th>
              <th>项目角色</th>
              <th>备注</th>
              <th>加入时间</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="m in profile.members"
              :key="m.userId"
              class="slib-row"
              :data-testid="`authz-member-${m.userId}`"
              @click="emit('openUser', m.userId)"
            >
              <td>{{ m.displayName || m.username }}</td>
              <td :class="{ muted: m.isActive }" class="authz-acct">
                <span class="authz-key">@{{ m.username }}</span>
                <span v-if="!m.isActive" class="authz-flag is-off">已停用</span>
              </td>
              <td>{{ projectRoleLabel(m.role) }}</td>
              <td>
                <span v-if="m.soleAdmin" class="authz-flag" data-testid="authz-sole-admin">唯一有效项目管理员</span>
              </td>
              <td class="muted">{{ mediumDateTime(m.addedAt ?? undefined) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="authz-empty">这个项目眼下没有成员。</p>
      </section>

      <section class="lib-card authz-sec">
        <div class="authz-h-row">
          <h3 class="authz-h">
            待审批的加入申请
            <span class="authz-count">{{ profile.joinRequests.length }}</span>
          </h3>
          <Button
            variant="outline" size="sm"
            data-testid="authz-project-open-trail"
            @click="emit('openTrail', { category: 'authz', project_id: profile.id })"
          >在变更流水里查看这个项目</Button>
        </div>
        <table v-if="profile.joinRequests.length" class="slib-table" data-testid="authz-project-joins">
          <thead>
            <tr>
              <th>申请人</th>
              <th>账号</th>
              <th>申请时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="j in profile.joinRequests" :key="j.id" class="slib-row" :data-testid="`authz-join-${j.id}`" @click="emit('openUser', j.userId)">
              <td>{{ j.displayName || j.username }}</td>
              <td class="authz-key">@{{ j.username }}</td>
              <td class="muted">{{ mediumDateTime(j.createdAt) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="authz-empty">没有待审批的加入申请。</p>

        <h3 class="authz-h authz-h-next">
          待裁决的内容加入申请
          <span class="authz-count">{{ profile.promotions.length }}</span>
          <QTip text="成员把自己的场景 / 场景集加入项目时解析有冲突,转给项目管理员逐项裁决" />
        </h3>
        <table v-if="profile.promotions.length" class="slib-table" data-testid="authz-project-promotions">
          <thead>
            <tr>
              <th>申请人</th>
              <th>内容</th>
              <th>申请时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in profile.promotions" :key="p.id" class="slib-row" :data-testid="`authz-promotion-${p.id}`" @click="emit('openUser', p.applicantId)">
              <td>{{ p.applicantName }}</td>
              <td>{{ PROMOTION_KIND_LABEL[p.kind] ?? p.kind }} <span class="authz-key">{{ p.sourceId }}</span></td>
              <td class="muted">{{ mediumDateTime(p.createdAt) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="authz-empty">没有待裁决的内容加入申请。</p>
      </section>

      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          项目令牌
          <span class="authz-count">{{ profile.tokens.length }}</span>
          <QTip text="负责人 = 以谁的身份问责的现任持有者;换绑之后等接任人确认。「待确认接任」= 已指定、对方还没确认" />
        </h3>
        <table v-if="profile.tokens.length" class="slib-table" data-testid="authz-project-tokens">
          <thead>
            <tr>
              <th>名称</th>
              <th>状态</th>
              <th>提示码</th>
              <th>到期</th>
              <th>负责人</th>
              <th>待确认接任</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in profile.tokens" :key="t.id" :data-testid="`authz-project-token-${t.id}`">
              <td>{{ t.name || '（未命名）' }}</td>
              <td>{{ TOKEN_STATUS_LABEL[t.status] ?? t.status }}</td>
              <td class="authz-key">{{ t.hint || '—' }}</td>
              <td class="muted">{{ mediumDateTime(t.expiresAt ?? undefined) }}</td>
              <td>
                <span class="authz-link" role="button" tabindex="0" @click="emit('openUser', t.holderId)">{{ t.holderName }}</span>
              </td>
              <td>
                <span
                  v-if="t.pendingHolderId != null"
                  class="authz-link"
                  role="button" tabindex="0"
                  @click="emit('openUser', t.pendingHolderId)"
                >{{ t.pendingHolderName }}</span>
                <span v-else class="muted">—</span>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else class="authz-empty">这个项目没有项目令牌。</p>
      </section>

      <section class="lib-card authz-sec">
        <h3 class="authz-h">
          这类项目的能力开关
          <QTip text="普通项目里有哪些功能面。亮的开着,暗的关着 —— 开关是产品裁定,看板只读,改不了" />
        </h3>
        <p class="authz-switches" data-testid="authz-project-caps">
          <span
            v-for="on in capabilityList"
            :key="on.name"
            class="authz-switch"
            :class="on.enabled ? '' : 'is-off'"
            :title="`${on.name}:${on.enabled ? '开' : '关'}`"
          >{{ containerCapabilityLabel(on.name) }}</span>
        </p>

        <h3 class="authz-h authz-h-next">
          行级功能开关
          <QTip text="逐位:哪一类对象的哪一项功能在普通项目里开放。暗的关着(比如普通项目里不能把场景设为平台模板)" />
        </h3>
        <dl class="authz-features" data-testid="authz-project-features">
          <div v-for="g in featureGroups" :key="g.objectType">
            <dt>{{ rowObjectLabel(g.objectType) }}</dt>
            <dd>
              <span
                v-for="row in g.rows"
                :key="row.feature"
                class="authz-switch"
                :class="row.enabled ? '' : 'is-off'"
                :data-testid="`authz-feature-${row.objectType}.${row.feature}`"
              >{{ ROW_FEATURE_LABEL[row.feature] ?? row.feature }}</span>
            </dd>
          </div>
        </dl>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { httpStatusOf } from '@/api/http'
import type { AuditLogFilters } from '@/api/admin'
import { getAuthzProjectProfile, type AuthzProjectProfile } from '@/api/adminAuthz'
import { Button } from '@/components/ui/button'
import QTip from '@/components/scenario-lib/QTip.vue'
import { mediumDateTime } from '@/utils/datetime'
import { containerCapabilityLabel } from '@/utils/capabilityText'
import { projectRoleLabel } from '@/utils/projectRole'
import {
  JOIN_MODE_LABEL, PROJECT_STATUS_LABEL, PROMOTION_KIND_LABEL, ROW_FEATURE_LABEL,
  TOKEN_STATUS_LABEL, rowObjectLabel,
} from '../authzText'

const props = defineProps<{ projectId: number }>()

const emit = defineEmits<{
  /** 点了成员 / 申请人 / 令牌负责人 → 换成那个人的授权画像 */
  openUser: [userId: number]
  /** 去变更流水里按项目看 */
  openTrail: [filters: AuditLogFilters]
}>()

const profile = ref<AuthzProjectProfile | null>(null)
const loading = ref(true)
const missing = ref(false)
const failed = ref(false)
/** 请求序号:换了项目之后,先前那次迟到的回应不作数 */
let request = 0

const joinModeText = computed(() => {
  const mode = profile.value?.joinMode
  return mode ? (JOIN_MODE_LABEL[mode] ?? mode) : '—'
})

const capabilityList = computed(() =>
  Object.entries(profile.value?.capabilities ?? {}).map(([name, enabled]) => ({ name, enabled })))

const featureGroups = computed(() => {
  const groups = new Map<string, { objectType: string; feature: string; enabled: boolean }[]>()
  for (const row of profile.value?.rowFeatures ?? []) {
    const bucket = groups.get(row.objectType)
    if (bucket) bucket.push(row)
    else groups.set(row.objectType, [row])
  }
  return [...groups.entries()].map(([objectType, rows]) => ({ objectType, rows }))
})

async function load(): Promise<void> {
  const mine = ++request
  loading.value = true
  missing.value = false
  failed.value = false
  profile.value = null
  try {
    const got = await getAuthzProjectProfile(props.projectId)
    if (mine === request) profile.value = got
  } catch (e) {
    if (mine !== request) return
    if (httpStatusOf(e) === 404) missing.value = true
    else failed.value = true
  } finally {
    if (mine === request) loading.value = false
  }
}

watch(() => props.projectId, () => { void load() }, { immediate: true })
</script>

<style scoped>
.authz-profile { display: flex; flex-direction: column; gap: 0.75rem; padding: 0.25rem; }
.authz-id { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
.authz-name { margin: 0; font-size: 1.0625rem; font-weight: 600; }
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
.authz-sec { padding: 0.875rem 1rem; }
.authz-h { margin: 0 0 0.625rem; font-size: 0.875rem; font-weight: 600; display: flex; align-items: center; gap: 0.375rem; }
.authz-h-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem; }
.authz-h-row .authz-h { margin: 0 0 0.625rem; }
.authz-h-next { margin-top: 1.25rem; }
.authz-count {
  font-size: 0.6875rem; font-weight: 500; color: var(--proof-muted);
  background: var(--soft-neutral-bg); border-radius: 62.4375rem; padding: 0 0.5rem;
}
.authz-acct { white-space: nowrap; }
.authz-flag { color: var(--sl-accent); font-weight: 600; font-size: 0.75rem; white-space: nowrap; }
.authz-flag.is-off { color: var(--proof-muted); }
.authz-link { color: var(--sl-accent); cursor: pointer; }
.authz-link:hover { text-decoration: underline; }
.authz-empty { margin: 0; font-size: 0.8125rem; color: var(--color-text-secondary); }
.authz-note { margin: 0; font-size: 0.71875rem; color: var(--color-text-tertiary); }
.authz-switches { margin: 0 0 0.25rem; }
.authz-switch {
  display: inline-block; margin: 0 0.375rem 0.375rem 0;
  padding: 0.125rem 0.5625rem; border-radius: 62.4375rem;
  font-size: 0.71875rem;
  border: 1px solid var(--sl-accent);
  color: var(--sl-accent);
}
.authz-switch.is-off {
  border-color: var(--color-border-tertiary, var(--sl-line));
  color: var(--color-text-tertiary);
  text-decoration: line-through;
}
.authz-features { margin: 0; font-size: 0.8125rem; }
.authz-features > div { display: flex; align-items: baseline; gap: 0.625rem; margin-bottom: 0.25rem; }
.authz-features dt { flex: none; width: 6.5rem; color: var(--color-text-secondary); }
.authz-features dd { margin: 0; }
.muted { color: var(--color-text-secondary); }
</style>
