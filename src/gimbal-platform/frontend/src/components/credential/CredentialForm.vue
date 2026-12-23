<!-- CredentialForm.vue — 凭证(账户)表单,个人池与项目池共用(多用户执行改造
     第一批,台账 §3.99;页面稿 P02)。此前个人凭证页(Auths.vue:vee-validate +
     zod,六个字段 + 账号字段)与项目凭证面板(ProjectCredentialsPanel:手写四
     字段)各写一份;抽出后两处同一张表单 —— 项目凭证因此多出 账号字段 /
     token 类型 / 有效期 三项(后端 /projects/{id}/credentials 与个人池同一对
     入参模型,一直收这三个字段,只是表单没给)。
     账户实体键 = (系统, 环境, 账号):编辑态锁定;能改的只有 password /
     token_type / expires_in / 账号字段(password 留空 = 不改)。
     只管表单与校验,不碰接口:校验通过 emit('submit', values),落库与错误
     提示由父级做。口令最小长度由父级按各自池的口径传入(minPassword)。
     初值走 props:父级每次打开弹窗换 :key 并给 initialValues,本组件在
     useForm 建立时取它 —— 弹窗关着时本组件不在树上,不依赖「先 reset 再
     打开」。f-* 测试锚沿用原个人页的。 -->
<template>
  <form class="flex flex-col gap-3" data-testid="credential-form" @submit="onSubmit">
    <div class="grid grid-cols-2 gap-3">
      <FormField v-slot="{ field }" name="system">
        <FormItem>
          <FormLabel>系统<span class="required-dot">*</span></FormLabel>
          <FormControl>
            <!-- 主档选择(C1 收口):系统来自服务主档,不再自由文本;
                 未注册系统的存量行/深链预填值并入选项(标「未注册」)。
                 原生 select 绑 `field`(带 value):`componentField` 给的是
                 modelValue(给组件用),原生 select 不认 —— 初值落不到选项
                 上,回显成第一项(编辑态锁定的系统、深链 / 登记预填的系统
                 都显示错;2026-12-23 维护动线收尾片修) -->
            <select v-bind="field" :disabled="editing"
              class="native-select" data-testid="f-system">
              <option value="" disabled>选择系统(主档)</option>
              <option v-for="o in systemChoices" :key="o.value" :value="o.value">
                {{ o.value }}{{ o.registered ? '' : '(未注册)' }}
              </option>
            </select>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>
      <FormField v-slot="{ field }" name="envId">
        <FormItem>
          <FormLabel>环境<span class="required-dot">*</span></FormLabel>
          <FormControl>
            <!-- 原生 select:jsdom 可测 + 键盘可达。编辑态锁定(envId 是实体键
                 第四位;patch 载荷本就不发 envId,不锁会被「已保存」静默丢弃)。
                 同上绑 `field`(带 value),初值才落得到选项上 -->
            <select v-bind="field" class="native-select"
              :disabled="editing" data-testid="f-env">
              <option value="" disabled>选择环境</option>
              <option v-for="e in envs" :key="e.id" :value="String(e.id)">
                {{ e.name }}
              </option>
            </select>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>
    </div>

    <FormField v-slot="{ componentField }" name="username">
      <FormItem>
        <FormLabel>username<span class="required-dot">*</span></FormLabel>
        <FormControl>
          <Input v-bind="componentField" :disabled="editing"
            placeholder="登录用户名(同系统内唯一,创建后不可改)" data-testid="f-username" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>

    <FormField v-slot="{ componentField }" name="password">
      <FormItem>
        <FormLabel>password<span v-if="!editing" class="required-dot">*</span></FormLabel>
        <FormControl>
          <Input v-bind="componentField" type="password"
            :placeholder="editing
              ? '留空表示不修改(改密一处,所有装载它的条目/场景同时生效)'
              : passwordPlaceholder" data-testid="f-password" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>

    <!-- 渐进披露:90% 场景是 system+env+账号密码;账号字段/token 类型/有效期
         收进「高级」折叠区(默认收起;初值有非缺省值时自动展开;v-show 保持
         字段常驻,vee-validate 不感知)。system/env/username 是实体键,编辑态锁定 -->
    <button
      type="button" class="adv-toggle" data-testid="f-advanced-toggle"
      @click="advancedOpen = !advancedOpen"
    >{{ advancedOpen ? '▾' : '▸' }} 高级(账号字段 / token 类型 / 有效期)</button>

    <div v-show="advancedOpen" class="flex flex-col gap-3" data-testid="f-advanced-body">
      <!-- FormField 外置 KV 行(vee-validate 不管控,提交时聚合) -->
      <div class="flex flex-col gap-1.5">
        <label class="text-label font-medium text-signal-ink">账号字段(供 ${slot.X.field} 注入,如 orgNo)</label>
        <div class="flex flex-col gap-2">
          <div v-for="(af, i) in accountFields" :key="i" class="flex items-center gap-2">
            <Input v-model="af.key" placeholder="字段名,例 orgNo" class="flex-1"
              :data-testid="`f-af-key-${i}`" />
            <Input v-model="af.value" placeholder="值" class="flex-1"
              :data-testid="`f-af-value-${i}`" />
            <Button type="button" variant="ghost" size="sm" :data-testid="`f-af-del-${i}`"
              @click="accountFields.splice(i, 1)">✕</Button>
          </div>
          <Button type="button" variant="outline" size="sm" data-testid="f-af-add"
            @click="accountFields.push({ key: '', value: '' })">+ 加字段</Button>
        </div>
        <p v-if="afError" class="text-signal-failed" data-testid="f-account-fields-error">{{ afError }}</p>
      </div>

      <div class="grid grid-cols-2 gap-3">
        <FormField v-slot="{ componentField }" name="token_type">
          <FormItem>
            <FormLabel>token_type</FormLabel>
            <FormControl>
              <Select v-bind="componentField">
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="Bearer">Bearer</SelectItem>
                  <SelectItem value="Basic">Basic</SelectItem>
                  <SelectItem value="Cookie">Cookie</SelectItem>
                  <SelectItem value="Authorization">Authorization（整段头）</SelectItem>
                </SelectContent>
              </Select>
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>
        <FormField v-slot="{ componentField }" name="expires_in">
          <FormItem>
            <FormLabel>expires_in（秒）</FormLabel>
            <FormControl>
              <div class="relative w-[8.75rem]">
                <Input v-bind="componentField" type="number" :min="0" :max="86400"
                  class="pr-12" data-testid="f-expires" />
                <span
                  v-if="expiresHintText" class="expires-hint"
                  data-testid="f-expires-hint"
                >{{ expiresHintText }}</span>
              </div>
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>
      </div>
    </div>

    <!-- 页脚归父级(取消 / 提交 / 各池自己的动作):插槽内容渲染在本 <form> 内,
         type="submit" 的按钮触发本表单的提交与校验 -->
    <slot name="footer" />
  </form>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { toTypedSchema } from '@/utils/zod-typed-schema'
import { z } from 'zod'
import { useForm } from 'vee-validate'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { FormField, FormItem, FormLabel, FormControl, FormMessage } from '@/components/ui/form'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { CredentialFormValues } from './credentialForm'

const props = withDefaults(defineProps<{
  /** 本次打开的初值(父级每次打开弹窗换 :key) */
  initialValues: CredentialFormValues
  /** 编辑态:实体键(系统 / 环境 / 账号)锁定,password 可留空(= 不改) */
  editing: boolean
  /** 环境选项 */
  envs: Array<{ id: number; name: string }>
  /** 主档里的系统(系统来自服务主档选择,不再自由文本) */
  registeredSystems: string[]
  /** 列表行里出现过的系统:主档外的存量行并入选项(标「未注册」) */
  knownSystems: string[]
  /** 主档是否已读到:未读到不标「未注册」,避免全员误报 */
  catalogLoaded: boolean
  /** 口令最小长度(0 = 只要求非空);两池各自的后端口径 */
  minPassword?: number
  /** 不达最小长度时的提示;不传用通用文案 */
  minPasswordMessage?: string
  /** 新建态 password 的占位提示 */
  passwordPlaceholder?: string
}>(), {
  minPassword: 0,
  minPasswordMessage: '',
  passwordPlaceholder: '登录密码',
})

const emit = defineEmits<{
  /** 校验通过;落库由父级做 */
  submit: [values: CredentialFormValues]
}>()

// 账号字段不走 vee-validate(外置 KV 行,提交时聚合)
const { accountFields: initialFields, ...initialForm } = props.initialValues
/** 一行账号字段:value 是输入框里的文本;raw 是初值里的原值 —— 存量可能是
 *  数字 / 布尔 / 嵌套 / null(后端收任意 JSON 字典,执行期按 str() 注入,
 *  文本是它的显示形态)。键与显示值都没动的行提交原值:此前编辑任何一项
 *  都会把整个集合按文本写回(2026-12-15 评审 P2-01)。preset 区分「初值
 *  带来的行」与「用户新增的行」—— 此前拿 raw != null 兼判,原值为 null
 *  的预置行被当成新增行,没动过也提交成空串(第二轮评审 P2-02)。 */
interface AccountFieldRow { key: string; value: string; raw?: unknown; preset?: boolean }
/** 原值的显示形态(null / undefined 显示为空)—— 回填与「没动过」判定
 *  共用这一个函数,两处口径不可能再分叉 */
function displayOf(value: unknown): string {
  return value == null ? '' : String(value)
}
function afRow(key: string, value: unknown): AccountFieldRow {
  return { key, value: displayOf(value), raw: value, preset: true }
}
const accountFields = ref<AccountFieldRow[]>(
  Object.entries(initialFields).map(([key, value]) => afRow(key, value)))
/** 行内错误(提交时判):重名字段 */
const afError = ref('')

const schema = toTypedSchema(z.object({
  // 实体键三件套(编辑态锁定;系统来自主档选择)
  system: z.string().min(1, '请选择系统'),
  // 环境选值是字符串 id(必选,无「不限」)
  envId: z.string().min(1, '请选择环境').refine((v) => v !== '', '请选择环境'),
  username: z.string().min(1, '请输入 username'),
  // 编辑态可留空(= 不修改) — 创建态必填与最小长度由 onSubmit 补判
  password: z.string(),
  token_type: z.enum(['Bearer', 'Basic', 'Cookie', 'Authorization']),
  expires_in: z.coerce.number().int('整数秒').min(0).max(86400, '最大 86400'),
}))

const { handleSubmit, setFieldError, values: formValues } = useForm({
  validationSchema: schema,
  initialValues: initialForm,
})

/** 渐进披露:高级区(账号字段 / token / 有效期)默认收起;初值有非缺省值时
 *  自动展开,一眼看到全部存量 */
const advancedOpen = ref(Boolean(
  accountFields.value.length
  || initialForm.token_type !== 'Bearer' || initialForm.expires_in !== 7200))

interface SystemChoice {
  value: string
  /** 主档里登记了的系统;false = 未注册(主档不可达时恒 true,避免误报) */
  registered: boolean
}

/** 系统选项 = 主档 ∪ 列表行出现过的系统;主档不可达时不标「未注册」。
 *  不写 `computed<SystemChoice[]>(() => …)`:类型实参里带对象字面量类型、实参
 *  又是箭头函数时 TS 解析有歧义 —— esbuild 在本文件里把它拆成了比较运算,
 *  不报错,运行时得到 false(2026-12-15 实测;逐字相同的一行在 Auths.vue 里
 *  正常,触发条件未定位)。给箭头函数标返回类型没有这个歧义。 */
const systemChoices = computed((): SystemChoice[] => {
  const reg = new Set(props.registeredSystems)
  return [...new Set([...props.registeredSystems, ...props.knownSystems])]
    .filter(Boolean)
    .sort()
    .map((value) => ({ value, registered: !props.catalogLoaded || reg.has(value) }))
})

/** KV 行 → 账号字段:键去首尾空白,空键的行不计;重名报错(此前后一行
 *  静默覆盖前一行);没动过的行提交原值 */
function accountFieldsToObject(): { fields: Record<string, unknown>; dupKeys: string[] } {
  const fields: Record<string, unknown> = {}
  const dupKeys: string[] = []
  const seen = new Set<string>()
  for (const af of accountFields.value) {
    const k = af.key.trim()
    if (!k) continue
    if (seen.has(k)) {
      if (!dupKeys.includes(k)) dupKeys.push(k)
      continue
    }
    seen.add(k)
    const untouched = af.preset === true && displayOf(af.raw) === af.value
    fields[k] = untouched ? af.raw : af.value
  }
  return { fields, dupKeys }
}

/** 弹窗内 expires_in 人类可读提示("2 小时")。 */
const expiresHintText = computed(() => {
  const n = Number((formValues as Record<string, unknown>).expires_in)
  if (!Number.isFinite(n) || n <= 0) return ''
  if (n % 86400 === 0) return `${n / 86400} 天`
  if (n % 3600 === 0) return `${n / 3600} 小时`
  if (n % 60 === 0) return `${n / 60} 分钟`
  return `${n} 秒`
})

const onSubmit = handleSubmit((values) => {
  // 创建态 password 必填(schema 静态化,条件规则在此单点补判)
  if (!props.editing && !values.password) {
    setFieldError('password', '请输入 password')
    return
  }
  if (!values.envId) {
    setFieldError('envId', '请选择环境')
    return
  }
  if (values.password && values.password.length < props.minPassword) {
    setFieldError('password', props.minPasswordMessage
      || `密码至少 ${props.minPassword} 位`)
    return
  }
  const { fields, dupKeys } = accountFieldsToObject()
  if (dupKeys.length) {
    afError.value = `字段名重复:${dupKeys.join('、')} —— 同名字段只有一行能生效,请改名或删掉多余的一行`
    advancedOpen.value = true
    return
  }
  afError.value = ''
  emit('submit', { ...values, accountFields: fields })
})
</script>

<style scoped>
/* 高级区折叠开关(渐进披露):贴表单节奏的弱化文字钮 */
.adv-toggle {
  align-self: flex-start;
  padding: 0;
  border: 0;
  background: none;
  font-size: 0.71875rem;
  color: var(--sl-ink-3, var(--proof-muted));
  cursor: pointer;
}
.adv-toggle:hover { color: var(--sl-ink, var(--sl-ink)); }

/* 原生 select(系统 / 环境字段):观感对齐 ui/Input */
.native-select {
  height: 2.25rem;
  width: 100%;
  padding: 0 0.625rem;
  font-size: 0.875rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  outline: none;
}
.native-select:focus { border-color: var(--sl-accent); }

/* 弹窗:expires 人类可读提示 */
.expires-hint {
  position: absolute;
  right: 0.5rem;
  top: 50%;
  transform: translateY(-50%);
  font-size: 0.65625rem;
  color: var(--sl-ink-3);
  white-space: nowrap;
  pointer-events: none;
}

.required-dot {
  @apply ml-1 font-bold text-signal-failed;
}
</style>
