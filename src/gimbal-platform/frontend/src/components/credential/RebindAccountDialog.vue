<!-- RebindAccountDialog.vue — 凭证行「换成另一个账户」(P02 批量换绑,页面稿
     v0.43 ①定稿;2026-12-26)。交互按定稿:**默认不勾选**;候选条目分三类 ——
     指定用户名·同环境 / 指定用户名·跨环境潜在 / 跟随默认(跟随默认不参与、
     不可勾:不因换账户被改成指定用户名,想换跟随取用请去设默认账户);逐条
     旧值 → 新值 + 可见影响范围 + 不可见引用计数;**二次确认**后提交到事务化
     批量端点(POST /service-aliases/rebind,整批成功或失败 —— 无部分成功);
     漂移 / 口径不符 409 带当前值,提示刷新重取。数据怎么取各池自己定(个人
     / 项目反查端点不同),loadRefs 由宿主给;accounts = 同系统的候选账户。

     逐条预演(评审整改 P2-02,台账 §3.172):换绑只写用户名,取用时按
     「同标签唯一 → 池内同名唯一」解析(identityResolve,镜像后端 _pick_one)。
     池里有跨环境的同名账户时,条目换绑后实际取到的可能不是选中的那一个 ——
     选定目标后逐条预演本池的取用结果,只有真取到所选账户的条目可勾,其余
     不可勾并写明会取到谁 / 歧义。预演只看本池:条目是全局资源,别的池
     (个人 / 其他项目)里的同名账户这里看不到,头部说明兜那一段。

     异步代次(评审整改 P2-07):反查与提交都记打开代次 openSeq —— 关掉
     (或换成别的账户)之前发出去的,回来一律不往现在这一面上写。同一次
     打开里反查还另记一代(refsSeq,第二轮评审 P2-06):A 换绑到 B 的提交
     在途时打开 B,A 成功会再查一次 B —— 只认最后一次,晚到的旧反查不覆盖。
     候选账户读取失败时(宿主给 accountsFailed)按失败说明、不能提交:空

     提交声明目标账户与所属池(第三轮评审 P1-02):逐条预演只是「打开弹窗那一刻的
     池」,提交前池变了预演就不作数 —— 服务端按声明在同一事务里重演逐条
     取用,对不上整批拒绝(409 rebind_target_drift);这一类点「刷新重试」时连
     候选账户一起重取(reloadAccounts 由宿主给)。条数上限 REBIND_MAX_ALIASES
     (第三轮评审 P3-01,与后端同一上限):勾满之后其余不可勾,分批提交。
     清单不是「没有其他账户」,半份清单的预演会把多候选误判成唯一(P2-05)。 -->
<template>
  <Sheet :open="open" @update:open="emit('update:open', $event)">
    <SheetContent
      side="right"
      class="flex w-[30rem] max-w-[92vw] flex-col gap-0 p-0 sm:max-w-[30rem]"
      data-testid="rebind-sheet"
    >
      <SheetHeader class="border-b border-signal-line px-4 py-3">
        <SheetTitle class="text-left">换成另一个账户</SheetTitle>
        <SheetDescription class="text-left">
          {{ source ? `${source.username}(系统 ${source.system})` : '' }} 的指定用户名引用,
          整批改指目标账户 —— 全部成功或全部不动。身份条目是全局资源:换绑后,
          所有项目与个人的执行只要引用这些条目,都会改用目标账户(不只是这个凭证池)。
        </SheetDescription>
      </SheetHeader>

      <div class="flex-1 overflow-y-auto px-4 py-3 text-caption">
        <label class="mb-1 block text-label font-semibold text-signal-ink" for="rebind-target">目标账户(同系统)</label>
        <select
          id="rebind-target" v-model="targetId" class="fld w-full"
          data-testid="rebind-target"
          :disabled="!targets.length"
          @change="onTargetChange"
        >
          <option v-if="!targets.length" :value="null">
            {{ accountsFailed ? '候选账户读取失败 —— 关掉重开一次' : '同系统没有其他账户可选' }}
          </option>
          <option v-for="t in targets" :key="t.id" :value="t.id">
            {{ t.username }}{{ t.isDefault ? '(默认)' : '' }} · 环境#{{ t.envId }}
          </option>
        </select>
        <p v-if="targets.length" class="ref-dim m-0 mt-1">
          同名账户在多个环境各有一个时,条目取哪一个由它自己的环境标签决定 —— 选定后逐条预演。
        </p>

        <h4 class="m-0 mb-1.5 mt-4 text-label font-semibold text-signal-ink">
          候选身份条目({{ usernameRows.length }} 条指定用户名引用)
        </h4>
        <p v-if="loading" class="m-0 py-4 text-center text-muted-foreground">扫描引用中…</p>
        <template v-else>
          <p v-if="!rows.length" class="ref-dim m-0">没有引用此账户的身份条目</p>
          <div v-for="r in rows" :key="r.aliasName" class="ref-row" :data-testid="`rebind-row-${r.aliasName}`">
            <label class="flex items-start gap-2">
              <input
                type="checkbox"
                :checked="checked.has(r.aliasName)"
                :disabled="r.cls === 'default' || r.outcome !== 'ok' || atCap(r.aliasName)"
                :data-testid="`rebind-check-${r.aliasName}`"
                @change="toggle(r.aliasName)"
              >
              <span>
                <span class="mono">{{ r.aliasName }}</span>
                <span class="ref-dim">({{ r.baseService }} · 环境#{{ r.envId }})</span><br>
                <span v-if="r.cls === 'default'" class="ref-dim" data-testid="rebind-default-hint">
                  跟随默认引用 —— 不参与换绑;想换跟随取用请把目标账户设为默认
                </span>
                <span v-else-if="r.cls === 'cross'" class="ref-dim">
                  跨环境潜在引用(条目环境 ≠ 账户环境,取用按同标签优先回退)
                </span>
                <span v-else class="ref-dim">指定用户名引用</span>
                <template v-if="r.cls !== 'default'">
                  <br><span :data-testid="`rebind-diff-${r.aliasName}`">
                    旧 {{ r.refUsername }} → 新 {{ target?.username ?? '…' }}
                  </span>
                  <span v-if="r.visibleNames.length" class="ref-dim">
                    · 影响 {{ r.visibleNames.join('、') }}
                  </span>
                  <span v-if="r.hiddenCount" class="ref-dim">· 另有 {{ r.hiddenCount }} 个不可见引用</span>
                  <br><span
                    class="ref-dim" :class="{ 'ref-block': !!target && r.outcome !== 'ok' }"
                    :data-testid="`rebind-outcome-${r.aliasName}`"
                  >{{ outcomeText(r) }}</span>
                </template>
              </span>
            </label>
          </div>
        </template>
        <p
          v-if="capReached" class="ref-dim m-0 mt-2" data-testid="rebind-cap-hint"
        >一次最多换绑 {{ REBIND_MAX_ALIASES }} 条(已勾 {{ checked.size }} / {{ REBIND_MAX_ALIASES }}),其余的分批提交。</p>

        <p
          v-if="error" class="rd-precheck-line is-warn" data-testid="rebind-error"
        >{{ error }}
          <button v-if="drifted" type="button" class="svc-link" data-testid="rebind-refresh" @click="refresh">刷新重试</button>
        </p>
      </div>

      <div class="border-t border-signal-line px-4 py-3">
        <Button
          variant="default" size="sm" class="w-full"
          :disabled="!targetId || !checked.size || submitting"
          :data-testid="armed ? 'rebind-confirm-armed' : 'rebind-confirm'"
          @click="armed ? submit() : arm()"
        >{{ confirmLabel }}</Button>
      </div>
    </SheetContent>
  </Sheet>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from '@/components/ui/sheet'
import { Button } from '@/components/ui/button'
import { rebindAliases, REBIND_MAX_ALIASES } from '@/api/service-aliases'
import type { AuthReferences } from '@/api/auth_sessions'
import { ApiError } from '@/api/http'
import { toast } from '@/utils/toast'
import { pickAccountLikeBackend } from '@/utils/identityResolve'

/** 发起账户(凭证行):system 用于提交口径与宿主筛候选,envId 区分直接/跨环境。 */
export interface RebindSource {
  id: number
  system: string
  envId: number
  username: string
  isDefault: boolean
}

/** 同系统的候选账户(宿主按池筛好后传入;含发起账户也无妨,这里会排除)。 */
export interface RebindTarget {
  id: number
  envId: number
  username: string
  isDefault: boolean
}

/** 所选账户所在的池(宿主给):个人凭证页 = 发起人自己的个人池;项目凭证
 *  面板 = 本项目的凭证池。提交时一并声明(第三轮评审 P1-02)。 */
export type RebindPool = { source: 'personal' } | { source: 'project'; projectId: number }

const props = defineProps<{
  open: boolean
  source: RebindSource | null
  accounts: RebindTarget[]
  /** 候选账户读取失败(宿主给):说明按失败说,不提交。 */
  accountsFailed?: boolean
  /** 打开时取反查(个人池 / 项目池端点不同,宿主各给各的)。 */
  loadRefs: (() => Promise<AuthReferences>) | null
  /** 所选账户所在的池:提交时一并声明,服务端按它重演逐条取用(第三轮评审 P1-02)。 */
  pool: RebindPool
  /** 候选账户重取(宿主给):服务端报「账户池变了」时连同反查一起刷新。 */
  reloadAccounts?: (() => Promise<unknown>) | null
}>()

const emit = defineEmits<{ 'update:open': [boolean]; rebound: [number] }>()

const refs = ref<AuthReferences | null>(null)
const loading = ref(false)
const targetId = ref<number | null>(null)
const checked = ref(new Set<string>())
const armed = ref(false)
const error = ref<string | null>(null)
const drifted = ref(false)
const submitting = ref(false)
/** 打开代次:每次打开 / 换账户 / 关闭都进一代;在途的反查与提交按它认归属 */
let openSeq = 0
/** 反查代次:同一次打开里也可能发多次反查(A 换绑到 B 的提交在途时打开 B,
 *  A 成功会再查一次 B)—— 只认最后一次,晚到的旧反查不覆盖
 *  (2026-12-26 第二轮评审 P2-06) */
let refsSeq = 0

const targets = computed(() =>
  props.source ? props.accounts.filter(a => a.username !== props.source!.username) : [])

const target = computed(() => targets.value.find(t => t.id === targetId.value) ?? null)

/** 换绑后在所选目标账户上的取用结果 */
type Outcome = 'ok' | 'other' | 'ambiguous' | 'unknown'

interface Row {
  aliasName: string
  baseService: string
  envId: number
  refUsername: string | null
  cls: 'direct' | 'cross' | 'default'
  visibleNames: string[]
  hiddenCount: number
  outcome?: Outcome
  /** 预演取到的那个账户(ok = 所选账户本身;other = 同名的另一个) */
  predicted?: { id: number; envId: number; username: string }
}

/** 预演池 = 宿主给的候选账户(同一系统;system 用发起账户的补齐) */
const pool = computed(() => props.source
  ? props.accounts.map((a) => ({ ...a, system: props.source!.system }))
  : [])

/** 与后端 _pick_one 同一套判定:条目换成目标账户的用户名后,在本池里取到谁 */
function predict(envId: number): Pick<Row, 'outcome' | 'predicted'> {
  const t = target.value
  if (!t || !props.source) return {}
  const hit = pickAccountLikeBackend(pool.value, props.source.system, {
    envId, refMode: 'username', refUsername: t.username,
  })
  if (hit?.id === t.id) return { outcome: 'ok', predicted: hit }
  if (hit) return { outcome: 'other', predicted: hit }
  // 没取到 = 同名的有多个、且没有同标签的(所选账户自己就在池里,不会是零个)
  const sameName = pool.value.filter((a) => a.username === t.username)
  return sameName.length >= 2 ? { outcome: 'ambiguous' } : { outcome: 'unknown' }
}

/** 三类区分(v0.43 ①):指定用户名·同环境 / 跨环境潜在 / 跟随默认。 */
const rows = computed<Row[]>(() => {
  if (!refs.value || !props.source) return []
  return refs.value.identityRefs.map((i) => {
    const cls = i.refMode !== 'username' ? 'default'
      : i.envId === props.source!.envId ? 'direct' : 'cross'
    return {
      aliasName: i.aliasName, baseService: i.baseService, envId: i.envId,
      refUsername: i.refUsername, cls,
      visibleNames: i.scenarioRefs?.visible.map(v => v.name) ?? [],
      hiddenCount: i.scenarioRefs?.hidden_count ?? 0,
      ...(cls === 'default' ? {} : predict(i.envId)),
    }
  })
})
const usernameRows = computed(() => rows.value.filter(r => r.cls !== 'default'))
/** 候选条目超过了单次上限:提前说一声(勾满之后其余的禁用) */
const capReached = computed(() => usernameRows.value.length > REBIND_MAX_ALIASES)

function outcomeText(r: Row): string {
  const t = target.value
  const hit = r.predicted
  if (!t) return '先选目标账户,这里逐条预演换绑后在本池取到谁'
  if (r.outcome === 'ok') {
    return hit && hit.envId !== r.envId
      ? `条目在环境#${r.envId}、账户在环境#${hit.envId}:本池里这个用户名只有它,跨标签也取得到`
      : `换绑后在本池取到: ${t.username}(环境#${t.envId})`
  }
  if (r.outcome === 'other' && hit) {
    return `换绑后在本池取到的是 ${hit.username}(环境#${hit.envId})`
      + ` —— 取到的是环境#${hit.envId} 的同名账户,不是你选的这个;这条不能换绑到所选账户`
  }
  if (r.outcome === 'ambiguous') {
    return `环境#${r.envId} 上有歧义:本池里有多个叫 ${t.username} 的账户、没有同标签的`
      + ' —— 换绑后取用会报歧义;这条不能换绑到所选账户'
  }
  return '所选账户不在候选池里,预演不了取用结果;这条不能换绑'
}

const confirmLabel = computed(() => {
  if (submitting.value) return '提交中…'
  if (!usernameRows.value.length) return '没有可换绑的条目'
  if (!target.value) return '先选目标账户,再勾选条目'
  if (!usernameRows.value.some(r => r.outcome === 'ok')) return '所选账户在这些条目上都取不到'
  if (!checked.value.size) return '先勾选要换绑的条目'
  return armed.value
    ? `再点一次,确认换绑 ${checked.value.size} 条`
    : `换绑 ${checked.value.size} 条`
})

/** 条数上限(与后端同一常量):勾满之后其余的不可勾 */
function atCap(aliasName: string): boolean {
  return checked.value.size >= REBIND_MAX_ALIASES && !checked.value.has(aliasName)
}

function toggle(aliasName: string) {
  const next = new Set(checked.value)
  if (next.has(aliasName)) next.delete(aliasName)
  else {
    // 到上限不再加(复选框此时是禁用的;键盘 / 程序化触发也拦住)
    if (next.size >= REBIND_MAX_ALIASES) return
    next.add(aliasName)
  }
  checked.value = next
  armed.value = false
  error.value = null
}

/** 换了目标账户:每条的取用结果都变了,已勾选的作废 */
function onTargetChange() {
  checked.value = new Set()
  armed.value = false
  error.value = null
}

function arm() {
  armed.value = true
}

async function reload() {
  const my = openSeq
  const rq = ++refsSeq
  const stale = (): boolean => my !== openSeq || rq !== refsSeq
  error.value = null
  drifted.value = false
  armed.value = false
  checked.value = new Set()
  loading.value = true
  try {
    const got = props.loadRefs ? await props.loadRefs() : null
    if (stale()) return   // 关了 / 换了账户 / 又发了新的一次:晚到的不覆盖
    refs.value = got
  } catch {
    if (stale()) return
    refs.value = null
    error.value = '引用反查失败,稍后重试'
  } finally {
    if (!stale()) loading.value = false
  }
}

/** 「刷新重试」:重取反查、清空勾选;服务端说账户池变了的(rebind_target_drift)
 *  连候选账户一起重取 —— 预演用的是打开弹窗那一刻的池,不重取等于拿旧池再判 */
async function refresh(): Promise<void> {
  await Promise.all([reload(), props.reloadAccounts?.() ?? Promise.resolve()])
}

async function submit() {
  const src = props.source
  const t = target.value
  // 候选清单没读全 / 读失败:预演不可信,不提交(正常也选不出目标,这里明说)
  if (!src || !t || props.accountsFailed) return
  // 只提交预演取得到所选账户的条目(勾选面本来也只放行这些)
  const aliases = usernameRows.value
    .filter(r => r.outcome === 'ok' && checked.value.has(r.aliasName))
    .map(r => r.aliasName)
  if (!aliases.length) return
  const my = openSeq
  submitting.value = true
  error.value = null
  try {
    // 「原绑定未变」的旧值只有一个 = 发起账户的用户名(fromUsername);
    // 服务端逐条校验当前仍引用它,并持有行锁到提交 —— 这里只报条目名
    const rebound = await rebindAliases({
      system: src.system,
      fromUsername: src.username,
      toUsername: t.username,
      aliases,
      // 目标账户与所属池一并声明:逐条预演用的是打开弹窗那一刻的池,服务端按
      // 这份声明在同一事务里重演逐条取用,对不上整批拒绝(第三轮评审 P1-02)
      toAccountId: t.id,
      toSource: props.pool.source,
      toProjectId: props.pool.source === 'project' ? props.pool.projectId : null,
    })
    toast.success(`已换绑 ${rebound.length} 条身份条目到 ${t.username}`)
    emit('rebound', rebound.length)
    if (my !== openSeq) {
      // 关掉(或换了账户)之后才成功:不关现在的弹窗;只有这次换绑的目标正是
      // 现在打开的账户(条目改指到它名下了),才重取它的反查
      if (t.id === props.source?.id) void reload()
      return
    }
    emit('update:open', false)
  } catch (e) {
    if (my !== openSeq) {
      // 错误不写到别人身上,但发起人得知道这一批没成
      toast.error(`「${src.username}」的换绑没有提交成功,重新打开再试`)
      return
    }
    if (e instanceof ApiError && e.status === 409) {
      // 整批拒绝:点名漂移条目与当前值,引导刷新重取(带当前值重新勾选)
      drifted.value = true
      const d = e.detail ?? {}
      // rebind_target_drift(打开弹窗之后账户池变了)的 current.refUsername 是
      // 事务内已回滚的值、与目标账户同名 —— 写「现为」反而误导,只给服务端原话
      if (d.code === 'rebind_target_drift') {
        error.value = `${d.message ?? e.message}`
      } else {
        const cur = d.refUsername == null ? '跟随默认' : String(d.refUsername)
        error.value = `${d.message ?? e.message}(该条目现为:${cur})`
      }
    } else {
      error.value = e instanceof ApiError ? e.message : '提交失败,稍后重试'
    }
    armed.value = false
  } finally {
    // 同一时刻只会有一笔提交在途(提交中按钮禁用),过代的那笔回来照常解锁
    submitting.value = false
  }
}

// 多源写法:逐个比较,同一个账户被重新赋值(对象换了、id 没换)不触发重载、
// 不清已勾选项(单 getter 返回新数组会每次都判为变化)
watch([() => props.open, () => props.source?.id], ([open]) => {
  openSeq += 1   // 关了 / 换账户:此前发出去的反查与提交都算过代
  if (open) {
    targetId.value = null
    armed.value = false
    error.value = null
    drifted.value = false
    void reload()
  }
}, { immediate: true })
</script>

<style scoped>
/* 条目行的说明压暗;取不到所选账户的结果用警示色(与反查抽屉 ref-dim 同色阶) */
.ref-dim { font-size: 0.6875rem; color: var(--sl-ink-3); }
.ref-block { color: var(--sl-warn); }
</style>
