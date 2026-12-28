<!-- TokensSection.vue — 访问令牌区块(webhook v4;原型 Tokens)。
     两处复用:个人设置(kind=personal)、用户管理 → 该用户的访问令牌
     子页(mode=admin:定属主 ownerId,?all=1&owner= + 强制失效;全局
     平铺视图已退役,令牌与用户强关联按用户钻取)。authz C1:平台令牌
     变体退役,kind 恒 personal。
     列表/创建(范围 chip 全选)/展开详情(范围·任务预检·最近调用)/
     续期·重新生成·吊销(确认对话框列受影响任务)/admin 强制失效(带
     处置说明,r10.4)。
     「检查调用」(第五步 5-2;页面稿 P13):行上的入口挂共用件 CheckCallDialog;
     深链 /profile/tokens?checkCall=<id|pick>&scenarioId=&schemeId=(方案工作台反向
     进入)—— 给了 id 直接打开那一枚,否则横幅里选一枚令牌。 -->
<template>
  <section id="tokens" class="flex flex-col gap-4" data-testid="tokens-section">
    <!-- 分区头(说明收进问号悬浮) -->
    <div class="flex flex-wrap items-center gap-2">
      <h2 class="m-0 text-[1rem] leading-[1.375rem] font-semibold">
        {{ mode === 'admin' ? `${props.ownerName ?? '该用户'} 的访问令牌` : '访问令牌' }}
      </h2>
      <QTip :text="sectionTip" />
      <span class="text-caption text-signal-ink/60">
        {{ mode === 'admin' ? '该用户' : '' }}已用 {{ quota.used }} · 上限 {{ quota.limit }}（不含已吊销）
      </span>
      <div class="flex-grow" />
      <template v-if="mode !== 'admin'">
        <!-- authz W5:个人令牌签发开放至全体用户(原 member+ 门删除) -->
        <Button size="sm" data-testid="token-create-toggle" @click="creating = !creating">
          {{ creating ? '收起' : '创建访问令牌' }}
        </Button>
      </template>
    </div>

    <!-- 深链进入「检查调用」:带了场景与方案、没带(或找不到)令牌 → 这里选一枚 -->
    <div
      v-if="checkCallPick" class="flex flex-wrap items-center gap-2 rounded-md border border-signal-line bg-signal-soft px-3 py-2 text-[0.8125rem]"
      data-testid="check-call-pick"
    >
      <span>
        检查调用:从方案工作台带来
        <code class="mono">{{ checkCallPick.scenarioId ?? '—' }}</code>
        <template v-if="checkCallPick.schemeId"> / <code class="mono">{{ checkCallPick.schemeId }}</code></template>
        —— 选一枚令牌:
      </span>
      <select
        v-model.number="pickTokenId" class="rounded-md border border-signal-line bg-signal-canvas px-2 py-1 text-[0.8125rem]"
        data-testid="check-call-pick-token"
      >
        <option :value="0">选一枚令牌…</option>
        <option v-for="t in items" :key="t.id" :value="t.id">{{ t.name }} · gtk_{{ t.tokenHint }}</option>
      </select>
      <span
        v-if="!items.length" class="text-caption text-signal-ink/60" data-testid="check-call-pick-empty"
      >还没有令牌 —— 先在下面签发一枚</span>
      <button class="text-signal-ink/60 hover:underline" data-testid="check-call-pick-cancel" @click="checkCallPick = null">取消</button>
    </div>

    <!-- admin 状态筛选(属主由子页钉死,kind 恒 personal) -->
    <div v-if="mode === 'admin'" class="flex flex-wrap items-center gap-2">
      <Select v-model="adminStatus" class="w-32">
        <SelectTrigger class="h-8"><SelectValue placeholder="全部状态" /></SelectTrigger>
        <SelectContent>
          <SelectItem value="all">全部</SelectItem>
          <SelectItem value="active">有效</SelectItem>
          <SelectItem value="expired">已到期</SelectItem>
          <SelectItem value="invalidated">已失效</SelectItem>
          <SelectItem value="revoked">已吊销</SelectItem>
        </SelectContent>
      </Select>
    </div>

    <!-- 创建表单(展开态) -->
    <form
      v-if="creating && canCreate"
      class="flex flex-col gap-3.5 rounded-card border border-signal bg-signal-card p-5 shadow-[0_0_0_3px_var(--proof-selected)]"
      data-testid="token-create-form" @submit.prevent="submitCreate"
    >
      <h3 class="m-0 text-body font-semibold">新建访问令牌</h3>
      <div class="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
        <label class="flex flex-col gap-1.5">
          <span class="text-caption font-medium text-signal-ink/60">名称</span>
          <Input v-model="form.name" placeholder="例如：agent-nightly" data-testid="token-create-name" />
        </label>
        <label class="flex flex-col gap-1.5">
          <span class="text-caption font-medium text-signal-ink/60">有效期</span>
          <Select v-model="form.ttl">
            <SelectTrigger data-testid="token-create-ttl"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="30">30 天</SelectItem>
              <SelectItem value="90">90 天</SelectItem>
              <SelectItem value="180">180 天</SelectItem>
              <SelectItem value="365">365 天（上限）</SelectItem>
            </SelectContent>
          </Select>
        </label>
        <label class="flex flex-col gap-1.5">
          <span class="text-caption font-medium text-signal-ink/60">回调地址（可选）</span>
          <Input v-model="form.callbackUrl" :placeholder="PH_CB_URL" />
        </label>
      </div>

      <fieldset class="m-0 flex flex-col gap-3 rounded-lg border border-signal-line p-3.5">
        <legend class="px-1.5 text-caption font-semibold">授权范围 · 未勾选的一律不可用</legend>
        <div class="flex flex-wrap items-center gap-2">
          <span class="w-16 flex-none text-caption text-signal-ink/60">服务别名</span>
          <button
            v-for="a in candidates?.aliases ?? []" :key="a"
            type="button" class="chip-toggle mono" :class="{ 'is-on': form.aliases.has(a) }"
            :aria-pressed="form.aliases.has(a)" @click="toggleSet(form.aliases, a)"
          >{{ a }}</button>
          <button
            v-if="candidates?.aliases?.length" type="button"
            class="ml-1 text-caption text-signal hover:underline" @click="selectAllAliases"
          >全选</button>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <span class="w-16 flex-none text-caption text-signal-ink/60">凭证</span>
          <button
            v-for="c in candidates?.auths ?? []" :key="c.id"
            type="button" class="chip-toggle mono" :class="{ 'is-on': form.authIds.has(c.id) }"
            :aria-pressed="form.authIds.has(c.id)" @click="toggleSet(form.authIds, c.id)"
          >{{ c.alias }}</button>
          <button
            v-if="candidates?.auths?.length" type="button"
            class="ml-1 text-caption text-signal hover:underline" @click="selectAllAuths"
          >全选</button>
        </div>
        <span v-if="emptyDimensionHint" class="text-caption text-signal-ink/60">
          某一维度未选：调用方将不能使用该类资源（这是合法状态，之后可编辑范围加入）。
          候选 = 全部服务别名、你的凭证池。
          别名或凭证被删除后，授权随之移除。
        </span>
      </fieldset>

      <div class="flex flex-wrap items-center gap-2">
        <span class="text-caption text-warning">令牌等同账号密码：明文只展示一次</span>
        <div class="flex-grow" />
        <Button type="button" variant="outline" @click="creating = false">取消</Button>
        <Button type="submit" :disabled="creatingBusy || !form.name.trim()" data-testid="token-create-submit">
          {{ creatingBusy ? '创建中…' : '创建' }}
        </Button>
      </div>
    </form>

    <!-- 令牌列表 -->
    <div v-if="loading" class="rounded-card border border-signal-line bg-signal-card p-6 text-center text-caption text-signal-ink/60">
      装载中…
    </div>
    <div v-else-if="!items.length" class="rounded-card border border-signal-line bg-signal-card p-6 text-center text-caption text-signal-ink/60">
      {{ mode === 'admin' ? '该用户还没有访问令牌。' : `还没有${kindLabel}；点右上角「创建访问令牌」签发第一张。` }}
    </div>
    <div v-else class="overflow-x-auto rounded-card border border-signal-line bg-signal-card" data-testid="token-list">
      <table class="w-full min-w-[56.25rem] border-collapse text-body">
        <thead>
          <tr class="bg-signal-soft text-left text-caption text-signal-ink/60">
            <th class="px-4 py-2.5 font-medium">名称</th>
            <th class="px-3 py-2.5 font-medium">状态</th>
            <th class="px-3 py-2.5 font-medium">授权范围</th>
            <th class="px-3 py-2.5 font-medium">到期</th>
            <th class="px-3 py-2.5 font-medium">最近使用</th>
            <th class="px-3 py-2.5 font-medium">任务</th>
            <th class="px-4 py-2.5 text-right font-medium">操作</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="t in items" :key="t.id">
            <tr
              class="cursor-pointer border-t border-signal-line hover:bg-signal-soft/50"
              :class="t.status === 'revoked' ? 'bg-muted text-signal-ink/60' : ''"
              @click="toggleExpand(t.id)"
            >
              <td class="px-4 py-3">
                <div class="flex flex-col gap-0.5">
                  <span class="font-semibold">{{ t.name }}</span>
                  <span class="mono text-caption text-signal-ink/60">gtk_{{ t.tokenHint }}</span>
                  <span v-if="hintOf(t)" class="text-caption" :class="hintClass(t)">{{ hintOf(t) }}</span>
                </div>
              </td>
              <td class="px-3 py-3">
                <span class="status-pill" :class="`st-${statusLabel(t).key}`">
                  {{ statusLabel(t).text }}
                </span>
              </td>
              <td class="whitespace-nowrap px-3 py-3 text-signal-ink/60">{{ scopeSummary(t) }}</td>
              <td class="mono whitespace-nowrap px-3 py-3 text-caption">{{ dateShort(t.expiresAt) }}</td>
              <td class="whitespace-nowrap px-3 py-3 text-signal-ink/60">{{ relTime(t.lastUsedAt) }}</td>
              <td class="whitespace-nowrap px-3 py-3" :class="taskClass(t)">{{ taskSummary(t) }}</td>
              <td class="whitespace-nowrap px-4 py-3 text-right" @click.stop>
                <button
                  type="button" class="row-btn" data-testid="token-check-call"
                  :title="t.status === 'active' ? '按这枚令牌的范围预检,给出可用参数与脱敏示例' : '令牌不在有效态:结论恒为不可跑'"
                  @click="openCheckCall(t)"
                >检查调用</button>
                <template v-if="t.status !== 'revoked'">
                  <button
                    v-if="t.status !== 'invalidated'" type="button" class="row-btn"
                    :class="t.status === 'expired' ? 'row-btn-primary' : ''"
                    :disabled="busy" data-testid="token-renew" @click="renew(t)"
                  >续期</button>
                  <button
                    type="button" class="row-btn"
                    :class="t.status === 'invalidated' ? 'row-btn-primary' : ''"
                    :disabled="busy" data-testid="token-regenerate" @click="regenerate(t)"
                  >重新生成</button>
                  <button
                    type="button" class="row-btn row-btn-danger"
                    :disabled="busy" data-testid="token-revoke" @click="askRevoke(t)"
                  >吊销</button>
                  <button
                    v-if="mode === 'admin'" type="button" class="row-btn row-btn-danger"
                    :disabled="busy || t.status === 'invalidated'" @click="askInvalidate(t)"
                  >强制失效</button>
                </template>
                <span v-else class="text-caption text-signal-ink/50">仅查看</span>
              </td>
            </tr>
            <!-- 展开详情 -->
            <tr v-if="expanded === t.id" class="border-t border-signal-line">
              <td colspan="7" class="bg-signal-soft p-4">
                <div class="grid grid-cols-1 gap-5 lg:grid-cols-2">
                  <div class="flex flex-col gap-3">
                    <dl class="m-0 grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-3 gap-y-2 text-caption">
                      <dt class="text-signal-ink/60">令牌</dt>
                      <dd class="m-0 mono">{{ t.name }} · gtk_{{ t.tokenHint }}</dd>
                      <template v-if="detailOf(t)">
                        <dt class="text-signal-ink/60">回调</dt>
                        <dd class="m-0 flex flex-wrap items-center gap-2">
                          <span class="mono">{{ detailOf(t)!.callbackUrl || '未设置（令牌可轮询使用）' }}</span>
                          <template v-if="t.status !== 'revoked'">
                            <Button variant="outline" size="sm" class="h-6" :disabled="busy" @click="rotateSecret(t)">轮换签名密钥</Button>
                            <Button variant="outline" size="sm" class="h-6" :disabled="busy" data-testid="token-callback-edit" @click="askCallback(t)">
                              {{ detailOf(t)!.callbackUrl ? '修改回调' : '设置回调' }}
                            </Button>
                          </template>
                        </dd>
                        <dt class="text-signal-ink/60">服务别名</dt>
                        <dd class="m-0 flex flex-wrap items-center gap-1.5">
                          <span v-for="a in detailOf(t)!.scope.aliases" :key="a" class="chip-pill mono">{{ a }}</span>
                          <span v-if="!detailOf(t)!.scope.aliases.length" class="text-signal-ink/60">（空 = 不允许任何别名）</span>
                        </dd>
                        <dt class="text-signal-ink/60">凭证</dt>
                        <dd class="m-0 flex flex-wrap items-center gap-1.5">
                          <span v-for="c in detailOf(t)!.scope.auths" :key="c.id" class="chip-pill mono">{{ c.alias }}</span>
                          <span v-if="!detailOf(t)!.scope.auths.length" class="text-signal-ink/60">（空 = 不允许任何凭证）</span>
                          <a class="text-signal hover:underline" href="#" @click.prevent="openScopeEdit(t)">编辑范围</a>
                        </dd>
                      </template>
                    </dl>

                    <div class="flex flex-col gap-1.5">
                      <span class="text-caption font-semibold">经此令牌注册的任务</span>
                      <div
                        v-for="task in detailOf(t)?.tasks ?? []" :key="task.id"
                        class="flex flex-col gap-1 rounded-md border border-signal-line bg-signal-card px-2.5 py-2 text-caption"
                      >
                        <div class="flex items-center gap-2.5">
                          <RouterLink :to="task.projectId != null ? `/integrations/${task.id}?projectId=${task.projectId}` : `/integrations/${task.id}`" class="min-w-0 flex-1 truncate text-signal-ink hover:underline">
                            {{ task.name }}
                          </RouterLink>
                          <span class="text-signal-ink/60">{{ task.cronText }}</span>
                          <span class="status-pill" :class="task.satisfied ? 'st-active' : 'st-invalidated'">
                            {{ task.satisfied ? '范围满足' : missingSummary(task.missing) }}
                          </span>
                        </div>
                        <span v-if="!task.satisfied" class="text-signal-ink/60">{{ task.hint }}</span>
                      </div>
                      <span v-if="!(detailOf(t)?.tasks ?? []).length" class="text-caption text-signal-ink/60">无注册任务</span>
                    </div>
                  </div>

                  <div class="flex flex-col gap-2">
                    <div class="flex items-center justify-between">
                      <span class="text-caption font-semibold">最近调用（含被拒）</span>
                      <!-- authz W4 定案:原 /executions?tokenId= 深链已死(执行列表
                           无令牌筛选,且执行可见已收敛属主∨本令牌)— 删链接 -->
                    </div>
                    <div
                      v-for="c in detailOf(t)?.recentCalls ?? []" :key="c.id"
                      class="flex items-center gap-2.5 rounded-md border border-signal-line bg-signal-card px-2.5 py-2 text-caption"
                    >
                      <span class="mono text-signal-ink/60">{{ c.executionId ? `#${c.executionId}` : '—' }}</span>
                      <span class="min-w-0 flex-1 truncate">
                        {{ c.scenarioName || (c.fn === 'adhoc' ? '临时调用' : '调用') }}
                      </span>
                      <span v-if="c.outOfScope" class="badge-oos">含范围外目标</span>
                      <span class="status-pill" :class="callClass(c)">{{ callText(c) }}</span>
                      <span class="whitespace-nowrap text-signal-ink/60">{{ relTime(c.at) }}</span>
                    </div>
                    <span v-if="!(detailOf(t)?.recentCalls ?? []).length" class="text-caption text-signal-ink/60">暂无调用</span>
                  </div>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
    <span class="text-caption text-signal-ink/50">吊销的令牌不占额度；已吊销令牌仅查看（在途回调照常投递）。</span>

    <!-- 吊销确认(原型 RevokeConfirm) -->
    <Dialog :open="!!revoking" @update:open="(v) => !v && (revoking = null)">
      <DialogContent class="max-w-xl" data-testid="revoke-dialog">
        <DialogHeader>
          <DialogTitle>吊销 {{ revoking?.name }}？</DialogTitle>
          <DialogDescription>吊销是终态：令牌永久不可用，不能续期或重新生成，只保留查看</DialogDescription>
        </DialogHeader>
        <div class="flex flex-col gap-3.5">
          <div class="flex items-start gap-2.5 rounded-lg border border-[var(--proof-brand-mountain-300)] bg-selected px-3 py-2.5 text-[0.75rem] text-primary">
            <span class="font-semibold whitespace-nowrap">只是轮换？</span>
            <span>用「重新生成」：令牌 id 不变，旧明文立即作废，经它注册的定时任务不受影响。</span>
            <div class="flex-grow" />
            <button class="font-medium whitespace-nowrap text-signal hover:underline" @click="revokeToRegen">改为重新生成</button>
          </div>
          <div v-if="revokePending.length" class="flex flex-col gap-2 rounded-lg border border-failed/40 bg-failed-bg p-3.5">
            <span class="text-[0.75rem] font-semibold text-failed">
              经此令牌注册的 {{ revokePending.length }} 个任务将暂停，需要在集成详情「解绑令牌」后由你接管
            </span>
            <div
              v-for="t in revokePending" :key="t.id"
              class="flex items-center gap-2.5 rounded-md border border-signal-line bg-white px-2.5 py-2 text-[0.75rem]"
            >
              <span class="flex-1">{{ t.name }}</span>
              <RouterLink :to="t.projectId != null ? `/integrations/${t.id}?projectId=${t.projectId}` : `/integrations/${t.id}`" class="text-signal hover:underline">打开</RouterLink>
            </div>
            <span class="text-caption text-signal-ink/60">解绑后任务改由你的账号管理，不再向这张令牌的回调地址推送事件。</span>
          </div>
          <ul class="m-0 flex list-disc flex-col gap-1 pl-4.5 text-caption text-signal-ink/60">
            <li>调用方的请求立即返回 401。</li>
            <li>已在途的回调事件仍会带签名投递，回调地址此后不可修改。</li>
            <li>吊销的令牌不占额度。</li>
          </ul>
        </div>
        <DialogFooter>
          <Button variant="outline" @click="revoking = null">取消</Button>
          <Button variant="destructive" :disabled="busy" data-testid="revoke-confirm" @click="doRevoke">吊销</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- admin 强制失效(r10.4:处置说明随通知下发) -->
    <Dialog :open="!!invalidating" @update:open="(v) => !v && (invalidating = null)">
      <DialogContent class="max-w-md" data-testid="invalidate-dialog">
        <DialogHeader>
          <DialogTitle>强制失效 {{ invalidating?.name }}？</DialogTitle>
          <DialogDescription>用于泄露处置：属主重新生成后任务自动恢复；处置说明将随通知下发给属主</DialogDescription>
        </DialogHeader>
        <label class="flex flex-col gap-1.5">
          <span class="text-caption font-medium text-signal-ink/60">处置说明（可选，随通知下发）</span>
          <textarea
            v-model="invalidateNote" rows="3" maxlength="500"
            class="rounded-md border border-signal-line px-2.5 py-2 text-body"
            placeholder="例如：疑似在 CI 日志中泄露，请重新生成并更换保管方式"
          />
        </label>
        <DialogFooter>
          <Button variant="outline" @click="invalidating = null">取消</Button>
          <Button variant="destructive" :disabled="busy" data-testid="invalidate-confirm" @click="doInvalidate">强制失效</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- 后配/修改回调(§8:后配回调自动发密钥,明文一次性) -->
    <Dialog :open="!!callbackEditing" @update:open="(v) => !v && (callbackEditing = null)">
      <DialogContent class="max-w-md" data-testid="callback-dialog">
        <DialogHeader>
          <DialogTitle>回调地址 · {{ callbackEditing?.name }}</DialogTitle>
          <DialogDescription>
            事件推送到该地址（POST + HMAC 签名）；主机须在部署白名单内。首次设置会自动生成签名密钥，随保存结果一次性展示
          </DialogDescription>
        </DialogHeader>
        <label class="flex flex-col gap-1.5">
          <span class="text-caption font-medium text-signal-ink/60">回调地址</span>
          <Input v-model="callbackUrl" :placeholder="PH_CB_URL" data-testid="token-callback-url" />
        </label>
        <div
          v-if="callbackEditing && detailOf(callbackEditing)?.callbackUrl"
          class="flex flex-wrap items-center gap-2 text-caption text-signal-ink/60"
        >
          <span class="mono">当前：{{ detailOf(callbackEditing)!.callbackUrl }}</span>
          <button
            class="text-failed hover:underline" :disabled="busy"
            data-testid="token-callback-clear" @click="doClearCallback"
          >清除回调（保留密钥）</button>
        </div>
        <DialogFooter>
          <Button variant="outline" @click="callbackEditing = null">取消</Button>
          <Button :disabled="busy || !callbackUrl.trim()" data-testid="token-callback-save" @click="doSaveCallback">保存</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- 明文一次性展示(创建/重新生成/轮换/后配回调共用) -->
    <TokenSecretDialog
      :open="secretOut !== null"
      :title="secretOut?.title ?? ''"
      :subtitle="secretOut?.subtitle"
      :token="secretOut?.token ?? null"
      :callback-secret="secretOut?.callbackSecret ?? null"
      @close="secretOut = null"
    />

    <!-- 检查调用(第五步 5-2;共用件:项目令牌面板也挂它) -->
    <CheckCallDialog
      :open="checkCall !== null"
      :token="checkCall?.token ?? null"
      :initial="checkCall?.initial ?? null"
      @close="checkCall = null"
    />

    <ScopeEditDialog
      :open="scopeEditing !== null"
      :token="scopeEditing"
      :initial-aliases="scopeEditing ? detailOf(scopeEditing)?.scope.aliases : undefined"
      :initial-auth-ids="scopeEditing ? detailOf(scopeEditing)?.scope.auths.map((a) => a.id) : undefined"
      @close="scopeEditing = null"
      @saved="reloadDetails"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import QTip from '@/components/scenario-lib/QTip.vue'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  createAccessToken, getAccessToken, getScopeCandidates,
  invalidateAccessToken, listAccessTokens, putTokenCallback,
  regenerateAccessToken, renewAccessToken, revokeAccessToken,
  rotateCallbackSecret,
  type AccessTokenDetail, type AccessTokenListItem,
  type ScopeCandidates, type TokenCreatedOut, type TokenKind,
  type TokenStatus,
} from '@/api/access-tokens'
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'
import TokenSecretDialog from '@/components/profile/TokenSecretDialog.vue'
import ScopeEditDialog from '@/components/profile/ScopeEditDialog.vue'
import CheckCallDialog from '@/components/profile/CheckCallDialog.vue'
import type { CheckCallTarget } from '@/utils/checkCall'

const props = withDefaults(defineProps<{
  /** personal = 个人设置;admin = 用户管理 → 该用户的访问令牌子页
   *  (定属主视图:必传 ownerId;authz C1:platform 变体退役) */
  variant?: 'personal' | 'admin'
  /** admin 变体:钉死的属主 id(取数 ?all=1&owner=) */
  ownerId?: number
  /** admin 变体:属主展示名(标题) */
  ownerName?: string
  /** 深链进入「检查调用」(/profile/tokens?checkCall=…):给了 tokenId 就直接
   *  打开那一枚;否则(pick,或那一枚不在列表里)出横幅选一枚令牌 */
  checkCallInitial?: {
    tokenId?: number | null
    scenarioId?: string | null
    schemeId?: string | null
    kind?: 'standard' | 'raw' | 'adhoc' | null
  } | null
}>(), { variant: 'personal' })

const mode = computed(() => props.variant)
// authz C1 后仅存 personal 一种 kind —— 语义面/取数面合一,不再有筛选。
const kind = computed<TokenKind>(() => 'personal')

// authz W5:个人令牌签发开放至全体用户 —— 非 admin 视图均可创建。
const canCreate = computed(() => props.variant !== 'admin')

const loading = ref(false)
const busy = ref(false)
const items = ref<AccessTokenListItem[]>([])
const quota = ref({ used: 0, limit: 5 })
const details = ref<Map<number, AccessTokenDetail>>(new Map())
const expanded = ref<number | null>(null)

// ── 检查调用(第五步 5-2)───────────────────────────────────────
type CheckCallInitial = NonNullable<typeof props.checkCallInitial>
const checkCall = ref<{ token: CheckCallTarget; initial: CheckCallInitial | null } | null>(null)
const checkCallPick = ref<CheckCallInitial | null>(null)
const pickTokenId = ref(0)

function openCheckCall(t: AccessTokenListItem, initial: CheckCallInitial | null = null): void {
  checkCall.value = {
    token: { id: t.id, name: t.name, kind: 'personal', allowAdhoc: t.allowAdhoc !== false },
    initial,
  }
}

/** 列表到了之后处理深链:那一枚在 → 直接打开;不在 / 没给 → 横幅里选 */
function resolveCheckCallLink(): void {
  const init = props.checkCallInitial
  if (!init || mode.value === 'admin') return
  const target = init.tokenId != null ? items.value.find((t) => t.id === init.tokenId) : undefined
  if (target) openCheckCall(target, init)
  else checkCallPick.value = init
}
watch(pickTokenId, (id) => {
  const t = id ? items.value.find((it) => it.id === id) : undefined
  if (!t) return
  openCheckCall(t, checkCallPick.value)
  pickTokenId.value = 0
  checkCallPick.value = null
})

/** 区块说明(问号悬浮):个人 = 授权面 */
const sectionTip = computed(() =>
  '令牌让第三方以你的身份调用 Gimbal，只能使用令牌范围内的服务别名与凭证；等同账号密码。')

const kindLabel = computed(() => '访问令牌')

// ── admin 筛选 ─────────────────────────────────────────────────
// 仅状态筛选(属主由子页 ownerId 钉死)。「全部」用哨兵 'all':reka-ui
// SelectItem 禁空串 value(空串保留给「清空选择」),挂载即抛错
// 的陷阱)。
const adminStatus = ref<TokenStatus | 'all'>('all')
watch(adminStatus, () => void reload())

// ── 创建表单 ──────────────────────────────────────────────────
const creating = ref(false)
const creatingBusy = ref(false)
const candidates = ref<ScopeCandidates | null>(null)
const form = ref<{
  name: string
  ttl: string
  callbackUrl: string
  aliases: Set<string>
  authIds: Set<number>
}>({ name: '', ttl: '90', callbackUrl: '', aliases: new Set(), authIds: new Set() })

watch(creating, async (v) => {
  if (!v || candidates.value || !canCreate.value) return
  try {
    candidates.value = await getScopeCandidates(kind.value)
  } catch (e) {
    toast.error((e as Error).message || '范围候选装载失败')
    creating.value = false
  }
})

const emptyDimensionHint = computed(() =>
  !form.value.aliases.size || !form.value.authIds.size)

function toggleSet<T>(set: Set<T>, v: T) {
  if (set.has(v)) set.delete(v)
  else set.add(v)
}
function selectAllAliases() {
  form.value.aliases = new Set(candidates.value?.aliases ?? [])
}
function selectAllAuths() {
  form.value.authIds = new Set((candidates.value?.auths ?? []).map((a) => a.id))
}

async function submitCreate() {
  if (creatingBusy.value || !form.value.name.trim()) return
  creatingBusy.value = true
  try {
    const out: TokenCreatedOut = await createAccessToken({
      kind: kind.value,
      name: form.value.name.trim(),
      ttlDays: Number(form.value.ttl),
      callbackUrl: form.value.callbackUrl.trim() || null,
      scope: { aliases: [...form.value.aliases], authIds: [...form.value.authIds] },
    })
    secretOut.value = {
      title: `访问令牌已创建 · ${form.value.name.trim()}`,
      subtitle: `${form.value.ttl} 天有效 · 代表你本人执行 · `
        + `${form.value.aliases.size} 个服务别名、${form.value.authIds.size} 个凭证`,
      token: out.token,
      callbackSecret: out.callbackSecret ?? null,
    }
    form.value = { name: '', ttl: '90', callbackUrl: '',
                   aliases: new Set(), authIds: new Set() }
    creating.value = false
    await reload()
  } catch (e) {
    toast.error((e as Error).message || '创建失败')
  } finally {
    creatingBusy.value = false
  }
}

// ── 列表 / 详情 ───────────────────────────────────────────────
async function reload() {
  // admin 变体必传 ownerId(缺省属防呆:不至退化为全平台平铺)
  if (props.variant === 'admin' && props.ownerId == null) return
  loading.value = true
  try {
    const env = await listAccessTokens(kind.value, {
      all: props.variant === 'admin' || undefined,
      owner: props.variant === 'admin' ? props.ownerId : undefined,
      status: props.variant === 'admin' && adminStatus.value !== 'all'
        ? adminStatus.value : undefined,
    })
    items.value = env.items
    quota.value = env.quota
  } catch (e) {
    toast.error((e as Error).message || '令牌列表装载失败')
  } finally {
    loading.value = false
  }
}

function detailOf(t: AccessTokenListItem): AccessTokenDetail | null {
  return details.value.get(t.id) ?? null
}

async function toggleExpand(id: number) {
  expanded.value = expanded.value === id ? null : id
  if (expanded.value === id && !details.value.has(id)) {
    try {
      details.value.set(id, await getAccessToken(id))
    } catch (e) {
      toast.error((e as Error).message || '详情装载失败')
    }
  }
}

async function reloadDetails() {
  details.value = new Map()
  if (expanded.value != null) {
    try {
      details.value.set(expanded.value, await getAccessToken(expanded.value))
    } catch { /* 下次展开重试 */ }
  }
  await reload()
}

// ── 生命周期操作 ──────────────────────────────────────────────
async function renew(t: AccessTokenListItem) {
  busy.value = true
  try {
    await renewAccessToken(t.id, 90)
    toast.success(`已续期 90 天（至 ${dateShort(new Date(Date.now() + 90 * 86400e3).toISOString())}）`)
    await reloadDetails()
  } catch (e) {
    toast.error((e as Error).message || '续期失败')
  } finally {
    busy.value = false
  }
}

async function regenerate(t: AccessTokenListItem) {
  // P2-4:一点旧明文立即作废,正在用它的调用方马上 401 —— 与吊销同级
  // 的破坏性,先确认再动。
  const ok = await confirmAction(
    '旧明文将立即作废，正在使用它的调用方会立刻开始 401，需要换上新令牌。'
    + '令牌 id 与经它注册的任务不变，失效/到期暂停的会自动恢复。',
    `重新生成「${t.name}」？`,
    { type: 'warning', confirmButtonText: '重新生成' })
  if (!ok) return
  busy.value = true
  try {
    const out = await regenerateAccessToken(t.id)
    secretOut.value = {
      title: `访问令牌已重新生成 · ${t.name}`,
      subtitle: '旧明文已立即作废；经它注册的任务不受影响，失效/到期暂停的已自动恢复',
      token: out.token,
      callbackSecret: null,
    }
    await reloadDetails()
  } catch (e) {
    toast.error((e as Error).message || '重新生成失败')
  } finally {
    busy.value = false
  }
}

const secretOut = ref<{
  title: string
  subtitle?: string
  token: string
  callbackSecret: string | null
} | null>(null)

async function rotateSecret(t: AccessTokenListItem) {
  busy.value = true
  try {
    const out = await rotateCallbackSecret(t.id)
    secretOut.value = {
      title: `签名密钥已轮换 · ${t.name}`,
      subtitle: '在途投递行按新密钥签发；请把新密钥交给接收方',
      token: '',
      callbackSecret: out.callbackSecret,
    }
  } catch (e) {
    toast.error((e as Error).message || '轮换失败')
  } finally {
    busy.value = false
  }
}

// ── 后配/修改回调(§8 第四场景:后配回调自动发密钥,一次性展示) ──
const callbackEditing = ref<AccessTokenListItem | null>(null)
const callbackUrl = ref('')
// vue-tsc 3(language-core #6322):静态属性值含 // 破坏 codegen → 常量绑定
const PH_CB_URL = 'https://agent.internal/gimbal/callback'

function askCallback(t: AccessTokenListItem) {
  callbackEditing.value = t
  callbackUrl.value = detailOf(t)?.callbackUrl ?? ''
}

async function doSaveCallback() {
  const t = callbackEditing.value
  if (!t || !callbackUrl.value.trim()) return
  busy.value = true
  try {
    const out = await putTokenCallback(t.id, callbackUrl.value.trim())
    if (out.callbackSecret) {
      secretOut.value = {
        title: `回调已设置 · ${t.name}`,
        subtitle: '签名密钥只展示这一次，请立即交给接收方；丢失可「轮换签名密钥」重新生成',
        token: '',
        callbackSecret: out.callbackSecret,
      }
    } else {
      toast.success('回调地址已更新')
    }
    callbackEditing.value = null
    await reloadDetails()
  } catch (e) {
    toast.error((e as Error).message || '回调保存失败')
  } finally {
    busy.value = false
  }
}

async function doClearCallback() {
  const t = callbackEditing.value
  if (!t) return
  busy.value = true
  try {
    await putTokenCallback(t.id, null)
    toast.success('回调已清除（签名密钥保留，再次设置地址可直接复用）')
    callbackEditing.value = null
    await reloadDetails()
  } catch (e) {
    toast.error((e as Error).message || '回调清除失败')
  } finally {
    busy.value = false
  }
}

// ── 吊销 ──────────────────────────────────────────────────────
const revoking = ref<AccessTokenListItem | null>(null)
const revokePending = ref<{ id: number; name: string; projectId?: number | null }[]>([])

async function askRevoke(t: AccessTokenListItem) {
  revoking.value = t
  revokePending.value = []
  try {
    const d = await getAccessToken(t.id)
    revokePending.value = d.tasks.map((x) => ({ id: x.id, name: x.name, projectId: x.projectId }))
  } catch { /* 预检失败不拦吊销入口 */ }
}

async function doRevoke() {
  if (!revoking.value) return
  busy.value = true
  try {
    await revokeAccessToken(revoking.value.id)
    toast.success('令牌已吊销')
    revoking.value = null
    await reloadDetails()
  } catch (e) {
    toast.error((e as Error).message || '吊销失败')
  } finally {
    busy.value = false
  }
}

function revokeToRegen() {
  const t = revoking.value
  revoking.value = null
  if (t) void regenerate(t)
}

// ── admin 强制失效 ────────────────────────────────────────────
const invalidating = ref<AccessTokenListItem | null>(null)
const invalidateNote = ref('')

function askInvalidate(t: AccessTokenListItem) {
  invalidating.value = t
  invalidateNote.value = ''
}

async function doInvalidate() {
  if (!invalidating.value) return
  busy.value = true
  try {
    await invalidateAccessToken(invalidating.value.id, invalidateNote.value.trim() || undefined)
    toast.success('已强制失效；属主将收到通知（含处置说明）')
    invalidating.value = null
    await reloadDetails()
  } catch (e) {
    toast.error((e as Error).message || '强制失效失败')
  } finally {
    busy.value = false
  }
}

// ── 展示助手 ──────────────────────────────────────────────────
const scopeEditing = ref<AccessTokenListItem | null>(null)
function openScopeEdit(t: AccessTokenListItem) { scopeEditing.value = t }

function statusLabel(t: AccessTokenListItem): { key: string; text: string } {
  if (t.status === 'revoked') return { key: 'revoked', text: '已吊销' }
  if (t.status === 'invalidated') {
    const reasons: Record<string, string> = {
      password: '改密失效', deactivated: '停用失效', admin: '超级管理员强制失效',
    }
    return { key: 'invalidated',
             text: reasons[t.invalidatedReason ?? ''] ?? '已失效' }
  }
  if (t.status === 'expired') return { key: 'expired', text: '已到期' }
  const days = t.expiresAt
    ? Math.ceil((new Date(t.expiresAt).getTime() - Date.now()) / 86400e3) : null
  if (days != null && days <= 7) {
    return { key: 'expired', text: days <= 0 ? '今天到期' : `${days} 天后到期` }
  }
  return { key: 'active', text: '有效' }
}

function hintOf(t: AccessTokenListItem): string {
  if (t.signingKeyUsable === false) return '签名密钥不可用 · 请轮换'
  if (t.status === 'invalidated') {
    return t.invalidationNote
      ? `超级管理员：${t.invalidationNote} · 重新生成后任务自动恢复`
      : '重新生成后任务自动恢复'
  }
  if (t.status === 'expired') return '续期或重新生成后恢复'
  return ''
}
function hintClass(t: AccessTokenListItem): string {
  if (t.signingKeyUsable === false) return 'text-failed'
  return 'text-signal-ink/60'
}

function scopeSummary(t: AccessTokenListItem) {
  if (t.status === 'revoked') return '—'
  return `${t.scopeCounts.aliases} 别名 · ${t.scopeCounts.auths} 凭证`
}
function taskSummary(t: AccessTokenListItem) {
  if (!t.taskCounts.total) return '—'
  return t.taskCounts.unsatisfied
    ? `${t.taskCounts.total}（${t.taskCounts.unsatisfied} 不满足）` : String(t.taskCounts.total)
}
function taskClass(t: AccessTokenListItem) {
  if (t.taskCounts.unsatisfied) return 'text-warning'
  if (t.taskCounts.total) return ''
  return 'text-signal-ink'
}

function missingSummary(missing: { kind: string; name: string; deleted: boolean }[]) {
  const first = missing[0]
  if (!first) return '不满足'
  return `${first.deleted ? '对象已不存在' : '未授权'} · ${first.name}`
}

function callClass(c: { denied: boolean; status?: string }) {
  if (c.denied) return 'st-expired'
  if (c.status === 'failed') return 'st-invalidated'
  return 'st-active'
}
function callText(c: { denied: boolean; reason?: string | null; status?: string }) {
  if (c.denied) return `拒绝 · ${c.reason ?? ''}`
  if (c.status === 'failed') return '失败'
  if (c.status === 'done') return '通过'
  return c.status ?? ''
}

function dateShort(iso: string | null) {
  if (!iso) return '—'
  return iso.slice(0, 10)
}

function relTime(iso: string | null) {
  if (!iso) return '—'
  const ms = Date.now() - new Date(iso).getTime()
  const min = Math.floor(ms / 60e3)
  if (min < 1) return '刚刚'
  if (min < 60) return `${min} 分钟前`
  const h = Math.floor(min / 60)
  if (h < 24) return `${h} 小时前`
  const d = Math.floor(h / 24)
  if (d < 30) return d === 1 ? '昨天' : `${d} 天前`
  return dateShort(iso)
}

onMounted(async () => {
  await reload()
  resolveCheckCallLink()
})
</script>

<style scoped>
.chip-toggle {
  height: 1.625rem;
  padding: 0 0.625rem;
  border-radius: 62.4375rem;
  border: 1px solid var(--color-signal-line, var(--sl-line));
  background: var(--c-surface);
  color: var(--color-signal-ink, var(--sl-ink));
  font-size: 0.75rem;
}
.chip-toggle.is-on {
  border-color: var(--color-signal, var(--sl-accent));
  background: var(--soft-accent-bg);
  color: var(--proof-hover);
}
.chip-pill {
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  background: var(--soft-accent-bg);
  color: var(--proof-hover);
  font-size: 0.6875rem;
}
.status-pill {
  font-size: 0.6875rem;
  font-weight: 600;
  padding: 0.125rem 0.5rem;
  border-radius: 62.4375rem;
  white-space: nowrap;
}
.st-active { background: var(--proof-passed-bg); color: var(--sl-ok); }
.st-expired { background: var(--proof-warning-bg); color: var(--sl-warn); }
.st-invalidated { background: var(--proof-failed-bg); color: var(--proof-failed); }
.st-revoked { background: var(--proof-subtle); color: var(--proof-muted); }
.badge-oos {
  font-size: 0.6875rem;
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  border: 1px dashed var(--sl-warn);
  color: var(--sl-warn);
  white-space: nowrap;
}
.btn-emphasis {
  background: var(--color-signal, var(--sl-accent));
  color: #fff;
  border-color: var(--color-signal, var(--sl-accent));
}
/* 行操作钮(原型 Tokens:1.625rem / 0.25rem 圆角 / 0.75rem;危险红字描边;
   强调态蓝底白字 —— 续期对到期、重新生成对失效) */
.row-btn {
  height: 1.625rem; padding: 0 0.625rem; margin-left: 0.375rem;
  border: 1px solid var(--sl-line); border-radius: 0.25rem;
  background: var(--c-surface); color: var(--sl-ink); font-size: 0.75rem; cursor: pointer;
}
.row-btn:first-child { margin-left: 0; }
.row-btn:hover { background: var(--proof-subtle); }
.row-btn:disabled { opacity: .5; cursor: not-allowed; }
.row-btn-danger { color: var(--sl-bad); }
.row-btn-primary { border-color: var(--sl-accent); background: var(--sl-accent); color: var(--proof-on-primary); }
.row-btn-primary:hover { background: var(--proof-light-primary); }
.mono { font-family: var(--font-mono, monospace); }
</style>
