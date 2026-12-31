<!-- ProjectTokensPanel.vue — M2b Q2 项目令牌(项目详情「项目令牌」页签)。
     项目令牌 = 以「项目用户」权限访问单个项目的外部调用身份,执行恒用
     项目凭证;负责人 = 指定的一位项目管理员(问责 / 通知)。页签只对
     项目管理员可见(r5-2.2 同口径:Admin+ 非成员不旁路,令牌是项目的
     不是平台的);待确认的新负责人在本页确认 / 拒绝接任(深链
     ?tab=tokens)。重塑:行卡信息分层(主行身份/状态,次行
     归属明细,到期 ≤14 天亮临期);接任待办升为行内 banner;管理操作
     收敛为「续期」+ ⋯ 菜单(编辑范围 / 回调设置 / 轮换签名密钥 / 换绑 /
     重新生成 / 吊销,都读行上的能力位);三个自绘 modal → ui/Dialog;
     重新生成走 confirmAction,吊销走列出受影响任务的确认弹窗(原生 confirm 退役)。
     临时调用授予(第五步 5-1 · Q07):签发时可勾选(缺省不勾)、行上 ⋯ 菜单
     「允许 / 关闭临时调用…」读 setAdhoc 位,确认后才提交;次行标出当前状态。 -->
<template>
  <div class="ptp list-frame__fill" data-testid="project-tokens">
    <div class="head">
      <span class="label">项目令牌</span>
      <span class="quota" :class="{ full: quota.used >= quota.limit }" data-testid="prj-tok-quota">
        已用 <b>{{ quota.used }}</b> / 上限 {{ quota.limit }}
      </span>
      <span class="flex-1" />
      <button v-if="canManage" type="button" class="add-btn"
              data-testid="prj-tok-add" @click="openCreate">+ 签发令牌</button>
    </div>
    <p class="hint">
      外部系统(CI / Agent)用项目令牌只能读和执行本项目内容,恒用项目凭证;负责人须是项目管理员,
      失格(移出 / 降级 / 停用)时令牌暂不可用,换绑后自动恢复。
    </p>
    <!-- 深链进入「检查调用」(动线评审中#5,方案工作台反向进入):选一枚令牌
         —— 与个人令牌页同款横幅 -->
    <div v-if="checkCallPick" class="ptp-checkcall-pick" data-testid="prj-tok-check-call-pick">
      <span>检查调用:从方案工作台带来
        <code class="mono">{{ checkCallPick.scenarioId ?? '—' }}</code>
        <template v-if="checkCallPick.schemeId"> / <code class="mono">{{ checkCallPick.schemeId }}</code></template>
        —— 选一枚项目令牌:</span>
      <select v-model.number="pickTokenId" data-testid="prj-tok-check-call-pick-token">
        <option :value="0">选一枚令牌…</option>
        <option v-for="t in rows" :key="t.id" :value="t.id">{{ t.name }} · gtk_{{ t.tokenHint }}</option>
      </select>
      <span v-if="!rows.length" class="hint">还没有项目令牌 —— 由项目管理员签发</span>
      <button type="button" class="ptp-checkcall-cancel" @click="checkCallPick = null">取消</button>
    </div>
    <!-- 列表体:固定骨架的滑轨体,令牌卡片在其中滚动;客户端分页 -->
    <ListBody :reset-key="page">
    <p v-if="loading" class="hint list-frame__state">加载中…</p>
    <div v-else-if="!rows.length" class="empty-cta list-frame__state" data-testid="prj-tok-empty">
      <p>尚未签发项目令牌。</p>
      <Button v-if="canManage" variant="outline" size="sm" @click="openCreate">+ 签发令牌</Button>
    </div>
    <div v-else class="list">
      <div v-for="t in paged" :key="t.id" class="tok-card" :class="{ dead: t.status === 'revoked' }"
           :data-testid="`prj-tok-${t.id}`">
        <!-- 主行:身份 + 状态 -->
        <div class="row-main">
          <b class="tok-name">{{ t.name }}</b>
          <span class="mono muted hint-tok">gtk_{{ t.tokenHint }}</span>
          <span class="svc-flag" :class="STATUS_TONE[t.status] ?? 'ink'">{{ STATUS_LABEL[t.status] ?? t.status }}</span>
          <span v-if="!t.principalValid && t.status === 'active'" class="svc-flag amber"
                data-testid="prj-tok-holder-invalid">{{ t.principalProblem || '负责人失格' }}</span>
          <span v-if="expiringSoon(t)" class="svc-flag amber" title="14 天内到期,请及时续期">临期</span>
        </div>

        <!-- 接任待办:本人是待确认负责人 → 升为主行 banner。两个动作各读各的位
             (授权体系切片 2c):被降级的接任人确认不了、但仍可拒绝;令牌已吊销同理 -->
        <div v-if="acts(t).accept || acts(t).decline" class="takeover">
          <span>待你确认接任「{{ t.name }}」负责人 —— 确认前仍由 {{ t.principalName || '原负责人' }} 负责。</span>
          <span class="flex-1" />
          <Button v-if="acts(t).accept" size="xs" data-testid="prj-tok-accept" @click="accept(t)">确认接任</Button>
          <Button v-if="acts(t).decline" size="xs" variant="outline" data-testid="prj-tok-decline" @click="decline(t)">拒绝</Button>
        </div>

        <!-- 次行:归属与用量明细 -->
        <div class="row-sub">
          <span>负责人 {{ t.principalName || '—' }}</span>
          <span v-if="t.holderPendingId" class="warn-text">待 {{ t.holderPendingName }} 确认接任</span>
          <span class="dot">·</span>
          <span>范围 {{ t.scopeCounts.aliases }} 别名 / {{ t.scopeCounts.auths }} 项目凭证</span>
          <span class="dot">·</span>
          <span>注册任务 {{ t.taskCounts.total }}</span>
          <span class="dot">·</span>
          <span :title="t.callbackUrl ?? ''">回调 {{ t.callbackUrl ? '已设置' : '未设置' }}</span>
          <span class="dot">·</span>
          <span data-testid="prj-tok-adhoc-state">临时调用 {{ t.allowAdhoc === true ? '已允许' : '未允许' }}</span>
          <span class="dot">·</span>
          <span :class="{ 'warn-text': expiringSoon(t) }">到期 {{ fmt(t.expiresAt) }}</span>
          <span class="dot">·</span>
          <span>最近调用 {{ fmt(t.lastUsedAt) }}</span>
        </div>

        <!-- 操作:「检查调用」是读面(看得到面板就能查),不读能力位;高频「续期」
             平铺,其余收 ⋯ —— 都读行上的能力位(缺位即只读) -->
        <div class="row-actions">
          <button type="button" class="act-btn" :data-testid="`prj-tok-check-${t.id}`"
                  :title="t.status === 'active' ? '按这枚令牌的范围预检,给出可用参数与脱敏示例' : '令牌不在有效态:结论恒为不可跑'"
                  @click="openCheckCall(t)">检查调用</button>
          <span class="flex-1" />
          <button v-if="acts(t).renew" type="button" class="act-btn" :data-testid="`prj-tok-renew-${t.id}`" @click="renew(t)">续期 90 天</button>
          <DropdownMenu v-if="acts(t).menu.length">
            <DropdownMenuTrigger class="more-btn" aria-label="令牌操作" :data-testid="`prj-tok-more-${t.id}`">⋯</DropdownMenuTrigger>
            <DropdownMenuContent align="end" class="sl-menu">
              <DropdownMenuItem v-for="item in acts(t).menu" :key="item.key"
                                :class="['sl-menu-item', { danger: item.danger }]"
                                :data-testid="`${MENU_TESTID[item.key]}-${t.id}`"
                                @click="onMenu(item.key, t)">{{ item.label }}</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </div>
    </ListBody>
    <div class="list-frame__foot">
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="rows.length"
        bar
        show-page-size
        show-jump
      />
    </div>

    <!-- 签发 / 编辑范围(原生控件:选择器/勾选集走轻量面) -->
    <Dialog :open="formMode !== null" @update:open="formMode = $event ? formMode : null">
      <DialogContent class="max-w-[30rem]">
        <DialogHeader>
          <DialogTitle>{{ formMode === 'create' ? '签发项目令牌' : `编辑范围 · ${editing?.name}` }}</DialogTitle>
        </DialogHeader>
        <form class="flex flex-col gap-3" data-testid="prj-tok-form" @submit="saveForm">
          <template v-if="formMode === 'create'">
            <label class="field">
              <span class="field-label">名称<span class="req">*</span></span>
              <input v-model="form.name" class="field-input" data-testid="prj-tok-name" placeholder="例 ci-deploy" />
            </label>
            <div class="grid grid-cols-2 gap-3">
              <label class="field">
                <span class="field-label">有效期(天)</span>
                <input v-model.number="form.ttlDays" class="field-input" type="number" min="1" max="365" data-testid="prj-tok-ttl" />
              </label>
              <label class="field">
                <span class="field-label">负责人</span>
                <select v-model.number="form.principalId" class="field-input" data-testid="prj-tok-holder">
                  <option v-for="a in admins" :key="a.userId" :value="a.userId">
                    {{ a.displayName || a.username }}
                  </option>
                </select>
              </label>
            </div>
            <label class="field">
              <span class="field-label">回调地址(可空)</span>
              <input v-model="form.callbackUrl" class="field-input" :placeholder="PH_URL" data-testid="prj-tok-callback" />
            </label>
            <!-- 第五步 5-1 · Q07:缺省不授予(存量项目令牌不因此新增权限);发起时
                 身份与账户只在项目凭证池取用、执行配置只认本项目的行 -->
            <label class="ck" data-testid="prj-tok-adhoc-label">
              <input v-model="form.allowAdhoc" type="checkbox" data-testid="prj-tok-adhoc" />
              允许发起临时调用(POST /api/runs 带 steps;身份与账户只在项目凭证池取用)
            </label>
          </template>
          <fieldset class="scope">
            <legend>服务别名</legend>
            <label v-for="a in cand.aliases" :key="a" class="ck">
              <input type="checkbox" :checked="selAliases.has(a)" @change="toggle(selAliases, a)" />{{ a }}
            </label>
            <p v-if="!cand.aliases.length" class="muted small">暂无服务别名</p>
          </fieldset>
          <fieldset class="scope">
            <legend>项目凭证</legend>
            <label v-for="c in cand.auths" :key="c.id" class="ck">
              <input type="checkbox" :checked="selAuths.has(c.id)" @change="toggle(selAuths, c.id)" />
              {{ c.slot }}<span v-if="c.alias !== c.slot" class="muted"> · {{ c.alias }}</span>
            </label>
            <p v-if="!cand.auths.length" class="muted small">本项目尚未登记项目凭证(配置页签「项目凭证」)</p>
          </fieldset>
          <p v-if="formError" class="err">{{ formError }}</p>
          <DialogFooter class="mt-1">
            <Button type="button" variant="outline" @click="formMode = null">取消</Button>
            <Button type="submit" data-testid="prj-tok-save" :disabled="saving">
              {{ saving ? '保存中…' : '保存' }}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>

    <!-- 检查调用(第五步 5-2;与个人令牌同一个共用件) -->
    <CheckCallDialog
      :open="checkCall !== null"
      :token="checkCall?.token ?? null"
      :initial="checkCall?.initial ?? null"
      @close="checkCall = null"
    />

    <!-- 换绑负责人 -->
    <Dialog :open="holderOf !== null" @update:open="holderOf = $event ? holderOf : null">
      <DialogContent class="max-w-[25rem]">
        <DialogHeader>
          <DialogTitle>换绑负责人 · {{ holderOf?.name }}</DialogTitle>
        </DialogHeader>
        <p class="hint">选自己立即生效;选其他项目管理员需对方确认,确认前令牌仍由原负责人负责。</p>
        <select v-model.number="holderTarget" class="field-input w-full" data-testid="prj-tok-holder-target">
          <option v-for="a in admins" :key="a.userId" :value="a.userId">
            {{ a.displayName || a.username }}
          </option>
        </select>
        <DialogFooter>
          <Button variant="outline" @click="holderOf = null">取消</Button>
          <Button data-testid="prj-tok-holder-save" @click="saveHolder">确定</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- 回调设置(与个人令牌同一套):设置地址时若还没有签名密钥会自动生成,
         明文一次性展示;清除地址保留密钥 -->
    <Dialog :open="callbackOf !== null" @update:open="(v) => !v && (callbackOf = null)">
      <DialogContent class="max-w-[25rem]">
        <div data-testid="prj-tok-callback-dialog">
          <DialogHeader>
            <DialogTitle>回调地址 · {{ callbackOf?.name }}</DialogTitle>
          </DialogHeader>
          <p class="hint">
            外部系统投递结果时回调这个地址(须在回调主机白名单内)。不设地址时令牌仍可轮询使用;
            清除地址会停用回调,签名密钥保留,再次设置地址可直接复用。
          </p>
          <input v-model="callbackUrl" class="field-input" :placeholder="PH_URL" data-testid="prj-tok-callback-url" />
          <p v-if="callbackError" class="err" data-testid="prj-tok-callback-err">{{ callbackError }}</p>
          <DialogFooter>
            <Button
              v-if="callbackOf?.callbackUrl"
              type="button" variant="outline" data-testid="prj-tok-callback-clear"
              :disabled="saving" @click="clearCallback"
            >清除回调</Button>
            <Button type="button" variant="outline" @click="callbackOf = null">取消</Button>
            <Button data-testid="prj-tok-callback-save" :disabled="saving || !callbackUrl.trim()" @click="saveCallback">
              {{ saving ? '保存中…' : '保存' }}
            </Button>
          </DialogFooter>
        </div>
      </DialogContent>
    </Dialog>

    <!-- 吊销确认(梳理稿修改 8;与个人令牌同一套):先列出经这张令牌注册的集成任务
         —— 它们会随之暂停,要逐个「解绑令牌」后由管理者接管;只想换明文的改走
         「重新生成」。任务清单读令牌详情,读取失败显性成错误行 + 重试,不当「没有」 -->
    <Dialog :open="revoking !== null" @update:open="(v) => !v && (revoking = null)">
      <DialogContent class="max-w-[32rem]">
        <div data-testid="prj-tok-revoke-dialog">
          <DialogHeader>
            <DialogTitle>吊销「{{ revoking?.name }}」?</DialogTitle>
          </DialogHeader>
          <p class="hint">吊销是终态:令牌永久不可用,不能续期或重新生成,只保留查看。</p>

          <p class="hint">
            只是想换一个明文?用「重新生成」:令牌 id 不变,旧明文立即作废,经它注册的定时任务不受影响。
            <button type="button" class="link-btn" data-testid="prj-tok-revoke-to-regen" @click="revokeToRegen">改为重新生成</button>
          </p>

          <div class="revoke-box">
            <p v-if="revokeLoading" class="hint">正在读取经这张令牌注册的任务…</p>
            <template v-else-if="revokeLoadErr">
              <p class="err" data-testid="prj-tok-revoke-err">{{ revokeLoadErr }}</p>
              <p class="hint">受影响的任务可能没有列全,可以重试,或直接吊销。</p>
              <button type="button" class="link-btn" data-testid="prj-tok-revoke-retry" @click="loadRevokeTasks">重试</button>
            </template>
            <template v-else-if="revokeTasks.length">
              <p class="revoke-warn" data-testid="prj-tok-revoke-summary">
                经这张令牌注册的 {{ revokeTasks.length }} 个任务将暂停,需要在集成任务详情「解绑令牌」后由你接管:
              </p>
              <ul class="revoke-list">
                <li v-for="tk in revokeTasks" :key="tk.id" class="revoke-task" data-testid="prj-tok-revoke-task">
                  <span>{{ tk.name }}</span>
                  <RouterLink :to="revokeTaskPath(tk)" class="link-btn" data-testid="prj-tok-revoke-open">打开</RouterLink>
                </li>
              </ul>
              <p class="hint">解绑后任务改由你的账号管理,不再向这张令牌的回调地址推送事件。</p>
            </template>
            <p v-else class="hint">没有经这张令牌注册的任务。</p>
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" data-testid="prj-tok-revoke-cancel" @click="revoking = null">取消</Button>
            <Button
              variant="destructive" data-testid="prj-tok-revoke-confirm"
              :disabled="revokingBusy || revokeLoading" @click="doRevoke"
            >吊销</Button>
          </DialogFooter>
        </div>
      </DialogContent>
    </Dialog>

    <TokenSecretDialog
      :open="!!secret"
      :title="secret?.title ?? ''"
      :subtitle="secret?.subtitle ?? SECRET_SUBTITLE"
      :token="secret?.token"
      :callback-secret="secret?.callbackSecret"
      @close="secret = null"
    />
  </div>
</template>

<script setup lang="ts">
/**
 * ProjectTokensPanel —— M2b Q2 项目令牌面板。
 * api/project_tokens:列表 / 候选 / 签发 / 续期 / 重新生成 / 范围 / 回调 /
 * 签名密钥轮换 / 吊销 / 换绑(本人立即,他人待确认)/ 接任确认。门由后端把
 * (_require_manage)。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  acceptProjectTokenHolder, createProjectToken, declineProjectTokenHolder,
  getProjectScopeCandidates, getProjectToken, listProjectTokens, putProjectTokenScope,
  putProjectTokenCallback, rebindProjectTokenHolder, regenerateProjectToken,
  renewProjectToken, revokeProjectToken, rotateProjectTokenSecret,
  putProjectTokenAdhoc,
  type ProjectScopeCandidates, type ProjectTokenItem,
} from '@/api/project_tokens'
import { listMembers, type ProjectMember } from '@/api/projects'
import TokenSecretDialog from '@/components/profile/TokenSecretDialog.vue'
import CheckCallDialog from '@/components/profile/CheckCallDialog.vue'
import type { CheckCallTarget } from '@/utils/checkCall'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { confirmAction } from '@/utils/confirmAction'
import { tokenRowActions } from '@/utils/rowCaps'
import { isProjectAdminRole } from '@/utils/projectRole'
import type { TokenMenuItem } from '@/utils/rowCaps'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import { useClientPager } from '@/composables/useClientPager'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'

const props = defineProps<{
  projectId: number
  canManage: boolean
  /** 深链进入「检查调用」(动线评审中#5,方案工作台反向进入):给了就出
   *  「选一枚令牌」横幅(与个人令牌页同款),选中即开弹窗并带上场景/方案 */
  checkCallInitial?: {
    tokenId?: number | null
    scenarioId?: string | null
    schemeId?: string | null
    kind?: 'standard' | 'raw' | 'adhoc' | null
  } | null
  /** 深链直接打开换绑弹窗(剥离兼容层批 0;成员面板的影响预览「须换绑」
   *  的落点):给了就在列表就绪后找那一枚令牌开弹窗;找不到(已吊销 /
   *  不在列表)不弹,列表照常。一次性消费,换完关弹窗即清。 */
  rebindTokenId?: number | null
}>()

const STATUS_LABEL: Record<string, string> = {
  active: '有效', expired: '已到期', invalidated: '已失效', revoked: '已吊销',
}
const STATUS_TONE: Record<string, string> = {
  active: 'green', expired: 'ink', invalidated: 'amber', revoked: 'red',
}

const auth = useAuthStore()
const myId = computed(() => auth.currentUser?.id ?? null)
const rows = ref<ProjectTokenItem[]>([])

// ── 检查调用(第五步 5-2;页面稿 P13):只读,门同读面 ──────────────
type CheckCallInitial = NonNullable<typeof props.checkCallInitial>
const checkCall = ref<{ token: CheckCallTarget; initial: CheckCallInitial | null } | null>(null)
/** 深链带来的「选一枚令牌」横幅(动线评审中#5):列表到了之后,那一枚在 →
 *  直接打开;不在 / 没给(pick)→ 横幅里选 —— 与个人令牌页同款。 */
const checkCallPick = ref<CheckCallInitial | null>(null)
const pickTokenId = ref(0)
/** rebind 深链是否已消费(批 0):一次性,避免 load() 重拉时反复弹 */
const rebindDone = ref(false)
function openCheckCall(t: ProjectTokenItem, initial: CheckCallInitial | null = null): void {
  checkCall.value = {
    token: { id: t.id, name: t.name, kind: 'project', projectId: props.projectId,
             // 缺键(旧后端)= 按未授予:临时调用那一格不出
             allowAdhoc: t.allowAdhoc === true },
    initial,
  }
}
function resolveCheckCallLink(): void {
  const init = props.checkCallInitial
  if (!init || checkCall.value || checkCallPick.value) return
  const target = init.tokenId != null
    ? rows.value.find((t) => t.id === init.tokenId) : undefined
  if (target) openCheckCall(target, init)
  else checkCallPick.value = init
}
watch(pickTokenId, (id) => {
  const t = id ? rows.value.find((it) => it.id === id) : undefined
  if (!t) return
  openCheckCall(t, checkCallPick.value)
  pickTokenId.value = 0
  checkCallPick.value = null
})

// ── 行内动作只读行上的能力位(授权体系切片 2c;适配在 utils/rowCaps.ts)──
/** 项目级的 canManage 只决定出不出「签发令牌」;行上的续期 / ⋯ 菜单 / 接任
 *  待办各读各的位,缺位一律只读。 */
/** 「临时调用」菜单项按行上现状写「允许」或「关闭」—— 行数据一并交给适配 */
function acts(t: ProjectTokenItem) {
  return tokenRowActions(t.capabilities, t)
}
const MENU_TESTID: Record<TokenMenuItem['key'], string> = {
  rescope: 'prj-tok-scope', setCallback: 'prj-tok-callback', rotateSecret: 'prj-tok-rotate',
  setAdhoc: 'prj-tok-adhoc',
  rebind: 'prj-tok-holder',
  regenerate: 'prj-tok-regen', revoke: 'prj-tok-revoke',
}
function onMenu(key: TokenMenuItem['key'], t: ProjectTokenItem): void {
  if (key === 'rescope') void openScope(t)
  else if (key === 'rebind') void openHolder(t)
  else if (key === 'regenerate') void regenerate(t)
  else if (key === 'setCallback') void openCallback(t)
  else if (key === 'rotateSecret') void rotateSecret(t)
  else if (key === 'setAdhoc') void toggleAdhoc(t)
  else void askRevoke(t)
}
/** 令牌列表客户端分页(一次拉全,切片在端上);每页行数走用户偏好。 */
const { page, pageSize, paged } = useClientPager(() => rows.value, 20, 'prj-tokens')
const quota = ref({ used: 0, limit: 5 })
const loading = ref(true)
const members = ref<ProjectMember[]>([])
/** 令牌负责人候选 = 现任项目管理员(与后端同口径:负责人须为现任项目管理员)。
 *  按角色挑候选名单,不是判权 —— 角色字面量住在 utils/projectRole.ts。 */
const admins = computed(() => members.value.filter((m) => isProjectAdminRole(m.role)))
const cand = ref<ProjectScopeCandidates>({ aliases: [], auths: [] })

const formMode = ref<'create' | 'scope' | null>(null)
const editing = ref<ProjectTokenItem | null>(null)
const form = ref({ name: '', ttlDays: 90, principalId: 0, callbackUrl: '', allowAdhoc: false })
// vue-tsc 3(language-core #6322):静态属性值含 // 破坏 codegen → 常量绑定
const PH_URL = 'https://…'
const selAliases = ref(new Set<string>())
const selAuths = ref(new Set<number>())
const saving = ref(false)
const formError = ref('')
const holderOf = ref<ProjectTokenItem | null>(null)
const holderTarget = ref(0)
const secret = ref<{
  title: string
  subtitle?: string
  token?: string | null
  callbackSecret?: string | null
} | null>(null)
/** 一次性展示的缺省说明(签发 / 重新生成);回调与轮换另给各自的说明 */
const SECRET_SUBTITLE = '项目令牌:外部调用只能访问本项目,执行用项目凭证'

// ── 回调设置与签名密钥轮换(与个人令牌同一套做法;明文只出现一次)────────
const callbackOf = ref<ProjectTokenItem | null>(null)
const callbackUrl = ref('')
const callbackError = ref('')

function openCallback(t: ProjectTokenItem): void {
  callbackError.value = ''
  callbackUrl.value = t.callbackUrl ?? ''
  callbackOf.value = t
}

async function saveCallback(): Promise<void> {
  const t = callbackOf.value
  if (!t || !callbackUrl.value.trim()) return
  saving.value = true
  callbackError.value = ''
  try {
    const out = await putProjectTokenCallback(props.projectId, t.id, callbackUrl.value.trim())
    if (out.callbackSecret) {
      secret.value = {
        title: `回调已设置 · ${t.name}`,
        subtitle: '签名密钥只展示这一次,请立即交给接收方;丢失可「轮换签名密钥」重新生成',
        token: null,
        callbackSecret: out.callbackSecret,
      }
    } else {
      toast.success('回调地址已更新')
    }
    callbackOf.value = null
    await load()
  } catch (e) {
    callbackError.value = String((e as Error).message ?? e)
  } finally {
    saving.value = false
  }
}

async function clearCallback(): Promise<void> {
  const t = callbackOf.value
  if (!t) return
  saving.value = true
  try {
    await putProjectTokenCallback(props.projectId, t.id, null)
    toast.success('回调已清除(签名密钥保留,再次设置地址可直接复用)')
    callbackOf.value = null
    await load()
  } catch (e) {
    callbackError.value = String((e as Error).message ?? e)
  } finally {
    saving.value = false
  }
}

async function rotateSecret(t: ProjectTokenItem): Promise<void> {
  try {
    const out = await rotateProjectTokenSecret(props.projectId, t.id)
    secret.value = {
      title: `签名密钥已轮换 · ${t.name}`,
      subtitle: '在途投递行按新密钥签发;请把新密钥交给接收方',
      token: null,
      callbackSecret: out.callbackSecret,
    }
  } catch (e) {
    showError('轮换签名密钥', e)
  }
}

/** 临时调用授予开关(第五步 5-1 · Q07):扩张(允许)与收缩(关闭)都先确认 ——
 *  允许是给外部系统开一条新的发起路径,要说清池语义;已吊销的令牌后端 409。 */
async function toggleAdhoc(t: ProjectTokenItem): Promise<void> {
  const next = t.allowAdhoc !== true
  const ok = await confirmAction(
    next
      ? `允许「${t.name}」发起临时调用?它将以负责人身份、只用项目凭证池发起;执行配置只认本项目的行,执行记录不归属项目。`
      : `关闭「${t.name}」的临时调用?正在用它的外部系统会收到 403 adhoc_not_granted。`,
    next ? '允许临时调用' : '关闭临时调用',
    { danger: !next, confirmButtonText: next ? '允许' : '关闭' },
  )
  if (!ok) return
  try {
    await putProjectTokenAdhoc(props.projectId, t.id, next)
    toast.success(`「${t.name}」${next ? '已允许' : '已关闭'}临时调用`)
    await load()
  } catch (e) {
    showError(next ? '允许临时调用' : '关闭临时调用', e)
  }
}

function fmt(iso: string | null): string {
  return iso ? iso.slice(0, 16).replace('T', ' ') : '—'
}

/** 到期 ≤14 天 → 临期警示(行内 chip + 明细行变色) */
function expiringSoon(t: ProjectTokenItem): boolean {
  if (!t.expiresAt || t.status !== 'active') return false
  return Date.parse(t.expiresAt) - Date.now() < 14 * 86400_000
}

function toggle<T>(set: Set<T>, v: T): void {
  if (set.has(v)) set.delete(v)
  else set.add(v)
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const out = await listProjectTokens(props.projectId)
    rows.value = out.items
    quota.value = out.quota
    resolveCheckCallLink()
    resolveRebindLink()
  } catch (e) {
    showError('加载项目令牌', e)
  } finally {
    loading.value = false
  }
}

/** rebind 深链(批 0):列表就绪后对上那一枚令牌就开换绑弹窗;找不到
 *  不弹。与 resolveCheckCallLink 同款一次性消费 —— 换完即清。 */
async function resolveRebindLink(): Promise<void> {
  const id = props.rebindTokenId
  if (id == null || rebindDone.value) return
  const target = rows.value.find((t) => t.id === id)
  if (target) {
    rebindDone.value = true
    await openHolder(target)
  }
}

async function loadSupport(): Promise<void> {
  const [m, c] = await Promise.all([
    listMembers(props.projectId),
    getProjectScopeCandidates(props.projectId),
  ])
  members.value = m
  cand.value = c
}

async function openCreate(): Promise<void> {
  formError.value = ''
  try {
    await loadSupport()
  } catch (e) {
    showError('加载范围候选', e)
    return
  }
  form.value = {
    name: '', ttlDays: 90, callbackUrl: '', allowAdhoc: false,
    principalId: admins.value.some((a) => a.userId === myId.value)
      ? (myId.value as number) : (admins.value[0]?.userId ?? 0),
  }
  selAliases.value = new Set()
  selAuths.value = new Set()
  editing.value = null
  formMode.value = 'create'
}

async function openScope(t: ProjectTokenItem): Promise<void> {
  formError.value = ''
  try {
    await loadSupport()
    const d = await getProjectToken(props.projectId, t.id)
    selAliases.value = new Set(d.scope.aliases)
    selAuths.value = new Set(d.scope.auths.map((a) => a.id))
  } catch (e) {
    showError('加载令牌范围', e)
    return
  }
  editing.value = t
  formMode.value = 'scope'
}

async function saveForm(): Promise<void> {
  formError.value = ''
  saving.value = true
  const scope = { aliases: [...selAliases.value], authIds: [...selAuths.value] }
  try {
    if (formMode.value === 'create') {
      const out = await createProjectToken(props.projectId, {
        name: form.value.name.trim(), ttlDays: form.value.ttlDays,
        callbackUrl: form.value.callbackUrl.trim() || null,
        principalId: form.value.principalId || null, scope,
        allowAdhoc: form.value.allowAdhoc,
      })
      secret.value = { title: '项目令牌已签发', token: out.token, callbackSecret: out.callbackSecret }
    } else if (editing.value) {
      await putProjectTokenScope(props.projectId, editing.value.id, scope)
      toast.success('令牌范围已更新')
    }
    formMode.value = null
    await load()
  } catch (e) {
    formError.value = String((e as Error).message ?? e)
  } finally {
    saving.value = false
  }
}

async function renew(t: ProjectTokenItem): Promise<void> {
  try {
    await renewProjectToken(props.projectId, t.id, 90)
    toast.success(`「${t.name}」已续期 90 天`)
    await load()
  } catch (e) {
    showError('续期', e)
  }
}

async function regenerate(t: ProjectTokenItem): Promise<void> {
  const ok = await confirmAction(
    `重新生成「${t.name}」?旧明文立即失效,持有旧令牌的外部系统须更新配置。`,
    '重新生成令牌',
    { danger: true, confirmButtonText: '重新生成' },
  )
  if (!ok) return
  try {
    const out = await regenerateProjectToken(props.projectId, t.id)
    secret.value = { title: '项目令牌已重新生成', token: out.token }
    await load()
  } catch (e) {
    showError('重新生成', e)
  }
}

// ── 吊销(梳理稿修改 8;个人令牌同款):先列出经这张令牌注册的集成任务 ——
//    它们会随之暂停,要逐个「解绑令牌」后由管理者接管。任务清单取自令牌详情
//    (与个人令牌同一个核心)。读取失败显性成错误行 + 重试,不当「没有」,也不
//    拦吊销入口;读取在途时「吊销」先不可点(让人先看到后果) ──────────────
const revoking = ref<ProjectTokenItem | null>(null)
const revokeTasks = ref<{ id: number; name: string; projectId?: number | null }[]>([])
const revokeLoading = ref(false)
const revokeLoadErr = ref('')
const revokingBusy = ref(false)
/** 任务清单请求的序号:读了 A 的过程中切到 B,A 晚到的响应作废 */
let revokeSeq = 0

async function loadRevokeTasks(): Promise<void> {
  const t = revoking.value
  if (!t) return
  const mine = ++revokeSeq
  revokeLoading.value = true
  revokeLoadErr.value = ''
  try {
    const d = await getProjectToken(props.projectId, t.id)
    if (revokeSeq !== mine) return           // 期间换了令牌:这一次作废
    revokeTasks.value = d.tasks.map((x) => ({ id: x.id, name: x.name, projectId: x.projectId }))
  } catch (e) {
    if (revokeSeq !== mine) return
    revokeTasks.value = []
    revokeLoadErr.value = String((e as Error).message ?? e) || '读取失败'
  } finally {
    if (revokeSeq === mine) revokeLoading.value = false
  }
}

async function askRevoke(t: ProjectTokenItem): Promise<void> {
  revoking.value = t
  revokeTasks.value = []
  revokeLoadErr.value = ''
  await loadRevokeTasks()
}

/** 受影响任务的详情路径:任务带所属项目就走项目路径(与集成任务列表同一条) */
function revokeTaskPath(tk: { id: number; projectId?: number | null }): string {
  return tk.projectId != null
    ? `/projects/${tk.projectId}/integrations/${tk.id}`
    : `/integrations/${tk.id}`
}

async function doRevoke(): Promise<void> {
  const t = revoking.value
  if (!t || revokingBusy.value) return
  revokingBusy.value = true
  try {
    await revokeProjectToken(props.projectId, t.id)
    toast.success('项目令牌已吊销')
    revoking.value = null
    await load()
  } catch (e) {
    showError('吊销', e)
  } finally {
    revokingBusy.value = false
  }
}

/** 只是想换一个明文:关掉吊销确认,改走「重新生成」(它自带确认) */
function revokeToRegen(): void {
  const t = revoking.value
  revoking.value = null
  if (t) void regenerate(t)
}

async function openHolder(t: ProjectTokenItem): Promise<void> {
  try {
    members.value = await listMembers(props.projectId)
  } catch (e) {
    showError('加载成员', e)
    return
  }
  holderTarget.value = t.principalId ?? admins.value[0]?.userId ?? 0
  holderOf.value = t
}

async function saveHolder(): Promise<void> {
  const t = holderOf.value
  if (!t || !holderTarget.value) return
  try {
    const out = await rebindProjectTokenHolder(props.projectId, t.id, holderTarget.value)
    toast.success(out.pending ? '已发送换绑请求,等待对方确认' : '负责人已更新')
    holderOf.value = null
    await load()
  } catch (e) {
    showError('换绑负责人', e)
  }
}

async function accept(t: ProjectTokenItem): Promise<void> {
  try {
    await acceptProjectTokenHolder(props.projectId, t.id)
    toast.success(`已接任「${t.name}」负责人`)
    await load()
  } catch (e) {
    showError('确认接任', e)
  }
}

async function decline(t: ProjectTokenItem): Promise<void> {
  try {
    await declineProjectTokenHolder(props.projectId, t.id)
    toast.info('已拒绝接任')
    await load()
  } catch (e) {
    showError('拒绝接任', e)
  }
}

onMounted(load)
// 跨项目直达(同路由复用组件)→ 令牌列表随项目重载
watch(() => props.projectId, () => void load())
</script>

<style scoped>
.ptp { display: flex; flex-direction: column; gap: 0.875rem; }
/* 深链「选一枚令牌」横幅(动线评审中#5):与个人令牌页同款形态 */
.ptp-checkcall-pick {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem;
  padding: 0.5rem 0.75rem; border: 1px solid var(--sl-line);
  border-radius: 0.5rem; font-size: 0.8125rem;
  background: var(--sl-soft, #fafafa);
}
.ptp-checkcall-pick .mono { font-family: var(--font-mono, monospace); }
.ptp-checkcall-pick button, .ptp-checkcall-pick .ptp-checkcall-cancel {
  border: 0; background: none; cursor: pointer; font-size: 0.8125rem;
  color: var(--sl-ink-2, #666); text-decoration: underline;
}
/* 说明行与令牌卡列表之间的呼吸间距:0.875(容器 gap) + 0.375 = 1.25rem */
.list-frame__body { margin-top: 0.375rem; }
.head { display: flex; align-items: center; gap: 0.625rem; }
.label { font-size: 0.8125rem; font-weight: 600; color: var(--sl-ink); }
.quota {
  font-size: 0.71875rem;
  color: var(--sl-ink-2);
  background: var(--soft-neutral-bg);
  border: 1px solid var(--sl-line);
  border-radius: 62.4375rem;
  padding: 0.0625rem 0.625rem;
}
.quota b { font-family: var(--font-mono, monospace); color: var(--sl-ink); }
.quota.full { color: var(--sl-bad); background: var(--sl-bad-soft); border-color: var(--sv-bad-line, var(--sl-bad)); }
.quota.full b { color: var(--sl-bad); }
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.add-btn {
  height: 1.75rem;
  padding: 0 0.75rem;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--proof-on-primary);
  background: var(--sl-accent);
  border: none;
  border-radius: 0.375rem;
  cursor: pointer;
  white-space: nowrap;
}
.add-btn:hover { background: var(--proof-light-primary); }

.list { display: flex; flex-direction: column; gap: 0.625rem; }
.tok-card {
  border: 1px solid var(--sl-line);
  border-left: 3px solid var(--sl-divider);
  border-radius: 0.625rem;
  padding: 0.625rem 0.8125rem;
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  background: var(--c-surface);
}
.tok-card.dead { opacity: 0.62; }
.row-main { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.tok-name { font-size: 0.875rem; color: var(--sl-ink); }
.hint-tok { font-size: 0.6875rem; }
.row-sub { display: flex; align-items: center; gap: 0.375rem; flex-wrap: wrap; font-size: 0.71875rem; color: var(--sl-ink-3); }
.row-sub .dot { color: var(--sl-divider); }
.warn-text { color: var(--sl-warn); }

.takeover {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.4375rem 0.625rem;
  font-size: 0.75rem;
  color: var(--sl-ink);
  background: var(--sl-accent-soft);
  border: 1px solid var(--sl-accent);
  border-radius: 0.5rem;
}

.row-actions { display: flex; align-items: center; gap: 0.375rem; }
.act-btn {
  height: 1.6875rem;
  padding: 0 0.625rem;
  font-size: 0.75rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  cursor: pointer;
  white-space: nowrap;
}
.act-btn:hover { border-color: var(--sl-accent); color: var(--sl-accent); }
.muted { color: var(--sl-ink-3); }
.small { font-size: 0.71875rem; }
.mono { font-family: var(--font-mono, monospace); }

.field { display: flex; flex-direction: column; gap: 0.25rem; }
.field-label { font-size: 0.78125rem; font-weight: 600; color: var(--sl-ink); }
.req { color: var(--sl-bad); margin-left: 0.125rem; }
.field-input {
  height: 2.125rem;
  padding: 0 0.625rem;
  font-size: 0.8125rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  outline: none;
}
.field-input:focus { border-color: var(--sl-accent); }
.scope {
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  padding: 0.4375rem 0.625rem;
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 0.75rem;
}
.scope legend { font-size: 0.75rem; color: var(--sl-ink-2); padding: 0 0.25rem; }
.ck { display: flex; align-items: center; gap: 0.25rem; font-size: 0.78125rem; color: var(--sl-ink); cursor: pointer; }
.ck input { accent-color: var(--sl-accent); }
.err { color: var(--sl-bad); font-size: 0.78125rem; margin: 0; }
.revoke-box {
  display: flex; flex-direction: column; gap: 0.5rem;
  padding: 0.625rem 0.75rem; border: 1px solid var(--sl-line); border-radius: 0.5rem;
}
.revoke-warn { margin: 0; font-size: 0.78125rem; font-weight: 600; color: var(--sl-warn); }
.revoke-list { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 0.375rem; }
.revoke-task {
  display: flex; align-items: center; justify-content: space-between; gap: 0.75rem;
  padding: 0.375rem 0.625rem; border: 1px solid var(--sl-line); border-radius: 0.375rem;
  font-size: 0.78125rem; color: var(--sl-ink); background: var(--c-surface);
}
.link-btn {
  padding: 0; border: none; background: none; font: inherit; font-size: 0.75rem;
  color: var(--sl-accent); cursor: pointer; text-decoration: none;
}
.link-btn:hover { text-decoration: underline; }
</style>
