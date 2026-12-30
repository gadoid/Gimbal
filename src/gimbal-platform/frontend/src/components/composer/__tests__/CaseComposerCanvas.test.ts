/**
 * CaseComposerCanvas.vue — 变量工作台迁移(#1/#2/#5/#6/#8)挂载级测试。
 *
 * 覆盖:VariableRegistryPanel 紧凑形态迁入右栏、FieldForm 菜单接线
 * (varChoices/injectChoices 分流 + 时序门控)、快捷策略骨架
 * (extract/assign/assertion)、降级 UI 的 addExtract scope='scenario'。
 *
 * plate 代理 API(listStrategyKinds/getStrategyKindFull/getFullEndpoint/
 * listAuths)全部 mock — 挂载级测试不碰网络。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { provide, defineComponent, h, reactive, ref } from 'vue'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CaseComposerCanvas from '@/components/composer/CaseComposerCanvas.vue'
import FieldForm from '@/components/composer/FieldForm.vue'
import ValueSourcePicker from '@/components/composer/ValueSourcePicker.vue'
import draggable from 'vuedraggable'
import {
  getFullEndpoint, resolveResponsePaths, validateEndpointFieldStates,
} from '@/api/scenario-composer'
import type { FieldState, StepView, ServiceScopeRef, ScenarioParticipant } from '@/types/plate'
import type { Orchestration, StepOrchestration } from '@/types/scenario-composer'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { useScenarioComposerStore } from '@/stores/scenario-composer'
import type * as aliasesApi from '@/api/service-aliases'
import { _resetEndpointFullCacheForTest, FULL_TTL_MS } from '@/composables/useEndpointFull'
import { useInsertTarget, INSERT_TARGET_KEY } from '@/composables/useInsertTarget'
import { useConstantsStore } from '@/stores/constants'
import type { ConstantEntry } from '@/types/constants'
import { fetchQueryViewIndex, fetchQueryViewRows } from '@/api/query-views'
import type { ComposerDebug } from '@/composables/useComposerDebug'
import type { EffectiveConfigPreview, ParticipantOverride, PreviewParticipant } from '@/api/runs'
import { queryHintOf, stepDebugStatus } from '@/utils/composerDebug'
import type { StepDebugStatus } from '@/utils/composerDebug'
import { configCandidates, mappingFor } from '@/utils/config-candidates'
import type { ExecConfigRow } from '@/api/execConfigs'
import type { ParticipantComboRow } from '@/api/accountCombos'

// ── plate 代理 API mock(挂载即触发的:listStrategyKinds/listAuths) ──
vi.mock('@/api/scenario-composer', () => ({
  listStrategyKinds: vi.fn().mockResolvedValue([]),
  // extract 的 expression 带 B1 候选下拉用输入控件(fields 描述符);
  // 其余 kind 保持无字段(既有用例不依赖其 DOM)
  getStrategyKindFull: vi.fn().mockImplementation((kind: string) => Promise.resolve({
    extract: { kind: 'extract', label: '从响应提取变量', phase: 'after_request', fields: [
      { name: 'target', path: 'target', ui_kind: 'text', source_kind: 'independent', required: true, description: null, example: null, default: null, enum: null },
      { name: 'expression', path: 'expression', ui_kind: 'text', source_kind: 'independent', required: true, description: null, example: null, default: null, enum: null },
    ], base_fields: [] },
    assertion: { kind: 'assertion', label: '断言', phase: 'verifying', fields: [
      { name: 'target', path: 'target', ui_kind: 'text', source_kind: 'independent', required: true, description: null, example: null, default: null, enum: null },
      { name: 'expected', path: 'expected', ui_kind: 'text', source_kind: 'independent', required: false, description: null, example: null, default: null, enum: null },
    ], base_fields: [] },
    assign: { kind: 'assign', label: '注入响应变量', phase: 'before_request', fields: [], base_fields: [] },
  }[kind] ?? { kind, label: kind, phase: 'after_request', fields: [], base_fields: [] })),
  resolveResponsePaths: vi.fn().mockResolvedValue([]),
  // §3.5 前端门禁校验:默认放行(errors/warnings 空)—— G 组用例按需
  // mockResolvedValueOnce 覆写拒绝/软警告分支
  validateEndpointFieldStates: vi.fn().mockResolvedValue({ errors: [], warnings: [] }),
  getFullEndpoint: vi.fn().mockImplementation((endpointId: string) => Promise.resolve({
    // /full 顶层 description(接口编辑页只读展示的事实源)
    description: 'ep-1 plate 契约描述',
    request: {
      // declarations = 字段状态目录(children 树 + state 共识默认;
      // 旧 channel/fields 键已退役)。ep-1: orderId 平铺叶;
      // ep-2(T6 嵌套注入用): 深叶 $.nested.oid(目录可直声明深叶);
      // ep-carry(carry 零感知不变式用例): $.remark 共识 carry
      // 且 schema properties 另含 remark + hidden_req → 差集须滤 carry 键;
      // ep-deep(R1 数组行注入用): $.supplier 数组容器 + 行模板叶
      // $.supplier.order_supplier_id,body 2 行 → 行数跟 body;
      // ep-list(修轮 R1 根 list 用): 根数组 $(type array, children $.sku)—
      // 请求体直接是 JSON 数组的端点,assign target 须落 $.call.request.body[0].sku
      declarations: [
        ...(endpointId === 'ep-2'
          ? [{
              name: 'oid', path: '$.nested.oid',
              ui_kind: 'text', source_kind: 'independent',
              required: true, description: '', assertable: false,
            } as any]
          : endpointId === 'ep-list'
          ? [{
              name: 'root', path: '$', type: 'array',
              ui_kind: 'json', source_kind: 'independent',
              required: false, description: '', assertable: false,
              children: [{
                name: 'sku', path: '$.sku',
                ui_kind: 'text', source_kind: 'independent',
                required: false, description: '', assertable: false,
              }],
            } as any]
          : endpointId === 'ep-deep'
          ? [{
              name: 'supplier', path: '$.supplier', type: 'array',
              ui_kind: 'json', source_kind: 'independent',
              required: false, description: '', assertable: false,
              children: [{
                name: 'order_supplier_id', path: '$.supplier.order_supplier_id',
                ui_kind: 'text', source_kind: 'independent',
                required: false, description: '', assertable: false,
              }],
            } as any]
          : endpointId === 'ep-carry-tree'
          ? [{
              // 2026-09-07 §2 找回用例:carry 容器(真目录不变式 —
              // carry 容器子叶同 carry,buildNode 整树剪除)
              name: 'supplier', path: '$.supplier', type: 'object', state: 'carry',
              ui_kind: 'json', source_kind: 'independent',
              required: false, description: '', assertable: false,
              children: [{
                name: 'order_supplier_id', path: '$.supplier.order_supplier_id',
                state: 'carry',
                ui_kind: 'text', source_kind: 'independent',
                required: false, description: '', assertable: false,
              }],
            } as any]
          : endpointId === 'ep-vs'
          ? [{
              // 2026-09-07 §7 一查多填用例:$.a/$.b 同组 'g' 显式绑定
              // (列 x/y),$.c 无绑定(恒不被扇出覆写)
              name: 'a', path: '$.a',
              ui_kind: 'text', source_kind: 'independent',
              required: false, description: '', assertable: false,
              value_source: { view: 'v', column: 'x', group: 'g' },
            } as any,
              {
                name: 'b', path: '$.b',
                ui_kind: 'text', source_kind: 'independent',
                required: false, description: '', assertable: false,
                value_source: { view: 'v', column: 'y', group: 'g' },
              } as any,
              {
                name: 'c', path: '$.c',
                ui_kind: 'text', source_kind: 'independent',
                required: false, description: '', assertable: false,
              } as any]
          : endpointId === 'ep-vs-arr'
          ? [{
              // 修轮 R1 数组嵌套绑定用例:$.fees 数组容器,行模板叶
              // $.fees.cost_id(value_source 绑定,列 cid)— 渲染叶实例
              // 路径 $.fees[0].cost_id,查钮组匹配须走模板路径剥 [i]
              name: 'fees', path: '$.fees', type: 'array',
              ui_kind: 'json', source_kind: 'independent',
              required: false, description: '', assertable: false,
              children: [
                {
                  name: 'cost_id', path: '$.fees.cost_id',
                  ui_kind: 'text', source_kind: 'independent',
                  required: false, description: '', assertable: false,
                  value_source: { view: 'v2', column: 'cid', group: 'g2' },
                },
                {
                  name: 'note', path: '$.fees.note',
                  ui_kind: 'text', source_kind: 'independent',
                  required: false, description: '', assertable: false,
                },
              ],
            } as any]
          : endpointId === 'ep-vs-params'
          ? [{
              // §13.5 参数面用例:customer_id 绑 customer_list(同名参数源,
              // 其查钮不点击);client_expand_id/name 同组绑 customer_part
              // 点列(点路径列到达前端已被后端投影为扁平键,row[col] 直吃)
              name: 'customer_id', path: '$.customer_id',
              ui_kind: 'text', source_kind: 'independent',
              required: false, description: '', assertable: false,
              value_source: { view: 'customer_list', column: 'customer_id' },
            } as any,
            {
              name: 'client_expand_id', path: '$.client_expand_id',
              ui_kind: 'text', source_kind: 'independent',
              required: false, description: '', assertable: false,
              value_source: { view: 'customer_part', column: 'handover_form.client_expand_id' },
            } as any,
            {
              name: 'client_expand_name', path: '$.client_expand_name',
              ui_kind: 'text', source_kind: 'independent',
              required: false, description: '', assertable: false,
              value_source: { view: 'customer_part', column: 'handover_form.client_expand_name' },
            } as any]
          : endpointId === 'ep-vs2'
          ? [{
              // Task 3 multi-N3 用例:$.a/$.b 各绑**不同**视图(v1/v2)→
              // 同 var 双引用时 warnMultiViewVar 的多视图判定源
              name: 'a', path: '$.a',
              ui_kind: 'text', source_kind: 'independent',
              required: false, description: '', assertable: false,
              value_source: { view: 'v1', column: 'x' },
            } as any,
            {
              name: 'b', path: '$.b',
              ui_kind: 'text', source_kind: 'independent',
              required: false, description: '', assertable: false,
              value_source: { view: 'v2', column: 'y' },
            } as any]
          : [{
              name: 'orderId', path: '$.orderId',
              ui_kind: 'text', source_kind: 'independent',
              required: true, description: '', assertable: false,
            } as any]),
        ...(endpointId === 'ep-carry'
          ? [{
              name: 'remark', path: '$.remark', type: 'string', state: 'carry',
              ui_kind: 'unknown', source_kind: 'independent',
              required: false, description: '', assertable: false,
            } as any]
          : []),
      ],
      schema: endpointId === 'ep-carry'
        ? { properties: {
            hidden_req: { type: 'string', default: 'hd-default' },
            remark: { type: 'string' },
          } }
        : { properties: { hidden_req: { type: 'string', default: 'hd-default' } } },
    },
    responses: endpointId === 'ep-resp'
      ? {
          // P7 响应契约树用:嵌套目录($.data 对象容器,行内 $.data.items
          // 数组容器)— 响应签此前平铺渲染,树化后须照目录嵌套展示
          '200': {
            description: 'OK',
            declarations: [
              {
                name: 'data', path: '$.data', type: 'object',
                ui_kind: 'json', source_kind: 'independent',
                required: true, description: '', assertable: false,
                children: [
                  {
                    name: 'orderId', path: '$.data.orderId',
                    ui_kind: 'text', source_kind: 'independent', example: 'ord-9',
                    required: true, description: '', assertable: true,
                  },
                  {
                    name: 'items', path: '$.data.items', type: 'array',
                    ui_kind: 'json', source_kind: 'independent',
                    required: false, description: '', assertable: false,
                    children: [{
                      name: 'sku', path: '$.data.items.sku',
                      ui_kind: 'text', source_kind: 'independent', example: 'S-1',
                      required: false, description: '', assertable: true,
                    }],
                  },
                ],
              } as any,
              {
                name: 'code', path: '$.code',
                ui_kind: 'number', source_kind: 'independent', example: 0,
                required: true, description: '', assertable: true,
              },
            ],
          },
          '404': { description: '未找到', declarations: [] },
        }
      : {
      '200': {
        description: 'OK',
        schema: { properties: { trace_id: { type: 'string' } } },
        // 响应单脸全量投影 = orderId + code;assertable 面 =
        // [$.data.orderId, $.code](assertable 条目保序)
        declarations: [
          {
            name: 'orderId', path: '$.data.orderId',
            ui_kind: 'text', source_kind: 'independent', example: 'ord-9',
            required: true, description: '', assertable: true,
          },
          {
            name: 'code', path: '$.code',
            ui_kind: 'unknown', source_kind: 'independent',
            required: true, description: '', assertable: true,
          },
        ],
      },
      '401': { description: '未认证', declarations: [] },
    },
  })),
}))
vi.mock('@/api/auth_sessions', () => ({
  list: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 200 }),
  listAll: vi.fn().mockResolvedValue([]),
}))
// F4 别名注册表默认空(与未 mock 时拉取失败 → registeredAliases=[] 行为
// 一致);注入用例内 mockResolvedValueOnce 喂已登记行。listAliases(带 q 的分页
// 读面)注册表被截断时按名精确确认用(第二十轮评审 P2-02),用例内覆写
vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn(async () => []),
  listAliases: vi.fn(),
}))
// carry 值表默认空(与未 mock 时拉取失败 → carryValues=null 行为一致,
// 既有用例零影响);E8 徽标用例内 mockResolvedValueOnce 注入非空默认
vi.mock('@/api/carry', () => ({
  getDefaults: vi.fn().mockResolvedValue({}),
  getBindings: vi.fn().mockResolvedValue({}),
}))
// 目录服务名加载器 mock(别名派生 deriveBase 的唯一外部输入)—— 用例
// 不碰 /plate 网络;catalog miss 时锚点回落 deriveBase(当前 api.service)。
// 2c:systemByService 映射(查询换源的装载判定 scope 键)默认空 —
// 映射缺席时 queryAliasOf 退首条目候选(后端诚实 422),用例内覆写。
vi.mock('@/utils/catalog-services', () => ({
  loadCatalogServiceNames: vi.fn(async () => ['fin-service', 'order-svc']),
  loadCatalogSystemByService: vi.fn(async () => new Map<string, string>()),
}))
vi.mock('@/api/constants', () => ({
  list: vi.fn().mockResolvedValue([]),
  create: vi.fn(),
  patch: vi.fn(),
  remove: vi.fn(),
}))
// §7 一查多填:行集拉取 mock(用例内 mockResolvedValue 注入行集);
// §13.5 索引 mock 默认空目录(既有用例 = 无参视图,直通行集零变化)
vi.mock('@/api/query-views', () => ({
  fetchQueryViewRows: vi.fn(),
  fetchQueryViewIndex: vi.fn().mockResolvedValue([]),
}))

const flush = () => new Promise((r) => setTimeout(r, 0))

function mkStep(over: Partial<StepView> = {}): StepView {
  return {
    kind: 'step',
    description: 'test step',
    endpoint: 'ep-1',
    call: {
      kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
      headers: {},
    },
    request: {
      kind: 'request',
      body: { orderId: 'ord-1' },
    },
    strategy: [],
    ...over,
  } as StepView
}

/** ep-resp step:响应 200 目录 = $.data 对象容器(orderId 叶 + items 数组容器
 *  (sku 叶))— 请求侧落 else 分支(orderId 平铺叶)无关紧要。
 *  住模块作用域(原在 P7 describe 内):响应侧用例散在多个 describe(§5 标记 /
 *  P7 契约树 / C2 双签),fixture 只应有这一份。 */
function respStep(over: Partial<StepView> = {}): StepView {
  return mkStep({
    description: 'resp',
    call: {
      kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
      headers: {}, view_hints: { endpoint_id: 'ep-resp' },
    },
    request: { kind: 'request', body: {} },
    ...over,
  })
}

function mkOrch(n: number): Orchestration {
  return {
    steps: Array.from({ length: n }, (_, i) => ({ enabled: true, name: `s${i + 1}` })) as StepOrchestration[],
    resourceMeta: {},
  }
}

/** 指定 service 的最小 step(服务引用双显用例;endpoint_id=ep-1 走既有
 *  /full mock —— mock 返回体无 service 字段,锚点回落 deriveBase)。 */
function stepOf(service: string): StepView {
  return {
    kind: 'step',
    description: 'ep',
    call: { kind: 'call', protocol: 'http', service, method: 'GET', path: '/x', headers: {} },
    request: { kind: 'request', body: {} },
    strategy: [],
  } as StepView
}

/** 挂载前激活的 pinia(beforeEach 里 setActivePinia 的同一实例) */
let activePinia: ReturnType<typeof createPinia>

/** 既有 mount 包装的多态入参:数组 = 仅 steps;对象 = steps + services
 *  (场景服务声明 dict,spec §1.4 服务引用双显用)。 */
type CanvasMountOpts = {
  steps: StepView[]
  /** 01-04:已保存场景的 scenarioId(上下文通道);不传 = 未保存草稿 */
  scenarioId?: string
  services?: Record<string, string>
  /** 三级收敛:存储范围(config.service_scope)—— 实例引用 */
  serviceScope?: ServiceScopeRef[]
  /** W11 三态:M1 plateRefOf + 无锚服务分类 */
  plateRefOf?: (system: string) => string
  serviceKinds?: Record<string, 'plate' | 'external' | 'unknown'>
  /** 2c:待保存身份草稿名进悬空判定已知集(将登记放行) */
  authDrafts?: Array<{ name: string; baseService: string; envId: number; username: string }>
  /** 参与者声明(config.participants):步骤「执行人」下拉的候选 */
  participants?: ScenarioParticipant[]
  /** 画布顶部的调试条件(第三步第三片 · 画布):用例给一份假的(真组合式函数
   *  另有 useComposerDebug.test.ts) */
  debug?: ComposerDebug | null
}

/** M3 归一:历史种子把锚点写在 call.view_hints —— 就地上提为
 *  step.endpoint(引用不变,步骤级断言照常工作)。 */
function normalizeStepAnchors(steps: any[]): void {
  for (const st of steps) {
    const vh = st?.call?.view_hints
    if (vh?.endpoint_id) {
      delete st.call.view_hints
      // 显式 view_hints 覆盖 mkStep 的默认 endpoint(种子意图优先)
      st.endpoint = vh.endpoint_id
    }
  }
}

function mountCanvas(stepsOrOpts: StepView[] | CanvasMountOpts, activeIdx = 0, attach = false) {
  const steps = Array.isArray(stepsOrOpts) ? stepsOrOpts : stepsOrOpts.steps
  normalizeStepAnchors(steps as any[])
  const services = Array.isArray(stepsOrOpts) ? undefined : stepsOrOpts.services
  const orch = ref<Orchestration>(mkOrch(steps.length))
  // M4:field_states 出 step —— 增量经 v-model 捕获到 fs(断言面)
  const fs = ref<Record<string, Record<string, FieldState>>>({})
  // 参与者声明:父级持有一份,画布的新增经 v-model 回写(生产用法镜像)
  const parts = ref<ScenarioParticipant[] | undefined>(
    Array.isArray(stepsOrOpts) ? undefined : stepsOrOpts.participants)
  // col-info 常驻 ConstantPoolPanel 注入 INSERT_TARGET_KEY —— 挂载 Canvas
  // 的 Parent 必须提供,否则 useSharedInsertTarget 抛错。
  const inserter = useInsertTarget()
  const Parent = defineComponent({
    setup() {
      provide(INSERT_TARGET_KEY, inserter)
      const opts: Partial<CanvasMountOpts> = Array.isArray(stepsOrOpts) ? {} : stepsOrOpts
      return () => h(CaseComposerCanvas, {
        steps: steps,
        orchestration: orch.value,
        scenarioId: opts.scenarioId,
        services: services,
        serviceScope: opts.serviceScope,
        plateRefOf: opts.plateRefOf,
        serviceKinds: opts.serviceKinds,
        authDrafts: opts.authDrafts,
        fieldStates: fs.value,
        participants: parts.value,
        debug: opts.debug,
        'onUpdate:steps': () => {},
        'onUpdate:orchestration': () => {},
        'onUpdate:fieldStates': (v: Record<string, Record<string, FieldState>>) => { fs.value = v },
        'onUpdate:participants': (v: ScenarioParticipant[]) => { parts.value = v },
      })
    },
  })
  // attach=B4 角标跳转用:VTU 默认挂脱离 document 的 div,
  // document.getElementById(策略卡 id) 落空 → 跳转 no-op
  const w = mount(Parent, {
    global: { plugins: [activePinia] },
    ...(attach ? { attachTo: document.body } : {}),
  })
  return { w, fs }
}

beforeEach(() => {
  activePinia = createPinia()
  setActivePinia(activePinia)
  // /full 结构契约缓存已收编为**真·会话级**共享模块(原先在 <script setup>
  // 里其实是每挂载一份)→ 用例之间须显式清空,否则前一个用例拉过的端点
  // 会让后一个用例的「预拉」断言失去意义
  _resetEndpointFullCacheForTest()
  // 重置 draft store(config vars 数据源)
  const draft = useScenarioDraftStore()
  draft.draft = {
    id: 'd1', name: 'n', definition: {
      meta: {} as any, resource: {} as any,
      config: { vars: { base_url: 'http://x' } } as any,
      steps: [],
    },
  } as any
})

describe('CaseComposerCanvas — 变量注册表迁入(#1)', () => {
  it('T9: 面板渲染在 col-info;config vars + extract 均展示', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 'token', expression: '$.data.t' } as any] })
    const { w } = mountCanvas([s0, mkStep()])
    await flushPromises()
    const info = w.find('.col-info')
    expect(info.exists()).toBe(true)
    expect(info.text()).toContain('base_url')
    expect(info.text()).toContain('token')
    // 紧凑形态:变量名 + 徽章 + 产出者
    expect(info.text()).toContain('共享变量')
    expect(info.text()).toContain('步骤 1')
  })

  it('T9b: 同名双产出 → 黄标"后者生效"', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 'x', expression: '$.a' } as any] })
    const s1 = mkStep({ strategy: [{ kind: 'extract', target: 'x', expression: '$.b' } as any] })
    const { w } = mountCanvas([s0, s1])
    await flushPromises()
    expect(w.find('.col-info').text()).toContain('后者生效')
  })
})

describe('CaseComposerCanvas — FieldForm 菜单接线(#5)', () => {
  it('T5: 提取该字段(请求侧)→ push extract{expression=$.call.request.body.<path>, scope=scenario}', async () => {
    const steps = [mkStep()]
    const { w } = mountCanvas(steps)
    await flushPromises()
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const item = w.findAll('.fa-item').find((b) => b.text().includes('提取该字段'))
    await item!.trigger('click')
    await flush()
    const ex = steps[0].strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex).toBeTruthy()
    expect(ex.target).toBe('orderId')
    expect(ex.scope).toBe('scenario')
    // 请求侧提取 = 取本步发出的请求体字段(after_request 时 scratch 已有
    // request_body)— 表达式确定 = requestBodyTargetOf,不再按名猜响应位
    expect(ex.expression).toBe('$.call.request.body.orderId')
  })

  it('T6: 注入 → push assign{source=$.<name>, target=$.call.request.body.<path>}', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 'token', expression: '$.t' } as any] })
    const s1 = mkStep({
      call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order', headers: {}, view_hints: { endpoint_id: 'ep-2' } },
      request: {
        kind: 'request',
        body: { nested: { oid: '' } },
      },
    })
    const { w } = mountCanvas([s0, s1])
    ;(w.vm.$ as any)
    await flushPromises()
    // 选中 step2
    const rows = w.findAll('.step-row')
    await rows[1].trigger('click')
    await flush()
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const inj = w.findAll('.fa-item').find((b) => b.text().includes('向该字段动态注入'))
    await inj!.trigger('click')
    await flush()
    const cand = w.findAll('.fa-var-item').find((b) => b.text().includes('token'))
    await cand!.trigger('click')
    await flush()
    const as = s1.strategy.find((s: any) => s.kind === 'assign') as any
    expect(as).toBeTruthy()
    expect(as.source).toBe('$.token')
    expect(as.target).toBe('$.call.request.body.nested.oid')
  })

  it('T7: 注入候选时序门控 — 当前 step 产出的变量 disabled 标"步骤 N 才产出"', async () => {
    // step2 自己产出 token(产出步 index 1 = 当前步)→ disabled
    const s0 = mkStep()
    const s1 = mkStep({ strategy: [{ kind: 'extract', target: 'token', expression: '$.t' } as any] })
    const { w } = mountCanvas([s0, s1])
    await flushPromises()
    const rows = w.findAll('.step-row')
    await rows[1].trigger('click')
    await flush()
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const inj = w.findAll('.fa-item').find((b) => b.text().includes('向该字段动态注入'))
    await inj!.trigger('click')
    await flush()
    const cand = w.findAll('.fa-var-item').find((b) => b.text().includes('token'))
    expect(cand!.classes()).toContain('disabled')
    expect(w.text()).toContain('步骤 2 才产出')
  })

  it('T8: 断言该字段 → push assertion{target=assertable 匹配, operator=exists}', async () => {
    const steps = [mkStep()]
    const { w } = mountCanvas(steps)
    await flushPromises()
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const item = w.findAll('.fa-item').find((b) => b.text().includes('断言该字段'))
    await item!.trigger('click')
    await flush()
    const as = steps[0].strategy.find((s: any) => s.kind === 'assertion' && (s as any).target !== '$.call.response.status') as any
    expect(as).toBeTruthy()
    expect(as.target).toBe('$.call.response.body.data.orderId')
    expect(as.operator).toBe('exists')
  })
})

describe('CaseComposerCanvas — addExtract scope(#8)', () => {
  it('降级 UI(strategyKinds 拉取失败)手动 extract scope=scenario', async () => {
    const steps = [mkStep()]
    const { w } = mountCanvas(steps)
    await flushPromises()
    // 降级 extract UI 与签页无关(策略区共用)
    const btn = w.findAll('button').find((b) => b.text().includes('添加 extract'))
    expect(btn).toBeTruthy()
    await btn!.trigger('click')
    const ex = steps[0].strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex).toBeTruthy()
    expect(ex.scope).toBe('scenario')
  })
})

describe('CaseComposerCanvas — IO 双签卡片(C2)', () => {
  it('T13: 切 Response 签 → 全状态码契约渲染;菜单三项;提取落 scratch 域', async () => {
    const steps = [mkStep()]
    const { w } = mountCanvas(steps)
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))
    await respTab!.trigger('click')
    await flushPromises()
    // 全状态码分组(200 + 401),描述渲染
    expect(w.findAll('.resp-spec').length).toBe(2)
    expect(w.text()).toContain('未认证')
    // assertable 字段有 ✓ 标;契约参考值(example)只读展示
    expect(w.find('.assertable-mark').exists()).toBe(true)
    const ctl = w.find('.io-card input.ctl')
    expect((ctl.element as HTMLInputElement).disabled).toBe(true)
    expect((ctl.element as HTMLInputElement).value).toBe('ord-9')
    // 菜单三项:提取 / 加入断言管理 / 断言(值写入三项仍不出现 ——
    // 响应侧无从写请求体的值)
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const items = w.findAll('.fa-item')
    expect(items.length).toBe(3)
    expect(items.map((b) => b.text()).join('|')).toContain('提取该字段')
    expect(items.map((b) => b.text()).join('|')).toContain('加入断言管理')
    expect(items.map((b) => b.text()).join('|')).toContain('断言该字段')
    expect(w.text()).not.toContain('引用共享变量')
    expect(w.text()).not.toContain('向该字段动态注入')
    // 点提取 → strategy 落 scratch 域路径
    const exItem = items.find((b) => b.text().includes('提取该字段'))!
    await exItem.trigger('click')
    await flush()
    const ex = steps[0].strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex.expression).toBe('$.call.response.body.data.orderId')
  })

  it('T14: 策略区 request/response 共用 — 两签均显示全部策略', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const StrategyForm = (await import('@/components/composer/StrategyForm.vue')).default
    // onMounted 会调一次 loadStrategyKinds;此处持续 mock 以防
    // 其它用例留下的实现污染本用例的 kinds 列表。
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([
      { kind: 'extract', label: '从响应提取' },
      { kind: 'assertion', label: '断言' },
      { kind: 'assign', label: '注入' },
    ])
    try {
    const steps = [mkStep({
      strategy: [
        { kind: 'assign', source: '$.t', target: '$.call.request.body.x' } as any,
        { kind: 'extract', target: 't', expression: '$.call.response.body.data.t' } as any,
        { kind: 'assertion', target: '$.call.response.status', operator: 'eq', expected: 200 } as any,
      ],
    })]
    const { w } = mountCanvas(steps)
    await flushPromises()
    // request 签(默认):三种策略全显示(共用,不按签页过滤)
    expect(w.findAllComponents(StrategyForm).length).toBe(3)
    // response 签:同样全部显示
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    expect(w.findAllComponents(StrategyForm).length).toBe(3)
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
    }
  })

  it('T15: 切 step → 签页重置回 request', async () => {
    const { w } = mountCanvas([mkStep(), mkStep()])
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    expect(w.text()).not.toContain('请求体')
    const rows = w.findAll('.step-row')
    await rows[1].trigger('click')
    await flush()
    expect(w.text()).toContain('请求体')
  })
})

describe('CaseComposerCanvas — 右栏分流 + Type C(C3)', () => {
  it('T20: 右栏按签页分流 — request 页请求侧统计,response 页响应契约全状态码', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 'token', expression: '$.call.response.body.data.t' } as any] })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const info = w.find('.col-info')
    // request 签(默认):请求侧统计,无 extracts/响应契约
    expect(info.text()).toContain('请求侧')
    expect(info.text()).toContain('字段')
    expect(info.text()).not.toContain('响应契约')
    // response 签:extracts + 响应契约(200 + 401)
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    // 需求1:extracts 信息块已删,策略信息迁到字段行角标
    expect(info.text()).not.toContain('extracts')
    expect(info.text()).toContain('响应契约')
    expect(info.findAll('.resp-contract-group').length).toBe(2)
    // assertable 字段(命中 $.data.orderId)带 ✓ 标
    expect(info.find('.assertable-mark').exists()).toBe(true)
  })

  it('T21: Type C — 请求侧差集随「其他字段」区撤销退场 / 响应侧 trace_id 只读块', async () => {
    const { w } = mountCanvas([mkStep()])
    await flushPromises()
    // request 签:请求 schema 差集(hidden_req)无编辑面 —「其他字段」区
    // 已撤销(2026-09-14),目录外/差集键不进编排 UI(值仍随 body 透传)
    expect(w.findAll('.typec-block').length).toBe(0)
    expect(w.find('[data-testid="extra-fields"]').exists()).toBe(false)
    expect(w.text()).not.toContain('hidden_req')
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    // response 签:200 契约 schema 差集 trace_id(响应侧只读块保留)
    expect(w.findAll('.typec-block').length).toBe(1)
    expect(w.find('.typec-block').text()).toContain('trace_id')
  })

  it('T21b: carry 声明键不进请求编排面(值由运行时注入,零感知不变式)', async () => {
    // ep-carry:$.remark 声明在 request.carry → 编排面无任何 remark 入口
    // (此前经「其他字段」差集行过滤钉住;extras 撤销后整面缺席即天然满足)
    const s0 = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-carry' },
      },
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    expect(w.find('[data-testid="extra-fields"]').exists()).toBe(false)
    // 请求签整体不出现 remark(编排面零感知,无重复注入入口)
    expect(w.text()).not.toContain('remark')
    w.unmount()
  })

  it('E8: carry 徽标 base-null 守卫 — 未知服务(裸声明)不显徽标', async () => {
    // 已知服务(catalog 内)显徽标为对照,证明值表/face 链路通;
    // 裸声明服务 deriveBase=null → 运行时整步跳过注入(carry_injection
    // 失败短路)→ 徽标不得显示(不过度承诺)
    const { getDefaults } = await import('@/api/carry')
    vi.mocked(getDefaults).mockResolvedValueOnce({ '$.remark': { value: '默认备注' } })
    const withEid = (svc: string): StepView => {
      const s = stepOf(svc)
      ;(s as any).endpoint = 'ep-carry'
      return s
    }
    const { w } = mountCanvas([withEid('fin-service'), withEid('ghost-svc')])
    await flushPromises()
    const rows = w.findAll('.step-row')
    expect(rows[0].find('.carry-badge').exists()).toBe(true)   // 对照:显
    expect(rows[1].find('.carry-badge').exists()).toBe(false)  // 裸声明:无
    w.unmount()
  })
})

describe('VarSelectorModal 分流(#7)', () => {
  it('T12: extract 出身条目禁选 + 分流提示文案', async () => {
    const { mount: mountModal } = await import('@vue/test-utils')
    const VarSelectorModal = (await import('@/components/composer/VarSelectorModal.vue')).default
    const open = ref(true)
    const w = mountModal(VarSelectorModal, {
      props: {
        modelValue: open.value,
        'onUpdate:modelValue': (v: boolean) => { open.value = v },
        entries: [
          { name: 'base_url', origin: 'config', stepIdx: null, expression: null },
          { name: 'token', origin: 'extract', stepIdx: 0, expression: '$.t' },
        ],
      },
      global: { plugins: [] },
      attachTo: document.body,
    })
    await flush()
    // el-dialog teleport 到 body — 从 document 查
    const items = [...document.querySelectorAll('.var-item')] as HTMLElement[]
    const extractEl = items.find((el) => el.textContent!.includes('token'))
    expect(extractEl!.classList.contains('disabled')).toBe(true)
    const hint = document.querySelector('.split-hint')
    expect(hint?.textContent).toContain('向该字段动态注入')
    // 条目级 title 也给出具体原因
    expect(extractEl!.title).toContain('响应变量不能进 headers')
    // config 出身仍可选
    const configEl = items.find((el) => el.textContent!.includes('base_url'))
    expect(configEl!.classList.contains('disabled')).toBe(false)
    configEl!.click()
    await flush()
    const preview = document.querySelector('.preview-hint')
    expect(preview?.textContent).toContain('base_url')
    w.unmount()
  })
})

describe('CaseComposerCanvas — auth 引用徽章 union(2026-08-25;2c 口径翻转)', () => {
  it('存量 users 键(未登记)现在标悬空(2c:users 键域退场,红 chip = 清账信号);手配待保存名不标悬空', async () => {
    // 设计 §4.1:已知集 = 纯注册表 ∪ 待保存手配名,恰是「引用即登记」口径
    // —— users 键不再豁免;手配名(将登记,与后端登记闸 extra_known 同
    // 口径)在落池前也不标悬空。
    const draft = useScenarioDraftStore()
    ;(draft.draft as any).definition.config.users = {
      'local-user-1': { url: 'https://x', username: 'u', password: 'p', token_type: 'Bearer', expires_in: 3600 },
    }
    const s0 = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: { Authorization: '${auth.local-user-1.token}' },
        view_hints: { endpoint_id: 'ep-1' },
      },
    })
    const s1 = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: { Authorization: '${auth.draft-pending-1.token}' },
        view_hints: { endpoint_id: 'ep-1' },
      },
    })
    const { w: w0 } = mountCanvas({ steps: [s0], authDrafts: [{ name: 'draft-pending-1', baseService: 'fin', envId: 1, username: 'u' }] })
    await flushPromises()
    const chips0 = w0.findAll('.ref-chip')
    expect(chips0.length).toBe(1)
    // users 键:悬空(未登记 → 登记闸 audit 放行/enforce 拒;红 chip 指清账)
    expect(chips0[0].classes()).toContain('dangling')
    w0.unmount()
    // 手配待保存名(步骤 2):不悬空(将登记,落池前与登记闸 extra_known 同口径)
    const { w: w1 } = mountCanvas({ steps: [s1], authDrafts: [{ name: 'draft-pending-1', baseService: 'fin', envId: 1, username: 'u' }] }, 0)
    await flushPromises()
    const chips1 = w1.findAll('.ref-chip')
    expect(chips1.length).toBe(1)
    expect(chips1[0].classes()).not.toContain('dangling')
    w1.unmount()
  })

  it('引用两边都没有的 alias 仍标悬空', async () => {
    const s0 = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: { Authorization: '${auth.ghost.token}' },
        view_hints: { endpoint_id: 'ep-1' },
      },
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const chip = w.findAll('.ref-chip').find((c) => c.text().includes('ghost'))
    expect(chip).toBeTruthy()
    expect(chip!.classes()).toContain('dangling')
    w.unmount()
  })
})

describe('CaseComposerCanvas — 常量池 col-info 常驻(F12/F13)', () => {
  const GEN: ConstantEntry = {
    id: 1,
    name: 'bl_no',
    description: '',
    entry_kind: 'generator',
    value: null,
    spec: { kind: 'random_decorated', length: 6 },
    created_at: '',
    updated_at: '',
  }

  function mountCanvasWithPool(entries: ConstantEntry[], stepList: StepView[] = [mkStep()]) {
    const store = useConstantsStore()
    store.entries = entries
    const inserter = useInsertTarget()
    inserter.start(document.body)
    const Parent = defineComponent({
      setup() {
        provide(INSERT_TARGET_KEY, inserter)
        const steps = ref(stepList)
        normalizeStepAnchors(steps.value)
        const orch = ref(mkOrch(0))
        return () =>
          h(CaseComposerCanvas, {
            steps: steps.value,
            orchestration: orch.value,
            'onUpdate:steps': (v: unknown) => {
              steps.value = v as typeof steps.value
            },
            'onUpdate:orchestration': (v: unknown) => {
              orch.value = v as typeof orch.value
            },
          })
      },
    })
    return mount(Parent, {
      global: { plugins: [activePinia] },
      attachTo: document.body,
    })
  }

  it('F12: panel 常驻 col-info(VRP/info-empty 之后、aside 最后一个子元素)', async () => {
    const w = mountCanvasWithPool([GEN])
    await flushPromises()
    const info = w.find('.col-info')
    expect(info.exists()).toBe(true)
    const panel = info.find('.cp-panel')
    expect(panel.exists()).toBe(true) // 无选中 step 时也常驻
    expect(info.element.lastElementChild!.classList.contains('cp-panel')).toBe(true)
    w.unmount()
  })

  it('F12b: 拆分后三卡独立 — 0 步(无选中 step)时 VRP 仍常驻, CPP 仍为末位', async () => {
    const w = mountCanvasWithPool([], [])
    await flushPromises()
    const info = w.find('.col-info')
    // step 信息卡自身空态(VRP/CPP 不再嵌在其结构里)
    expect(info.find('.info-card').exists()).toBe(true)
    expect(info.find('.info-empty').exists()).toBe(true)
    // VRP 独立成卡:草稿级数据,无选中 step 也常驻(与 CPP 同语义)
    expect(info.find('.vr-panel').exists()).toBe(true)
    // CPP 保持 aside 最后一个子元素(F12 语义不因拆分回退)
    expect(info.element.lastElementChild!.classList.contains('cp-panel')).toBe(true)
    w.unmount()
  })

  it('F13: panel 插入生成器 key → Canvas 转发 seedVar 事件', async () => {
    const w = mountCanvasWithPool([GEN])
    await flushPromises()
    const input = w.element.querySelector('input') as HTMLInputElement
    expect(input).toBeTruthy()
    input.dispatchEvent(new FocusEvent('focusin', { bubbles: true }))
    await w.find('[data-entry="bl_no"] .act-insert-key').trigger('click')
    const canvas = w.findComponent(CaseComposerCanvas)
    expect(canvas.emitted('seedVar')).toBeTruthy()
    const [[name, spec]] = canvas.emitted('seedVar')!
    expect(name).toBe('bl_no')
    expect(spec).toEqual(GEN.spec)
    w.unmount()
  })
})

describe('CaseComposerCanvas — 服务引用下拉 + 内联创建别名(spec §1.4)', () => {
  it('三级收敛缺省(未传 scope):步骤引用键即生效域 —— 下拉收敛为锚点直引,声明键不再进下拉(② 层退役)', async () => {
    const { w } = mountCanvas({
      steps: [stepOf('fin-service')],
      services: { 'fin-service': 'https://a', 'fin-service-2': 'https://b', 'order-svc-1': 'https://c' },
    })
    await flushPromises()
    const opts = w.find('.svc-ref-select').findAll('option').map((o) => o.text())
    // 生效域 = scope ∪ 步骤键 = {fin-service} → 只剩锚点直引 + 管理入口
    expect(opts.some((t) => t.includes('fin-service(服务键直引'))).toBe(true)
    expect(opts.some((t) => t.includes('管理服务范围'))).toBe(true)
    // 声明键(fin-service-2 / order-svc-1)不再进入下拉 —— 声明面已退役,
    // 扩域走「管理服务范围」收敛,不在步骤页重开全量口子
    expect(opts.some((t) => t.includes('fin-service-2'))).toBe(false)
    expect(opts.some((t) => t.includes('order-svc-1'))).toBe(false)
    w.unmount()
  })

  it('锚点缺失(引用未挂目录键):裸键保留在收敛域可继续引用;切回目录服务走管理范围', async () => {
    // 步骤引用手写键 fin(不在目录)→ 派生 null → 锚点缺失 → 域不过滤。
    const { w } = mountCanvas({
      steps: [stepOf('fin')],
      services: { fin: 'https://a' },
    })
    await flushPromises()
    const opts = w.find('.svc-ref-select').findAll('option').map((o) => o.text())
    // 裸声明键仍在列(域 = 生效域全量),不丢
    expect(opts.some((t) => t.includes('fin'))).toBe(true)
    // 目录名不再直接铺开 —— 收敛模型下扩域入口统一是「管理服务范围」
    expect(opts.some((t) => t.includes('目录服务'))).toBe(false)
    expect(opts.some((t) => t.includes('管理服务范围'))).toBe(true)
    w.unmount()
  })

  it('内联创建改走配置页(架构一致性):__create__ → emit manageScope,不在场景内写声明/URL', async () => {
    const steps = [stepOf('fin-service')]
    const { w } = mountCanvas({
      steps,
      services: { 'fin-service': 'https://a' },
    })
    await flushPromises()
    const canvas = w.findComponent(CaseComposerCanvas)
    await w.find('.svc-ref-select').setValue('__create__')
    expect(canvas.emitted('manageScope')).toBeTruthy()
    // 身份面/实例创建归配置页 —— 场景不写地址不写声明
    expect(canvas.emitted('update:services')).toBeUndefined()
    expect(steps[0].call?.service).toBe('fin-service')
    w.unmount()
  })

  it('三级收敛:scope 非空 → 下拉只列锚点服务下域内键(直引+已登记面),跨服务 scope 键退场 + 管理入口在列', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      { aliasName: 'fin-service-uat', baseService: 'fin-service',
        slot: null, kind: 'plate' as const, envId: 1,
        refMode: 'default' as const, refUsername: null, display: '',
        createdAt: '', updatedAt: '' },
      { aliasName: 'order-svc-uat', baseService: 'order-svc',
        slot: null, kind: 'plate' as const, envId: 1,
        refMode: 'default' as const, refUsername: null, display: '',
        createdAt: '', updatedAt: '' },
    ] as never)
    const { w } = mountCanvas({
      steps: [stepOf('fin-service')],
      services: { 'fin-service': 'https://a', 'order-svc-1': 'https://c' },
      serviceScope: [
        { service: 'fin-service' },
        { service: 'fin-service', envId: 1 },
        { service: 'order-svc', envId: 1 },
      ],
    })
    await flushPromises()
    const opts = w.find('.svc-ref-select').findAll('option').map((o) => o.text())
    // 域内:锚点直引 + 同基已登记面
    expect(opts.some((t) => t.includes('fin-service(服务键直引'))).toBe(true)
    expect(opts.some((t) => t.includes('fin-service-uat') && t.includes('已登记'))).toBe(true)
    // 跨服务 scope 键 / 声明键退场(不再从全量里选)
    expect(opts.some((t) => t.includes('order-svc'))).toBe(false)
    // 管理入口在列
    expect(opts.some((t) => t.includes('管理服务范围'))).toBe(true)
    expect(opts.some((t) => t.includes('新建身份面'))).toBe(true)
    w.unmount()
  })

  it('三级收敛:当前值域外(接口面锚定 fin-service,引用跨服务键)→ 兜底 option 保留并标「未入范围」', async () => {
    // 锚点来自 plate 接口面(currentFull.service),与 call.service 解耦 —
    // 跨服务引用形态:锚 fin-service + 值 order-svc-1(base order-svc)
    const full = vi.mocked(getFullEndpoint)
    const origImpl = full.getMockImplementation()!
    full.mockClear()
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      { aliasName: 'fin-service-uat', baseService: 'fin-service',
        slot: null, kind: 'plate' as const, envId: 1,
        refMode: 'default' as const, refUsername: null, display: '',
        createdAt: '', updatedAt: '' },
    ] as never)
    try {
      full.mockResolvedValue({ description: 'ep', service: 'fin-service',
        request: { declarations: [] }, responses: {} } as any)
      const { w } = mountCanvas({
        steps: [mkStep({
          call: { kind: 'call', protocol: 'http', service: 'order-svc-1',
            method: 'GET', path: '/x', headers: {},
            view_hints: { endpoint_id: 'ep-1' } },
        })],
        serviceScope: [
          { service: 'fin-service' },
          { service: 'fin-service', envId: 1 },
        ],
      })
      await flushPromises()
      const opts = w.find('.svc-ref-select').findAll('option').map((o) => o.text())
      expect(opts.some((t) => t.includes('order-svc-1') && t.includes('当前值·未入范围'))).toBe(true)
      // 域内两键照常(直引 + 已登记面)
      expect(opts.some((t) => t.includes('fin-service(服务键直引'))).toBe(true)
      w.unmount()
    } finally {
      full.mockImplementation(origImpl)
    }
  })

  it('三级收敛:__manage__ → emit manageScope(父级切配置页收敛面)', async () => {
    const steps0 = [stepOf('fin-service')]
    const { w } = mountCanvas({
      steps: steps0,
      serviceScope: [{ service: 'fin-service' }],
    })
    await flushPromises()
    const canvas = w.findComponent(CaseComposerCanvas)
    await w.find('.svc-ref-select').setValue('__manage__')
    expect(canvas.emitted('manageScope')).toBeTruthy()
    // 管理入口不落引用值(call.service 不动;真实流程随即切配置页卸载)
    expect(steps0[0].call?.service).toBe('fin-service')
    w.unmount()
  })

  it('F4 注入(registry 条目口径):选中已登记身份条目 → headers 直接写入 ${auth.<条目名>} 行,既有 Authorization(含大小写变体)先清', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      {
        aliasName: 'fin-service-uat', baseService: 'fin-service',
        slot: 'fin-service-uat', kind: 'plate' as const, envId: 1,
        refMode: 'default' as const, refUsername: null, display: '',
        createdAt: '', updatedAt: '',
      },
    ] as never)
    // 既有小写 authorization 行 + 另一个无关头:注入后只留一行 Authorization
    const s0 = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin-service', method: 'POST', path: '/order',
        headers: { authorization: 'Bearer old', 'X-Trace': 't1' },
        view_hints: { endpoint_id: 'ep-1' },
      },
    })
    const { w } = mountCanvas({ steps: [s0], services: { 'fin-service': 'https://a' },
      serviceScope: [{ service: 'fin-service', envId: 1 }] })
    await flushPromises()
    await w.find('.svc-ref-select').setValue('fin-service-uat')
    expect(s0.call?.service).toBe('fin-service-uat')
    expect(s0.call?.headers).toEqual({
      Authorization: '${auth.fin-service-uat.token}',
      'X-Trace': 't1',           // 无关头不动
    })
    w.unmount()
  })

  it('F4 注入:headers 原本为空也注入;切回未登记服务名清掉模板行', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    const s0 = stepOf('fin-service')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      {
        aliasName: 'fin-service-uat', baseService: 'fin-service',
        slot: 'fin-service-uat', kind: 'plate' as const, envId: 1,
        refMode: 'default' as const, refUsername: null, display: '',
        createdAt: '', updatedAt: '',
      },
      {
        aliasName: 'fin-service-bare', baseService: 'fin-service',
        slot: 'fin-service-bare', kind: 'plate' as const, envId: 1,
        refMode: 'default' as const, refUsername: null, display: '',
        createdAt: '', updatedAt: '',
      },
    ] as never)
    const { w } = mountCanvas({
      steps: [s0],
      services: { 'fin-service': 'https://a' },
      serviceScope: [
        { service: 'fin-service' },
        { service: 'fin-service', envId: 1 },
      ],
    })
    await flushPromises()
    // 任一已登记条目都注入(条目名即 ${auth.X} 域;条目必 ref 账户)
    await w.find('.svc-ref-select').setValue('fin-service-bare')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-service-bare.token}' })
    // 换选另一条目:注入行随选刷新
    await w.find('.svc-ref-select').setValue('fin-service-uat')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-service-uat.token}' })
    // 切回未登记的目录服务名:注入的模板行必须清掉 —— 不能带着上一个
    // 服务的 token 发请求(2026-09-23 评审修补)
    await w.find('.svc-ref-select').setValue('fin-service')
    expect(s0.call?.headers).toEqual({})
    w.unmount()
  })

  it('F4 清行边界:切到无凭证别名只清注入的模板行,手写 Authorization 保留', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    const s0 = stepOf('fin-service')
    s0.call = {
      kind: 'call', protocol: 'http', service: 'fin-service', method: 'POST', path: '/order',
      headers: { Authorization: 'Bearer handwritten', 'X-Trace': 't1' },
      view_hints: { endpoint_id: 'ep-1' },
    }
    vi.mocked(listAllAliases).mockResolvedValueOnce([] as never)
    const { w } = mountCanvas({
      steps: [s0],
      services: { 'fin-service': 'https://a' },
    })
    await flushPromises()
    // 未登记服务名:手写的字面凭证不是注入痕迹,原样保留
    await w.find('.svc-ref-select').setValue('fin-service')
    expect(s0.call?.headers).toEqual({
      Authorization: 'Bearer handwritten',
      'X-Trace': 't1',
    })
    w.unmount()
  })
})

describe('CaseComposerCanvas — 步骤执行人(参与者;映射来源第二步第二片)', () => {
  const CREATOR: ScenarioParticipant = {
    key: 'creator', display: '制单人', services: { 'fin.order': 'p-creator-fin-order' },
  }
  const AUDITOR: ScenarioParticipant = {
    key: 'auditor', display: '审核人',
    services: { 'fin.order': 'p-auditor-fin-order', 'fin.audit': 'p-auditor-fin-audit' },
  }
  const alias = (aliasName: string, baseService: string) => ({
    aliasName, baseService, slot: aliasName, kind: 'plate' as const, envId: 1,
    refMode: 'default' as const, refUsername: null, display: '', createdAt: '', updatedAt: '',
  })
  const stepOn = (service: string, headers: Record<string, string> = {}, user?: string) => {
    const s = stepOf(service)
    s.call = { ...s.call!, headers, ...(user ? { user } : {}) } as any
    return s
  }
  const bodyQ = (sel: string) => document.body.querySelector(sel) as HTMLElement | null
  const setBody = (sel: string, v: string) => new DOMWrapper(bodyQ(sel)!).setValue(v)
  const clickBody = async (sel: string) => { bodyQ(sel)!.click(); await flushPromises() }
  type W = ReturnType<typeof mountCanvas>['w']
  const execSelect = (w: W) => w.find('[data-testid="exec-select"]')
  const execValue = (w: W) => (execSelect(w).element as HTMLSelectElement).value
  const execOptions = (w: W) => execSelect(w).findAll('option')
  const execValues = (w: W) => execOptions(w).map((o) => (o.element as HTMLOptionElement).value)
  /** 画布手里的步骤(父级直接传数组;画布就地改,经回传看结果) */
  const canvasSteps = (w: W) => w.findComponent(CaseComposerCanvas).props('steps') as StepView[]
  // 弹层传送出到 body:哪条用例提前失败,留下的 DOM 会让下一条命中旧实例
  afterEach(() => { document.body.innerHTML = '' })

  it('没有身份引用 → 未指定;引用的是登记条目 / call.user → 直接身份;选项就这三类', async () => {
    const { w } = mountCanvas({ steps: [stepOn('fin.order')] })
    await flushPromises()
    expect(execValue(w)).toBe('')
    expect(execValues(w)).toEqual(['', '__direct__', '__new__'])
    expect(execOptions(w).map((o) => o.text())).toEqual([
      '未指定(不带身份)', '直接身份 —— 在上方「服务」里选已登记的条目', '+ 新增参与者…',
    ])
    w.unmount()
    const a = stepOn('fin.order', { Authorization: '${auth.qa1.token}' })
    const wa = mountCanvas({ steps: [a] }).w
    await flushPromises()
    expect(execValue(wa)).toBe('__direct__')
    wa.unmount()
    const b = stepOn('fin.order', {}, 'qa1')
    const wb = mountCanvas({ steps: [b] }).w
    await flushPromises()
    expect(execValue(wb)).toBe('__direct__')
    wb.unmount()
  })

  it('在本步骤服务上声明的参与者进下拉(值 p:<键>,文字是显示名);别的服务上的不进', async () => {
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    expect(execValues(w)).toEqual(['', 'p:creator', 'p:auditor', '__direct__', '__new__'])
    expect(execOptions(w).map((o) => o.text())).toContain('制单人 · 参与者')
    w.unmount()
    const other = mountCanvas({ steps: [stepOn('fin.pay')], participants: [CREATOR, AUDITOR] }).w
    await flushPromises()
    expect(execValues(other)).toEqual(['', '__direct__', '__new__'])
    other.unmount()
  })

  it('选参与者 → 请求头写 ${auth.<标签>.token};既有 Authorization(含大小写变体)先清,无关头不动;回显', async () => {
    const s0 = stepOn('fin.order', { authorization: '${auth.qa1.token}', 'X-Trace': 't1' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    await execSelect(w).setValue('p:creator')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-creator-fin-order.token}', 'X-Trace': 't1' })
    expect(execValue(w)).toBe('p:creator')
    // 换选另一参与者:模板行随选刷新,只有一行
    await execSelect(w).setValue('p:auditor')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-auditor-fin-order.token}', 'X-Trace': 't1' })
    w.unmount()
  })

  it('参与者声明在多个服务上:写进去的是本步骤服务上的那一个标签(不是它名下的第一个)', async () => {
    // auditor 名下 fin.order 在前、fin.audit 在后;这一步跑在 fin.audit 上
    const s0 = stepOn('fin.audit')
    const { w } = mountCanvas({ steps: [s0], participants: [AUDITOR] })
    await flushPromises()
    await execSelect(w).setValue('p:auditor')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-auditor-fin-audit.token}' })
    expect(execValue(w)).toBe('p:auditor')
    w.unmount()
  })

  it('换选「直接身份」/「未指定」:参与者的模板行清掉;服务是已登记条目时注入它的', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service')] as never)
    const keeper: ScenarioParticipant = {
      key: 'keeper', display: '仓管员', services: { 'fin-dev': 'p-keeper-fin-dev' },
    }
    const s0 = stepOn('fin-dev')
    const { w } = mountCanvas({ steps: [s0], participants: [keeper] })
    await flushPromises()
    await execSelect(w).setValue('p:keeper')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    await execSelect(w).setValue('__direct__')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(execValue(w)).toBe('__direct__')
    await execSelect(w).setValue('')
    expect(s0.call?.headers).toEqual({})
    expect(execValue(w)).toBe('')
    w.unmount()
  })

  it('不注入的时候,手写的字面凭证不是注入痕迹,保留(与「服务」下拉同一口径)', async () => {
    const s0 = stepOn('fin.order', { Authorization: 'Bearer handwritten' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    expect(execValue(w)).toBe('')                      // 没有模板引用 / call.user
    expect(execOptions(w)[0].text()).toContain('自带凭证')   // 但说清请求头里有手写的凭证
    // 服务 fin.order 不是已登记条目:选「直接身份」没有可注入的,不动手写行
    await execSelect(w).setValue('__direct__')
    expect(s0.call?.headers).toEqual({ Authorization: 'Bearer handwritten' })
    await execSelect(w).setValue('')
    expect(s0.call?.headers).toEqual({ Authorization: 'Bearer handwritten' })
    w.unmount()
  })

  it('先选参与者再换服务:参与者的模板行随之清掉 / 换成新条目的(不带着上一个执行人的 token 发请求)', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('order-dev', 'order-svc')] as never)
    const s0 = stepOn('fin.order')
    const { w } = mountCanvas({
      steps: [s0], participants: [CREATOR],
      serviceScope: [{ service: 'fin.order' }, { service: 'order-svc', envId: 1 }, { service: 'other' }],
    })
    await flushPromises()
    await execSelect(w).setValue('p:creator')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-creator-fin-order.token}' })
    // 换成已登记条目:注入条目自己的模板行
    await w.find('.svc-ref-select').setValue('order-dev')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.order-dev.token}' })
    // 回到服务键、再选参与者,然后换成未登记的服务名:模板行清掉
    await w.find('.svc-ref-select').setValue('fin.order')
    expect(s0.call?.headers).toEqual({})
    await execSelect(w).setValue('p:creator')
    await w.find('.svc-ref-select').setValue('other')
    expect(s0.call?.service).toBe('other')
    expect(s0.call?.headers).toEqual({})
    w.unmount()
  })

  it('就地新增:键 + 显示名 → emit update:participants(声明在当前步骤的服务上,标签按规则生成)并选中', async () => {
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], participants: [AUDITOR] })
    await flushPromises()
    await execSelect(w).setValue('__new__')
    expect(bodyQ('[data-testid="exec-dlg"]')).toBeTruthy()
    await setBody('[data-testid="exec-dlg-key"]', 'creator')
    expect(bodyQ('[data-testid="exec-dlg-preview"]')!.textContent).toContain('p-creator-fin-order')
    await setBody('[data-testid="exec-dlg-display"]', '  制单人 ')
    await clickBody('[data-testid="exec-dlg-ok"]')
    expect(bodyQ('[data-testid="exec-dlg"]')).toBeNull()
    const canvas = w.findComponent(CaseComposerCanvas)
    expect(canvas.emitted('update:participants')).toHaveLength(1)
    expect(canvas.emitted('update:participants')![0][0]).toEqual([
      AUDITOR,
      { key: 'creator', display: '制单人', services: { 'fin.order': 'p-creator-fin-order' } },
    ])
    const step = canvasSteps(w)[0]
    expect(step.call?.headers).toEqual({ Authorization: '${auth.p-creator-fin-order.token}' })
    expect(execValue(w)).toBe('p:creator')
    w.unmount()
  })

  it('就地新增的本地校验:键不合规 / 生成的标签与登记的身份条目同名 → 不提交,留在弹层', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('p-keeper-fin-order', 'fin.order')] as never)
    const { w } = mountCanvas({ steps: [stepOn('fin.order')] })
    await flushPromises()
    await execSelect(w).setValue('__new__')
    await setBody('[data-testid="exec-dlg-key"]', 'order-creator')
    await clickBody('[data-testid="exec-dlg-ok"]')
    expect(bodyQ('[data-testid="exec-dlg-err"]')!.textContent).toContain('不含连字符')
    await setBody('[data-testid="exec-dlg-key"]', 'keeper')
    await clickBody('[data-testid="exec-dlg-ok"]')
    expect(bodyQ('[data-testid="exec-dlg-err"]')!.textContent).toContain('p-keeper-fin-order')
    expect(bodyQ('[data-testid="exec-dlg-err"]')!.textContent).toContain('身份条目同名')
    expect(w.findComponent(CaseComposerCanvas).emitted('update:participants')).toBeUndefined()
    expect(bodyQ('[data-testid="exec-dlg"]')).toBeTruthy()
    w.unmount()
  })

  it('键已存在(声明在别的服务上)= 给它加当前服务:显示名沿用,原有服务不动', async () => {
    // 审核人只在 fin.audit 上声明过;当前步骤跑在 fin.order 上
    const only = mountCanvas({ steps: [stepOn('fin.order')], participants: [
      { ...AUDITOR, services: { 'fin.audit': 'p-auditor-fin-audit' } },
    ] })
    await flushPromises()
    await execSelect(only.w).setValue('__new__')
    await setBody('[data-testid="exec-dlg-key"]', 'auditor')
    await clickBody('[data-testid="exec-dlg-ok"]')
    expect(only.w.findComponent(CaseComposerCanvas).emitted('update:participants')![0][0]).toEqual([{
      key: 'auditor', display: '审核人',
      services: { 'fin.audit': 'p-auditor-fin-audit', 'fin.order': 'p-auditor-fin-order' },
    }])
    only.w.unmount()
  })

  it('取消新增:不提交,请求头不动,下拉回到原值', async () => {
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('p:creator')
    await execSelect(w).setValue('__new__')
    await setBody('[data-testid="exec-dlg-key"]', 'auditor')
    await clickBody('[data-testid="exec-dlg-cancel"]')
    expect(w.findComponent(CaseComposerCanvas).emitted('update:participants')).toBeUndefined()
    expect(bodyQ('[data-testid="exec-dlg"]')).toBeNull()
    expect(canvasSteps(w)[0].call?.headers)
      .toEqual({ Authorization: '${auth.p-creator-fin-order.token}' })
    expect(execValue(w)).toBe('p:creator')
    w.unmount()
  })

  it('声明了的参与者标签不判悬空;没声明的照旧悬空', async () => {
    const s0 = stepOn('fin.order', { Authorization: '${auth.p-creator-fin-order.token}' })
    const withDecl = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    const chip = withDecl.w.find('.ref-chip')
    expect(chip.exists()).toBe(true)
    expect(chip.classes()).not.toContain('dangling')
    expect(chip.text()).toContain('p-creator-fin-order')
    withDecl.w.unmount()
    const s1 = stepOn('fin.order', { Authorization: '${auth.p-creator-fin-order.token}' })
    const without = mountCanvas({ steps: [s1] })
    await flushPromises()
    const chip1 = without.w.find('.ref-chip')
    expect(chip1.classes()).toContain('dangling')
    expect(chip1.text()).toContain('认证 p-creator-fin-order 不存在')
    without.w.unmount()
  })

  it('步骤服务与参与者声明的服务对不上(存量手改):下拉保留当前值并明示;重新选别的服务上的参与者即改写', async () => {
    const s0 = stepOn('fin.pay', { Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({
      steps: [s0], participants: [CREATOR, { ...AUDITOR, services: { 'fin.pay': 'p-auditor-fin-pay' } }],
    })
    await flushPromises()
    expect(execValue(w)).toBe('p:creator')
    const mine = execOptions(w).filter((o) => (o.element as HTMLOptionElement).value === 'p:creator')
    expect(mine).toHaveLength(1)
    expect(mine[0].text()).toContain('不在本步骤的服务上')
    expect(w.find('[data-testid="exec-warn"]').text()).toContain('fin.order')
    expect(w.find('[data-testid="exec-warn"]').text()).toContain('fin.pay')
    await execSelect(w).setValue('p:auditor')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-auditor-fin-pay.token}' })
    expect(w.find('[data-testid="exec-warn"]').exists()).toBe(false)
    w.unmount()
  })

  it('认证标签与登记的身份条目同名:黄警说清运行时会被拦', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('p-creator-fin-order', 'fin.order')] as never)
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('p:creator')
    expect(w.find('[data-testid="exec-warn"]').text()).toContain('身份条目同名')
    w.unmount()
  })

  it('步骤还没有服务:下拉禁用,不提供新增', async () => {
    const { w } = mountCanvas({ steps: [stepOn('')] })
    await flushPromises()
    expect(execSelect(w).attributes('disabled')).toBeDefined()
    expect(execValues(w)).not.toContain('__new__')
    w.unmount()
  })

  // ── 执行人 / 取数 / 写回是同一个身份(第十七份评审 P1-01、P2-02)──────
  /** 取数按钮可用的步骤:端点 ep-vs 在目录夹具里带值来源 */
  const qStep = (headers: Record<string, string> = {}, user?: string) => {
    const s = stepOn('fin.order', headers, user)
    s.endpoint = 'ep-vs'
    ;(s.call as unknown as Record<string, unknown>).view_hints = { endpoint_id: 'ep-vs' }
    return s
  }
  const rows = { view: 'v', rows: [{ x: '1', nm: 'r1' }], truncated: false, fetched_at: 'T', cached: false, stale: false }
  /** 点一次取数,返回这次请求里的 queryAlias(undefined = 没发) */
  const queryOnce = async (w: W) => {
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rows)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    return vi.mocked(fetchQueryViewRows).mock.calls.at(-1)?.[1] as { queryAlias: string | null } | undefined
  }
  const callUserOf = (s: StepView) => (s as unknown as { call?: { user?: unknown } }).call?.user
  const execText = (w: W, id: string) => w.find(`[data-testid="${id}"]`).text()

  it('P1-01:原有执行用户 call.user 的步骤切到参与者 → call.user 清掉、请求头写标签,取数跟着用参与者', async () => {
    const s0 = qStep({}, 'query-qa')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    expect(execValue(w)).toBe('__direct__')               // 读:call.user 就是执行人
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'query-qa' })
    await execSelect(w).setValue('p:creator')
    // 此前:请求头写了参与者的标签,call.user 还留着,取数仍用它
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-creator-fin-order.token}' })
    expect(execValue(w)).toBe('p:creator')
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'p-creator-fin-order' })
    w.unmount()
  })

  it('选「未指定」清掉 call.user(此前留着 —— 下拉说「不带身份」,步骤仍带着)', async () => {
    const s0 = qStep({}, 'query-qa')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('')
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({})
    expect(execValue(w)).toBe('')
    w.unmount()
  })

  it('受管的几处对不上(存量手改):下拉如实显示、黄警逐处点名;取数不发(不猜,也不落到域内首键);重选后归一', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' }, 'query-qa')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    expect(execValue(w)).toBe('__conflict__')
    expect(execOptions(w).map((o) => o.text())).toContain('两处身份对不上 —— 重新选择')
    expect(execText(w, 'exec-warn')).toContain('请求头 Authorization → p-creator-fin-order(参与者「creator」)')
    expect(execText(w, 'exec-warn')).toContain('执行用户(call.user) → query-qa')
    expect(await queryOnce(w)).toBeUndefined()
    expect(w.find('.vsp-error-msg').text()).toContain('两处身份对不上')
    // 重选审核人:两处旧身份都清掉,只剩一处;黄警消失,取数恢复
    await execSelect(w).setValue('p:auditor')
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-auditor-fin-order.token}' })
    expect(w.find('[data-testid="exec-warn"]').exists()).toBe(false)
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'p-auditor-fin-order' })
    w.unmount()
  })

  it('对不上时选回「直接身份」:参与者的模板行清掉,call.user 里原有的直接身份沿用', async () => {
    // 直接身份要**可用**才沿用(已登记的身份条目;第十九轮评审 P2-02)
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('query-qa', 'fin.order')] as never)
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' }, 'query-qa')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    expect(callUserOf(s0)).toBe('query-qa')
    expect(s0.call?.headers).toEqual({})
    expect(execValue(w)).toBe('__direct__')
    w.unmount()
  })

  it('P2-02 情况一:别的请求头里有参与者的标签 —— 执行人只按受管的位置判,别处如实提示', async () => {
    const s0 = qStep({ 'X-Extra': '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    // 没有执行人就是「未指定」,不是 X-Extra 里的制单人;提示列出这处引用
    expect(execValue(w)).toBe('')
    expect(execText(w, 'exec-extra')).toContain('请求头 X-Extra → p-creator-fin-order(参与者「creator」)')
    await execSelect(w).setValue('p:auditor')
    // X-Extra 有自己的用途:不动;显示的是选中的审核人(此前显示制单人)
    expect(s0.call?.headers).toEqual({
      'X-Extra': '${auth.p-creator-fin-order.token}', Authorization: '${auth.p-auditor-fin-order.token}' })
    expect(execValue(w)).toBe('p:auditor')
    expect(execText(w, 'exec-extra')).toContain('取数用的是执行人')
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'p-auditor-fin-order' })
    w.unmount()
  })

  it('P2-02 情况二:带空白的合法模板 ${ auth.… } 也认是执行人、选「未指定」也清得掉', async () => {
    const s0 = qStep({ Authorization: '${ auth.p-creator-fin-order.token }' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    expect(execValue(w)).toBe('p:creator')
    expect(execOptions(w)[0].text()).toBe('未指定(不带身份)')   // 不是「自带凭证」:它是控件管的模板行
    await execSelect(w).setValue('')
    expect(s0.call?.headers).toEqual({})                  // 此前留着
    expect(execValue(w)).toBe('')
    w.unmount()
  })

  it('要注入时既有的 Authorization 一并清(含手写的字面凭证),保证只有一行 —— 与「服务」下拉同一口径', async () => {
    const s0 = qStep({ authorization: 'Bearer old', 'X-Trace': 't1' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    expect(execOptions(w)[0].text()).toContain('自带凭证')
    await execSelect(w).setValue('p:creator')
    expect(s0.call?.headers).toEqual({
      Authorization: '${auth.p-creator-fin-order.token}', 'X-Trace': 't1' })
    w.unmount()
  })

  it('手写的字面凭证不归执行人管:首项如实写「自带凭证」,选「未指定」也不清它;取数沿用请求头里的引用', async () => {
    const s0 = qStep({ Authorization: 'Bearer ${auth.qa1.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    expect(execOptions(w)[0].text()).toContain('自带凭证')
    expect(execValue(w)).toBe('')
    await execSelect(w).setValue('')
    expect(s0.call?.headers).toEqual({ Authorization: 'Bearer ${auth.qa1.token}' })
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'qa1' })
    w.unmount()
  })

  it('Authorization 行的值还空着(刚加的行 / 只有空白)不算「自带凭证」:首项仍是「未指定(不带身份)」', async () => {
    const blanks: Record<string, string>[] = [{ Authorization: '' }, { authorization: '   ' }]
    for (const headers of blanks) {
      const s0 = qStep(headers)
      const w = mountCanvas({ steps: [s0], participants: [CREATOR] }).w
      await flushPromises()
      expect(execValue(w)).toBe('')
      expect(execOptions(w)[0].text()).toBe('未指定(不带身份)')
      expect(w.find('[data-testid="exec-extra"]').exists()).toBe(false)   // 没有身份引用,没什么可提示的
      w.unmount()
    }
  })

  it('「服务」下拉换服务:受管的 call.user 一并归一 —— 选中已登记条目 = 换成那个直接身份,切到未登记 = 不带身份', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service')] as never)
    const s0 = stepOn('fin-service', {}, 'query-qa')
    const w0 = mountCanvas({
      steps: [s0], services: { 'fin-service': 'https://a' },
      serviceScope: [{ service: 'fin-service' }, { service: 'fin-service', envId: 1 }],
    }).w
    await flushPromises()
    await w0.find('.svc-ref-select').setValue('fin-dev')
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    w0.unmount()

    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service')] as never)
    const s1 = stepOn('fin-dev', { Authorization: '${auth.fin-dev.token}' }, 'query-qa')
    const w1 = mountCanvas({
      steps: [s1], services: { 'fin-service': 'https://a' },
      serviceScope: [{ service: 'fin-service' }, { service: 'fin-service', envId: 1 }],
    }).w
    await flushPromises()
    await w1.find('.svc-ref-select').setValue('fin-service')
    expect(callUserOf(s1)).toBeUndefined()
    expect(s1.call?.headers).toEqual({})
    w1.unmount()
  })

  // ── 第十八轮评审:反向切换与跨服务标签 ─────────────────────────────
  /** 可取数的步骤(端点 ep-vs),服务任选 */
  const qStepOn = (service: string, headers: Record<string, string> = {}, user?: string) => {
    const s = stepOn(service, headers, user)
    s.endpoint = 'ep-vs'
    ;(s.call as unknown as Record<string, unknown>).view_hints = { endpoint_id: 'ep-vs' }
    return s
  }
  const KEEPER: ScenarioParticipant = {
    key: 'keeper', display: '仓管员', services: { 'fin-dev': 'p-keeper-fin-dev' },
  }

  it('十八轮 P1-01 情况一:call.user 引用的是参与者标签,选「直接身份」→ 不沿用标签;服务是已登记条目就用它', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service')] as never)
    const s0 = qStepOn('fin-dev', {}, 'p-keeper-fin-dev')
    const { w } = mountCanvas({ steps: [s0], participants: [KEEPER] })
    await flushPromises()
    expect(execValue(w)).toBe('p:keeper')
    await execSelect(w).setValue('__direct__')
    // 此前:call.user 被当成直接身份沿用 —— 界面说切到了直接身份,步骤里留着
    // 参与者的标签、请求头是空的,取数仍用参与者
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(execValue(w)).toBe('__direct__')
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'fin-dev' })
    w.unmount()
  })

  it('十八轮 P1-01 情况二:对不上(call.user 是参与者标签、请求头是直接身份)→ 选「直接身份」留直接身份;另一方向选参与者留参与者', async () => {
    // 直接身份 query-qa 是已登记的条目才沿用(第十九轮评审 P2-02:悬空的不沿用)
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases)
      .mockResolvedValueOnce([alias('query-qa', 'fin.order')] as never)
      .mockResolvedValueOnce([alias('query-qa', 'fin.order')] as never)
    const s0 = qStep({ Authorization: '${auth.query-qa.token}' }, 'p-creator-fin-order')
    const w0 = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] }).w
    await flushPromises()
    expect(execValue(w0)).toBe('__conflict__')
    await execSelect(w0).setValue('__direct__')
    // 此前:call.user 里的参与者被沿用,请求头里的直接身份反而被清掉,对不上的黄警消失、取数仍用参与者
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.query-qa.token}' })
    expect(execValue(w0)).toBe('__direct__')
    expect(w0.find('[data-testid="exec-warn"]').exists()).toBe(false)
    expect(await queryOnce(w0)).toMatchObject({ queryAlias: 'query-qa' })
    w0.unmount()

    const s1 = qStep({ Authorization: '${auth.query-qa.token}' }, 'p-creator-fin-order')
    const w1 = mountCanvas({ steps: [s1], participants: [CREATOR, AUDITOR] }).w
    await flushPromises()
    await execSelect(w1).setValue('p:creator')
    // 反方向:直接身份清掉;参与者的标签本来就由 call.user 声明,留在原处、不另写请求头
    expect(s1.call?.headers).toEqual({})
    expect(callUserOf(s1)).toBe('p-creator-fin-order')
    expect(execValue(w1)).toBe('p:creator')
    expect(w1.find('[data-testid="exec-warn"]').exists()).toBe(false)
    expect(await queryOnce(w1)).toMatchObject({ queryAlias: 'p-creator-fin-order' })
    w1.unmount()
  })

  it('两处都是直接身份且不同:选「直接身份」沿用 call.user 里的(执行用户),请求头里的那个随之归一', async () => {
    // 两个都是已登记的条目(都可沿用)—— 取舍看的才是次序,不是「哪个可用」
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(
      [alias('query-qa', 'fin.order'), alias('qa9', 'fin.order')] as never)
    const s0 = qStep({ Authorization: '${auth.qa9.token}' }, 'query-qa')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    expect(execValue(w)).toBe('__conflict__')
    await execSelect(w).setValue('__direct__')
    expect(callUserOf(s0)).toBe('query-qa')
    expect(s0.call?.headers).toEqual({})
    expect(execValue(w)).toBe('__direct__')
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'query-qa' })
    w.unmount()
  })

  it('没有可用的直接身份(服务不是已登记条目):选「直接身份」不改数据、下拉回到原值,明说去「服务」里选登记条目', async () => {
    // 正带着参与者:不清掉它(选了直接身份却静默变成不带身份,也是换了身份),也不落到直接身份
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    await execSelect(w).setValue('__direct__')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-creator-fin-order.token}' })
    expect(execValue(w)).toBe('p:creator')
    expect((execSelect(w).element as HTMLSelectElement).value).toBe('p:creator')
    expect(execText(w, 'exec-direct-hint')).toContain('在上方「服务」里选一个已登记的条目')
    expect(execText(w, 'exec-direct-hint')).toContain('fin.order')
    expect(w.find('[data-testid="exec-warn"]').exists()).toBe(false)   // 这是去处提示,不是黄警
    // 提示已经在了再选一次「直接身份」:界面态没有变化、不会重渲染,下拉也要拨回当前值
    await execSelect(w).setValue('__direct__')
    expect((execSelect(w).element as HTMLSelectElement).value).toBe('p:creator')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-creator-fin-order.token}' })
    // 另选了执行人(另一个参与者):提示收起
    await execSelect(w).setValue('p:auditor')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-auditor-fin-order.token}' })
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    // 再选「直接身份」(还是没有可用的):提示再出现;改选「未指定」才收起
    await execSelect(w).setValue('__direct__')
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(true)
    expect(execValue(w)).toBe('p:auditor')
    await execSelect(w).setValue('')
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()

    // 本来就没有执行人:此前选了没有任何反应(下拉弹回「未指定」),现在说清为什么
    const s1 = qStep()
    const s2 = qStep()
    const w1 = mountCanvas({ steps: [s1, s2], participants: [CREATOR] }).w
    await flushPromises()
    await execSelect(w1).setValue('__direct__')
    expect(execText(w1, 'exec-direct-hint')).toContain('在上方「服务」里选一个已登记的条目')
    expect(execValue(w1)).toBe('')
    // 提示只属于当时那一步的选择:换了步骤就收起,回来也不重现
    const vm = w1.findComponent(CaseComposerCanvas).vm as unknown as { activeStepIdx: number }
    vm.activeStepIdx = 1
    await flushPromises()
    expect(w1.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    vm.activeStepIdx = 0
    await flushPromises()
    expect(w1.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w1.unmount()
  })

  it('提示之后在「服务」里选了已登记条目 → 它就是执行人,提示消失', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service')] as never)
    const s0 = qStepOn('fin-service')
    const w = mountCanvas({
      steps: [s0], services: { 'fin-service': 'https://a' },
      serviceScope: [{ service: 'fin-service' }, { service: 'fin-service', envId: 1 }],
    }).w
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    expect(execText(w, 'exec-direct-hint')).toContain('fin-service')
    expect(s0.call?.headers).toEqual({})
    await w.find('.svc-ref-select').setValue('fin-dev')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(execValue(w)).toBe('__direct__')
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('十八轮 P2-01:引用的是同一参与者在别的服务上的标签 → 下拉明示、黄警点名两个服务、取数不发;重选该参与者即改用本步骤服务上的标签', async () => {
    const s0 = qStep({
      Authorization: '${auth.p-auditor-fin-audit.token}', 'X-Extra': '${auth.qa9.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    // 此前:显示「审核人」、没有黄警、取数把 fin.audit 上的标签发了出去,到保存才被拒
    expect(execValue(w)).toBe('p:auditor~')
    const rebind = execOptions(w).filter((o) => (o.element as HTMLOptionElement).value === 'p:auditor~')
    expect(rebind).toHaveLength(1)
    expect(rebind[0].text()).toContain('服务 fin.audit 上的标签')
    const warn = execText(w, 'exec-warn')
    expect(warn).toContain('p-auditor-fin-audit')
    expect(warn).toContain('fin.audit')
    expect(warn).toContain('fin.order')
    expect(warn).toContain('p-auditor-fin-order')
    expect(warn).toContain('participant_service_mismatch')
    expect(warn).toContain('重新选「审核人」即改用本步骤服务上的标签')
    // 别处引用照旧列出来,但取数是被拦的 —— 不说「取数用的是执行人」
    expect(execText(w, 'exec-extra')).toContain('请求头 X-Extra → qa9')
    expect(execText(w, 'exec-extra')).not.toContain('取数用的是执行人')
    expect(await queryOnce(w)).toBeUndefined()
    const err = w.find('.vsp-error-msg').text()
    expect(err).toContain('participant_service_mismatch')
    expect(err).toContain('服务 fin.audit 上的标签')            // 弹层里说的是黄警那句话,不只有码
    expect(err).toContain('保存会被拒')
    // 「审核人」这一项照常在列:选它 = 改用它在 fin.order 上的标签
    await execSelect(w).setValue('p:auditor')
    expect(s0.call?.headers).toEqual({
      'X-Extra': '${auth.qa9.token}', Authorization: '${auth.p-auditor-fin-order.token}' })
    expect(execValue(w)).toBe('p:auditor')
    expect(w.find('[data-testid="exec-warn"]').exists()).toBe(false)
    expect(execText(w, 'exec-extra')).toContain('取数用的是执行人')
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'p-auditor-fin-order' })
    w.unmount()
  })

  it('参与者没在本步骤的服务上声明(存量手改):取数同样不发(此前把别的服务上的标签发了出去)', async () => {
    const s0 = qStepOn('fin.pay', { Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    expect(execValue(w)).toBe('p:creator')
    expect(execText(w, 'exec-warn')).toContain('fin.order')
    expect(execText(w, 'exec-warn')).toContain('fin.pay')
    expect(await queryOnce(w)).toBeUndefined()
    const err = w.find('.vsp-error-msg').text()
    expect(err).toContain('服务 fin.order 上的标签')
    expect(err).toContain('跑在服务 fin.pay 上')
    w.unmount()
  })

  // ── 第十九轮评审:取数请求的生命周期与最终查询身份 ─────────────────
  /** 可由用例决定何时返回 / 抛错的 Promise */
  const deferred = <T,>() => {
    let resolve!: (v: T) => void
    let reject!: (e: unknown) => void
    const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
    return { promise, resolve, reject }
  }
  const rowsOf = (x: string) => ({
    view: 'v', rows: [{ x, nm: `${x}-nm` }], truncated: false,
    fetched_at: 'T', cached: false, stale: false,
  })

  it('十九轮 P1-01 情况一:旧身份的慢请求晚于新身份返回 —— 不盖掉新结果;选行写回的是当前执行人查到的数据', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const slow = deferred<ReturnType<typeof rowsOf>>()
    const fast = deferred<ReturnType<typeof rowsOf>>()
    vi.mocked(fetchQueryViewRows).mockReset()
      .mockImplementationOnce(() => slow.promise)     // 制单人:先发、后回
      .mockImplementationOnce(() => fast.promise)     // 审核人:后发、先回
    await w.find('.vs-query-btn').trigger('click')    // 制单人取数,请求未回
    await flushPromises()
    expect(vi.mocked(fetchQueryViewRows).mock.calls[0][1]).toMatchObject({ queryAlias: 'p-creator-fin-order' })
    await w.find('.vsp-close').trigger('click')       // 关弹窗
    await flushPromises()
    await execSelect(w).setValue('p:auditor')         // 换执行人
    await w.find('.vs-query-btn').trigger('click')    // 审核人重新取数
    await flushPromises()
    expect(vi.mocked(fetchQueryViewRows).mock.calls[1][1]).toMatchObject({ queryAlias: 'p-auditor-fin-order' })
    fast.resolve(rowsOf('auditor-row'))
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('auditor-row')
    slow.resolve(rowsOf('creator-row'))               // 制单人的旧请求这时才回
    await flushPromises()
    // 此前:行集被旧结果盖成 creator-row —— 执行人显示审核人,候选却是制单人查到的
    expect(w.findAll('tr.vsp-row')).toHaveLength(1)
    expect(w.find('tr.vsp-row').text()).toContain('auditor-row')
    expect(w.find('tr.vsp-row').text()).not.toContain('creator-row')
    await w.find('tr.vsp-row').trigger('click')
    expect(s0.request?.body).toMatchObject({ a: 'auditor-row' })   // 此前写进去的是 creator-row
    w.unmount()
  })

  it('旧请求先回、新请求还在路上:加载态不被旧请求收起,旧结果也不显示;旧请求的失败同样不算数', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const slow = deferred<ReturnType<typeof rowsOf>>()
    const fast = deferred<ReturnType<typeof rowsOf>>()
    vi.mocked(fetchQueryViewRows).mockReset()
      .mockImplementationOnce(() => slow.promise)
      .mockImplementationOnce(() => fast.promise)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    await w.find('.vsp-close').trigger('click')
    await flushPromises()
    await execSelect(w).setValue('p:auditor')
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    slow.reject(new Error('旧请求迟到的失败'))          // 旧请求以失败告终
    await flushPromises()
    expect(w.find('.vsp-empty').text()).toBe('加载中…')  // 此前:loading 被旧请求的 finally 收起
    expect(w.find('.vsp-error-msg').exists()).toBe(false)
    expect(fetchQueryViewRows).toHaveBeenCalledTimes(2)
    fast.resolve(rowsOf('auditor-row'))
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('auditor-row')
    w.unmount()
  })

  it('十九轮 P1-01 情况二:等本人账户池期间换了步骤 —— 不拿旧步骤的身份去配新步骤的下标,请求根本不发', async () => {
    const { listAll } = await import('@/api/auth_sessions')
    const pool = deferred<never[]>()
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const s1 = qStep({ Authorization: '${auth.p-auditor-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0, s1], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    vi.mocked(listAll).mockImplementationOnce(() => pool.promise)
    vi.mocked(fetchQueryViewRows).mockClear()
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()                               // 取数停在等账户池
    const vm = w.findComponent(CaseComposerCanvas).vm as unknown as { activeStepIdx: number }
    vm.activeStepIdx = 1                                // 第二步的执行人是审核人
    await flushPromises()
    pool.resolve([])
    await flushPromises()
    // 此前:发出 { stepIndex: 1, service: 'fin.order', queryAlias: 'p-creator-fin-order' }
    expect(fetchQueryViewRows).not.toHaveBeenCalled()
    w.unmount()
  })

  it('开弹窗要等视图索引:等的期间换了步骤 —— 不按旧步骤的分组开弹窗、不发请求', async () => {
    const { fetchQueryViewIndex } = await import('@/api/query-views')
    const idx = deferred<never[]>()
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const s1 = qStep({ Authorization: '${auth.p-auditor-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0, s1], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    vi.mocked(fetchQueryViewIndex).mockImplementationOnce(() => idx.promise)
    vi.mocked(fetchQueryViewRows).mockClear()
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    const vm = w.findComponent(CaseComposerCanvas).vm as unknown as { activeStepIdx: number }
    vm.activeStepIdx = 1
    await flushPromises()
    idx.resolve([])
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(false)
    expect(fetchQueryViewRows).not.toHaveBeenCalled()
    w.unmount()
  })

  it('候选取到之后这一步的执行人变了(弹窗还开着):候选立刻撤掉、提示重新取数;这一拍点下去的行也不写回', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rowsOf('creator-row'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('creator-row')
    // 这一步的执行人在弹窗开着时被换掉(父级回写 / 别的入口):手里的候选是旧身份取的
    await execSelect(w).setValue('p:auditor')
    await flushPromises()
    // 此前:候选照旧留在弹窗里,点了才写进去;现在换执行人这一下就撤掉并说明
    expect(w.find('tr.vsp-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    // 点击事件比重渲染先到(同一拍里已经点下去的那一行):选行前核对归属,照样不写回
    w.findComponent(ValueSourcePicker).vm.$emit('select', { x: 'creator-row', nm: 'creator-row-nm' })
    await flushPromises()
    expect(s0.request?.body ?? {}).toEqual({})          // 此前:旧身份查到的值写进了新身份的请求
    expect(w.find('.vsp-dialog').exists()).toBe(true)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    w.unmount()
  })

  it('在途的请求因为换了执行人而作废时弹窗还开着:说明原因,不留一个空白的加载态', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const pend = deferred<ReturnType<typeof rowsOf>>()
    vi.mocked(fetchQueryViewRows).mockReset().mockImplementationOnce(() => pend.promise)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(w.find('.vsp-empty').text()).toBe('加载中…')
    await execSelect(w).setValue('p:auditor')           // 换执行人(弹窗还开着)
    await flushPromises()
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    expect(w.find('.vsp-empty').exists()).toBe(false)
    w.unmount()
  })

  it('在途的请求因为换了步骤而作废时弹窗还开着:同样立刻说明原因(两步的执行人相同,不等那个请求自己回来)', async () => {
    // 两步的执行人相同:只认「取数身份变了」的监听不会响,必须是「换了步骤」这一下就作废
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const s1 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0, s1], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const pend = deferred<ReturnType<typeof rowsOf>>()
    vi.mocked(fetchQueryViewRows).mockReset().mockImplementationOnce(() => pend.promise)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    const vm = w.findComponent(CaseComposerCanvas).vm as unknown as { activeStepIdx: number }
    vm.activeStepIdx = 1
    await flushPromises()
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    expect(w.find('.vsp-empty').exists()).toBe(false)
    w.unmount()
  })

  it('候选取到之后换了步骤(两步的执行人相同,弹窗还开着):候选立刻撤掉、提示重新取数;上一步的行不写进这一步', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const s1 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0, s1], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rowsOf('row-s0'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('row-s0')
    const vm = w.findComponent(CaseComposerCanvas).vm as unknown as { activeStepIdx: number }
    vm.activeStepIdx = 1
    await flushPromises()
    expect(w.find('tr.vsp-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    // 同一拍里已经点下去的那一行:候选属于上一步,不写进这一步
    w.findComponent(ValueSourcePicker).vm.$emit('select', { x: 'row-s0', nm: 'row-s0-nm' })
    await flushPromises()
    expect(s1.request?.body ?? {}).toEqual({})
    expect(s0.request?.body ?? {}).toEqual({})
    w.unmount()
  })

  it('没有执行人、取数回退到请求头里第一个身份引用:它在途时变了 → 同样作废并说明', async () => {
    const s0 = qStep({ 'X-Extra': '${auth.qa1.token}', 'X-Other': '${auth.qa2.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const pend = deferred<ReturnType<typeof rowsOf>>()
    vi.mocked(fetchQueryViewRows).mockReset().mockImplementationOnce(() => pend.promise)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(vi.mocked(fetchQueryViewRows).mock.calls[0][1]).toMatchObject({ queryAlias: 'qa1' })
    // 第一个引用没了(就地改请求头):回退到的身份从 qa1 变成 qa2 —— 旧身份的在途请求作废
    const vm = w.findComponent(CaseComposerCanvas).vm as unknown as {
      local: Array<{ call?: { headers?: Record<string, unknown> } }>
    }
    delete vm.local[0].call!.headers!['X-Extra']
    await flushPromises()
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    expect(w.find('.vsp-empty').exists()).toBe(false)
    w.unmount()
  })

  it('十九轮 P2-01:没有执行人、手写请求头里是别的服务上的参与者标签 —— 黄警点名,取数不发', async () => {
    const variants: Array<Record<string, string>> = [
      { 'X-Extra': '${auth.p-auditor-fin-audit.token}' },
      { Authorization: 'Bearer ${auth.p-auditor-fin-audit.token}' },
    ]
    for (const headers of variants) {
      const s0 = qStep(headers)
      const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
      await flushPromises()
      expect(execValue(w)).toBe('')                       // 没有执行人
      // 此前:没有黄警;取数回退到「请求头里第一个身份引用」,把 fin.audit 上的标签发了出去
      const warn = execText(w, 'exec-warn')
      expect(warn).toContain('p-auditor-fin-audit')
      expect(warn).toContain('fin.audit')
      expect(warn).toContain('fin.order')
      expect(warn).toContain('p-auditor-fin-order')
      expect(warn).toContain('participant_service_mismatch')
      expect(warn).toContain('手写位置上的标签要自己改')
      // 别处引用那一行照旧列出来,但取数是被拦的 —— 不说「取数用请求头里第一个」
      expect(execText(w, 'exec-extra')).toContain('请求头')
      expect(execText(w, 'exec-extra')).not.toContain('取数用')
      expect(await queryOnce(w)).toBeUndefined()
      expect(w.find('.vsp-error-msg').text()).toContain('保存会被拒')
      w.unmount()
    }
  })

  it('执行人没问题、只是别的请求头里有跨服务标签:黄警照给(保存会被拒),取数照发 —— 校验的是最终实际使用的查询身份', async () => {
    const s0 = qStep({
      Authorization: '${auth.p-creator-fin-order.token}', 'X-Extra': '${auth.p-auditor-fin-audit.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    expect(execValue(w)).toBe('p:creator')
    const warn = execText(w, 'exec-warn')
    expect(warn).toContain('X-Extra')
    expect(warn).toContain('participant_service_mismatch')
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'p-creator-fin-order' })
    w.unmount()
  })

  it('十九轮 P2-02:对不上的两处里只有悬空的直接身份(没登记、也不是待保存的草稿),服务是已登记条目 → 用服务的条目,不沿用悬空的那一个', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service')] as never)
    const s0 = qStepOn('fin-dev', { Authorization: '${auth.missing-qa.token}' }, 'p-keeper-fin-dev')
    const { w } = mountCanvas({ steps: [s0], participants: [KEEPER] })
    await flushPromises()
    expect(execValue(w)).toBe('__conflict__')
    await execSelect(w).setValue('__direct__')
    // 此前:悬空的 missing-qa 被当成「已有的直接身份」沿用 —— 冲突消失了,取数用 missing-qa
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(execValue(w)).toBe('__direct__')
    expect(w.find('[data-testid="exec-warn"]').exists()).toBe(false)
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'fin-dev' })
    w.unmount()
  })

  it('只有悬空的直接身份、服务也不是已登记条目:不改数据,对不上的黄警还在,提示点名那个悬空的直接身份', async () => {
    const s0 = qStep({ Authorization: '${auth.missing-qa.token}' }, 'p-creator-fin-order')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    expect(execValue(w)).toBe('__conflict__')
    expect(callUserOf(s0)).toBe('p-creator-fin-order')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.missing-qa.token}' })
    expect(execText(w, 'exec-warn')).toContain('两处身份对不上')
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('missing-qa')
    expect(hint).toContain('不是已登记的条目')
    w.unmount()
  })

  it('待保存的身份草稿算可用的直接身份', async () => {
    const s0 = qStep({ Authorization: '${auth.draft-qa.token}' }, 'p-creator-fin-order')
    const { w } = mountCanvas({
      steps: [s0], participants: [CREATOR],
      authDrafts: [{ name: 'draft-qa', baseService: 'fin.order', envId: 1, username: 'u-draft' }],
    })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.draft-qa.token}' })
    expect(execValue(w)).toBe('__direct__')
    w.unmount()
  })

  it('十九轮 P3-01:注册表还没回来时选「直接身份」→ 只说正在确认,不下「不是已登记的条目」的结论;注册表回来后提示跟着变', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    const reg = deferred<never[]>()
    vi.mocked(listAllAliases).mockImplementationOnce(() => reg.promise)
    const s0 = qStepOn('fin-dev')                          // fin-dev 其实是已登记条目
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    // 此前:提示「服务 fin-dev 还不是已登记的条目」;注册表回来后这句还留着
    expect(execText(w, 'exec-direct-hint')).toContain('正在确认')
    expect(execText(w, 'exec-direct-hint')).not.toContain('还不是已登记的条目')
    reg.resolve([alias('fin-dev', 'fin-service')] as never)
    await flushPromises()
    expect(execText(w, 'exec-direct-hint')).not.toContain('还不是已登记的条目')
    expect(execText(w, 'exec-direct-hint')).toContain('再选一次')
    expect(s0.call?.headers).toEqual({})                   // 不替用户补做选择
    await execSelect(w).setValue('__direct__')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('注册表加载失败:提示说没取到、要去重试,不下「不是已登记的条目」的结论;重试成功后提示跟着变', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockRejectedValueOnce(new Error('boom'))
    const s0 = qStepOn('fin-dev')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('没取到')
    expect(hint).toContain('重试')
    expect(hint).not.toContain('还不是已登记的条目')
    const again = deferred<never[]>()
    vi.mocked(listAllAliases).mockImplementationOnce(() => again.promise)
    await w.find('[data-testid="registry-retry"]').trigger('click')
    await flushPromises()
    // 重试进行中同样只是「正在确认」:降级横幅已经收起,这一拍不能反过来下结论
    expect(execText(w, 'exec-direct-hint')).toContain('正在确认')
    expect(execText(w, 'exec-direct-hint')).not.toContain('还不是已登记的条目')
    again.resolve([alias('fin-dev', 'fin-service')] as never)
    await flushPromises()
    expect(execText(w, 'exec-direct-hint')).not.toContain('没取到')
    expect(execText(w, 'exec-direct-hint')).not.toContain('正在确认')
    expect(execText(w, 'exec-direct-hint')).toContain('再选一次')
    w.unmount()
  })

  it('注册表被截断(达到上限):提示说没法确认,不下「不是已登记的条目」的结论', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(
      Array.from({ length: 200 }, (_, i) => alias(`bulk-${i}`, 'fin-service')) as never)
    const s0 = qStepOn('fin-dev')
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('截断')
    expect(hint).not.toContain('还不是已登记的条目')
    w.unmount()
  })

  // ── 第二十轮评审:取数操作的全过程(从点按钮到选行)与没法确认的直接身份 ──
  /** 两个取数按钮各绑一个视图的步骤:$.a → v1(列 x)、$.b → v2(列 y) */
  const q2Step = (headers: Record<string, string> = {}) => {
    const s = stepOn('fin.order', headers)
    s.endpoint = 'ep-vs2'
    ;(s.call as unknown as Record<string, unknown>).view_hints = { endpoint_id: 'ep-vs2' }
    return s
  }
  /** 参数面视图的步骤(customer_list 无参、customer_part 带 customer_id) */
  const paramsStep = (user: string) => mkStep({
    endpoint: 'ep-vs-params',
    call: {
      kind: 'call', protocol: 'http', service: 'fin.order', method: 'POST', path: '/order',
      headers: { Authorization: `\${auth.${user}.token}` }, view_hints: { endpoint_id: 'ep-vs-params' },
    },
    request: { kind: 'request', body: {} },
  })
  const vmOf = (w: W) => w.findComponent(CaseComposerCanvas).vm as unknown as {
    activeStepIdx: number
    local: Array<{ call?: { user?: unknown; headers?: Record<string, unknown> } }>
  }
  const V2 = [{ name: 'v2', query_params: [] }] as never

  it('二十轮 P1-01 情况一:同一步骤连点两个取数按钮,先点的那个视图索引慢 —— 旧索引回来不再发起查询、不盖掉正在选的候选', async () => {
    const { fetchQueryViewIndex } = await import('@/api/query-views')
    const s0 = q2Step({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const slow = deferred<never[]>()
    vi.mocked(fetchQueryViewIndex).mockReset()
      .mockImplementationOnce(() => slow.promise)                 // 字段 a(v1):索引慢
      .mockResolvedValueOnce(V2)                                   // 字段 b(v2):索引快
    vi.mocked(fetchQueryViewRows).mockReset()
      .mockResolvedValueOnce({ ...rowsOf('v2'), rows: [{ x: 'v2-x', y: 'v2-y' }] })
      .mockResolvedValueOnce({ ...rowsOf('v1'), rows: [{ x: 'v1-x', y: 'v1-y' }] })
    await w.findAll('.vs-query-btn')[0].trigger('click')          // a:视图索引还没回来
    await w.findAll('.vs-query-btn')[1].trigger('click')          // b:索引先回 → 开弹窗、查 v2
    await flushPromises()
    expect(w.find('.vsp-dialog').text()).toContain('v2')
    expect(w.find('tr.vsp-row').text()).toContain('v2-y')
    slow.resolve([{ name: 'v1', query_params: [] }] as never)     // a 的索引这时才回
    await flushPromises()
    // 此前:按 v1 重新查询,行集被 v1 的数据盖掉 —— 标题还是 v2,用户在为 b 选,写进去的是 v1 的
    expect(fetchQueryViewRows).toHaveBeenCalledTimes(1)
    expect(w.find('tr.vsp-row').text()).toContain('v2-y')
    await w.find('tr.vsp-row').trigger('click')
    expect(s0.request?.body).toMatchObject({ b: 'v2-y' })
    w.unmount()
  })

  it('二十轮 P1-01 情况二:连点两个取数按钮,后点的先开弹窗;关掉弹窗、换了执行人之后先点的索引才回来 —— 弹窗不被重新打开,也不发请求', async () => {
    const { fetchQueryViewIndex } = await import('@/api/query-views')
    const s0 = q2Step({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const slow = deferred<never[]>()
    vi.mocked(fetchQueryViewIndex).mockReset()
      .mockImplementationOnce(() => slow.promise)
      .mockResolvedValueOnce(V2)
    vi.mocked(fetchQueryViewRows).mockReset()
      .mockResolvedValue({ ...rowsOf('v2'), rows: [{ x: 'v2-x', y: 'v2-y' }] })
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await w.findAll('.vs-query-btn')[1].trigger('click')
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(true)
    await w.find('.vsp-close').trigger('click')
    await flushPromises()
    await execSelect(w).setValue('p:auditor')
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(false)
    slow.resolve([{ name: 'v1', query_params: [] }] as never)
    await flushPromises()
    // 此前:已经关掉的弹窗被重新打开,还按刚切换的审核人身份把 v1 查了一遍
    expect(w.find('.vsp-dialog').exists()).toBe(false)
    expect(fetchQueryViewRows).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('二十轮 P2-01:参数填写阶段换了步骤 —— 参数面撤掉并说明原因;确认参数、选行都不再往新步骤上发、不写回', async () => {
    const { fetchQueryViewIndex } = await import('@/api/query-views')
    const s0 = paramsStep('p-creator-fin-order')
    const s1 = qStep({ Authorization: '${auth.p-auditor-fin-order.token}' })
    vi.mocked(fetchQueryViewIndex).mockResolvedValue([{ name: 'customer_part', query_params: ['customer_id'] }] as never)
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('OLD-EX'),
      rows: [{ 'handover_form.client_expand_id': 'OLD-EX', 'handover_form.client_expand_name': 'Old' }],
    })
    const { w } = mountCanvas({ steps: [s0, s1], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    await w.findAll('.vs-query-btn')[1].trigger('click')          // customer_part → 参数段
    await flushPromises()
    await w.find('.vsp-param-row input').setValue('C1')
    vmOf(w).activeStepIdx = 1                                     // 参数还没提交,换了步骤
    await flushPromises()
    // 此前:参数面原样留着;确认之后按新步骤的下标 + 新步骤的执行人查旧步骤的视图,选行写进新步骤
    expect(w.find('.vsp-param-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    w.findComponent(ValueSourcePicker).vm.$emit('query', { customer_id: 'C1' })
    await flushPromises()
    expect(fetchQueryViewRows).not.toHaveBeenCalled()
    w.findComponent(ValueSourcePicker).vm.$emit('select', {
      'handover_form.client_expand_id': 'OLD-EX', 'handover_form.client_expand_name': 'Old' })
    await flushPromises()
    expect(s1.request?.body ?? {}).toEqual({})
    expect(s0.request?.body ?? {}).toEqual({})
    w.unmount()
  })

  it('二十轮 P2-03:候选取到之后执行人变成「对不上」(第二处多了一个身份引用)—— 候选撤掉并说明;旧候选不再写回', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rowsOf('old'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('old')
    // 步骤数据被外部改了:call.user 多了一个审核人的引用(存量手改 / 父级回写)
    vmOf(w).local[0].call!.user = 'p-auditor-fin-order'
    await flushPromises()
    expect(execValue(w)).toBe('__conflict__')
    // 此前:取数身份比较的只是一个名字,冲突之后回退到请求头里第一个引用、名字没变 —— 候选留着,点了照样写回
    expect(w.find('tr.vsp-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    w.findComponent(ValueSourcePicker).vm.$emit('select', { x: 'old', nm: 'old-nm' })
    await flushPromises()
    expect(s0.request?.body ?? {}).toEqual({})
    w.unmount()
  })

  it('二十轮 P3-01:上一个视图留下「已截断 / 缓存副本 / 取数时间」之后换一个视图取数 —— 新查询在路上时这些提示不残留', async () => {
    const s0 = q2Step({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    const pend = deferred<ReturnType<typeof rowsOf>>()
    vi.mocked(fetchQueryViewRows).mockReset()
      .mockResolvedValueOnce({
        ...rowsOf('a1'), truncated: true, stale: true, fetched_at: '2026-12-20T10:00:00Z',
        rows: [{ x: 'a1', y: 'a1-y' }],
      })
      .mockImplementationOnce(() => pend.promise)
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    expect(w.find('.vsp-truncated').exists()).toBe(true)
    expect(w.find('.vsp-stale').exists()).toBe(true)
    expect(w.find('.vsp-meta').text()).toContain('10:00:00')
    await w.find('.vsp-close').trigger('click')
    await flushPromises()
    await w.findAll('.vs-query-btn')[1].trigger('click')          // 另一个视图,请求还没回
    await flushPromises()
    expect(w.find('.vsp-empty').text()).toBe('加载中…')
    // 此前:行集清了,上一视图的截断 / 缓存副本 / 取数时间还挂着 —— 像是这次查询已经失败
    expect(w.find('.vsp-truncated').exists()).toBe(false)
    expect(w.find('.vsp-stale').exists()).toBe(false)
    expect(w.find('.vsp-meta').exists()).toBe(false)
    w.unmount()
  })

  it('二十轮 P2-02:注册表被截断时,受管位置上「不在取到的那一页里」的直接身份先按名精确确认 —— 确认有的照常沿用,不被替换', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias(`bulk-${i}`, 'fin-service')),
    ] as never)
    vi.mocked(listAliases).mockResolvedValueOnce(
      { items: [alias('zz-query', 'fin-service')], total: 1, page: 1, pageSize: 200 } as never)
    const s0 = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s0], participants: [KEEPER] })
    await flushPromises()
    expect(execValue(w)).toBe('__conflict__')
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    // 此前:zz-query 不在第一页,被当成悬空引用,步骤的服务 fin-dev(在第一页)顶替了它
    // 按名确认走的是条目名精确过滤(不是子串模糊匹配的 q —— 第二十一轮评审 P2-03)
    expect(vi.mocked(listAliases).mock.calls[0][0]).toMatchObject({ alias: 'zz-query', page: 1 })
    expect(vi.mocked(listAliases).mock.calls[0][0]).not.toHaveProperty('q')
    expect(callUserOf(s0)).toBe('zz-query')
    expect(s0.call?.headers).toEqual({})
    expect(execValue(w)).toBe('__direct__')
    expect(await queryOnce(w)).toMatchObject({ queryAlias: 'zz-query' })
    w.unmount()
  })

  it('注册表被截断、按名精确确认「没有」:才算悬空,退到服务本身的条目(与不被截断时同一规则)', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias(`bulk-${i}`, 'fin-service')),
    ] as never)
    vi.mocked(listAliases).mockResolvedValueOnce({ items: [], total: 0, page: 1, pageSize: 200 } as never)
    const s0 = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s0], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(execValue(w)).toBe('__direct__')
    w.unmount()
  })

  it('注册表被截断、按名确认的读面回了别的名字(后端还不认精确过滤 —— 前端先于后端部署时就是这样):没法确认,不改数据', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias(`bulk-${i}`, 'fin-service')),
    ] as never)
    // 旧后端忽略 alias 参数,回的是没过滤的第一页(或模糊匹配的第一页):里面没有全名相同的
    vi.mocked(listAliases).mockResolvedValueOnce(
      { items: [alias('zz-query-2', 'fin-service')], total: 201, page: 1, pageSize: 200 } as never)
    const s0 = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s0], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    // 不能把「这一页里没有」当成「没有」—— 真实存在的身份不能被换掉
    expect(execValue(w)).toBe('__conflict__')
    expect(callUserOf(s0)).toBe('zz-query')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('没法确认')
    expect(hint).toContain('zz-query')
    w.unmount()
  })

  it('注册表被截断、按名确认还在路上:提示说正在按名确认;期间另选了执行人 —— 确认回来不盖掉后来的选择', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias(`bulk-${i}`, 'fin-service')),
    ] as never)
    const look = deferred<{ items: ReturnType<typeof alias>[]; total: number; page: number; pageSize: number }>()
    vi.mocked(listAliases).mockImplementationOnce(() => look.promise as never)
    const s0 = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s0], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(execText(w, 'exec-direct-hint')).toContain('正在按名确认')
    expect(execText(w, 'exec-direct-hint')).toContain('zz-query')
    expect(callUserOf(s0)).toBe('zz-query')                  // 确认之前不动数据
    await execSelect(w).setValue('p:keeper')                 // 等查询期间另选了执行人
    await flushPromises()
    expect(execValue(w)).toBe('p:keeper')
    look.resolve({ items: [alias('zz-query', 'fin-service')], total: 1, page: 1, pageSize: 200 })
    await flushPromises()
    expect(execValue(w)).toBe('p:keeper')                    // 不被确认结果盖掉
    expect(callUserOf(s0)).toBeUndefined()
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('注册表被截断、按名精确确认没查成:不改数据(真实存在的直接身份不能因为没在第一页就被换掉),提示点名它', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias(`bulk-${i}`, 'fin-service')),
    ] as never)
    vi.mocked(listAliases).mockRejectedValueOnce(new Error('boom'))
    const s0 = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s0], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(execValue(w)).toBe('__conflict__')
    expect(callUserOf(s0)).toBe('zz-query')
    expect(s0.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('没法确认')
    expect(hint).toContain('zz-query')
    expect(hint).not.toContain('还不是已登记的条目')
    w.unmount()
  })

  // 第二十一轮评审，覆盖视图索引等待期间仍能操作画布的情况
  it('取数期间删除目标行，前移的下一行不接收已删行的值', async () => {
    const s = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs-arr' },
      },
      request: { kind: 'request', body: {
        fees: [{ cost_id: 'A-0', note: 'A' }, { cost_id: 'B-0', note: 'B' }],
      } },
    })
    const { w } = mountCanvas([s])
    await flushPromises()
    const index = deferred<never[]>()
    vi.mocked(fetchQueryViewIndex).mockImplementationOnce(() => index.promise)
    vi.mocked(fetchQueryViewRows).mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'for-A', nm: 'r' }],
    })
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(false)
    await w.findAll('.arr-del')[0].trigger('click')
    await flushPromises()
    const remaining = { fees: [{ note: 'B', cost_id: 'B-0' }] }
    expect(s.request!.body).toMatchObject(remaining)
    index.resolve([])
    await flushPromises()
    if (w.find('tr.vsp-row').exists()) await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    w.unmount()
    expect(s.request!.body).toMatchObject(remaining)
  })

  it.each(['先', '后'])('连点 a 和 b，a 的索引%s返回时，b 仍可取数和刷新', async (order) => {
    const { w } = mountCanvas({ steps: [q2Step()] })
    await flushPromises()
    const a = deferred<never[]>()
    const b = deferred<never[]>()
    vi.mocked(fetchQueryViewIndex)
      .mockImplementationOnce(() => a.promise)
      .mockImplementationOnce(() => b.promise)
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ y: 'b-v2' }],
    })
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    await w.findAll('.vs-query-btn')[1].trigger('click')
    await flushPromises()
    if (order === '先') {
      a.resolve([])
      await flushPromises()
    }
    b.resolve([])
    await flushPromises()
    if (order === '后') {
      a.resolve([])
      await flushPromises()
    }
    expect(vi.mocked(fetchQueryViewRows).mock.calls.map(([v]) => v)).toEqual(['v2'])
    await w.find('.vsp-toolbar .vs-refresh').trigger('click')
    await flushPromises()
    expect(vi.mocked(fetchQueryViewRows).mock.calls.map(([v]) => v)).toEqual(['v2', 'v2'])
    expect(w.find('tr.vsp-row').text()).toContain('b-v2')
    w.unmount()
  })

  it('等账户池时关闭弹窗，账户池返回后不再发起取数', async () => {
    const { listAll } = await import('@/api/auth_sessions')
    const prep = deferred<never[]>()
    vi.mocked(listAll).mockImplementationOnce(() => prep.promise)
    vi.mocked(fetchQueryViewIndex).mockResolvedValueOnce([])
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rowsOf('value'))
    const { w } = mountCanvas({ steps: [qStep({}, 'p-creator-fin-order')], participants: [CREATOR] })
    await flushPromises()
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(fetchQueryViewRows).not.toHaveBeenCalled()
    await w.find('.vsp-close').trigger('click')
    await flushPromises()
    prep.resolve([])
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(false)
    w.unmount()
    expect(fetchQueryViewRows).not.toHaveBeenCalled()
  })

  it('换执行人使旧查询作废，旧查询的失败不覆盖重新取数提示', async () => {
    const req = deferred<ReturnType<typeof rowsOf>>()
    vi.mocked(fetchQueryViewIndex).mockResolvedValueOnce([])
    vi.mocked(fetchQueryViewRows).mockImplementationOnce(() => req.promise)
    const { w } = mountCanvas({ steps: [qStep({}, 'p-creator-fin-order')], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    await execSelect(w).setValue('p:auditor')
    await flushPromises()
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    req.reject(new Error('old-error'))
    await flushPromises()
    const message = w.find('.vsp-error-msg').text()
    w.unmount()
    expect(message).toContain('重新取数')
    expect(message).not.toContain('old-error')
  })

  it('按名检索的第二页才有同名身份，不得把原身份改写成服务名', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    const sorted = [
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 200 }, (_, i) =>
        alias('qa-' + String(i).padStart(3, '0') + '-zz-query', 'fin-service')),
      alias('zz-query', 'fin-service'),
    ]
    vi.mocked(listAllAliases).mockResolvedValueOnce(sorted.slice(0, 200))
    vi.mocked(listAliases).mockImplementation(async (opts) => {
      const matches = sorted.filter((a) => a.aliasName.includes(opts?.q ?? ''))
      const page = opts?.page ?? 1
      const pageSize = opts?.page_size ?? 200
      const offset = (page - 1) * pageSize
      return { items: matches.slice(offset, offset + pageSize), total: matches.length, page, pageSize }
    })
    const s = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    try {
      await flushPromises()
      expect(execValue(w)).toBe('__conflict__')
      await execSelect(w).setValue('__direct__')
      await flushPromises()
      expect(callUserOf(s)).toBe('zz-query')
      expect(s.call?.headers).not.toMatchObject({ Authorization: '${auth.fin-dev.token}' })
    } finally {
      vi.mocked(listAliases).mockReset()
      w.unmount()
    }
  })

  // ── 第二十一轮:取数锚点所在的数组行(评审只覆盖了「等索引期间删除」) ──
  /** 两行费用的步骤(端点 ep-vs-arr:$.fees[].cost_id 绑 v2) */
  const feesStep = () => mkStep({
    call: {
      kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
      headers: {}, view_hints: { endpoint_id: 'ep-vs-arr' },
    },
    request: { kind: 'request', body: {
      fees: [{ cost_id: 'A-0', note: 'A' }, { cost_id: 'B-0', note: 'B' }],
    } },
  })
  const feesOf = (w: W) =>
    (vmOf(w).local[0] as unknown as { request: { body: { fees: Array<Record<string, unknown>> } } }).request.body.fees
  /** 第一行 A 的 cost_id 取数,候选到位 */
  const openForFirstFee = async (s: StepView) => {
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'for-A', nm: 'r' }],
    })
    const { w } = mountCanvas([s])
    await flushPromises()
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('for-A')
    return w
  }

  it('候选已在弹窗里时那一行被删除(外部回写):候选立刻撤掉并说明;为 A 查的候选不写进顶上来的 B', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    await w.findAll('.arr-del')[0].trigger('click')          // A 被删,B 顶上来
    await flushPromises()
    // 此前:步骤、执行人、序号都没变,所有核对通过
    expect(w.find('tr.vsp-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    w.findComponent(ValueSourcePicker).vm.$emit('select', { cid: 'for-A', nm: 'r' })
    await flushPromises()
    expect(s.request!.body).toMatchObject({ fees: [{ note: 'B', cost_id: 'B-0' }] })
    w.unmount()
  })

  it('候选已在弹窗里时数组前面插入了一行:同一下标换成了另一行 → 作废;旧候选不写', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    feesOf(w).unshift({ cost_id: 'C-0', note: 'C' })
    await flushPromises()
    expect(w.find('tr.vsp-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    w.findComponent(ValueSourcePicker).vm.$emit('select', { cid: 'for-A', nm: 'r' })
    await flushPromises()
    expect(s.request!.body).toMatchObject({
      fees: [{ cost_id: 'C-0' }, { cost_id: 'A-0' }, { cost_id: 'B-0' }],
    })
    w.unmount()
  })

  it('候选已在弹窗里时两行对调(重排):长度没变,那一行换了 → 同样作废', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    const fees = feesOf(w)
    fees.push(fees.shift()!)                                 // [A, B] → [B, A]
    await flushPromises()
    expect(w.find('tr.vsp-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    w.findComponent(ValueSourcePicker).vm.$emit('select', { cid: 'for-A', nm: 'r' })
    await flushPromises()
    expect(s.request!.body).toMatchObject({ fees: [{ cost_id: 'B-0' }, { cost_id: 'A-0' }] })
    w.unmount()
  })

  it('候选已在弹窗里时只是行里的字段变了(还是那一行):候选照旧可选,写回的还是那一行', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    feesOf(w)[0]!.note = 'A-edited'
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('for-A')
    await w.find('tr.vsp-row').trigger('click')
    expect(s.request!.body).toMatchObject({
      fees: [{ cost_id: 'for-A', note: 'A-edited' }, { cost_id: 'B-0' }],
    })
    w.unmount()
  })

  it('数组换了一份浅拷贝(那一行还是同一个对象):只比长度与那一行、不比数组本身 —— 候选照旧可选,写回的还是那一行', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    const step0 = vmOf(w).local[0] as unknown as {
      request: { body: { fees: Array<Record<string, unknown>> } }
    }
    step0.request.body.fees = [...step0.request.body.fees]
    await flushPromises()
    expect(w.find('.vsp-error-msg').exists()).toBe(false)
    expect(w.find('tr.vsp-row').text()).toContain('for-A')
    await w.find('tr.vsp-row').trigger('click')
    expect(s.request!.body).toMatchObject({
      fees: [{ cost_id: 'for-A', note: 'A' }, { cost_id: 'B-0' }],
    })
    w.unmount()
  })

  it('数组后面追加了一行:长度变了 —— 按保守做法同样作废(原始值数组没有行对象可比,后面的增删一并要求重新取数)', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    feesOf(w).push({ cost_id: 'C-0', note: 'C' })
    await flushPromises()
    expect(w.find('tr.vsp-row').exists()).toBe(false)
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    w.unmount()
  })

  it('换一行再取数是另一次操作:锚点换了不触发作废(弹窗照常开、候选写回的是新锚点那一行)', async () => {
    const s = feesStep()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'for-B', nm: 'r' }],
    })
    const { w } = mountCanvas([s])
    await flushPromises()
    await w.findAll('.vs-query-btn')[0].trigger('click')     // 第一行 A
    await flushPromises()
    await w.find('.vsp-close').trigger('click')
    await flushPromises()
    await w.findAll('.vs-query-btn')[1].trigger('click')     // 第二行 B:锚点换了一行
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(true)
    expect(w.find('.vsp-error-msg').exists()).toBe(false)
    await w.find('tr.vsp-row').trigger('click')
    expect(s.request!.body).toMatchObject({
      fees: [{ cost_id: 'A-0' }, { cost_id: 'for-B', note: 'B' }],
    })
    w.unmount()
  })

  it('非数组字段取数:没有数组行可比,步骤与身份不变时不受数组增删的影响', async () => {
    const s0 = qStep({ Authorization: '${auth.p-creator-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], participants: [CREATOR, AUDITOR] })
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rowsOf('flat'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(w.find('tr.vsp-row').text()).toContain('flat')
    w.unmount()
  })

  it('二十二轮 等索引期间换到另一服务，两边均未指定执行人，旧操作不能借用新服务发起取数', async () => {
    const { listAllAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-qa', 'fin.order'), alias('other-qa', 'other'),
    ])
    const s = qStep()
    const { w } = mountCanvas({
      steps: [s], scenarioId: 'sc-review', serviceScope: [{ service: 'fin.order' }, { service: 'other' }],
    })
    await flushPromises()
    const index = deferred<never[]>()
    vi.mocked(fetchQueryViewIndex).mockImplementationOnce(() => index.promise)
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rowsOf('other-value'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(false)
    await w.find('.svc-ref-select').setValue('other')
    await flushPromises()
    expect(s.call?.service).toBe('other')
    index.resolve([])
    await flushPromises()
    if (w.find('tr.vsp-row').exists()) await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    w.unmount()
    expect(fetchQueryViewRows).not.toHaveBeenCalled()
    expect(s.request?.body ?? {}).toEqual({})
  })

  it('二十二轮 删除已取数的行，来源徽标不得出现在前移的行上', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').text()).toContain('view:v2')
    await w.findAll('.arr-del')[0].trigger('click')
    await flushPromises()
    const kept = w.find('.vs-badge').exists()
    w.unmount()
    expect(s.request!.body).toMatchObject({ fees: [{ cost_id: 'B-0', note: 'B' }] })
    expect(kept).toBe(false)
  })

  it('二十二轮 不同步骤的同名字段不能共用取数来源徽标', async () => {
    const { w } = mountCanvas({ steps: [qStep(), qStep()] })
    await flushPromises()
    vi.mocked(fetchQueryViewIndex).mockResolvedValueOnce([])
    vi.mocked(fetchQueryViewRows).mockResolvedValue(rowsOf('from-step-1'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(true)
    await w.findAll('.step-row')[1].trigger('click')
    await flushPromises()
    expect(vmOf(w).activeStepIdx).toBe(1)
    const kept = w.find('.vs-badge').exists()
    w.unmount()
    expect(kept).toBe(false)
  })

  it('二十二轮 按名确认还在路上时手改 Authorization，确认结果不覆盖后来的编辑', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias('bulk-' + i, 'fin-service')),
    ])
    const look = deferred<Awaited<ReturnType<typeof listAliases>>>()
    vi.mocked(listAliases).mockImplementationOnce(() => look.promise)
    const s = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(execText(w, 'exec-direct-hint')).toContain('按名确认')
    const edited = 'Bearer ${auth.fin-dev.token}'
    await w.find('input.hdr-val').setValue(edited)
    await flushPromises()
    expect(s.call?.headers).toEqual({ Authorization: edited })
    look.resolve({ items: [alias('zz-query', 'fin-service')], total: 1, page: 1, pageSize: 200 })
    await flushPromises()
    w.unmount()
    expect(s.call?.headers).toEqual({ Authorization: edited })
  })

  // ── 第二十二轮:评审四条之外的边界(同一条规则的别的入口、对照) ──────
  it('二十二轮 等索引期间换到另一服务,请求头里手写的身份引用还在(取数身份的键没变):旧操作同样作废', async () => {
    const hand = 'Bearer ${auth.p-creator-fin-order.token}'
    const s = qStep({ Authorization: hand })
    const { w } = mountCanvas({
      steps: [s], scenarioId: 'sc-review', serviceScope: [{ service: 'fin.order' }, { service: 'other' }],
    })
    await flushPromises()
    const index = deferred<never[]>()
    vi.mocked(fetchQueryViewIndex).mockImplementationOnce(() => index.promise)
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(rowsOf('other-value'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    await w.find('.svc-ref-select').setValue('other')
    await flushPromises()
    expect(s.call?.headers).toEqual({ Authorization: hand })        // 手写的保留:取数身份的键没变
    index.resolve([])
    await flushPromises()
    expect(w.find('.vsp-dialog').exists()).toBe(false)
    expect(fetchQueryViewRows).not.toHaveBeenCalled()               // 此前:按新服务的身份去查
    w.unmount()
  })

  it('二十二轮 候选已在弹窗里时换了服务(外部回写):候选立刻撤掉并说明原因', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    ;(vmOf(w).local[0] as unknown as { call: { service: string } }).call.service = 'other'
    await flushPromises()
    expect(w.find('tr.vsp-row').exists()).toBe(false)             // 此前:步骤、身份的键都没变,候选留着
    expect(w.find('.vsp-error-msg').text()).toContain('服务')
    w.unmount()
  })

  it('二十二轮 换了服务的同一拍就点选(作废的监听还没来得及跑):选行前核对归属,不写', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    ;(vmOf(w).local[0] as unknown as { call: { service: string } }).call.service = 'other'
    w.findComponent(ValueSourcePicker).vm.$emit('select', { cid: 'for-A', nm: 'r' })
    await flushPromises()
    expect(s.request!.body).toMatchObject({ fees: [{ cost_id: 'A-0' }, { cost_id: 'B-0' }] })
    w.unmount()
  })

  /** 被截断的注册表 + 一条按名确认挂起:zz-query 不在取到的那一页里 */
  const pendingDirectConfirm = async (withScope: boolean) => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockClear().mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias('bulk-' + i, 'fin-service')),
    ])
    const look = deferred<Awaited<ReturnType<typeof listAliases>>>()
    vi.mocked(listAliases).mockClear().mockImplementationOnce(() => look.promise)
    const s = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({
      steps: [s], participants: [KEEPER],
      ...(withScope ? { serviceScope: [{ service: 'fin-dev' }, { service: 'other' }] } : {}),
    })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(execText(w, 'exec-direct-hint')).toContain('按名确认')
    const finish = async () => {
      look.resolve({ items: [alias('zz-query', 'fin-service')], total: 1, page: 1, pageSize: 200 })
      await flushPromises()
    }
    return { w, s, listAliases, finish }
  }

  it('二十二轮 按名确认还在路上时手改 Authorization:确认回来不盖掉后来的编辑,去处提示随之收起;确认结果照常记下 —— 再选一次即沿用,不重查', async () => {
    const { w, s, listAliases, finish } = await pendingDirectConfirm(false)
    const edited = 'Bearer ${auth.fin-dev.token}'
    await w.find('input.hdr-val').setValue(edited)
    await flushPromises()
    await finish()
    expect(s.call?.headers).toEqual({ Authorization: edited })       // 后来的编辑留着(此前:被删掉)
    expect(callUserOf(s)).toBe('zz-query')
    // 这一下选择的提示收起(没有提示时这个元素不渲染)
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    await execSelect(w).setValue('__direct__')                       // 用户重新选:才是新的选择
    await flushPromises()
    expect(listAliases).toHaveBeenCalledTimes(1)                      // 确认结果在缓存里,不重查
    expect(callUserOf(s)).toBe('zz-query')
    expect(s.call?.headers).toEqual({})                               // 这一次才归一到执行人
    w.unmount()
  })

  it('二十二轮 按名确认还在路上时改的是不归执行人管的请求头:确认回来照常做完这一下选择', async () => {
    const { w, s, finish } = await pendingDirectConfirm(false)
    ;(s.call?.headers as Record<string, string>)['X-Trace'] = 't1'
    await finish()
    expect(callUserOf(s)).toBe('zz-query')
    expect(s.call?.headers).toEqual({ 'X-Trace': 't1' })              // 受管的那一条归一;别处不动
    w.unmount()
  })

  it('二十二轮 按名确认还在路上时换了服务:确认回来不往下写(服务切换自己定的执行人不被盖),去处提示随之收起', async () => {
    const { w, s, finish } = await pendingDirectConfirm(true)
    await w.find('.svc-ref-select').setValue('other')
    await flushPromises()
    expect(s.call?.service).toBe('other')
    expect(callUserOf(s)).toBeUndefined()                             // 切到未登记的服务:执行人清空
    await finish()
    expect(callUserOf(s)).toBeUndefined()                             // 此前:提示还挂着,像是那一下选择还没完
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('二十二轮 按名确认还在路上时服务被外部改了(受管的几处没动):快照里的服务对不上,确认回来不往下写', async () => {
    const { w, s, finish } = await pendingDirectConfirm(false)
    ;(vmOf(w).local[0] as unknown as { call: { service: string } }).call.service = 'other'
    await flushPromises()
    await finish()
    expect(s.call?.service).toBe('other')
    expect(callUserOf(s)).toBe('zz-query')
    // 此前:照常做完这一下选择,请求头被归一(删掉)
    expect(s.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('二十二轮 已取数的行里经表单改了别的字段(还是那一行):徽标照旧;切到别的步骤再切回来:徽标还在', async () => {
    const s = feesStep()
    const other = feesStep()
    const { w } = mountCanvas([s, other])
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'for-A', nm: 'r' }],
    })
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').text()).toContain('view:v2')
    await w.findAll('.field-control input.ctl')[1].setValue('A-edited')   // 第一行的 note
    await flushPromises()
    expect(s.request!.body).toMatchObject({
      fees: [{ cost_id: 'for-A', note: 'A-edited' }, { cost_id: 'B-0' }],
    })
    expect(w.find('.vs-badge').text()).toContain('view:v2')          // 还是那一行:徽标不丢
    await w.findAll('.step-row')[1].trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(false)                 // 第二步没有取过数
    await w.findAll('.step-row')[0].trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').text()).toContain('view:v2')          // 回到第一步:还在
    w.unmount()
  })

  it('二十二轮 已取数的行前面插入了一行:原位置上的行不显示别人的徽标;那一行回到原位置,徽标跟着回来', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').text()).toContain('view:v2')
    feesOf(w).unshift({ cost_id: 'C-0', note: 'C' })
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(false)                 // 下标 0 现在是 C
    feesOf(w).shift()                                                // 刚插的那行删掉:A 回到下标 0
    await flushPromises()
    expect(w.find('.vs-badge').text()).toContain('view:v2')
    w.unmount()
  })

  it('二十二轮 两次取数写回(第二行):第一行的徽标还在(写回时整份请求体换成克隆,已有的徽标重新锚到新的行对象上)', async () => {
    const s = feesStep()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'for-A', nm: 'r' }],
    })
    const { w } = mountCanvas([s])
    await flushPromises()
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.findAll('.vs-badge')).toHaveLength(1)
    vi.mocked(fetchQueryViewRows).mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'for-B', nm: 'r' }],
    })
    await w.findAll('.vs-query-btn')[1].trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(s.request!.body).toMatchObject({ fees: [{ cost_id: 'for-A' }, { cost_id: 'for-B' }] })
    expect(w.findAll('.vs-badge')).toHaveLength(2)                 // 此前(只按路径记时)也在;按行锚定后也要在
    // 第一行删掉:顶上来的第二行不继承第一行的徽标;它自己的徽标按路径记,不跟着行走
    await w.findAll('.arr-del')[0].trigger('click')
    await flushPromises()
    expect(w.findAll('.vs-badge')).toHaveLength(0)
    w.unmount()
  })

  it('二十二轮 行删掉之后才再取数:早已不在的那一行的徽标不借着这一次写回复活到顶替的行上', async () => {
    const s = feesStep()
    const { w } = mountCanvas([s])
    await flushPromises()
    feesOf(w).push({ cost_id: 'C-0', note: 'C' })                 // 三行 A、B、C
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'for-B', nm: 'r' }],
    })
    await w.findAll('.vs-query-btn')[1].trigger('click')          // 第二行 B
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.findAll('.vs-badge')).toHaveLength(1)
    await w.findAll('.arr-del')[0].trigger('click')                // A 删掉:B、C 前移
    await flushPromises()
    expect(w.findAll('.vs-badge')).toHaveLength(0)
    vi.mocked(fetchQueryViewRows).mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 'again', nm: 'r' }],
    })
    await w.findAll('.vs-query-btn')[0].trigger('click')          // 现在的第一行(B)
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.findAll('.vs-badge')).toHaveLength(1)                 // 只有 B 这一次的;C 那一行没有
    w.unmount()
  })

  it('二十二轮 在第二步取数:徽标只记在第二步(第一步的同路径字段不显示;回到第二步还在)', async () => {
    const { w } = mountCanvas({ steps: [qStep(), qStep()] })
    await flushPromises()
    await w.findAll('.step-row')[1].trigger('click')
    await flushPromises()
    vi.mocked(fetchQueryViewIndex).mockResolvedValueOnce([])
    vi.mocked(fetchQueryViewRows).mockResolvedValue(rowsOf('from-step-2'))
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(true)
    await w.findAll('.step-row')[0].trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(false)              // 第一步没有取过数
    await w.findAll('.step-row')[1].trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(true)
    w.unmount()
  })

  it.each(['先', '后'])('二十三轮 连续确认两个直接身份，旧查询%s返回时仍按第二次选择完成', async (order) => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias('bulk-' + i, 'fin-service')),
    ])
    const first = deferred<Awaited<ReturnType<typeof listAliases>>>()
    const second = deferred<Awaited<ReturnType<typeof listAliases>>>()
    const page = (name: string) => ({
      items: [alias(name, 'fin-service')], total: 1, page: 1, pageSize: 200,
    })
    vi.mocked(listAliases).mockClear()
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise)
    const s = qStepOn('fin-dev', { Authorization: '${auth.zz-first.token}' }, 'p-keeper-fin-dev')
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    try {
      await flushPromises()
      await execSelect(w).setValue('__direct__')
      await flushPromises()
      await w.find('input.hdr-val').setValue('${auth.zz-second.token}')
      await flushPromises()
      await execSelect(w).setValue('__direct__')
      await flushPromises()
      expect(vi.mocked(listAliases).mock.calls.map(([p]) => p?.alias)).toEqual(['zz-first', 'zz-second'])
      if (order === '先') {
        first.resolve(page('zz-first'))
        await flushPromises()
      }
      second.resolve(page('zz-second'))
      await flushPromises()
      if (order === '后') {
        first.resolve(page('zz-first'))
        await flushPromises()
      }
      expect(execValue(w)).toBe('__direct__')
      expect(callUserOf(s)).toBeUndefined()
      expect(s.call?.headers).toEqual({ Authorization: '${auth.zz-second.token}' })
      expect(await queryOnce(w)).toMatchObject({ queryAlias: 'zz-second' })
    } finally {
      w.unmount()
    }
  })

  it('二十三轮 手动改写已取数的字段值后，不再显示原查询的来源徽标', async () => {
    const s = feesStep()
    const w = await openForFirstFee(s)
    try {
      await w.find('tr.vsp-row').trigger('click')
      await flushPromises()
      expect(w.find('.vs-badge').text()).toContain('view:v2')
      await w.findAll('.field-control input.ctl')[0].setValue('manual-fee')
      await flushPromises()
      expect(s.request!.body).toMatchObject({ fees: [{ cost_id: 'manual-fee' }, { cost_id: 'B-0' }] })
      expect(w.find('.vs-badge').exists()).toBe(false)
    } finally {
      w.unmount()
    }
  })

  // ── 第二十三轮:评审三条之外的边界(把两个守卫分开验、对照) ──────────
  it('二十三轮 连续两次选择「直接身份」(中间什么都没改),旧查询先返回:不收走后来那次的「正在按名确认」,也不替它写回;后一次回来才做完', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockClear().mockResolvedValueOnce([
      alias('fin-dev', 'fin-service'),
      ...Array.from({ length: 199 }, (_, i) => alias('bulk-' + i, 'fin-service')),
    ])
    const first = deferred<Awaited<ReturnType<typeof listAliases>>>()
    const second = deferred<Awaited<ReturnType<typeof listAliases>>>()
    const page = { items: [alias('zz-query', 'fin-service')], total: 1, page: 1, pageSize: 200 }
    vi.mocked(listAliases).mockClear()
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise)
    const s = qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    await execSelect(w).setValue('__direct__')                 // 又选了一次(下拉已弹回原值)
    await flushPromises()
    expect(vi.mocked(listAliases).mock.calls.map(([p]) => p?.alias)).toEqual(['zz-query', 'zz-query'])
    first.resolve(page)
    await flushPromises()
    // 此前:旧的那次按自己的结论收场 —— 收掉「正在按名确认」;快照没变时还直接写回
    const hint = w.find('[data-testid="exec-direct-hint"]')
    expect(hint.exists() ? hint.text() : '').toContain('正在按名确认 zz-query')
    expect(execValue(w)).toBe('__conflict__')
    second.resolve(page)
    await flushPromises()
    expect(execValue(w)).toBe('__direct__')
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('二十三轮 查询写进的是数字:表单里改成同样的字面(42 → \'42\')徽标还在;改成别的值就不在;改回原来的值徽标回来', async () => {
    const s = feesStep()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), view: 'v2', rows: [{ cid: 42, nm: 'r' }],
    })
    const { w } = mountCanvas([s])
    await flushPromises()
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(s.request!.body).toMatchObject({ fees: [{ cost_id: 42 }, { cost_id: 'B-0' }] })
    expect(w.find('.vs-badge').exists()).toBe(true)
    const costInput = () => w.findAll('.field-control input.ctl')[0]
    await costInput().setValue('42')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(true)            // 还是那个值
    await costInput().setValue('43')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(false)           // 手改成了别的值
    await costInput().setValue('42')
    await flushPromises()
    expect(w.find('.vs-badge').exists()).toBe(true)            // 又是当时写进来的那一个
    w.unmount()
  })

  it('二十三轮 重新取数:徽标的来源与取数时间跟着更新', async () => {
    const s = feesStep()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue({
      ...rowsOf('x'), fetched_at: 'T1', view: 'v2', rows: [{ cid: 'for-A', nm: 'r' }],
    })
    const { w } = mountCanvas([s])
    await flushPromises()
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').attributes('title')).toContain('fetched_at T1')
    vi.mocked(fetchQueryViewRows).mockResolvedValue({
      ...rowsOf('x'), fetched_at: 'T2', view: 'v2', rows: [{ cid: 'for-A2', nm: 'r' }],
    })
    await w.findAll('.vs-query-btn')[0].trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    expect(w.find('.vs-badge').attributes('title')).toContain('fetched_at T2')
    w.unmount()
  })

  // ── 前两步交付的阶段评审:两条 P2(按名确认的缓存、确认链走完) ──────────
  /** 被截断的注册表首页:200 条与用例无关的条目 —— fin-dev、zz-* 都不在其中 */
  const TRUNCATED_BULK = Array.from({ length: 200 }, (_, i) => alias(`bulk-${i}`, 'fin-service'))
  type AliasPage = Awaited<ReturnType<typeof aliasesApi.listAliases>>
  /** 按名精确确认的回包:有条目 → 有;null → 没有 */
  const pageOf = (name: string | null) => ({
    items: name ? [alias(name, 'fin-service')] : [], total: name ? 1 : 0, page: 1, pageSize: 200,
  }) as AliasPage
  /** 受管位置上只有一个直接身份(call.user → zz-query),整条模板的 Authorization 引用参与者标签 */
  const zzQueryStep = () => qStepOn('fin-dev', { Authorization: '${auth.p-keeper-fin-dev.token}' }, 'zz-query')
  const aliasAsked = (listAliases: typeof aliasesApi.listAliases) =>
    vi.mocked(listAliases).mock.calls.map(([p]) => p?.alias)

  it.each([
    { order: '先', first: true, second: false },
    { order: '后', first: true, second: false },
    { order: '先', first: false, second: true },
    { order: '后', first: false, second: true },
  ])('阶段评审 P2-01 同一个名字连续两次确认、结论不同(前一次「$first」、后一次「$second」):以最后一次为准 —— 前一次的查询$order返回也不翻盘', async ({ order, first, second }) => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service'), ...TRUNCATED_BULK.slice(0, 199)] as never)
    const a = deferred<AliasPage>()
    const b = deferred<AliasPage>()
    vi.mocked(listAliases).mockClear()
      .mockImplementationOnce(() => a.promise)
      .mockImplementationOnce(() => b.promise)
    const s = zzQueryStep()
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    try {
      await flushPromises()
      await execSelect(w).setValue('__direct__')
      await flushPromises()
      await execSelect(w).setValue('__direct__')                 // 什么都没改,又选了一次
      await flushPromises()
      expect(aliasAsked(listAliases)).toEqual(['zz-query', 'zz-query'])
      if (order === '先') { a.resolve(pageOf(first ? 'zz-query' : null)); await flushPromises() }
      b.resolve(pageOf(second ? 'zz-query' : null))
      await flushPromises()
      if (order === '后') { a.resolve(pageOf(first ? 'zz-query' : null)); await flushPromises() }
      // 后一次说「有」:沿用 zz-query;后一次说「没有」:它才算悬空,退到服务本身的条目
      const settled = () => {
        expect(execValue(w)).toBe('__direct__')
        if (second) {
          expect(callUserOf(s)).toBe('zz-query')
          expect(s.call?.headers).toEqual({})
        } else {
          expect(callUserOf(s)).toBeUndefined()
          expect(s.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
        }
      }
      settled()
      // 再选一次「直接身份」:结论已在缓存里,不再查,也不翻盘
      await execSelect(w).setValue('__direct__')
      expect(vi.mocked(listAliases).mock.calls).toHaveLength(2)
      settled()
      if (!second) {
        // 此前:两次的结论分别进了「有的」「没有的」两个集合,读取时「有」压过「没有」——
        // 前一次的查询后回来时把「有」留在了缓存里;用户再把这个名字写回去、选「直接身份」,
        // 就沿用了后一次已确认没有的名字
        await w.find('input.hdr-val').setValue('${auth.zz-query.token}')
        await flushPromises()
        await execSelect(w).setValue('__direct__')
        expect(vi.mocked(listAliases).mock.calls).toHaveLength(2)
        settled()
      }
    } finally {
      w.unmount()
    }
  })

  it('阶段评审 P2-01 按名确认还在路上时注册表重拉:旧结果不写进新缓存,提示不再说「正在按名确认」', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(TRUNCATED_BULK as never)
    const look = deferred<AliasPage>()
    vi.mocked(listAliases).mockClear().mockImplementationOnce(() => look.promise)
    const s = zzQueryStep()
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(execText(w, 'exec-direct-hint')).toContain('正在按名确认')
    // 注册表有了变化(store 的版本号加一 → 重拉);新的一份没被截断,里面只有 fin-dev
    vi.mocked(listAllAliases).mockResolvedValueOnce([alias('fin-dev', 'fin-service')] as never)
    useScenarioComposerStore().registryRev++
    await flushPromises()
    // 此前:重拉只清了缓存、没作废在途的确认 —— 过期的那一次收不了场,提示一直停在「正在按名确认」
    expect(execText(w, 'exec-direct-hint')).not.toContain('正在按名确认')
    look.resolve(pageOf('zz-query'))
    await flushPromises()
    // 此前:对着上一份注册表问来的「有」写进了新缓存 —— 再选一次就沿用了新注册表里没有的条目
    await execSelect(w).setValue('__direct__')
    expect(callUserOf(s)).toBeUndefined()
    expect(s.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(execValue(w)).toBe('__direct__')
    expect(vi.mocked(listAliases)).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('阶段评审 P2-02 受管位置上的身份确认「没有」、服务本身也不在取到的那一页里:同一下选择里接着确认服务本身的条目 —— 确认有就退到它', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(TRUNCATED_BULK as never)
    vi.mocked(listAliases).mockClear()
      .mockResolvedValueOnce(pageOf(null))
      .mockResolvedValueOnce(pageOf('fin-dev'))
    const s = zzQueryStep()
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    // 此前:确认完只重算一次 —— 重算里新冒出来的 fin-dev 停在「没法确认」,要用户再选一次才退过去
    expect(aliasAsked(listAliases)).toEqual(['zz-query', 'fin-dev'])
    expect(callUserOf(s)).toBeUndefined()
    expect(s.call?.headers).toEqual({ Authorization: '${auth.fin-dev.token}' })
    expect(execValue(w)).toBe('__direct__')
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('阶段评审 P2-02 确认链走到服务本身的条目、它也确认「没有」:才算没有可用的直接身份 —— 不改数据,提示把两处都点名', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(TRUNCATED_BULK as never)
    vi.mocked(listAliases).mockClear()
      .mockResolvedValueOnce(pageOf(null))
      .mockResolvedValueOnce(pageOf(null))
    const s = zzQueryStep()
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(aliasAsked(listAliases)).toEqual(['zz-query', 'fin-dev'])
    expect(callUserOf(s)).toBe('zz-query')
    expect(s.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('直接身份要用已登记的身份条目')
    expect(hint).toContain('zz-query')
    expect(hint).toContain('fin-dev')
    expect(hint).not.toContain('没法确认')
    expect(hint).not.toContain('正在按名确认')
    w.unmount()
  })

  it.each([
    ['没查成', () => Promise.reject(new Error('boom'))],
    ['回的不是精确过滤的结果', () => Promise.resolve({
      items: [alias('fin-dev-2', 'fin-service')], total: 201, page: 1, pageSize: 200 })],
  ] as const)('阶段评审 P2-02 确认链的第二跳%s:保持「没法确认」、不改数据', async (_label, second) => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(TRUNCATED_BULK as never)
    vi.mocked(listAliases).mockClear()
      .mockResolvedValueOnce(pageOf(null))
      .mockImplementationOnce(second)
    const s = zzQueryStep()
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(aliasAsked(listAliases)).toEqual(['zz-query', 'fin-dev'])
    expect(callUserOf(s)).toBe('zz-query')
    expect(s.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('没法确认')
    expect(hint).toContain('fin-dev')
    expect(hint).not.toContain('正在按名确认')
    w.unmount()
  })

  it('阶段评审 P2-02 确认链第二跳还在路上时另选了执行人:链停下 —— 第二跳回来不写回、不改数据', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(TRUNCATED_BULK as never)
    const second = deferred<AliasPage>()
    vi.mocked(listAliases).mockClear()
      .mockResolvedValueOnce(pageOf(null))
      .mockImplementationOnce(() => second.promise)
    const s = zzQueryStep()
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    expect(execText(w, 'exec-direct-hint')).toContain('正在按名确认 fin-dev')
    await execSelect(w).setValue('p:keeper')                    // 等第二跳时另选了执行人
    await flushPromises()
    second.resolve(pageOf('fin-dev'))
    await flushPromises()
    expect(execValue(w)).toBe('p:keeper')
    expect(callUserOf(s)).toBeUndefined()
    expect(s.call?.headers).toEqual({ Authorization: '${auth.p-keeper-fin-dev.token}' })
    expect(w.find('[data-testid="exec-direct-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('阶段评审 P2-02 一次操作里每个名字至多问一次:两处都没法确认、其中一处问过还是没法确认 —— 不再问,停在「没法确认」并点名它', async () => {
    const { listAllAliases, listAliases } = await import('@/api/service-aliases')
    vi.mocked(listAllAliases).mockResolvedValueOnce(TRUNCATED_BULK as never)
    vi.mocked(listAliases).mockClear()
      .mockRejectedValueOnce(new Error('boom'))
      .mockResolvedValueOnce(pageOf('zz-b'))
    // call.user 与整条模板的 Authorization 各引用一个不在首页里的名字;call.user 那一个没查成
    const s = qStepOn('fin-dev', { Authorization: '${auth.zz-b.token}' }, 'zz-a')
    const { w } = mountCanvas({ steps: [s], participants: [KEEPER] })
    await flushPromises()
    await execSelect(w).setValue('__direct__')
    await flushPromises()
    // 此前没有这个上限时,重算冒出来的还是 zz-a —— 会一直问下去
    expect(aliasAsked(listAliases)).toEqual(['zz-a', 'zz-b'])
    expect(callUserOf(s)).toBe('zz-a')
    expect(s.call?.headers).toEqual({ Authorization: '${auth.zz-b.token}' })
    const hint = execText(w, 'exec-direct-hint')
    expect(hint).toContain('没法确认')
    expect(hint).toContain('zz-a')
    expect(hint).not.toContain('正在按名确认')
    w.unmount()
  })
})

// ── headers 常用 key 下拉(默认配置头 + 可自行新增) ──────────────────
// 契约:header key 由裸 el-input 换为 el-select(filterable +
// allow-create)— 常用 key 下拉即选,自定义 key 仍可输入;
// 值仍走 updateHeaderKey 重命名,headers 对象形状不变。
describe('CaseComposerCanvas — headers 常用 key 下拉', () => {
  /** 挂载一个带单行 header 的 step,返回 wrapper + step 引用 */
  async function mountWithHeader() {
    const s0 = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: { 'X-Header': 'v' }, view_hints: { endpoint_id: 'ep-1' },
      },
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    return { w, step: s0 }
  }

  /** 定位 header key 输入(迁移后 Input+datalist;.hdr-key 落原生 input) */
  function findHeaderKeyInput(w: ReturnType<typeof mountCanvas>['w']) {
    return w.findAll('input.hdr-key').at(0)
  }

  it('H1: 预设含标准头与网关/链路追踪常用头(datalist 候选);改值即 key 重命名', async () => {
    const { w, step } = await mountWithHeader()
    const input = findHeaderKeyInput(w)
    expect(input).toBeTruthy()
    // datalist 候选 = COMMON_HEADER_KEYS(render 进 body)
    const opts = w.findAll('#canvas-header-keys option').map((o) => o.attributes('value'))
    expect(opts).toContain('Authorization')
    expect(opts).toContain('Content-Type')
    expect(opts).toContain('X-Request-ID')
    expect(opts).toContain('traceparent')
    // 改 key → 既有 value 保留,key 重命名(Input 的 update 管道)
    await input!.setValue('Authorization')
    await flush()
    expect((step.call ?? step.call ?? {} as any).headers).toEqual({ Authorization: 'v' })
    w.unmount()
  })

  it('H2: allow-create 等价 — 自定义 key 仍可自由输入(不锁死预设)', async () => {
    const { w, step } = await mountWithHeader()
    const input = findHeaderKeyInput(w)
    expect(input).toBeTruthy()
    await input!.setValue('X-Custom-Trace')
    await flush()
    expect((step.call ?? step.call ?? {} as any).headers).toEqual({ 'X-Custom-Trace': 'v' })
    w.unmount()
  })
})

describe('CaseComposerCanvas — B1 响应样本路径推断', () => {
  // spy 计数跨用例累积(无全局 restore)— 本 describe 每用例前清零
  beforeEach(() => {
    vi.mocked(resolveResponsePaths).mockClear()
  })

  /**
   * 痛点: 端点无 assertable_fields(未录响应模型)时按名匹配(respPathByName)静默
   * 兜底 $.data.<字段>,响应 data 为数组则丢 [0] 段(2026-08-28 用户
   * 踩坑 $.data.data[0].order_id → $.call.response.body.data.order_id)。
   * 正解: 粘真实响应样本 → plate resolve-paths 展开候选(数组天然
   * 出下标)→ 合入策略路径字段候选(scratch 域),点选即正确。
   */
  it('B1a: 粘贴样本 → 解析 → 候选含数组下标路径(scratch 域),与 assertable 联合', async () => {
    // 策略区 v-if="strategyKinds.length" — 基线 mock 返回空走降级 UI,
    // 本用例一次性给非空让策略卡渲染
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    vi.mocked(listStrategyKinds).mockResolvedValueOnce([
      { kind: 'extract', label: '从响应提取变量' },
      { kind: 'assertion', label: '断言' },
    ] as any)
    const extract = { kind: 'extract', target: 'order_id', expression: '' } as any
    const s0 = mkStep({ strategy: [extract] })
    const { w } = mountCanvas([s0])
    await flushPromises()

    // 展开样本折叠条 → 填样本 → 解析(mock 只回数组下标路径)
    await w.find('.sample-toggle').trigger('click')
    await w.find('.sample-input').setValue('{"code":0,"data":{"data":[{"order_id":"BL1"}]}}')
    vi.mocked(resolveResponsePaths).mockResolvedValueOnce([
      { path: "$.data['data'][0]['order_id']", depth: 4, extracted_by_default: false },
    ] as any)
    await w.find('.sample-parse').trigger('click')
    await flushPromises()
    expect(resolveResponsePaths).toHaveBeenCalledTimes(1)
    // 样本解析后的 body 对象直传(不是 JSON 字符串)
    expect((vi.mocked(resolveResponsePaths).mock.calls[0] as any[])[0]).toEqual({
      code: 0, data: { data: [{ order_id: 'BL1' }] },
    })

    // 展开策略卡 → expression 字段出现候选按钮 → 候选含 plate 域→scratch
    // 域转换后的数组下标路径,同时含 assertable 转换候选(联合)。
    // .cand-btn 会命中请求体字段的 fa-menu-btn(同名类)— 排除之
    await w.find('.sf-head').trigger('click')
    const candBtn = w.findAll('.cand-btn').find((b) => !b.classes().includes('fa-menu-btn'))
    expect(candBtn).toBeTruthy()
    await candBtn!.trigger('click')
    const items = w.findAll('.cand-item').map((b) => b.text())
    expect(items).toContain("$.call.response.body.data['data'][0]['order_id']")
    expect(items).toContain('$.call.response.body.data.orderId')
    w.unmount()
  })

  it('B1b: 非法 JSON → 提示且不调 API', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    vi.mocked(listStrategyKinds).mockResolvedValueOnce([
      { kind: 'extract', label: '从响应提取变量' },
    ] as any)
    const { w } = mountCanvas([mkStep()])
    await flushPromises()
    await w.find('.sample-toggle').trigger('click')
    await w.find('.sample-input').setValue('{not json')
    await w.find('.sample-parse').trigger('click')
    await flushPromises()
    expect(resolveResponsePaths).not.toHaveBeenCalled()
    expect(w.find('.sample-error').exists()).toBe(true)
    w.unmount()
  })
})

describe('CaseComposerCanvas — B1c 响应侧路径只信 plate 解析(不猜)', () => {
  /**
   * 统一原则(2026-09-05 域感知后限响应侧):respPathOf 的路径只信 plate —
   * 运行时样本(resolve-paths,数组下标天然正确)按字段名结尾优先,
   * 否则字段自身模板路径直转;请求侧断言(respPathByName)无命中返回 ''
   * (宁空勿错:兜底模板 $.data.<字段> 在数组响应上丢 [0] 段,静默错
   * 路径比空更糟)。
   */
  beforeEach(() => {
    vi.mocked(resolveResponsePaths).mockClear()
  })

  /** 切 Response 签(样本在策略区,两签共用;提取点在响应字段上) */
  async function toRespTab(w: ReturnType<typeof mountCanvas>['w']) {
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
  }

  it('B1c: 样本无同名字段 → 响应侧提取落自身模板路径(不硬贴样本)', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    vi.mocked(listStrategyKinds).mockResolvedValueOnce([
      { kind: 'extract', label: '从响应提取变量' },
    ] as any)
    const s0 = mkStep()
    const { w } = mountCanvas([s0])
    await flushPromises()
    // 解析样本(order_id 数组路径 — 与响应字段 orderId 名字不结尾匹配)
    await w.find('.sample-toggle').trigger('click')
    await w.find('.sample-input').setValue('{"data":{"data":[{"order_id":"BL1"}]}}')
    vi.mocked(resolveResponsePaths).mockResolvedValueOnce([
      { path: "$.data['data'][0]['order_id']", depth: 4, extracted_by_default: false },
    ] as any)
    await w.find('.sample-parse').trigger('click')
    await flushPromises()
    await toRespTab(w)
    // 点响应字段 orderId 的 ☰ → "提取该字段":样本名不中 → 自身模板路径
    await w.find('.io-card .fa-menu-btn').trigger('click')
    await flush()
    const item = w.findAll('.fa-item').find((b) => b.text().includes('提取该字段'))
    await item!.trigger('click')
    await flush()
    const ex = s0.strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex.expression).toBe('$.call.response.body.data.orderId')
    w.unmount()
  })

  it('B1d: 样本命中字段名结尾 → 直接用样本路径(数组下标)', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    vi.mocked(listStrategyKinds).mockResolvedValueOnce([
      { kind: 'extract', label: '从响应提取变量' },
    ] as any)
    // 响应字段 orderId;样本解析出 ['orderId'] 结尾的数组路径 → 样本优先
    const s0 = mkStep()
    const { w } = mountCanvas([s0])
    await flushPromises()
    await w.find('.sample-toggle').trigger('click')
    await w.find('.sample-input').setValue('{"data":{"items":[{"orderId":"O1"}]}}')
    vi.mocked(resolveResponsePaths).mockResolvedValueOnce([
      { path: "$.data['items'][0]['orderId']", depth: 4, extracted_by_default: false },
    ] as any)
    await w.find('.sample-parse').trigger('click')
    await flushPromises()
    await toRespTab(w)
    await w.find('.io-card .fa-menu-btn').trigger('click')
    await flush()
    const item = w.findAll('.fa-item').find((b) => b.text().includes('提取该字段'))
    await item!.trigger('click')
    await flush()
    const ex = s0.strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex.expression).toBe("$.call.response.body.data['items'][0]['orderId']")
    w.unmount()
  })

  it('B1e: 请求侧提取确定落 $.call.request.body.<深路径>;断言无响应命中 → target 空(不猜)', async () => {
    // ep-2 请求深叶 oid($.nested.oid):提取 = 请求体地址确定,无需匹配;
    // 断言 = 按名找响应位,assertable(mock 共用)= $.data.orderId/$.code
    // 不含 oid 也无样本 → ''(宁空勿错保留在断言名匹配)
    const s0 = mkStep({
      call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/x', headers: {}, view_hints: { endpoint_id: 'ep-2' } },
      request: { kind: 'request', body: { nested: { oid: '' } } },
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const exItem = w.findAll('.fa-item').find((b) => b.text().includes('提取该字段'))
    await exItem!.trigger('click')
    await flush()
    const ex = s0.strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex.expression).toBe('$.call.request.body.nested.oid')
    // 断言(菜单动作后已收,重开)
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const asItem = w.findAll('.fa-item').find((b) => b.text().includes('断言该字段'))
    await asItem!.trigger('click')
    await flush()
    const as = s0.strategy.find(
      (s: any) => s.kind === 'assertion' && s.target !== '$.call.response.status',
    ) as any
    expect(as.target).toBe('')
    w.unmount()
  })
})

describe('CaseComposerCanvas — description 取 plate(问题2)', () => {
  it('desc-1: 编辑页 description 展示 /full 的 description(老草稿显示侧自愈,非 step.description)', async () => {
    const { w } = mountCanvas([mkStep()])
    await flushPromises()
    // mkStep.description='test step' 是旧的 name 兜底;展示以 plate 事实源优先
    expect(w.find('.desc-readonly').text()).toBe('ep-1 plate 契约描述')
    w.unmount()
  })

  it('desc-2: 目录加入 → step.description 落 plate description(非 ep.name)', async () => {
    // catalog 列表走原生 fetch(绕 axios /api 前缀)→ stub
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ items: [{
        id: 'ep-d', system: 'fin', service: 'fin-service', name: '下单',
        description: '创建订单', call: { method: 'POST', path: '/o' },
      }] }),
    }))
    // ep-d 定向覆写(catalog 选中拉 /full 与 Canvas ensureEndpointFull 两拉都命中;
    // 不能用 Once — mount 时 ep-1 首拉就会消费掉共享 mock 的 Once 队列)
    const origImpl = vi.mocked(getFullEndpoint).getMockImplementation()!
    try {
      vi.mocked(getFullEndpoint).mockImplementation(async (endpointId: string) =>
        endpointId === 'ep-d'
          ? { id: 'ep-d', description: '创建订单', request: { declarations: [] }, responses: {} } as any
          : origImpl(endpointId))
      const updates: StepView[][] = []
      const orch = ref<Orchestration>(mkOrch(1))
      const inserter = useInsertTarget()
      const Parent = defineComponent({
        setup() {
          provide(INSERT_TARGET_KEY, inserter)
          normalizeStepAnchors([mkStep()] as any[])
          return () => h(CaseComposerCanvas, {
            steps: [mkStep()],
            orchestration: orch.value,
            'onUpdate:steps': (v: StepView[]) => { updates.push(v) },
            'onUpdate:orchestration': () => {},
          })
        },
      })
      const w = mount(Parent, { global: { plugins: [activePinia] } })
      await flushPromises()
      await w.find('.add-step').trigger('click')
      await flushPromises()
      // 树:catalog 自动展开首个 system → 点 service 展开 endpoints → 点 endpoint
      await w.find('.tree-service-node').trigger('click')
      await flushPromises()
      await w.find('.tree-endpoint-node').trigger('click')
      await flushPromises()
      const addBtn = w.findAll('button').find((b) => b.text().includes('加入编排画布'))
      expect(addBtn).toBeTruthy()
      await addBtn!.trigger('click')
      await flushPromises()
      await flush()
      const added = updates.at(-1)?.[1]
      expect(added).toBeTruthy()
      expect(added!.description).toBe('创建订单')
      expect(added!.call?.service).toBe('fin-service')
      w.unmount()
    } finally {
      vi.mocked(getFullEndpoint).mockImplementation(origImpl)
      vi.unstubAllGlobals()
    }
  })
})

describe('CaseComposerCanvas — 策略角标(需求1)', () => {
  it('B1: 策略命中字段 → 对应签页字段行显角标(extract/assertion→Response,assign→Request)', async () => {
    const s0 = mkStep({
      strategy: [
        { kind: 'extract', target: 'oid', expression: '$.call.response.body.data.orderId' } as any,
        { kind: 'assign', source: '$.oid', target: '$.call.request.body.orderId' } as any,
        { kind: 'assertion', target: '$.call.response.body.data.orderId', operator: 'exists', expected: null } as any,
      ],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    // request 签(默认):assign 角标挂 orderId 行;extract/assertion 不挂(响应侧)
    const reqTag = w.find('.field-label .strategy-tag')
    expect(reqTag.text()).toBe('assign')
    // response 签:extract + assertion 两枚角标(assign 不挂)
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    const respTags = w.findAll('.field-label .strategy-tag').map((b) => b.text()).sort()
    expect(respTags).toEqual(['assertion', 'extract'])
  })

  it('B2: 同 kind 两条 → 编号 extract_1/extract_2(数组序,不论是否命中字段)', async () => {
    const s0 = mkStep({
      strategy: [
        { kind: 'extract', target: 'a', expression: '$.call.response.body.data.orderId' } as any,
        { kind: 'extract', target: 'b', expression: '$.call.response.body.nowhere' } as any,
      ],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    // 命中字段的角标按数组序编号:第 1 条 extract → extract_1
    expect(w.find('.field-label .strategy-tag').text()).toBe('extract_1')
  })

  it('B3: plate 域旧格式 expression 兼容 — 老草稿 $.data.orderId 也命中', async () => {
    const s0 = mkStep({
      strategy: [{ kind: 'extract', target: 'oid', expression: '$.data.orderId' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    expect(w.find('.field-label .strategy-tag').text()).toBe('extract')
  })

  it('B4: 点击角标 → 滚动定位对应策略卡并展开 + flash;卡头显示编号', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([
      { kind: 'extract', label: '从响应提取' },
      { kind: 'assertion', label: '断言' },
      { kind: 'assign', label: '注入' },
    ])
    // jsdom 无 scrollIntoView → stub(记录调用)
    const origScroll = Element.prototype.scrollIntoView
    const scrolled: unknown[] = []
    Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this) }
    try {
      const s0 = mkStep({
        strategy: [
          { kind: 'extract', target: 'oid', expression: '$.call.response.body.data.orderId' } as any,
          { kind: 'extract', target: 'x', expression: '$.call.response.body.nowhere' } as any,
        ],
      })
      const { w } = mountCanvas([s0], 0, true)
      await flushPromises()
      const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
      await respTab.trigger('click')
      await flush()
      // 卡头编号:第 1/2 条 extract → extract_1/extract_2(与角标对应)
      const kindTags = w.findAll('.sf-kind').map((b) => b.text())
      expect(kindTags).toContain('extract_1')
      expect(kindTags).toContain('extract_2')
      // 点击角标 extract_1 → 定位 strategy-card-0:展开 + flash + scrollIntoView
      const tag = w.findAll('.field-label .strategy-tag').find((b) => b.text() === 'extract_1')!
      await tag.trigger('click')
      await flushPromises()
      const card = w.find('#strategy-card-0')
      expect(card.exists()).toBe(true)
      expect(card.classes()).toContain('sf-flash')
      expect(card.find('.sf-body').isVisible()).toBe(true)
      expect(scrolled.length).toBe(1)
      w.unmount()
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
      Element.prototype.scrollIntoView = origScroll
    }
  })

  it('B5: Request 签 assign 角标同样生效 — 点击跳转混合策略中的 assign 卡', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([
      { kind: 'extract', label: '从响应提取' },
      { kind: 'assign', label: '注入' },
    ])
    const origScroll = Element.prototype.scrollIntoView
    const scrolled: unknown[] = []
    Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this) }
    try {
      const s0 = mkStep({
        strategy: [
          { kind: 'extract', target: 'oid', expression: '$.call.response.body.data.orderId' } as any,
          { kind: 'assign', source: '$.oid', target: '$.call.request.body.orderId' } as any,
        ],
      })
      const { w } = mountCanvas([s0], 0, true)
      await flushPromises()
      // request 签为默认签:assign 角标直接可见(extract 是响应侧,不挂)
      const tag = w.find('.field-label .strategy-tag')
      expect(tag.text()).toBe('assign')
      // 卡头与角标同一标签(单条 assign → 裸 kind)
      expect(w.findAll('.sf-kind').map((b) => b.text())).toContain('assign')
      await tag.trigger('click')
      await flushPromises()
      const card = w.find('#strategy-card-1')   // 混合策略中 assign 是第 2 条
      expect(card.exists()).toBe(true)
      expect(card.classes()).toContain('sf-flash')
      expect(card.find('.sf-body').isVisible()).toBe(true)
      expect(scrolled.length).toBe(1)
      w.unmount()
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
      Element.prototype.scrollIntoView = origScroll
    }
  })
})

describe('CaseComposerCanvas — 动态注入只读态(assign 覆盖请求字段值)', () => {
  it('I1: assign 命中请求字段 → 值控件换只读提示条 + 原值兜底行;角标保留', async () => {
    const s0 = mkStep({
      strategy: [{ kind: 'assign', source: '$.oid', target: '$.call.request.body.orderId' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    // mkStep body orderId='ord-1':值控件被提示条代替,不再出值输入框
    expect(w.find('.ctl-injected').exists()).toBe(true)
    expect(w.text()).toContain('已使用动态策略注入')
    expect(w.find('.field-control input.ctl').exists()).toBe(false)
    expect(w.find('.ctl-injected').attributes('title')).toBe('$.oid → $.call.request.body.orderId')
    // 兜底行:原值 + continue 语义
    const fb = w.find('.injected-fallback')
    expect(fb.text()).toContain('ord-1')
    expect(fb.text()).toContain('continue')
    // assign 角标保留(跳转策略卡入口不因只读丢失)
    expect(w.find('.field-label .strategy-tag').text()).toBe('assign')
  })

  it('I2: 无 assign(extract 不锁请求值)→ 常规值控件', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 't', expression: '$.t' } as any] })
    const { w } = mountCanvas([s0])
    await flushPromises()
    expect(w.find('.ctl-injected').exists()).toBe(false)
    expect(w.find('.field-control input.ctl').exists()).toBe(true)
  })

  it('I3: 注入行 ☰ 菜单 — 引用/设为变量/注入禁用(写入必被覆盖),提取/断言可用', async () => {
    const s0 = mkStep({
      strategy: [{ kind: 'assign', source: '$.oid', target: '$.call.request.body.orderId' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const item = (label: string) => w.findAll('.fa-item').find((b) => b.text().includes(label))!
    expect((item('引用共享变量').element as HTMLButtonElement).disabled).toBe(true)
    expect((item('设为变量').element as HTMLButtonElement).disabled).toBe(true)
    expect((item('向该字段动态注入').element as HTMLButtonElement).disabled).toBe(true)
    expect((item('提取该字段').element as HTMLButtonElement).disabled).toBe(false)
    expect((item('断言该字段').element as HTMLButtonElement).disabled).toBe(false)
  })
})

/**
 * R1(树模式全链):数组行注入态/策略角标接入 Canvas 匹配面 —
 * requestFieldSurface = leafSurface(buildTree)(实例路径含 [i])+
 * extraSurfaceBindings;injected/strategyTags 键 = path(实例地址唯一,
 * name 在行间共享会整列误标)→ 行 assign 命中同得只读提示条/兜底行/
 * 角标,菜单注入真驱动 onFieldAssign 落行实例深路径。
 */
describe('CaseComposerCanvas — 数组行注入态/角标(树模式全链)', () => {
  /** ep-deep step:$.supplier 数组容器,body 2 行 → 行数跟 body */
  const deepStep = (over: Partial<StepView> = {}): StepView => ({
    kind: 'step',
    description: 'deep',
    call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order', headers: {}, view_hints: { endpoint_id: 'ep-deep' } },
    request: { kind: 'request', body: { supplier: [{ order_supplier_id: 'x' }, { order_supplier_id: 'y' }] } },
    strategy: [],
    ...over,
  } as StepView)

  it('R1-D1: 数组行 assign 命中 → 只读提示条 + 兜底行 + assign 角标(path 键控不误伤同行)', async () => {
    const s0 = deepStep({
      strategy: [{ kind: 'assign', source: '$.oid', target: '$.call.request.body.supplier[1].order_supplier_id' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const rows = w.findAll('.arr-row')
    expect(rows).toHaveLength(2)
    const row1 = rows[1]
    // 行内叶子:模板名 + 实例 path(含 [1])
    expect(row1.find('.label-text').text()).toBe('order_supplier_id')
    expect(row1.find('.path-badge').text()).toBe('$.supplier[1].order_supplier_id')
    // 只读态:值控件换提示条(运行时覆盖,防编辑误导)
    expect(row1.find('.ctl-injected').exists()).toBe(true)
    expect(row1.find('.ctl-injected').attributes('title'))
      .toBe('$.oid → $.call.request.body.supplier[1].order_supplier_id')
    // 兜底行:原值 'y' + continue 语义
    expect(row1.find('.injected-fallback').text()).toContain('y')
    expect(row1.find('.injected-fallback').text()).toContain('continue')
    // 策略角标按 path 匹配挂上(assign)
    expect(row1.find('.field-label .strategy-tag').text()).toBe('assign')
    // 同名不同 path:row[0] 不被整列误标(name 共享,path 键控)
    expect(rows[0].find('input.ctl').exists()).toBe(true)
    expect(rows[0].find('.ctl-injected').exists()).toBe(false)
    expect(w.findAll('.ctl-injected')).toHaveLength(1)
  })

  it('R1-D2: 数组行菜单注入 → 真 onFieldAssign 落 $.call.request.body.<行实例路径>,注入态即时闭环', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 'token', expression: '$.t' } as any] })
    const s1 = deepStep()
    const { w } = mountCanvas([s0, s1])
    await flushPromises()
    // 选中 step2(产出变量在 step1 → 注入候选不被时序门控禁用)
    const rows = w.findAll('.step-row')
    await rows[1].trigger('click')
    await flush()
    const row1 = w.findAll('.arr-row')[1]
    expect(row1.find('input.ctl').exists()).toBe(true) // 注入前可编辑
    await row1.find('.fa-menu-btn').trigger('click')
    await flush()
    const inj = w.findAll('.fa-item').find((b) => b.text().includes('向该字段动态注入'))
    await inj!.trigger('click')
    await flush()
    const cand = w.findAll('.fa-var-item').find((b) => b.text().includes('token'))
    await cand!.trigger('click')
    await flushPromises()
    // assign 骨架经 Canvas onFieldAssign 落行实例 path(真驱动,非测试内模拟变换)
    const as = s1.strategy.find((s: any) => s.kind === 'assign') as any
    expect(as).toBeTruthy()
    expect(as.source).toBe('$.token')
    expect(as.target).toBe('$.call.request.body.supplier[1].order_supplier_id')
    // 注入态闭环:该行换只读提示条 + assign 角标
    const row1After = w.findAll('.arr-row')[1]
    expect(row1After.find('.ctl-injected').exists()).toBe(true)
    expect(row1After.find('.field-label .strategy-tag').text()).toBe('assign')
  })
})

/**
 * 修轮 R1(Task 10 concern 转正,树模式继任):根数组 body(目录根 $
 * type=array)的 assign target 派生与策略匹配面 —— `replace(/^\$\./,
 * '$.call.request.body.')` 对根数组叶子 `$[0].sku` 不匹配(无点)→ target
 * 落裸 `$[0].sku`、角标/注入态匹配双双落空。统一改:剥 `/^\$\.?/` 得
 * rel,`'$.call.request.body' + ('[' 开头直拼无点,否则加 '.') + rel` ——
 * `$.supplier[0].x` → `$.call.request.body.supplier[0].x`(不变),
 * `$[0].sku` → `$.call.request.body[0].sku`(修好)。
 */
describe('CaseComposerCanvas — 根数组字段 assign/角标 target 派生(修轮 R1)', () => {
  /** ep-list step:根数组容器($ + children $.sku),body 直接是 JSON 数组 */
  const listStep = (over: Partial<StepView> = {}): StepView => ({
    kind: 'step',
    description: 'rootlist',
    call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order', headers: {}, view_hints: { endpoint_id: 'ep-list' } },
    request: { kind: 'request', body: [{ sku: 'A' }] },
    strategy: [],
    ...over,
  } as StepView)

  it('RL1: 菜单注入根数组行 → onFieldAssign 落 target=$.call.request.body[0].sku(前缀直拼无点),注入态即时闭环', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 'token', expression: '$.t' } as any] })
    const s1 = listStep()
    const { w } = mountCanvas([s0, s1])
    await flushPromises()
    // 选中 step2(产出变量在 step1 → 注入候选不被时序门控禁用)
    const rows = w.findAll('.step-row')
    await rows[1].trigger('click')
    await flush()
    // 根数组行内叶子(实例 $[0].sku)注入前可编辑
    expect(w.find('input.ctl').exists()).toBe(true)
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    const inj = w.findAll('.fa-item').find((b) => b.text().includes('向该字段动态注入'))
    await inj!.trigger('click')
    await flush()
    const cand = w.findAll('.fa-var-item').find((b) => b.text().includes('token'))
    await cand!.trigger('click')
    await flushPromises()
    // assign 骨架经 Canvas onFieldAssign 落前缀贯通的 target(真驱动)
    const as = s1.strategy.find((s: any) => s.kind === 'assign') as any
    expect(as).toBeTruthy()
    expect(as.source).toBe('$.token')
    expect(as.target).toBe('$.call.request.body[0].sku')
    // 注入态闭环:根数组行换只读提示条 + assign 角标(匹配面同式贯通)
    expect(w.find('.ctl-injected').exists()).toBe(true)
    expect(w.find('.ctl-injected').attributes('title')).toBe('$.token → $.call.request.body[0].sku')
    expect(w.find('.field-label .strategy-tag').text()).toBe('assign')
  })

  it('RL2: 既有 assign target=$.call.request.body[0].sku → 根数组行注入态 + assign 角标(匹配面贯通)', async () => {
    const s0 = listStep({
      strategy: [{ kind: 'assign', source: '$.oid', target: '$.call.request.body[0].sku' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    // 注入只读态:值控件换提示条(同 I1 惯例,title 透出 source → target)
    expect(w.find('.ctl-injected').exists()).toBe(true)
    expect(w.find('.ctl-injected').attributes('title')).toBe('$.oid → $.call.request.body[0].sku')
    // 兜底行:原值 'A' + continue 语义
    expect(w.find('.injected-fallback').text()).toContain('A')
    expect(w.find('.injected-fallback').text()).toContain('continue')
    // 策略角标按 target 匹配挂上(assign)
    expect(w.find('.field-label .strategy-tag').text()).toBe('assign')
  })
})

/**
 * P6(整容器注入提示态,2026-09-05 注入粒度):向嵌套结构注入(整容器
 * assign,target 命中 $.call.request.body<容器实例路径>)此前零提示零角标 —
 * requestFieldSurface 匹配面只含叶子(leafSurface),FieldForm 容器头
 * 也无徽标/角标渲染位。修:containerSurface 并入匹配面 + 容器头注入
 * 徽标/角标/体锁定。与 I1(平铺叶)/R1(数组行叶)同族,粒度到整容器。
 */
describe('CaseComposerCanvas — 整容器注入态/角标(P6)', () => {
  /** ep-deep step:$.supplier 数组容器,body 2 行 → 行数跟 body */
  const deepStep = (over: Partial<StepView> = {}): StepView => ({
    kind: 'step',
    description: 'deep',
    call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order', headers: {}, view_hints: { endpoint_id: 'ep-deep' } },
    request: { kind: 'request', body: { supplier: [{ order_supplier_id: 'x' }, { order_supplier_id: 'y' }] } },
    strategy: [],
    ...over,
  } as StepView)

  it('P6-1: 既有整容器 assign → 容器头徽标(title 透出 source → target)+ assign 角标 + 体锁定;行叶不误标', async () => {
    const s0 = deepStep({
      strategy: [{ kind: 'assign', source: '$.oid', target: '$.call.request.body.supplier' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const head = w.find('.arr-node > .node-head')
    expect(head.find('.node-injected').exists()).toBe(true)
    expect(head.find('.node-injected').attributes('title')).toBe('$.oid → $.call.request.body.supplier')
    expect(head.find('.strategy-tag').text()).toBe('assign')
    // 体锁定 + 加行隐藏(I1 防编辑误导的容器面);行叶不逐叶横幅
    expect(w.find('.arr-node .arr-body').classes()).toContain('body-locked')
    expect(w.find('.arr-add').exists()).toBe(false)
    expect(w.findAll('.ctl-injected')).toHaveLength(0)
    // 原值仍可见(策略失败 continue 兜底)— 值控件在场,仅被锁定
    expect(w.find('.arr-row input.ctl').exists()).toBe(true)
    w.unmount()
  })

  it('P6-2: 容器菜单注入闭环 — ☰ 注入 → target=$.call.request.body.supplier,徽标/角标即时出现', async () => {
    const s0 = mkStep({ strategy: [{ kind: 'extract', target: 'token', expression: '$.t' } as any] })
    const s1 = deepStep()
    const { w } = mountCanvas([s0, s1])
    await flushPromises()
    // 选中 step2(产出变量在 step1 → 注入候选不被时序门控禁用)
    const rows = w.findAll('.step-row')
    await rows[1].trigger('click')
    await flush()
    // 注入前:无徽标无角标,加行在
    expect(w.find('.node-injected').exists()).toBe(false)
    expect(w.find('.arr-add').exists()).toBe(true)
    // 容器头 ☰(node-fa 是容器菜单专属挂载位,行叶菜单不在此列)
    await w.find('.node-fa .fa-menu-btn').trigger('click')
    await flush()
    const inj = w.findAll('.fa-item').find((b) => b.text().includes('向该字段动态注入'))
    await inj!.trigger('click')
    await flush()
    const cand = w.findAll('.fa-var-item').find((b) => b.text().includes('token'))
    await cand!.trigger('click')
    await flushPromises()
    // assign 经 onFieldAssign 落整容器 target(单一真源派生)
    const as = s1.strategy.find((s: any) => s.kind === 'assign') as any
    expect(as).toBeTruthy()
    expect(as.source).toBe('$.token')
    expect(as.target).toBe('$.call.request.body.supplier')
    // 注入态闭环:头徽标 + 角标 + 体锁定(匹配面 containerSurface 贯通)
    expect(w.find('.node-injected').attributes('title')).toBe('$.token → $.call.request.body.supplier')
    expect(w.find('.arr-node > .node-head .strategy-tag').text()).toBe('assign')
    expect(w.find('.arr-node .arr-body').classes()).toContain('body-locked')
    w.unmount()
  })
})

/**
 * P7(响应侧渲染一致性,2026-09-05):响应契约此前平铺渲染(bindings
 * 模式),嵌套目录压平成行 — 与请求侧树渲染不一致,容器头角标/☰
 * 快捷策略(P3/P6 面)也零承载。修:contractTree 模板树(响应面无视
 * state §2.6;数组一行模板集,路径保持模板态无 [i] — 角标/断言候选
 * 匹配面 responseBindings 键宇宙零漂移)+ FieldForm 树模式复用;
 * 菜单文案同步去响应化(提取该字段/向该字段动态注入)。
 */
describe('CaseComposerCanvas — 响应契约树(P7)', () => {
  it('P7-1: 响应签照目录嵌套渲染 — 容器面板 + 一行模板集(无 [i])+ example 只读值 + ✓ 标', async () => {
    const { w } = mountCanvas([respStep()])
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    // 嵌套结构成树:$.data 对象面板 + 行内 $.data.items 数组面板
    const dataNode = w.find('.obj-node')
    expect(dataNode.exists()).toBe(true)
    expect(dataNode.find('.node-head .path-badge').text()).toBe('$.data')
    const itemsNode = w.find('.arr-node')
    expect(itemsNode.find('.node-head .path-badge').text()).toBe('$.data.items')
    expect(itemsNode.find('.arr-count').text()).toBe('1 行')
    // 一行模板集:行内叶子路径保持模板态($.data.items.sku,无 [0]);
    // 值 = example 契约参考(body=null → getValue 回落 binding.example)
    const skuInputs = w.findAll('.arr-row input.ctl')
    expect(skuInputs).toHaveLength(1)
    expect((skuInputs[0].element as HTMLInputElement).value).toBe('S-1')
    expect((skuInputs[0].element as HTMLInputElement).disabled).toBe(true)
    expect(w.findAll('.arr-row .path-badge')[0].text()).toBe('$.data.items.sku')
    // 容器内 orderId:example 值 + assertable ✓ 标
    const orderRow = w.find('.obj-node .field')
    expect(orderRow.find('.label-text').text()).toBe('orderId')
    expect(orderRow.find('.assertable-mark').exists()).toBe(true)
    const orderInput = orderRow.find('input.ctl')
    expect((orderInput.element as HTMLInputElement).value).toBe('ord-9')
    expect((orderInput.element as HTMLInputElement).disabled).toBe(true)
    // 只读契约:无加行/删行/状态下拉/折叠区(与请求侧编辑面区分)
    expect(w.find('.arr-add').exists()).toBe(false)
    expect(w.find('.arr-del').exists()).toBe(false)
    expect(w.find('.fss-sel').exists()).toBe(false)
    expect(w.find('[data-testid="folded-fields"]').exists()).toBe(false)
    w.unmount()
  })

  it('P7-2: 嵌套叶策略角标照挂(模板路径匹配面零漂移)+ 容器头角标', async () => {
    const s0 = respStep({
      strategy: [
        { kind: 'extract', target: 'oid', expression: '$.call.response.body.data.orderId' } as any,
        { kind: 'assertion', target: '$.call.response.body.data', operator: 'exists', expected: null } as any,
      ],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    // 容器内叶子角标:extract 命中 $.data.orderId(模板路径,树化不漂移)
    const orderRow = w.find('.obj-node .field')
    expect(orderRow.find('.field-label .strategy-tag').text()).toBe('extract')
    // 容器头角标:assertion 命中整容器 $.data(P6 头部渲染位在响应侧生效)
    const dataHead = w.find('.obj-node > .node-head')
    expect(dataHead.find('.strategy-tag').text()).toBe('assertion')
    w.unmount()
  })

  it('P7-3: 响应侧菜单 — 嵌套叶与容器头 ☰ 均三项(提取/加入断言管理/断言)', async () => {
    const { w } = mountCanvas([respStep()])
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    // 嵌套叶 ☰
    await w.find('.obj-node .field .fa-menu-btn').trigger('click')
    await flush()
    let items = w.findAll('.fa-item')
    expect(items).toHaveLength(3)
    expect(items[0].text()).toContain('提取该字段')
    expect(items[1].text()).toContain('加入断言管理')
    expect(items[2].text()).toContain('断言该字段')
    expect(w.text()).not.toContain('引用共享变量')
    expect(w.text()).not.toContain('向该字段动态注入')
    // 收起叶菜单(叶子与容器头菜单分属不同 FieldForm 实例,状态各自独立)
    await w.find('.obj-node .field .fa-menu-btn').trigger('click')
    await flush()
    expect(w.findAll('.fa-item')).toHaveLength(0)
    // 容器头 ☰(P3 structured 菜单在响应侧同款三项)
    await w.find('.obj-node > .node-head .node-fa .fa-menu-btn').trigger('click')
    await flush()
    items = w.findAll('.fa-item')
    expect(items).toHaveLength(3)
    expect(items.map((b) => b.text()).join('|')).toContain('提取该字段')
    expect(items.map((b) => b.text()).join('|')).toContain('加入断言管理')
    expect(items.map((b) => b.text()).join('|')).toContain('断言该字段')
    w.unmount()
  })

  it('P7-4: 响应树叶提取/断言 → expression 落字段自身模板路径(深层字段不再空)', async () => {
    const s0 = respStep()
    const { w } = mountCanvas([s0])
    await flushPromises()
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    // 嵌套叶 sku($.data.items.sku):字段名对不上 $.data.<名>/$.<名> 惯例
    // 形状,按名匹配此前落空 — 响应侧(respPathOf)现直取字段自身模板路径
    await w.find('.arr-row .fa-menu-btn').trigger('click')
    await flush()
    const exItem = w.findAll('.fa-item').find((b) => b.text().includes('提取该字段'))!
    await exItem.trigger('click')
    await flush()
    const ex = s0.strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex).toBeTruthy()
    expect(ex.target).toBe('sku')
    expect(ex.expression).toBe('$.call.response.body.data.items.sku')
    // 断言同源(respPathOf 单一真源,深层 target 同式落自身路径)
    await w.find('.arr-row .fa-menu-btn').trigger('click')
    await flush()
    const asItem = w.findAll('.fa-item').find((b) => b.text().includes('断言该字段'))!
    await asItem.trigger('click')
    await flush()
    const as = s0.strategy.find(
      (s: any) => s.kind === 'assertion' && s.target !== '$.call.response.status',
    ) as any
    expect(as.target).toBe('$.call.response.body.data.items.sku')
    w.unmount()
  })
})

/**
 * 请求侧提取域感知(2026-09-05 修复):菜单"提取该字段"在请求签此前按
 * 字段名去响应 assertable 撞(撞不上即空)。用户实际工作流是"取本步
 * 发出的请求体字段"(如 container 整容器提出、下一步注入复用 — 运行
 * 草稿里已存在 $.call.request.body.container 提取模式)。修:提取/断言按签
 * 页域分流 — request 侧表达式确定 = $.call.request.body<path>
 * (requestBodyTargetOf,与 assign target 同源);角标匹配面同步
 * (请求侧 extract 按 requestBodyTargetOf 命中挂请求字段行/容器头)。
 */
describe('CaseComposerCanvas — 请求侧提取域感知(2026-09-05)', () => {
  /** ep-deep step:$.supplier 数组容器,body 2 行 → 行数跟 body */
  const deepStep = (over: Partial<StepView> = {}): StepView => ({
    kind: 'step',
    description: 'deep',
    call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order', headers: {}, view_hints: { endpoint_id: 'ep-deep' } },
    request: { kind: 'request', body: { supplier: [{ order_supplier_id: 'x' }, { order_supplier_id: 'y' }] } },
    strategy: [],
    ...over,
  } as StepView)

  it('N1: 请求容器头提取 → expression=$.call.request.body.supplier;容器头挂 extract 角标', async () => {
    const s0 = deepStep()
    const { w } = mountCanvas([s0])
    await flushPromises()
    await w.find('.node-fa .fa-menu-btn').trigger('click')
    await flush()
    const item = w.findAll('.fa-item').find((b) => b.text().includes('提取该字段'))
    await item!.trigger('click')
    await flush()
    const ex = s0.strategy.find((s: any) => s.kind === 'extract') as any
    expect(ex).toBeTruthy()
    expect(ex.target).toBe('supplier')
    // 整容器提出(运行草稿 $.call.request.body.container 同式,与 assign target 同源)
    expect(ex.expression).toBe('$.call.request.body.supplier')
    // 角标匹配面同步:容器头挂 extract
    expect(w.find('.arr-node > .node-head .strategy-tag').text()).toBe('extract')
    w.unmount()
  })

  it('N2: 既有请求侧 extract($.call.request.body.orderId)→ 请求签字段行挂角标;响应签不误挂', async () => {
    const s0 = mkStep({
      strategy: [{ kind: 'extract', target: 'orderId', expression: '$.call.request.body.orderId' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    // 请求签(默认):orderId 行挂 extract 角标
    expect(w.find('.field-label .strategy-tag').text()).toBe('extract')
    // 响应签:response 字段路径($.data.orderId → $.call.response.body.data.orderId)
    // 与请求域表达式不等 → 不误挂
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    expect(w.findAll('.field-label .strategy-tag')).toHaveLength(0)
    w.unmount()
  })

  it('N3: 提取态提示与注入态分面 — 容器提取挂绿色「已提取」徽标,不锁体不藏加行', async () => {
    // 提取只读取不覆盖:此前 requestInjected 混收 extract → 容器头误显
    // 「已注入·运行时覆盖整个区块」+ 体锁定 + 藏加行(注入语义错挂)
    const s0 = deepStep({
      strategy: [{ kind: 'extract', target: 'supplier', expression: '$.call.request.body.supplier' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const head = w.find('.arr-node > .node-head')
    expect(head.find('.node-extracted').exists()).toBe(true)
    expect(head.find('.node-extracted').text()).toContain('已提取')
    expect(head.find('.node-injected').exists()).toBe(false)
    // 不锁体 + 加行在 + 行值控件可编辑(与 P6 注入锁定面对照)
    expect(w.find('.arr-node .arr-body').classes()).not.toContain('body-locked')
    expect(w.find('.arr-add').exists()).toBe(true)
    expect(w.find('.arr-row input.ctl').exists()).toBe(true)
    w.unmount()
  })

  it('N4: 叶提取 → 值控件保持可编辑 + 「已提取」提示行;无注入只读条', async () => {
    const s0 = mkStep({
      strategy: [{ kind: 'extract', target: 'orderId', expression: '$.call.request.body.orderId' } as any],
    })
    const { w } = mountCanvas([s0])
    await flushPromises()
    // 提取不覆盖值:控件照常(I1 只读条是 assign 专属)
    expect(w.find('.field-control input.ctl').exists()).toBe(true)
    expect(w.find('.ctl-injected').exists()).toBe(false)
    expect(w.find('.injected-fallback').exists()).toBe(false)
    const hint = w.find('.extracted-hint')
    expect(hint.exists()).toBe(true)
    expect(hint.text()).toContain('orderId')
    expect(hint.attributes('title')).toBe('$.call.request.body.orderId → orderId')
    w.unmount()
  })
})

/**
 * 容器头值写入项恢复(2026-09-05):P3 曾以 structured 门控藏掉容器头
 * 「引用共享变量/设为变量」(行组无法承载 ${var.x})— 用户工作流容器重,
 * 整容器提升是目录化前的既有能力。修:容器菜单五项齐全 + 容器模板态
 * 渲染(单行模板输入替行组,清空恢复结构编辑)+ 引用整串替换语义。
 */
describe('CaseComposerCanvas — 容器头值写入项恢复(2026-09-05)', () => {
  /** ep-deep step:$.supplier 数组容器,body 2 行 */
  const deepStep = (over: Partial<StepView> = {}): StepView => ({
    kind: 'step',
    description: 'deep',
    call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order', headers: {}, view_hints: { endpoint_id: 'ep-deep' } },
    request: { kind: 'request', body: { supplier: [{ order_supplier_id: 'x' }, { order_supplier_id: 'y' }] } },
    strategy: [],
    ...over,
  } as StepView)

  it('V1: 容器头「设为变量」→ body 整容器替换 + varPromote 上抛原数组 + 模板态闭环', async () => {
    const s0 = deepStep()
    const { w } = mountCanvas([s0])
    await flushPromises()
    await w.find('.node-fa .fa-menu-btn').trigger('click')
    await flush()
    // 五项齐全(值写入项恢复,与叶子菜单同款)
    const labels = w.findAll('.fa-item .fa-label').map((l) => l.text())
    expect(labels).toContain('引用共享变量')
    expect(labels).toContain('设为变量')
    await w.find('.fa-promote').trigger('click')
    await flush()
    expect((s0.request as any).body.supplier).toBe('${var.supplier}')
    // 默认值上抛链路入口:Canvas → CaseComposer 登记 config.vars(对象原样)
    const canvas = w.findComponent(CaseComposerCanvas)
    expect(canvas.emitted('varPromote')).toEqual([
      ['supplier', [{ order_supplier_id: 'x' }, { order_supplier_id: 'y' }]],
    ])
    // 模板态闭环:行组让位单行模板输入 + 头部「引用变量」徽标
    expect((w.find('.node-tpl-ctl input.ctl').element as HTMLInputElement).value).toBe('${var.supplier}')
    expect(w.find('.node-tpl-badge').exists()).toBe(true)
    expect(w.find('.arr-row').exists()).toBe(false)
    w.unmount()
  })

  it('V2: 容器头「引用共享变量」→ 整容器整串替换(先清空再写入)', async () => {
    const s0 = deepStep()
    const { w } = mountCanvas([s0])
    await flushPromises()
    await w.find('.node-fa .fa-menu-btn').trigger('click')
    await flush()
    await w.findAll('.fa-item').find((b) => b.text().includes('引用共享变量'))!.trigger('click')
    await flush()
    // config 变量 base_url(draft store beforeEach 注入)可选用
    await w.findAll('.fa-var-item').find((b) => b.text().includes('base_url'))!.trigger('click')
    await flush()
    expect((s0.request as any).body.supplier).toBe('${var.base_url}')
    expect((w.find('.node-tpl-ctl input.ctl').element as HTMLInputElement).value).toBe('${var.base_url}')
    w.unmount()
  })
})

describe('CaseComposerCanvas — 策略显示名统一(2026-09-05)', () => {
  /**
   * P7 菜单更名(提取该字段/向该字段动态注入/断言该字段)后,策略卡徽标
   * 仍显 plate 旧 label(从响应提取变量/注入响应变量)— 同名两套叫法。
   * 修:展示层覆写(strategyLabelOf,plate 数据面不动)。
   */
  it('L1: 策略卡徽标显示统一名(覆写 plate 旧 label),未知 kind 回落', async () => {
    const { strategyLabelOf } = await import('@/utils/strategy-labels')
    // 覆写表:与菜单动作同口径;未知 kind 原样回落
    expect(strategyLabelOf('extract', '从响应提取变量')).toBe('提取该字段')
    expect(strategyLabelOf('assign', '注入响应变量')).toBe('向该字段动态注入')
    expect(strategyLabelOf('assertion', '断言')).toBe('断言该字段')
    expect(strategyLabelOf('custom_x', '自定义策略')).toBe('自定义策略')

    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([
      { kind: 'extract', label: '从响应提取变量' },
      { kind: 'assertion', label: '断言' },
      { kind: 'assign', label: '注入响应变量' },
    ])
    try {
      const s0 = mkStep({
        strategy: [
          { kind: 'extract', target: 't', expression: '$.call.response.body.data.t' } as any,
          { kind: 'assign', source: '$.t', target: '$.call.request.body.orderId' } as any,
        ],
      })
      const { w } = mountCanvas([s0])
      await flushPromises()
      // 策略卡徽标:覆写名(旧 label 不再出现)
      const badges = w.findAll('.sf-badge').map((b) => b.text())
      expect(badges).toContain('提取该字段')
      expect(badges).toContain('向该字段动态注入')
      expect(w.text()).not.toContain('从响应提取变量')
      expect(w.text()).not.toContain('注入响应变量')
      w.unmount()
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
    }
  })
})

/**
 * 字段状态控制门禁(2026-09-05 spec §3.5,Canvas 落地层 onFieldState):
 * 行尾下拉写 ui.fieldStates 稀疏增量 → validateEndpointFieldStates
 * 合成态裁决 —— errors 非空 = 拒(回滚本次写入);warnings 仅提示;
 * plate 校验不可达 = 不阻塞编辑(保存链路兜底)。重置(↺)= 清除该条
 * 增量,增量空整键删除(§3.1 稀疏写入)。
 */
describe('CaseComposerCanvas — 字段状态控制门禁(§3.5)', () => {
  it('G1: 下拉切 carry → 稀疏增量落 ui.fieldStates,校验放行不回滚', async () => {
    const steps = [mkStep()]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    const sel = w.find('.field .fss-sel')
    expect(sel.exists()).toBe(true)
    await sel.setValue('carry')
    await flushPromises()
    expect(fs.value['0']).toEqual({ '$.orderId': 'carry' })
    expect(validateEndpointFieldStates).toHaveBeenCalledWith('ep-1', { '$.orderId': 'carry' })
  })

  it('G2: 校验 errors 非空 → 回滚本次写入(首次写入 fieldStates 整键不落)', async () => {
    vi.mocked(validateEndpointFieldStates).mockResolvedValueOnce({
      errors: [{ path: '$.orderId', message: 'required 字段不可 carry(硬拒)' }],
      warnings: [],
    } as any)
    const steps = [mkStep()]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    await w.find('.field .fss-sel').setValue('carry')
    await flushPromises()
    expect(fs.value['0']).toBeUndefined()
  })

  it('G3: plate 校验不可达 → 不阻塞(增量保留,保存链路兜底)', async () => {
    vi.mocked(validateEndpointFieldStates).mockRejectedValueOnce(new Error('net down'))
    const steps = [mkStep()]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    await w.find('.field .fss-sel').setValue('collapse')
    await flushPromises()
    expect(fs.value['0']).toEqual({ '$.orderId': 'collapse' })
  })

  it('G4: warnings 软警告 → 不回滚(stale 增量等提示透出)', async () => {
    vi.mocked(validateEndpointFieldStates).mockResolvedValueOnce({
      errors: [],
      warnings: [{ path: '$.ghost', message: '增量路径不在目录宇宙: $.ghost' }],
    } as any)
    const steps = [mkStep()]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    await w.find('.field .fss-sel').setValue('carry')
    await flushPromises()
    expect(fs.value['0']).toEqual({ '$.orderId': 'carry' })
  })

  it('G5: ↺ 重置 → 清除该条增量;增量空整键删除(§3.1 稀疏写入)', async () => {
    const steps = [mkStep()]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    // 用 collapse 写增量(carry 会让行离树 — 翻回入口 = 字段找回搜索框,
    // 2026-09-07 §2 已实现,见 C2);collapse 叶子收进「已折叠字段」区,
    // 区内行尾 ↺ 仍可达
    await w.find('.field .fss-sel').setValue('collapse')
    await flushPromises()
    expect(fs.value['0']).toEqual({ '$.orderId': 'collapse' })
    // overlay 命中 → 折叠区行内 ↺ 可见;点击上抛 (path, null) →
    // 增量清空整键删除,叶子回直接渲染面(折叠区随之消失)
    await w.find('.folded-toggle').trigger('click')
    const reset = w.find('.folded-row .fss-reset')
    expect(reset.exists()).toBe(true)
    await reset.trigger('click')
    await flushPromises()
    expect(fs.value['0']).toBeUndefined()
    expect(w.find('[data-testid="folded-fields"]').exists()).toBe(false)
  })
})

describe('CaseComposerCanvas — 级联与找回(2026-09-07 §2.3/§2.4)', () => {
  /** 搜索框防抖 200ms,真实定时器等待 */
  async function waitForDebounce() {
    await new Promise((r) => setTimeout(r, 230))
    await flushPromises()
  }

  function mkStepOn(eid: string): StepView {
    return mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: eid },
      },
    })
  }

  it('C1: 行尾 carry 容器一次成功(sink 压平子孙,隐性缺陷修复)', async () => {
    const steps = [mkStepOn('ep-deep')]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    // 容器头是文档序首个 FieldStateSelect(supplier 先序;body 无数组行,
    // 叶子行不存在,.field .fss-sel 落空 —— 须找容器头)
    await w.find('.fss-sel').setValue('carry')
    await flushPromises()
    expect(fs.value['0']).toEqual({
      '$.supplier': 'carry',
      '$.supplier.order_supplier_id': 'carry',
    })
  })

  it('C2: 搜索找回 carry 容器深子(surface 拉起祖先落 collapse)', async () => {
    const steps = [mkStepOn('ep-carry-tree')]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    const input = w.find('input.fss-search-input')
    expect(input.exists()).toBe(true)
    await input.setValue('order_supplier_id')
    await waitForDebounce()
    const sel = w.find('.fss-search-row select.fss-sel')
    expect(sel.exists()).toBe(true)
    await sel.setValue('form')
    await flushPromises()
    expect(fs.value['0']).toEqual({
      '$.supplier.order_supplier_id': 'form',
      '$.supplier': 'collapse',
    })
    expect(validateEndpointFieldStates).toHaveBeenCalledWith('ep-carry-tree', {
      '$.supplier.order_supplier_id': 'form',
      '$.supplier': 'collapse',
    })
  })

  it('C3: 校验拒绝 → 整批回滚(不落半套增量)', async () => {
    vi.mocked(validateEndpointFieldStates).mockResolvedValueOnce({
      errors: [{ path: '$.supplier', message: 'tree_inconsistency(构造)' }],
      warnings: [],
    } as any)
    const steps = [mkStepOn('ep-carry-tree')]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    await w.find('input.fss-search-input').setValue('order_supplier_id')
    await waitForDebounce()
    await w.find('.fss-search-row select.fss-sel').setValue('form')
    await flushPromises()
    expect(fs.value['0']).toBeUndefined()
  })

  it('C4: 搜索行 ↺ 仅清自身增量(祖先 surface 意图保留)', async () => {
    const steps = [mkStepOn('ep-carry-tree')]
    const { w, fs } = mountCanvas(steps)
    await flushPromises()
    await w.find('input.fss-search-input').setValue('order_supplier_id')
    await waitForDebounce()
    await w.find('.fss-search-row select.fss-sel').setValue('form')
    await flushPromises()
    expect(fs.value['0']).toEqual({
      '$.supplier.order_supplier_id': 'form',
      '$.supplier': 'collapse',
    })
    // 再搜同一字段(当前 overlay 命中)→ 行内 ↺ 可见;点击仅清自身
    await w.find('input.fss-search-input').setValue('order_supplier_id')
    await waitForDebounce()
    const reset = w.find('.fss-search-row .fss-reset')
    expect(reset.exists()).toBe(true)
    await reset.trigger('click')
    await flushPromises()
    expect(fs.value['0']).toEqual({ '$.supplier': 'collapse' })
  })
})

/**
 * 步骤卡片三处改造(2026-09-08):
 * K1/K2 功能控制行 — carry 上移与 post/service 同行后,原 carry 落位行
 * 改为控制行,渲染 复制/删除;复制 = 深拷贝 step + orch 元数据插在源后。
 * K4 视口跟随 — >6 卡滚动视口下,选中卡自动滚入可视区(nearest)。
 * K3 carry 预拉 — 进页即拉全部 step 的 /full,徽标不再点击后补显(抖动根因)。
 * K5 scoped 拉取状态 — 预拉后全局 fullState 跨端点串台,改按当前端点判定。
 */
describe('CaseComposerCanvas — 步骤卡片三处改造(2026-09-08)', () => {
  function mkStepOn(eid: string): StepView {
    return mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: eid },
      },
    })
  }

  it('K1: 控制行「复制」→ 深拷贝插入紧随其后,名称加 (副本) 并选中新卡', async () => {
    const steps = [mkStep(), mkStep()]
    const { w } = mountCanvas(steps)
    await flushPromises()
    const rows = w.findAll('.step-row')
    expect(rows[0].find('.step-copy').exists()).toBe(true)
    await rows[0].find('.step-copy').trigger('click')
    await flushPromises()
    // 2 → 3 卡,副本插在源卡之后
    expect(w.findAll('.step-row')).toHaveLength(3)
    expect(w.findAll('.step-name')[1].text()).toBe('s1(副本)')
    // 选中跟随副本:中栏标题输入即副本名
    expect((w.find('.title-input').element as HTMLInputElement).value).toBe('s1(副本)')
    // update:steps 上抛:副本与源深相等(纯克隆,不共享引用)
    const canvas = w.findComponent(CaseComposerCanvas)
    const last = canvas.emitted('update:steps')!.at(-1)![0] as StepView[]
    expect(last).toHaveLength(3)
    expect(last[1]).not.toBe(steps[0])
    expect(JSON.stringify(last[1])).toBe(JSON.stringify(steps[0]))
    w.unmount()
  })

  it('K2: 删除按钮移入功能控制行 — 点击删除该卡', async () => {
    const { w } = mountCanvas([mkStep(), mkStep()])
    await flushPromises()
    const rows = w.findAll('.step-row')
    expect(rows[1].find('.step-actions .step-del').exists()).toBe(true)
    await rows[1].find('.step-actions .step-del').trigger('click')
    await flushPromises()
    expect(w.findAll('.step-row')).toHaveLength(1)
    expect(w.findAll('.step-name')[0].text()).toBe('s1')
    w.unmount()
  })

  it('K4: >6 卡滚动视口 — 选中视口外的卡自动滚入(scrollIntoView nearest)', async () => {
    // jsdom 无 scrollIntoView → stub 记录调用(B4 同款手法)
    const origScroll = Element.prototype.scrollIntoView
    const scrolled: Element[] = []
    Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this) }
    try {
      const { w } = mountCanvas(Array.from({ length: 8 }, () => mkStep()))
      await flushPromises()
      expect(scrolled).toHaveLength(0)   // 挂载不触发(初始选中第 1 卡本就在顶)
      const rows = w.findAll('.step-row')
      await rows[7].trigger('click')     // 选中末卡(视口外)
      await flushPromises()
      expect(scrolled).toHaveLength(1)
      expect(scrolled[0]).toBe(rows[7].element)
      w.unmount()
    } finally {
      Element.prototype.scrollIntoView = origScroll
    }
  })

  it('K3: carry 预拉 — 未点开的卡片进页即显徽标(点击补显=抖动根因)', async () => {
    const { getDefaults } = await import('@/api/carry')
    vi.mocked(getDefaults).mockResolvedValueOnce({ '$.remark': { value: '默认备注' } })
    const { getFullEndpoint } = await import('@/api/scenario-composer')
    vi.mocked(getFullEndpoint).mockClear()
    // step[1] 服务挂目录(fin-service → base 可派生)+ ep-carry($.remark carry 面);
    // 全程不点开它 — 旧实现 /full 只在卡片被选中时才拉,徽标无从渲染
    const s1 = mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin-service', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-carry' },
      },
    })
    const { w } = mountCanvas([mkStep(), s1])
    await flushPromises()
    // 预拉证据:ep-carry 的 /full 在无任何点击的情况下被请求
    expect(vi.mocked(getFullEndpoint)).toHaveBeenCalledWith('ep-carry')
    expect(w.findAll('.step-row')[1].find('.carry-badge').exists()).toBe(true)
    w.unmount()
  })

  it('K5: 预拉失败不串台 — 另一步 /full 失败,当前步(无契约)不走"plate 不可达"占位', async () => {
    // 预拉让全部端点的拉取在进页并发;旧全局 fullState 取"最后落定"状态,
    // 另一步失败会盖到当前步头上 → 误标"plate 不可达"。scoped 后按当前端点判定。
    const { getFullEndpoint } = await import('@/api/scenario-composer')
    const origImpl = vi.mocked(getFullEndpoint).getMockImplementation()!
    vi.mocked(getFullEndpoint).mockImplementation(async (id: string) =>
      id === 'ep-fail' ? Promise.reject(new Error('down'))
      : id === 'ep-empty'
        ? { description: 'e', request: { declarations: [] }, responses: {} } as any
        : origImpl(id))
    try {
      const s0 = mkStepOn('ep-empty')  // 当前步:契约空 → JSON 编辑 + "未声明请求字段契约"提示
      const s1 = mkStepOn('ep-fail')   // 另一步预拉失败 — 不得污染当前步占位
      const { w } = mountCanvas([s0, s1])
      await flushPromises()
      expect(w.text()).toContain('未声明请求字段契约')
      expect(w.text()).not.toContain('plate 不可达')
      w.unmount()
    } finally {
      vi.mocked(getFullEndpoint).mockImplementation(origImpl)
    }
  })
})

describe('CaseComposerCanvas — value_source 一查多填(spec §7.3)', () => {
  it('选行 → 组内字段全落;缺列跳过;未绑定字段不动', async () => {
    // fixture:step 请求声明三字段(组显式 'g'):
    //   $.a { value_source: { view: 'v', column: 'x', group: 'g' } }
    //   $.b { value_source: { view: 'v', column: 'y', group: 'g' } }
    //   $.c 无绑定
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs' },
      },
      request: { kind: 'request', body: {} },
    })]
    // 01-04:resolveQueryContext 不再消费 services 内嵌地址(地址面已随
    // D2 退役)—— 钉的是上下文通道形状(stepIndex + service + queryAlias;
    // mountCanvas 未传 scenarioId → 不带该键)
    // 2c 换源:queryAlias 候选 = 注册表条目 × 本人池装载(§3.6)——
    // registry:query-qa(base fin,default-ref);池有默认账户 → 装载命中
    const { listAllAliases } = await import('@/api/service-aliases')
    ;(listAllAliases as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { aliasName: 'query-qa', baseService: 'fin', slot: '', kind: 'plate',
        envId: 1, refMode: 'default', refUsername: null, display: '',
        createdAt: '', updatedAt: '' },
    ] as any)
    const { loadCatalogSystemByService } = await import('@/utils/catalog-services')
    ;(loadCatalogSystemByService as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      new Map([['fin', 'fin-sys']]))
    const { listAll } = await import('@/api/auth_sessions')
    ;(listAll as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { id: 1, source: 'personal', system: 'fin-sys', envId: 1,
        username: 'ua', isDefault: true },
    ] as any)
    const { w } = mountCanvas({ steps, services: { fin: 'http://fin.example' } })
    await flushPromises()
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v',
      rows: [{ x: '1', y: '2', nm: 'r1' }, { x: 'only-x', nm: 'r2' }],
      truncated: false, fetched_at: 'T', cached: false, stale: false,
    })
    await w.find('.vs-query-btn').trigger('click')   // $.a 查钮 → fieldQuery → picker 开
    await flushPromises()
    // 取数上下文钉死:view 名 + authored services URL + 注册表×池装载条目
    // + 非刷新 — alias=null 会被后端凭证闸 422(query_credential_required),
    // 此钉即凭证链防回归
    expect(fetchQueryViewRows).toHaveBeenCalledWith('v', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: 'query-qa',
    })
    await w.find('tr.vsp-row').trigger('click')      // 选第一行
    expect(steps[0].request!.body).toMatchObject({ a: '1', b: '2' })   // 组内扇出全落
    await w.find('.vs-query-btn').trigger('click')   // 再查,选第二行(y 缺列)
    await flushPromises()
    await w.findAll('tr.vsp-row')[1].trigger('click')
    expect(steps[0].request!.body).toMatchObject({ a: 'only-x' })      // a 覆写
    expect((steps[0].request!.body as Record<string, unknown>).b).toBe('2')   // 缺列跳过保留原值
    expect((steps[0].request!.body as Record<string, unknown>).c).toBeUndefined()  // 未绑定恒不写
    w.unmount()
  })

  it('数组嵌套绑定:查钮按模板路径命中组;选行写值锚定点击行实例;数组形态不破坏', async () => {
    // fixture:$.fees 数组容器,行模板叶 $.fees.cost_id(绑定,列 cid)
    // + $.fees.note(无绑定兄弟);body 已有 1 行 → 叶子渲染为实例路径
    // $.fees[0].cost_id(buildTree [i] 语义)
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs-arr' },
      },
      request: { kind: 'request', body: { fees: [{ cost_id: '', note: 'keep' }] } },
    })]
    const { w } = mountCanvas(steps)
    await flushPromises()
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v2',
      rows: [{ cid: 'C-9', nm: 'fee-1' }],
      truncated: false, fetched_at: 'T2', cached: false, stale: false,
    })
    await w.find('.vs-query-btn').trigger('click')   // 实例叶 $.fees[0].cost_id 的查钮
    await flushPromises()
    // beforeEach draft 无 config.users → queryAlias 诚实 null
    // (bearer 视图将 422 提示配置,§7.5 降级态)
    expect(fetchQueryViewRows).toHaveBeenCalledWith('v2', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: null,
    })
    await w.find('tr.vsp-row').trigger('click')      // 选行 → 扇出
    const body = steps[0].request!.body as {
      fees?: Array<{ cost_id?: string; note?: string }> & Record<string, unknown>
    }
    expect(body.fees).toHaveLength(1)                     // 未物化 dict 覆盖数组
    expect(Array.isArray(body.fees)).toBe(true)
    expect(body.fees![0].cost_id).toBe('C-9')            // 写值锚定点击行实例
    expect(body.fees![0].note).toBe('keep')              // 同数组未绑定兄弟不动
    expect(body.fees!.cost_id).toBeUndefined()           // 无模板路径幻影键(D7)
    // 来源徽标键 = 落值写路径(实例 $.fees[0].cost_id)— FieldForm 叶子
    // 行按实例路径查 queryBadges,模板键会让数组嵌套叶恒不亮(修轮 2)
    expect(w.find('.vs-badge').exists()).toBe(true)
    expect(w.find('.vs-badge').text()).toContain('view:v2')
    w.unmount()
  })

  it('查询换源装载判定(2c):池里装得上的候选优先,未装载不取', async () => {
    // 候选 = 步骤服务同基注册表条目;「装载」= pickAccountLikeBackend
    // (镜像 run_prepare._pick_one)× 本人池 —— 与查询视图 loader 同池
    // 同序,选中的候选执行时必查得到。同基两候选,池只装了 pangyan
    // (username-ref 认用户名)→ 取 pangyan 而非首条目。
    const { listAllAliases } = await import('@/api/service-aliases')
    ;(listAllAliases as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { aliasName: 'pangyan', baseService: 'fin', slot: '', kind: 'plate',
        envId: 1, refMode: 'username', refUsername: 'pangyan', display: '',
        createdAt: '', updatedAt: '' },
      { aliasName: 'backup', baseService: 'fin', slot: '', kind: 'plate',
        envId: 1, refMode: 'username', refUsername: 'backup', display: '',
        createdAt: '', updatedAt: '' },
    ] as any)
    const { loadCatalogSystemByService } = await import('@/utils/catalog-services')
    ;(loadCatalogSystemByService as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      new Map([['fin', 'fin-sys']]))
    const { listAll } = await import('@/api/auth_sessions')
    ;(listAll as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { id: 1, source: 'personal', system: 'fin-sys', envId: 1,
        username: 'pangyan', isDefault: false },
    ] as any)
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs' },
      },
      request: { kind: 'request', body: {} },
    })]
    const { w } = mountCanvas(steps)
    await flushPromises()
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v',
      rows: [{ x: '1', nm: 'r1' }],
      truncated: false, fetched_at: 'T', cached: false, stale: false,
    })
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    // 装载命中 pangyan;backup 池里没装 → 不取
    expect(fetchQueryViewRows).toHaveBeenCalledWith('v', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: 'pangyan',
    })
    w.unmount()
  })

  it('查询换源零装载(2c):同基条目池里全没装 → queryAlias 诚实 null', async () => {
    // 不再回退 authored users 旧值(§7 那是治理要清的陈旧凭证);
    // null → 后端凭证闸 422 query_credential_required,缺配置显形
    const { listAllAliases } = await import('@/api/service-aliases')
    ;(listAllAliases as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { aliasName: 'pangyan', baseService: 'fin', slot: '', kind: 'plate',
        envId: 1, refMode: 'username', refUsername: 'pangyan', display: '',
        createdAt: '', updatedAt: '' },
    ] as any)
    const { loadCatalogSystemByService } = await import('@/utils/catalog-services')
    ;(loadCatalogSystemByService as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      new Map([['fin', 'fin-sys']]))
    const { listAll } = await import('@/api/auth_sessions')
    ;(listAll as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { id: 1, source: 'personal', system: 'fin-sys', envId: 1,
        username: 'someone-else', isDefault: true },
    ] as any)
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs' },
      },
      request: { kind: 'request', body: {} },
    })]
    const { w } = mountCanvas(steps)
    await flushPromises()
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v',
      rows: [{ x: '1', nm: 'r1' }],
      truncated: false, fetched_at: 'T', cached: false, stale: false,
    })
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(fetchQueryViewRows).toHaveBeenCalledWith('v', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: null,
    })
    w.unmount()
  })

  it('多服务混编(2c 换源):查询别名随当前 step 服务的条目切换;未装载侧诚实 null', async () => {
    // 混编:step1 走 fin,step2 走 sysY —— 候选锚定**当前 step 的服务条目**;
    // 池只装了 fin 侧账户(finUser default-ref 命中),sysY 侧候选未装载 →
    // null 诚实 422(错域 token 必被 SUT 拒且 401/407 拉黑污染本域,§13.8)。
    const { listAllAliases } = await import('@/api/service-aliases')
    ;(listAllAliases as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { aliasName: 'finUser', baseService: 'fin', slot: '', kind: 'plate',
        envId: 1, refMode: 'default', refUsername: null, display: '',
        createdAt: '', updatedAt: '' },
      { aliasName: 'yUser', baseService: 'sysY', slot: '', kind: 'plate',
        envId: 1, refMode: 'default', refUsername: null, display: '',
        createdAt: '', updatedAt: '' },
    ] as any)
    const { loadCatalogSystemByService } = await import('@/utils/catalog-services')
    ;(loadCatalogSystemByService as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      new Map([['fin', 'fin-sys'], ['sysY', 'y-sys']]))
    const { listAll } = await import('@/api/auth_sessions')
    ;(listAll as ReturnType<typeof vi.fn>).mockResolvedValueOnce([
      { id: 1, source: 'personal', system: 'fin-sys', envId: 1,
        username: 'ua', isDefault: true },
    ] as any)
    const steps = [mkStep({
      call: { kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
             headers: {}, view_hints: { endpoint_id: 'ep-vs' } },
      request: { kind: 'request', body: {} },
    }), mkStep({
      call: { kind: 'call', protocol: 'http', service: 'sysY', method: 'POST', path: '/other',
             headers: {}, view_hints: { endpoint_id: 'ep-vs' } },
      request: { kind: 'request', body: {} },
    })]
    const { w } = mountCanvas({
      steps, services: { fin: 'http://fin.example', sysY: 'http://y.example' },
    })
    await flushPromises()
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v', rows: [{ x: '1', nm: 'r1' }],
      truncated: false, fetched_at: 'T', cached: false, stale: false,
    })
    await w.find('.vs-query-btn').trigger('click')       // step1(fin)查
    await flushPromises()
    expect(fetchQueryViewRows).toHaveBeenLastCalledWith('v', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: 'finUser',
    })
    await w.findAll('.step-row')[1].trigger('click')     // 切到 step2(sysY)
    await flushPromises()
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    // yUser 池里没装 → null(不回退他侧条目)
    expect(fetchQueryViewRows).toHaveBeenLastCalledWith('v', {
      refresh: false, stepIndex: 1, service: 'sysY', queryAlias: null,
    })
    w.unmount()
  })

  it('查询别名锚 headers auth 引用首命中(修订 11):同域双用户取引用 tag 非首键', async () => {
    // headers ${auth.userB.token} = 该步执行身份的声明 → 查询视角 = 执行视角
    // (为 B 的列查到的候选就是 B 能用的,构造消解 per-凭证);域内首键
    // userA 只是 fallback,有引用时不得吞掉引用
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: { Authorization: '${auth.userB.token}' },
        view_hints: { endpoint_id: 'ep-vs' },
      },
      request: { kind: 'request', body: {} },
    })]
    const { w } = mountCanvas({ steps, services: { fin: 'http://fin.example' } })
    await flushPromises()
    const draft = useScenarioDraftStore()
    draft.draft = {
      ...draft.draft!,
      definition: {
        ...draft.draft!.definition,
        config: {
          ...draft.draft!.definition.config,
          users: {   // 键序 userA 在前(域内首键)— headers 引用 userB 优先
            userA: { url: 'http://fin.example', token: 'tA' } as any,
            userB: { url: 'http://fin.example', token: 'tB' } as any,
          },
        } as any,
      },
    }
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v', rows: [{ x: '1', nm: 'r1' }],
      truncated: false, fetched_at: 'T', cached: false, stale: false,
    })
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(fetchQueryViewRows).toHaveBeenLastCalledWith('v', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: 'userB',
    })
    w.unmount()
  })

  it('悬空 auth 引用照发不猜(后端 422 显形);headers 无引用走域内首键 fallback', async () => {
    // 悬空引用不回退猜测:别名照发 'ghost',凭证池无此别名 → 后端诚实 422
    // 「未找到查询凭证」(悬空徽章另有显形)—— 回退到域内首键反而是静默错身份
    const withHeaders = (headers: Record<string, string>) => mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers,
      },
      endpoint: 'ep-vs',
      request: { kind: 'request', body: {} },
    })
    const { w } = mountCanvas({
      steps: [withHeaders({ Authorization: '${auth.ghost.token}' })],
      services: { fin: 'http://fin.example' },
    })
    await flushPromises()
    const draft = useScenarioDraftStore()
    draft.draft = {
      ...draft.draft!,
      definition: {
        ...draft.draft!.definition,
        config: {
          ...draft.draft!.definition.config,
          users: { 'query-qa': { url: 'http://fin.example', token: 't' } as any },
        } as any,
      },
    }
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v', rows: [{ x: '1', nm: 'r1' }],
      truncated: false, fetched_at: 'T', cached: false, stale: false,
    })
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(fetchQueryViewRows).toHaveBeenLastCalledWith('v', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: 'ghost',
    })
    w.unmount()
  })

  // ── §13.5 级联参数面:同名预填 / 携参查询 / 单对象点列扇出 ────────

  it('query_params 视图:打开即参数段;同名字面量预填、模板串留空', async () => {
    // decls(ep-vs-params):customer_id 绑 customer_list + client_expand_id/
    // name 绑 customer_part 点列;step body: { customer_id: 'C1' }
    // mock index:customer_part 声明 query_params: ['customer_id']
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs-params' },
      },
      request: { kind: 'request', body: { customer_id: 'C1' } },
    })]
    vi.mocked(fetchQueryViewIndex).mockResolvedValue([
      { name: 'customer_list', query_params: [] },
      { name: 'customer_part', query_params: ['customer_id'] },
    ] as any[])
    vi.mocked(fetchQueryViewRows).mockClear()
    const { w } = mountCanvas(steps)
    await flushPromises()
    // client_expand_id 查钮(customer_id 的查钮在先)→ 索引定参数面后
    // 打开即参数段;同名约定预填当前 step body 顶层 customer_id 字面量
    await w.findAll('.vs-query-btn')[1].trigger('click')
    await flushPromises()
    const input = w.find('.vsp-param-row input')
    expect(input.exists()).toBe(true)
    expect((input.element as HTMLInputElement).value).toBe('C1')
    // 参数未确认 → 不盲拉行集(缺参 422 由后端兜底)
    expect(fetchQueryViewRows).not.toHaveBeenCalled()
    // §13.6 模板串留空:body.customer_id 换 ${var.x} 重开 → 预填空(手输)
    ;(steps[0].request!.body as Record<string, unknown>).customer_id = '${var.x}'
    await w.find('.vsp-close').trigger('click')
    await w.findAll('.vs-query-btn')[1].trigger('click')
    await flushPromises()
    expect((w.find('.vsp-param-row input').element as HTMLInputElement).value).toBe('')
    w.unmount()
  })

  it('01-04 上下文通道:已保存场景带 scenarioId + stepIndex + service;未保存不带', async () => {
    // 地址解析移交后端 —— 已保存场景(mountCanvas 传 scenarioId)时
    // fetchQueryViewRows 收到上下文三元组;未保存(不传)则不带该键,
    // 后端 query_context_required 文案提示先保存再查。
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs' },
      },
      request: { kind: 'request', body: {} },
    })]
    const saved = mountCanvas({ steps, scenarioId: 'sc-ctx-1' })
    await flushPromises()
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockResolvedValue({
      view: 'v', rows: [], truncated: false,
      fetched_at: 'T', cached: false, stale: false,
    })
    await saved.w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(fetchQueryViewRows).toHaveBeenCalledWith('v', {
      refresh: false, scenarioId: 'sc-ctx-1', stepIndex: 0,
      service: 'fin', queryAlias: null,
    })
    saved.w.unmount()

    const draft = mountCanvas(steps)            // 未保存:无 scenarioId 键
    await flushPromises()
    ;(fetchQueryViewRows as ReturnType<typeof vi.fn>).mockClear()
    await draft.w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    const call = (fetchQueryViewRows as ReturnType<typeof vi.fn>).mock.calls[0]
    expect(call?.[1]).not.toHaveProperty('scenarioId')
    expect(call?.[1]).toMatchObject({ stepIndex: 0, service: 'fin' })
    draft.w.unmount()
  })

  it('参数确认携 params 查询;单对象行点选点列扇出(§13.4)', async () => {
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs-params' },
      },
      request: { kind: 'request', body: {} },
    })]
    vi.mocked(fetchQueryViewIndex).mockResolvedValue([
      { name: 'customer_part', query_params: ['customer_id'] },
    ] as any[])
    vi.mocked(fetchQueryViewRows).mockResolvedValue({
      view: 'customer_part',
      // 点路径列到达前端已被后端投影为扁平键(§13.4)— row[col] 直吃
      rows: [{
        'customer_service.user_name': '庞燕',
        'handover_form.client_expand_id': 'E1',
        'handover_form.client_expand_name': 'Expand',
      }],
      truncated: false, fetched_at: 'T3', cached: false, stale: false,
    })
    const { w } = mountCanvas(steps)
    await flushPromises()
    await w.findAll('.vs-query-btn')[1].trigger('click')   // client_expand_id 查钮 → 参数段
    await flushPromises()
    await w.find('.vsp-param-row input').setValue('C1')
    await w.find('.vsp-param-query').trigger('click')      // 确认 → 携参拉行集
    await flushPromises()
    expect(fetchQueryViewRows).toHaveBeenCalledWith('customer_part', {
      refresh: false, stepIndex: 0, service: 'fin', queryAlias: null,
      params: { customer_id: 'C1' },
    })
    // 单对象行点选 → 点列扇出(扁平键经 onVsSelect 既有通路直写 body)
    expect(w.find('tr.vsp-row').text()).toContain('庞燕')
    await w.find('tr.vsp-row').trigger('click')
    expect(steps[0].request!.body).toMatchObject({
      client_expand_id: 'E1',
      client_expand_name: 'Expand',
    })
    w.unmount()
  })

  it('R1: 拉数失败错误态困不住参数面 — ↩ 改参数清错回段(值保留),重开无残错', async () => {
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs-params' },
      },
      request: { kind: 'request', body: {} },
    })]
    vi.mocked(fetchQueryViewIndex).mockResolvedValue([
      { name: 'customer_part', query_params: ['customer_id'] },
    ] as any[])
    // 首次携参查询失败(§7.5 降级:错误块门控 template v-else,含参数段)
    vi.mocked(fetchQueryViewRows).mockRejectedValueOnce(new Error('上游查询失败'))
    const { w } = mountCanvas(steps)
    await flushPromises()
    await w.findAll('.vs-query-btn')[1].trigger('click')   // → 参数段
    await flushPromises()
    await w.find('.vsp-param-row input').setValue('C9')
    await w.find('.vsp-param-query').trigger('click')      // 携参查询 → 失败
    await flushPromises()
    expect(w.find('.vsp-error').exists()).toBe(true)
    // 错误块「↩ 改参数」:置段 + emit backParams → Canvas 清 error →
    // 参数段重现,已输值保留(paramValues 未被清)
    await w.find('.vsp-error .vsp-back-params').trigger('click')
    await flush()
    expect(w.find('.vsp-error').exists()).toBe(false)
    const input = w.find('.vsp-param-row input')
    expect(input.exists()).toBe(true)
    expect((input.element as HTMLInputElement).value).toBe('C9')
    // 开壳清错:关闭重开不残错(vsLoad 不跑,残错会盖住参数段)
    await w.find('.vsp-close').trigger('click')
    await w.findAll('.vs-query-btn')[1].trigger('click')
    await flushPromises()
    expect(w.find('.vsp-error').exists()).toBe(false)
    expect(w.find('.vsp-param-row input').exists()).toBe(true)
    w.unmount()
  })

  it('R1 开壳清错:错误态下直接关弹窗、重开 —— 残错不盖住参数面(参数面视图不开壳就重取,残错只能靠开壳那一下清)', async () => {
    const steps = [mkStep({
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
        headers: {}, view_hints: { endpoint_id: 'ep-vs-params' },
      },
      request: { kind: 'request', body: {} },
    })]
    vi.mocked(fetchQueryViewIndex).mockResolvedValue([
      { name: 'customer_part', query_params: ['customer_id'] },
    ] as any[])
    vi.mocked(fetchQueryViewRows).mockRejectedValueOnce(new Error('上游查询失败'))
    const { w } = mountCanvas(steps)
    await flushPromises()
    await w.findAll('.vs-query-btn')[1].trigger('click')   // → 参数段
    await flushPromises()
    await w.find('.vsp-param-query').trigger('click')      // 携参查询 → 失败
    await flushPromises()
    expect(w.find('.vsp-error').exists()).toBe(true)
    // 不经「↩ 改参数」,直接关弹窗再重开
    await w.find('.vsp-close').trigger('click')
    await w.findAll('.vs-query-btn')[1].trigger('click')
    await flushPromises()
    expect(w.find('.vsp-error').exists()).toBe(false)
    expect(w.find('.vsp-param-row input').exists()).toBe(true)
    w.unmount()
  })
})

describe('CaseComposerCanvas — 期望提升链退场(spec v2 §2)', () => {
  it('EXP-EXIT: 断言卡无「设为期望变量」动作;expected 模板串不再有提升/还原入口', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([{ kind: 'assertion', label: '断言' }])
    try {
      // 两形态并钉:字面量 expected + 已模板化 ${var.exp_*} — 均无提升/还原入口
      const s0 = mkStep({
        strategy: [
          { kind: 'assertion', target: '$.call.response.body.code', operator: 'eq', expected: 200 } as any,
          { kind: 'assertion', target: '$.call.response.body.msg', operator: 'eq', expected: '${var.exp_msg}' } as any,
        ],
      })
      const { w } = mountCanvas([s0])
      await flushPromises()
      const heads = w.findAll('.sf-head')
      expect(heads.length).toBe(2)
      for (const h of heads) await h.trigger('click')   // 展开两张断言卡
      await flush()
      expect(w.text()).not.toContain('设为期望变量')
      expect(w.text()).not.toContain('还原为字面量')
      expect(w.text()).not.toContain('期望列')
      w.unmount()
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
    }
  })
})

// ─── 断言卡呈现与跳转(§5.3)─────────────────────────────────────────
// focusJump 跨路由定位(期望列头↔断言卡)+ 多视图前移软提示 + 「同步骤
// 扰动位」列表的**退场**(2026-09-13 裁定:该列表与编排侧徽标同一过时前提 ——
// 值整串 ${var.x} 只说明是模板,不说明是扰动点;权威扰动点列表 = 断言管理
// 条目的 path)。用例名前缀 pert-/nav-/multi-(与「请求侧提取域感知」
// describe 的 N1-N4 区分,控制者裁定)。

describe('CaseComposerCanvas — 断言卡呈现与跳转(§5.3)', () => {
  it('pert-N1: 断言卡**不再**渲染「同步骤扰动位」列表(卡本身照常展开)', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([{ kind: 'assertion', label: '断言' }])
    try {
      const s0 = mkStep({
        request: {
          kind: 'request',
          body: { amount: '${var.amount}', policy_id: '${var.policy_id}', plain: 'x' },
        },
        strategy: [
          { kind: 'assertion', target: '$.call.response.body.code', operator: 'eq', expected: '${var.exp_code}' } as any,
        ],
      })
      const { w } = mountCanvas([s0])
      await flushPromises()
      await w.find('.sf-head').trigger('click')   // 展开断言卡
      await flush()
      // 非空洞:卡确实展开了(期望值渲染出来)—— 删的是列表,不是断言卡
      expect(w.text()).toContain('exp_code')
      expect(w.find('.sf-perturb-row').exists()).toBe(false)
      w.unmount()
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
    }
  })

  it('nav-N2: focusJump prop → 切步 + 定位策略卡(sf-flash 复用 B4 通路)', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([{ kind: 'assertion', label: '断言' }])
    const origScroll = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function () {}
    try {
      const s0 = mkStep()
      const s1 = mkStep({
        strategy: [
          { kind: 'assertion', target: '$.call.response.body.a', operator: 'eq', expected: null } as any,
          { kind: 'assertion', target: '$.call.response.body.code', operator: 'eq', expected: '${var.exp_code}' } as any,
        ],
      })
      // 本地复制 mountCanvas 骨架(控制者裁定:不改公用 mountCanvas),
      // 加 :focus-jump prop;attach 挂真 document(onStrategyJump 经
      // getElementById 寻卡)
      const orch = ref<Orchestration>(mkOrch(2))
      const inserter = useInsertTarget()
      const Parent = defineComponent({
        setup() {
          provide(INSERT_TARGET_KEY, inserter)
          return () => h(CaseComposerCanvas, {
            steps: [s0, s1],
            orchestration: orch.value,
            focusJump: { stepIdx: 1, strategyIdx: 1 },
            'onUpdate:steps': () => {},
            'onUpdate:orchestration': () => {},
          })
        },
      })
      const w = mount(Parent, {
        global: { plugins: [activePinia] },
        attachTo: document.body,
      })
      await flushPromises()
      await flush()
      // 切步:中栏标题输入值 = s2(orchestration step 2 展示名)
      expect((w.find('.title-input').element as HTMLInputElement).value).toBe('s2')
      // 定位:#strategy-card-1 sf-flash + 展开;卡 0 不动
      const card1 = document.getElementById('strategy-card-1')!
      expect(card1).toBeTruthy()
      expect(card1.classList.contains('sf-flash')).toBe(true)
      expect(w.find('#strategy-card-1 .sf-body').isVisible()).toBe(true)
      expect(w.find('#strategy-card-0 .sf-body').isVisible()).toBe(false)
      w.unmount()
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
      Element.prototype.scrollIntoView = origScroll
    }
  })

  it('nav-N4: focusJump 先于 steps 到达 — 空步不烧跳转,steps 到后一次性应用(场景加载竞态)', async () => {
    const { listStrategyKinds } = await import('@/api/scenario-composer')
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([{ kind: 'assertion', label: '断言' }])
    const origScroll = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function () {}
    try {
      // 竞态形态:Canvas 随空 steps 挂载(focusJump 已置 — 老时序在
      // loadScenario 前赋值),场景加载完成后 steps 才到位。栅栏须
      // hold 住跳转不烧 focusApplied,steps 到达后恰好一次应用。
      const s0 = mkStep()
      const s1 = mkStep({
        strategy: [
          { kind: 'assertion', target: '$.call.response.body.a', operator: 'eq', expected: null } as any,
          { kind: 'assertion', target: '$.call.response.body.code', operator: 'eq', expected: '${var.exp_code}' } as any,
        ],
      })
      const steps = ref<StepView[]>([])
      const orch = ref<Orchestration>(mkOrch(0))
      const inserter = useInsertTarget()
      const Parent = defineComponent({
        setup() {
          provide(INSERT_TARGET_KEY, inserter)
          return () => h(CaseComposerCanvas, {
            steps: steps.value,
            orchestration: orch.value,
            focusJump: { stepIdx: 1, strategyIdx: 1 },
            'onUpdate:steps': () => {},
            'onUpdate:orchestration': () => {},
          })
        },
      })
      const w = mount(Parent, {
        global: { plugins: [activePinia] },
        attachTo: document.body,
      })
      await flushPromises()
      await flush()
      // 空步期:无卡可闪,跳转被 hold(不消费)
      expect(document.getElementById('strategy-card-1')).toBeNull()
      // steps 到位(场景加载完成)→ 跳转此时应用:切步 + 定位卡 1
      steps.value = [s0, s1]
      orch.value = mkOrch(2)
      await flushPromises()
      await flush()
      expect((w.find('.title-input').element as HTMLInputElement).value).toBe('s2')
      const card1 = document.getElementById('strategy-card-1')
      expect(card1).toBeTruthy()
      expect(card1!.classList.contains('sf-flash')).toBe(true)
      const card0 = document.getElementById('strategy-card-0')
      expect(card0).toBeTruthy()
      expect(card0!.classList.contains('sf-flash')).toBe(false)
      w.unmount()
    } finally {
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
      Element.prototype.scrollIntoView = origScroll
    }
  })

  it('multi-N3: 多视图前移提示 — 同 var 引用字段声明视图 >1 → 软提示(§5.1)', async () => {
    const [a, b] = await Promise.all([
      import('@/api/scenario-composer'),
      import('@/utils/toast'),
    ])
    const listStrategyKinds = a.listStrategyKinds
    const kindsMock = (listStrategyKinds as any).getMockImplementation()
    ;(listStrategyKinds as any).mockResolvedValue([{ kind: 'assertion', label: '断言' }])
    const warnSpy = vi.spyOn(b.toast, 'warning').mockImplementation(() => ({} as any))
    try {
      // fixture:ep-vs2($.a 绑 view v1,$.b 绑 view v2);两字段同引 var.q
      // → 引用插入后 warnMultiViewVar(q) 检出双视图
      const draft = useScenarioDraftStore()
      draft.draft!.definition.config.vars = { base_url: 'http://x', q: 'Q0' }
      const s0 = mkStep({
        call: {
          kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/order',
          headers: {}, view_hints: { endpoint_id: 'ep-vs2' },
        },
        request: { kind: 'request', body: { a: '${var.q}', b: '${var.q}' } },
      })
      const { w } = mountCanvas([s0])
      await flushPromises()
      // DOM 通路:字段 a 菜单 → 引用共享变量 → 选 q(varInsert → 软提示)
      await w.findAll('.fa-menu-btn')[0].trigger('click')
      await flush()
      await w.findAll('.fa-item').find((b) => b.text().includes('引用共享变量'))!.trigger('click')
      await flush()
      await w.findAll('.fa-var-item').find((b) => b.text().includes('q'))!.trigger('click')
      await flush()
      expect(warnSpy).toHaveBeenCalledTimes(1)
      const msg = String(warnSpy.mock.calls[0][0])
      expect(msg).toContain('多视图')
      expect(msg).toContain('手输')
      w.unmount()
    } finally {
      warnSpy.mockRestore()
      ;(listStrategyKinds as any).mockImplementation(kindsMock)
    }
  })
})

describe('CaseComposerCanvas — 加入断言管理标记(spec v3 §5)', () => {
  it('REG-MARK: FieldForm registryMark → Canvas 组装 path(stepIndex=activeStepIdx)+ value 直传上抛 registryAdd', async () => {
    const { w } = mountCanvas([mkStep()])
    await flushPromises()
    const canvas = w.findComponent(CaseComposerCanvas)
    // 文档序第一个 FieldForm = 请求体侧(fieldActions=true);strategy=[]
    // → 无 StrategyForm 内嵌实例,findComponent 无歧义
    const ff = w.findComponent(FieldForm)
    expect(ff.props('fieldActions')).toBe(true)
    ;(ff.vm as any).$emit('registryMark', { field: { name: 'amount', path: '$.amount' }, value: '-1' })
    await flushPromises()
    const emits = canvas.emitted('registryAdd')
    expect(emits).toBeTruthy()
    // 载荷无 varName:path 即注入地址,value = 字段当前字面量原样直传
    expect(emits![0][0]).toEqual({ kind: 'inject', stepIndex: 0, source: 'body', jsonpath: '$.amount', value: '-1' })
    w.unmount()
  })

  it('REG-OPEN: 无模板守卫直通 — 非模板字段亦可偏离,上抛 registryAdd(value=字段当前字面量)', async () => {
    // mkStep body orderId='ord-1'(非 ${var} 模板)→ v3 去守卫(spec §5
    // 裁定 2「任意字段可偏离」):path 即注入地址,与模板化解耦,直通
    const { w } = mountCanvas([mkStep()])
    await flushPromises()
    const canvas = w.findComponent(CaseComposerCanvas)
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    await w.findAll('.fa-item').find((b) => b.text().includes('加入断言管理'))!.trigger('click')
    await flush()
    const emits = canvas.emitted('registryAdd')
    expect(emits).toBeTruthy()
    expect(emits![0][0]).toEqual({ kind: 'inject', stepIndex: 0, source: 'body', jsonpath: '$.orderId', value: 'ord-1' })
    w.unmount()
  })

  it('REG-RESP: 响应侧标记 → registryAdd(kind=assert, target=scratch 域路径);与请求侧分支不串', async () => {
    // 接线面唯一覆盖:菜单项存在(T13/P7-3)不等于**点在响应侧 FieldForm 上
    // 上抛的是响应域 handler** —— 接错成 onRegistryMark 会静默产出请求侧形状
    // (路径落错域、运行期永不生效),而菜单与条目 UI 都照常。
    const { w } = mountCanvas([respStep()])
    await flushPromises()
    const canvas = w.findComponent(CaseComposerCanvas)
    const respTab = w.findAll('.io-tab').find((b) => b.text().includes('Response'))!
    await respTab.trigger('click')
    await flush()
    await w.find('.obj-node .field .fa-menu-btn').trigger('click')
    await flush()
    await w.findAll('.fa-item').find((b) => b.text().includes('加入断言管理'))!.trigger('click')
    await flush()
    const emits = canvas.emitted('registryAdd')
    expect(emits).toBeTruthy()
    expect(emits![0][0]).toEqual({
      kind: 'assert', stepIndex: 0, target: '$.call.response.body.data.orderId',
    })
    w.unmount()
  })

  it('REG-CHAIN: 模板化字段全链 DOM 点击 → registryAdd(jsonpath=$.orderId, value=${var.oid} 原样字面量)', async () => {
    const s0 = mkStep({ request: { kind: 'request', body: { orderId: '${var.oid}' } } as any })
    const { w } = mountCanvas([s0])
    await flushPromises()
    const canvas = w.findComponent(CaseComposerCanvas)
    await w.find('.fa-menu-btn').trigger('click')
    await flush()
    await w.findAll('.fa-item').find((b) => b.text().includes('加入断言管理'))!.trigger('click')
    await flush()
    const emits = canvas.emitted('registryAdd')
    expect(emits).toBeTruthy()
    // v3:模板串不再解析为 varName — 原样作 value 预填(用户在编辑器改成偏离值)
    expect(emits![0][0]).toEqual({ kind: 'inject', stepIndex: 0, source: 'body', jsonpath: '$.orderId', value: '${var.oid}' })
    w.unmount()
  })
})

describe('CaseComposerCanvas — 渲染期取数收口(阶段二 Task 7)', () => {
  /** 只带接口身份引用的最小 step(stepDecls 的输入面)。 */
  function stepWith(eid: string): StepView {
    return {
      kind: 'step',
      description: eid,
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/x',
        headers: {}, view_hints: { endpoint_id: eid },
      },
      request: { kind: 'request', body: {} },
      strategy: [],
    } as StepView
  }

  it('CANVAS-FETCH-1: 预拉覆盖 stepDecls 会问到的每一个端点', async () => {
    const full = vi.mocked(getFullEndpoint)
    full.mockClear()
    const { w } = mountCanvas({ steps: [stepWith('ep-a'), stepWith('ep-b'), stepWith('ep-c')] })
    await flushPromises()
    // stepDecls 只在 local 里的 step 上被调用(currentStep 与模板 v-for 同源),
    // 预拉走的正是 local —— 故三者相等即「问得到 ⇒ 已预拉」。
    expect(new Set(full.mock.calls.map((c) => c[0])))
      .toEqual(new Set(['ep-a', 'ep-b', 'ep-c']))
    w.unmount()
  })

  it('CANVAS-FETCH-2: 渲染不再驱动取数', async () => {
    const full = vi.mocked(getFullEndpoint)
    full.mockClear()
    const { w } = mountCanvas({ steps: [stepWith('ep-a')] })
    await flushPromises()
    const afterMount = full.mock.calls.length
    // 「渲染期零请求」的可执行判据:预拉只在 stepEndpointIds 变化时触发,清空面 +
    // 逼一次重渲染,造出的正是「预拉没覆盖到这个端点」的形状 —— 读口若内部取数,
    // 渲染就会在这里发请求。
    _resetEndpointFullCacheForTest()
    await w.vm.$nextTick()
    await flushPromises()
    expect(full.mock.calls.length).toBe(afterMount)
    w.unmount()
  })
})

describe('CaseComposerCanvas — 契约降级重试入口(阶段二 Task 8)', () => {
  afterEach(() => { vi.useRealTimers() })

  /** 只带接口身份引用的最小 step(stepDecls 的输入面)。 */
  function stepWith(eid: string, body: Record<string, unknown> = {}): StepView {
    return {
      kind: 'step',
      description: eid,
      call: {
        kind: 'call', protocol: 'http', service: 'fin', method: 'POST', path: '/x',
        headers: {}, view_hints: { endpoint_id: eid },
      },
      request: { kind: 'request', body },
      strategy: [],
    } as StepView
  }

  /** 可换 steps 的挂载壳:换 steps = 用户动作(加/删 step),经既有预拉 watch
   *  重跑一次取数 —— 本组用它造「续用旧面」那一格(面到期后的那次刷新失败)。 */
  function mountCanvasLive(initial: StepView[]) {
    const stepsRef = ref<StepView[]>(initial)
    normalizeStepAnchors(initial as any[])
    const orch = ref<Orchestration>(mkOrch(initial.length))
    const inserter = useInsertTarget()
    const Parent = defineComponent({
      setup() {
        provide(INSERT_TARGET_KEY, inserter)
        return () => h(CaseComposerCanvas, {
          steps: stepsRef.value,
          orchestration: orch.value,
          'onUpdate:steps': () => {},
          'onUpdate:orchestration': () => {},
        })
      },
    })
    const w = mount(Parent, { global: { plugins: [activePinia] } })
    return { w, stepsRef }
  }

  it('CANVAS-RETRY-1: 失败态给可点重试入口 —— 点出来的那次取数真的发生', async () => {
    const full = vi.mocked(getFullEndpoint)
    const origImpl = full.getMockImplementation()!
    full.mockClear()
    try {
      full.mockRejectedValueOnce(new Error('plate down'))   // 挂载预拉失败
        .mockResolvedValue({                                 // 重试时 plate 已恢复
          description: 'ep', request: { declarations: [] }, responses: {},
        } as any)
      const { w } = mountCanvas([stepWith('ep-a')])
      await flushPromises()
      expect(full.mock.calls.length).toBe(1)
      // 失败态可见,且给的是**取数入口**(可点,不是静态说明文字)
      expect(w.text()).toContain('plate 不可达')
      const retry = w.find('.surface-notice-retry')
      expect(retry.exists()).toBe(true)

      // 点下去**当场**真发 —— 此刻还在失败负缓存窗(10s)之内,正说明显式动作
      // 不走那道闸(force 的判别器:退化成自发取数 ⇒ 这次点击被静默吞掉)。
      await retry.trigger('click')
      await flushPromises()

      expect(full.mock.calls.length).toBe(2)              // ← 点出来的那次取数
      expect(w.text()).not.toContain('plate 不可达')        // 恢复 ⇒ 失败态提示消失
      w.unmount()
    } finally {
      full.mockImplementation(origImpl)
    }
  })

  it('CANVAS-RETRY-2: 续用旧面那一格也标降级(裁定 R21)—— 树照旧渲染,提示照旧出现', async () => {
    const full = vi.mocked(getFullEndpoint)
    const origImpl = full.getMockImplementation()!
    full.mockClear()
    try {
      full.mockResolvedValueOnce({                           // 首取:有声明面 ⇒ 树渲染
        description: 'ep',
        request: { declarations: [
          { name: 'orderId', path: '$.orderId', ui_kind: 'text', source_kind: 'independent', required: true, description: '', assertable: false }] },
        responses: {},
      } as any)
        .mockRejectedValue(new Error('plate down'))          // 之后的刷新全失败
      const { w, stepsRef } = mountCanvasLive([stepWith('ep-a', { orderId: 'ord-1' })])
      await flushPromises()
      expect(w.find('.surface-notice').exists()).toBe(false)
      expect(w.text()).toContain('orderId')                 // 反空转:面确实在生产树

      // 面 TTL 到期 ⇒ 用户动作(加一步)经预拉重取 ⇒ 本次刷新失败
      vi.useFakeTimers({ toFake: ['Date'] })
      vi.setSystemTime(Date.now() + FULL_TTL_MS + 1)
      stepsRef.value = [...stepsRef.value, stepWith('ep-b')]
      await flushPromises()
      vi.useRealTimers()

      expect(full.mock.calls.length).toBeGreaterThan(1)      // 预拉确实重跑了
      const notice = w.find('.surface-notice')
      expect(notice.exists()).toBe(true)                     // 刷新失败 ⇒ 降级可见
      expect(notice.text()).toContain('刷新失败')
      expect(w.text()).toContain('orderId')                  // 旧面照旧:不是靠清面换来的降级
      w.unmount()
    } finally {
      full.mockImplementation(origImpl)
    }
  })
})

// ─── W11 三态徽标(钉修订/当前规格/外部别名·legacy(ext: 已退役)/未接入)─────────────
describe('CaseComposerCanvas — 步骤三态徽标', () => {
  it('锚定步骤:meta.plate 有值 → 钉修订 <ref>;无/working → 当前规格', () => {
    const { w } = mountCanvas({
      steps: [
        mkStep({ endpoint: 'fin.order.add' }),
        mkStep({ endpoint: 'wms.stock.query' }),
      ],
      plateRefOf: (sys) => (sys === 'fin' ? '1.0#1' : 'working'),
    })
    const badges = w.findAll('.ver-badge')
    expect(badges).toHaveLength(2)
    expect(badges[0]!.classes()).toContain('v-pinned')
    expect(badges[0]!.text()).toBe('钉修订 1.0#1')
    expect(badges[1]!.classes()).toContain('v-working')
    expect(badges[1]!.text()).toBe('当前规格')
    w.unmount()
  })

  it('无锚步骤:external → 外部别名·legacy(ext: 已退役);unknown → 未接入;plate/无键 → 不出', () => {
    const bare = (service: string) => mkStep({
      endpoint: undefined as unknown as string,
      call: { kind: 'call', protocol: 'http', service, method: 'GET',
              path: '/x', headers: {} },
    })
    const { w } = mountCanvas({
      steps: [bare('pay-service'), bare('ghost-svc'), bare('fin-service')],
      serviceKinds: {
        'pay-service': 'external', 'ghost-svc': 'unknown',
        'fin-service': 'plate',
      },
    })
    const badges = w.findAll('.ver-badge')
    expect(badges).toHaveLength(2)                    // plate 键不出徽标
    expect(badges[0]!.classes()).toContain('v-external')
    expect(badges[0]!.text()).toBe('外部别名·legacy(ext: 已退役)')
    expect(badges[1]!.classes()).toContain('v-unknown')
    expect(badges[1]!.text()).toBe('未接入')
    w.unmount()
  })

  it('未传 serviceKinds(读面失败退场):无锚步骤零徽标,锚定步骤不受影响', () => {
    const { w } = mountCanvas({
      steps: [
        mkStep({ endpoint: 'fin.order.add' }),
        mkStep({ endpoint: undefined as unknown as string,
                 call: { kind: 'call', protocol: 'http', service: 'pay-service',
                         method: 'GET', path: '/x', headers: {} } }),
      ],
      plateRefOf: () => '1.0#2',
    })
    const badges = w.findAll('.ver-badge')
    expect(badges).toHaveLength(1)
    expect(badges[0]!.text()).toBe('钉修订 1.0#2')
    w.unmount()
  })
})

/**
 * fsMap 位置重映射与外部回流(复核收口 2026-11-22):
 * 此前 remove/copy/reorder 均不重映射位置键 —— 字段状态串到错位步骤;
 * fsMap init-only 单向镜像 —— 外部(父级保存水化)变更不回流。
 */
describe('CaseComposerCanvas — fsMap 位置重映射与回流(复核收口 2026-11-22)', () => {
  it('R1 removeStep: 删除位丢弃、后继左移 —— 状态不串到错位步骤', async () => {
    const { w, fs } = mountCanvas([mkStep(), mkStep(), mkStep()])
    await flushPromises()
    // 外部种子(模拟父级水化):1 号步有字段状态增量
    fs.value = { '1': { '$.orderId': 'carry' } as Record<string, FieldState> }
    await flushPromises()
    await w.findAll('.step-row')[0].find('.step-actions .step-del').trigger('click')
    await flushPromises()
    // 旧 1 号 → 新 0 号;被删位无状态遗留
    expect(fs.value).toEqual({ '0': { '$.orderId': 'carry' } })
    w.unmount()
  })

  it('R2 copyStep: 副本不继承字段状态、后继右移', async () => {
    const { w, fs } = mountCanvas([mkStep(), mkStep()])
    await flushPromises()
    fs.value = { '1': { '$.orderId': 'carry' } as Record<string, FieldState> }
    await flushPromises()
    await w.findAll('.step-row')[0].find('.step-copy').trigger('click')
    await flushPromises()
    // 旧 1 号 → 新 2 号;副本位(1)无状态
    expect(fs.value).toEqual({ '2': { '$.orderId': 'carry' } })
    w.unmount()
  })

  it('R3 拖拽重排 0→1: 被移动位与途经位都重映射', async () => {
    const { w, fs } = mountCanvas([mkStep(), mkStep()])
    await flushPromises()
    fs.value = {
      '0': { '$.a': 'carry' } as Record<string, FieldState>,
      '1': { '$.b': 'carry' } as Record<string, FieldState>,
    }
    await flushPromises()
    w.findComponent(draggable).vm.$emit('end', { oldIndex: 0, newIndex: 1 })
    await flushPromises()
    expect(fs.value).toEqual({
      '0': { '$.b': 'carry' },
      '1': { '$.a': 'carry' },
    } as any)
    w.unmount()
  })

  it('R4 外部回流: 父级水化新 fieldStates 灌回本地镜像(fsMap 非 init-only)', async () => {
    const { w, fs } = mountCanvas([mkStep(), mkStep()])
    await flushPromises()
    fs.value = { '0': { '$.orderId': 'carry' } as Record<string, FieldState> }
    await flushPromises()
    // 回流路径:watch 灌回 fsMap → _replaceFs → _syncFs 上抛 —— 上抛
    // payload 即灌回后的镜像内容(等价断言,免穿 script-setup 私有态)
    const canvas = w.findComponent(CaseComposerCanvas)
    const last = canvas.emitted('update:fieldStates')!.at(-1)![0] as any
    expect(last).toEqual({ '0': { '$.orderId': 'carry' } })
    w.unmount()
  })
})

// ── 调试条件(第三步第三片 · 画布;台账 §3.154)────────────────────────
const dbgDeferred = <T,>() => {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}
/** 假的调试条件(画布与 StepDebugPanel 读到的那几个成员):逐步结论走真的纯函数 */
function fakeDebug(over: {
  ready?: boolean; stale?: boolean; key?: string
  query?: Record<string, unknown>
  preview?: EffectiveConfigPreview | null
  participants?: ScenarioParticipant[]
} = {}) {
  const ready = ref(over.ready ?? true)
  const stale = ref(over.stale ?? false)
  const conditionsKey = ref(over.key ?? 'k1')
  const queryParams = ref<Record<string, unknown>>(
    over.query ?? { schemeId: 'rs-1', credentialSource: 'personal', execConfigId: 7 })
  const envNames = ref<Record<number, string>>({ 1: 'SIT' })
  const preview = ref<EffectiveConfigPreview | null>(over.preview ?? null)
  const participants = over.participants ?? []
  const overrides = ref<ParticipantOverride[]>([])
  const statusOf = (step: StepView, stepIndex: number, identity: string | null) =>
    stepDebugStatus({ step, stepIndex, identity, participants, envNames: envNames.value },
      preview.value)
  return {
    ready, stale, conditionsKey, queryParams, envNames, preview,
    conditions: reactive({ execChoice: '7', credentialSource: 'personal', overrides: [] }),
    stepStatus: statusOf,
    queryHint: (st: StepDebugStatus) => queryHintOf(st, envNames.value),
    currentOf: (label: string) => ({
      identity: preview.value?.participants?.find((p) => p.label === label)?.identity ?? null,
      source: null,
    }),
    overrideOf: (key: string, service: string) =>
      overrides.value.find((o) => o.key === key && o.service === service),
    setOverride: (key: string, service: string, identity: string) => {
      overrides.value = [...overrides.value.filter((o) => !(o.key === key && o.service === service)),
        { key, service, identity }]
    },
    restoreOverride: (key: string, service: string) => {
      overrides.value = overrides.value.filter((o) => !(o.key === key && o.service === service))
    },
    restoreAllOverrides: () => { overrides.value = [] },
    // 改造计划 S07:当前配置与候选(缺省没有当前配置 = 没有候选)
    currentConfig: ref<ExecConfigRow | null>(null),
    combos: ref<ParticipantComboRow[]>([]),
    combosError: ref(false),
    candidatesFor: () => ({ candidates: [], unavailable: false }),
  } as unknown as ComposerDebug
}
/** 可取数的步骤(端点 ep-vs:$.a / $.b 带值来源) */
const dbgStep = (headers: Record<string, string> = {}): StepView => ({
  kind: 'step', description: 'dbg', endpoint: 'ep-vs',
  call: { kind: 'call', protocol: 'http', service: 'fin.order', method: 'GET', path: '/x', headers },
  request: { kind: 'request', body: {} }, strategy: [],
} as StepView)
const MAKER: ScenarioParticipant = {
  key: 'maker', display: '制单人', services: { 'fin.order': 'p-maker-fin-order' },
}
const dbgPreview = (partRow: Record<string, unknown>): EffectiveConfigPreview => ({
  env: { environmentId: 1, environmentSource: 'identity' },
  services: { 'fin.order': { url: 'http://b0', source: 'alias' } },
  auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  participants: [{
    key: 'maker', display: '制单人', service: 'fin.order', label: 'p-maker-fin-order',
    steps: [1], hooks: [], ...partRow,
  } as unknown as PreviewParticipant],
})
/** 顶部换了调试条件(指纹变):画布据它作废在途的取数 */
const setDebugKey = (debug: ComposerDebug, key: string) => {
  ;(debug as unknown as { conditionsKey: { value: string } }).conditionsKey.value = key
}
const dbgRows = { view: 'v', rows: [{ x: '1', nm: 'r1' }], truncated: false, fetched_at: 'T', cached: false, stale: false }

describe('CaseComposerCanvas — 调试条件(第三步第三片 · 画布)', () => {
  it('宿主没给调试条件:取数请求不带调试键,没有缺项标识、账户行与取数旁小字(与此前一致)', async () => {
    const { w } = mountCanvas({ steps: [dbgStep()], scenarioId: 'sc-1' })
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(dbgRows)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    const opts = vi.mocked(fetchQueryViewRows).mock.calls.at(-1)![1] as Record<string, unknown>
    expect(opts).toMatchObject({ scenarioId: 'sc-1', stepIndex: 0 })
    for (const k of ['schemeId', 'credentialSource', 'execConfigId', 'execConfigMode', 'participantOverrides']) {
      expect(opts).not.toHaveProperty(k)
    }
    expect(w.find('[data-testid^="step-issue-"]').exists()).toBe(false)
    expect(w.find('[data-testid="step-debug"]').exists()).toBe(false)
    expect(w.find('[data-testid="vs-query-hint"]').exists()).toBe(false)
    w.unmount()
  })

  it('传了调试条件:取数请求带同一组(方案 / 凭证来源 / 执行配置 / 调试期的调整)', async () => {
    const debug = fakeDebug({
      query: {
        schemeId: 'rs-1', credentialSource: 'project', execConfigMode: 'project_default',
        participantOverrides: [{ key: 'maker', service: 'fin.order', identity: 'qa-temp' }],
      },
      preview: dbgPreview({ identity: 'qa-temp', source: 'request_override', originalIdentity: null,
        account: { id: 11, username: 'maker01', envId: 1, isDefault: false } }),
      participants: [MAKER],
    })
    const s0 = dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })
    const { w } = mountCanvas({ steps: [s0], scenarioId: 'sc-1', participants: [MAKER], debug })
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(dbgRows)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(vi.mocked(fetchQueryViewRows).mock.calls.at(-1)![1]).toMatchObject({
      scenarioId: 'sc-1', stepIndex: 0, queryAlias: 'p-maker-fin-order',
      schemeId: 'rs-1', credentialSource: 'project', execConfigMode: 'project_default',
      participantOverrides: [{ key: 'maker', service: 'fin.order', identity: 'qa-temp' }],
    })
    w.unmount()
  })

  it('步骤流的缺项标识:这一步的身份是缺口时亮「!」并点名;身份账户齐备、或有未保存的改动时不出', async () => {
    const gap = fakeDebug({
      preview: dbgPreview({ identity: null, source: null, account: null }), participants: [MAKER],
    })
    const s0 = dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })
    const w0 = mountCanvas({ steps: [s0], scenarioId: 'sc-1', participants: [MAKER], debug: gap }).w
    await flushPromises()
    const mark = w0.find('[data-testid="step-issue-0"]')
    expect(mark.exists()).toBe(true)
    expect(mark.classes()).toContain('gap')
    expect(mark.attributes('title')).toContain('未匹配身份条目')
    w0.unmount()

    const ok = fakeDebug({
      preview: dbgPreview({ identity: 'qa-maker', source: 'exec_config',
        account: { id: 11, username: 'maker01', envId: 1, isDefault: false } }),
      participants: [MAKER],
    })
    const w1 = mountCanvas({ steps: [dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })],
      scenarioId: 'sc-1', participants: [MAKER], debug: ok }).w
    await flushPromises()
    expect(w1.find('[data-testid="step-issue-0"]').exists()).toBe(false)
    w1.unmount()

    const stale = fakeDebug({ stale: true, preview: dbgPreview({ identity: null, source: null, account: null }),
      participants: [MAKER] })
    const w2 = mountCanvas({ steps: [dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })],
      scenarioId: 'sc-1', participants: [MAKER], debug: stale }).w
    await flushPromises()
    expect(w2.find('[data-testid="step-issue-0"]').exists()).toBe(false)
    w2.unmount()
  })

  it('当前步骤的账户行与「检查此步」:身份条目 · 账户 · 环境 · 地址逐项列出;缺口那一项带「补齐」', async () => {
    const debug = fakeDebug({
      preview: dbgPreview({ identity: 'qa-maker', source: 'exec_config',
        account: { id: 11, username: 'maker01', envId: 1, isDefault: false } }),
      participants: [MAKER],
    })
    const { w } = mountCanvas({ steps: [dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })],
      scenarioId: 'sc-1', participants: [MAKER], debug })
    await flushPromises()
    expect(w.find('[data-testid="step-account"]').text()).toBe('qa-maker · maker01')
    expect(w.find('[data-testid="step-check-list"]').exists()).toBe(false)
    await w.find('[data-testid="step-check"]').trigger('click')
    const items = w.findAll('[data-testid^="step-check-item-"]').map((x) => x.text())
    expect(items.join(' | ')).toContain('身份条目 qa-maker')
    expect(items.join(' | ')).toContain('账户 maker01 · SIT')
    expect(items.join(' | ')).toContain('环境 SIT(身份标签)')
    expect(items.join(' | ')).toContain('地址 http://b0')
    w.unmount()
  })

  it('取数旁显示将用的环境与参与者;还不知道(没有生效预览)时不出字', async () => {
    const known = fakeDebug({
      preview: dbgPreview({ identity: 'qa-maker', source: 'request_override', originalIdentity: 'qa-old',
        account: { id: 11, username: 'maker01', envId: 1, isDefault: false } }),
      participants: [MAKER],
    })
    const w0 = mountCanvas({ steps: [dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })],
      scenarioId: 'sc-1', participants: [MAKER], debug: known }).w
    await flushPromises()
    const hint = w0.find('[data-testid="vs-query-hint"]')
    expect(hint.text()).toBe('SIT · maker01')
    expect(hint.attributes('title')).toContain('身份条目 qa-maker(调试期临时指定)')
    w0.unmount()

    const unknown = fakeDebug({ preview: null, participants: [MAKER] })
    const w1 = mountCanvas({ steps: [dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })],
      scenarioId: 'sc-1', participants: [MAKER], debug: unknown }).w
    await flushPromises()
    expect(w1.find('[data-testid="vs-query-hint"]').exists()).toBe(false)
    w1.unmount()
  })

  it('已查字段的徽标注明取数那一刻的条件;之后顶部换了调试条件 —— 徽标提示是按原条件取的,不自动重取', async () => {
    const debug = fakeDebug({
      preview: dbgPreview({ identity: 'qa-maker', source: 'exec_config',
        account: { id: 11, username: 'maker01', envId: 1, isDefault: false } }),
      participants: [MAKER],
    })
    const { w } = mountCanvas({ steps: [dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })],
      scenarioId: 'sc-1', participants: [MAKER], debug })
    await flushPromises()
    vi.mocked(fetchQueryViewRows).mockClear().mockResolvedValue(dbgRows)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    await w.find('tr.vsp-row').trigger('click')
    await flushPromises()
    const badge = w.find('.vs-badge')
    expect(badge.exists()).toBe(true)
    expect(badge.classes()).not.toContain('changed')
    expect(badge.attributes('title')).toContain('取数时将用 SIT · maker01')

    setDebugKey(debug, 'k2')                             // 顶部换了调试条件
    await flushPromises()
    expect(w.find('.vs-badge').classes()).toContain('changed')
    expect(w.find('.vs-badge').attributes('title')).toContain('调试条件之后变过')
    expect(fetchQueryViewRows).toHaveBeenCalledTimes(1)  // 不自动重放
    w.unmount()
  })

  it('调试条件变了也是另一次取数:在途的请求作废、弹窗里说明重新取数,不留空白的加载态', async () => {
    const debug = fakeDebug({ preview: null, participants: [MAKER] })
    const { w } = mountCanvas({ steps: [dbgStep({ Authorization: '${auth.p-maker-fin-order.token}' })],
      scenarioId: 'sc-1', participants: [MAKER], debug })
    await flushPromises()
    const pend = dbgDeferred<typeof dbgRows>()
    vi.mocked(fetchQueryViewRows).mockReset().mockImplementationOnce(() => pend.promise)
    await w.find('.vs-query-btn').trigger('click')
    await flushPromises()
    expect(w.find('.vsp-empty').text()).toBe('加载中…')
    setDebugKey(debug, 'k2')
    await flushPromises()
    expect(w.find('.vsp-error-msg').text()).toContain('重新取数')
    expect(w.find('.vsp-empty').exists()).toBe(false)
    pend.resolve(dbgRows)
    await flushPromises()
    expect(w.find('tr.vsp-row').exists()).toBe(false)   // 旧条件取回的候选不写进来
    w.unmount()
  })
})

// ── 从当前配置选人(改造计划 S07;收敛稿 §2.2 第 2～3 条;台账 §3.198)────────
describe('CaseComposerCanvas — 从当前配置选人(改造计划 S07)', () => {
  const stepOn = (service: string): StepView => ({ ...dbgStep(), call: { ...dbgStep().call, service } } as StepView)
  const CFG: ExecConfigRow = {
    id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [
      { service: 'fin.order', bindings: {}, carryOverrides: {},
        participants: { creator: 'erp-maker', keeper: 'wms-keeper', auditor: 'erp-auditor' } },
      { service: 'fin.audit', bindings: {}, carryOverrides: {}, mode: 'reference', comboRef: 2, overrides: {} },
    ],
  }
  const CREATOR: ScenarioParticipant = { key: 'creator', display: '制单人', services: { 'fin.order': 'p-creator-fin-order' } }
  /** 假的调试条件:当前配置 + 候选走真的纯函数(与 useComposerDebug.candidatesFor 同一实现);
   *  declared 由用例按父级回写的结果更新 */
  function debugWith(cfg: ExecConfigRow | null, combos: ParticipantComboRow[] = [], opts: {
    ready?: boolean; declared?: ScenarioParticipant[]
  } = {}) {
    const d = fakeDebug({ ready: opts.ready ?? true })
    const declared = ref<ScenarioParticipant[]>(opts.declared ?? [])
    const current = ref<ExecConfigRow | null>(cfg)
    return Object.assign(d, {
      currentConfig: current,
      candidatesFor: (svc: string) => configCandidates(current.value, combos, svc, declared.value),
      // 改造计划 S08:草稿未保存时的本地结论(与 useComposerDebug.localMappingOf 同一办法)
      localMappingOf: (key: string, svc: string) => {
        const cfg = current.value
        if (!cfg) return { kind: 'no-config' as const }
        const m = mappingFor(cfg, combos, svc)
        if (!m) return { kind: 'unmapped' as const, configName: cfg.name }
        if (m.unavailable) return { kind: 'unknown' as const, configName: cfg.name }
        return m.mapping[key] !== undefined
          ? { kind: 'mapped' as const, identity: m.mapping[key], configName: cfg.name }
          : { kind: 'unmapped' as const, configName: cfg.name }
      },
      __declared: declared,
    }) as unknown as ComposerDebug & { __declared: { value: ScenarioParticipant[] } }
  }
  const bodyQ = (sel: string) => document.body.querySelector(sel) as HTMLElement | null
  const setBody = (sel: string, v: string) => new DOMWrapper(bodyQ(sel)!).setValue(v)
  const clickBody = async (sel: string) => { bodyQ(sel)!.click(); await flushPromises() }
  /** 确认弹层整段的文字(标题 + 正文) */
  const pickText = () => bodyQ('[data-testid="exec-pick"]')!.closest('[role="dialog"]')!.textContent ?? ''
  const execSelect = (w: ReturnType<typeof mountCanvas>['w']) => w.find('[data-testid="exec-select"]')
  const execValues = (w: ReturnType<typeof mountCanvas>['w']) =>
    execSelect(w).findAll('option').map((o) => (o.element as HTMLOptionElement).value)
  const groupLabels = (w: ReturnType<typeof mountCanvas>['w']) =>
    execSelect(w).findAll('optgroup').map((g) => g.attributes('label'))
  const emittedParts = (w: ReturnType<typeof mountCanvas>['w']) =>
    w.findComponent(CaseComposerCanvas).emitted('update:participants')?.at(-1)?.[0] as ScenarioParticipant[] | undefined
  afterEach(() => { document.body.innerHTML = '' })

  it('下拉分组:本场景已声明 / 当前配置可用 / 直接身份 / 新增参与者;没有当前配置时与此前相同(不出空组)', async () => {
    const none = mountCanvas({ steps: [stepOn('fin.order')] }).w
    await flushPromises()
    expect(execValues(none)).toEqual(['', '__direct__', '__new__'])
    expect(groupLabels(none)).toEqual([])
    none.unmount()
    const fresh = mountCanvas({ steps: [stepOn('fin.order')], debug: debugWith(CFG) }).w
    await flushPromises()
    expect(execValues(fresh)).toEqual(['', 'c:creator', 'c:keeper', 'c:auditor', '__direct__', '__new__'])
    expect(groupLabels(fresh)).toEqual(['当前配置可用(选中即写入声明)'])
    expect(fresh.find('[data-testid="exec-cand-creator"]').text()).toBe('creator · 配置里是 erp-maker')
    fresh.unmount()
    const declared = mountCanvas({ steps: [stepOn('fin.order')], participants: [CREATOR],
      debug: debugWith(CFG, [], { declared: [CREATOR] }) }).w
    await flushPromises()
    // 同一键只显示一次:creator 已在本服务上声明,只在「本场景已声明」里
    expect(execValues(declared)).toEqual(['', 'p:creator', 'c:keeper', 'c:auditor', '__direct__', '__new__'])
    expect(groupLabels(declared)).toEqual(['本场景已声明', '当前配置可用(选中即写入声明)'])
    declared.unmount()
  })

  it('选候选 → 确认弹层(键、配置里指向的条目;显示名可填)→ 确定:只把这一位参与者 × 本服务写进声明并选中,映射不进草稿', async () => {
    const debug = debugWith(CFG)
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], debug })
    await flushPromises()
    await execSelect(w).setValue('c:creator')
    expect(pickText()).toContain('SIT 标准')
    expect(pickText()).toContain('erp-maker')
    expect(pickText()).toContain('保存场景后')
    expect((bodyQ('[data-testid="exec-pick-display"]') as HTMLInputElement).value).toBe('')
    expect((bodyQ('[data-testid="exec-pick-preview"]')!.textContent)).toContain('p-creator-fin-order')
    await setBody('[data-testid="exec-pick-display"]', ' 制单人 ')
    await clickBody('[data-testid="exec-pick-ok"]')
    expect(bodyQ('[data-testid="exec-pick"]')).toBeNull()
    expect(emittedParts(w)).toEqual([CREATOR])        // 只写选中的这一位;keeper / auditor 的映射不入草稿
    const step = (w.findComponent(CaseComposerCanvas).props('steps') as StepView[])[0]
    expect(step.call?.headers).toEqual({ Authorization: '${auth.p-creator-fin-order.token}' })
    expect((execSelect(w).element as HTMLSelectElement).value).toBe('p:creator')
    // 父级回写声明之后(用例里手动同步假的调试条件手里的声明):同一键只在「本场景已声明」里
    debug.__declared.value = emittedParts(w) ?? []
    await flushPromises()
    expect(execValues(w)).toEqual(['', 'p:creator', 'c:keeper', 'c:auditor', '__direct__', '__new__'])
    w.unmount()
  })

  it('取消:不写声明,请求头不动,下拉回到原值', async () => {
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], debug: debugWith(CFG) })
    await flushPromises()
    await execSelect(w).setValue('c:keeper')
    await clickBody('[data-testid="exec-pick-cancel"]')
    expect(bodyQ('[data-testid="exec-pick"]')).toBeNull()
    expect(w.findComponent(CaseComposerCanvas).emitted('update:participants')).toBeUndefined()
    expect((w.findComponent(CaseComposerCanvas).props('steps') as StepView[])[0].call?.headers).toEqual({})
    expect((execSelect(w).element as HTMLSelectElement).value).toBe('')
    w.unmount()
  })

  it('同键复用:键在场景的别的服务上声明过 → 候选注明;显示名预填;确定 = 给同一个人加本服务', async () => {
    const auditorOnPay: ScenarioParticipant = { key: 'auditor', display: '审核人', services: { 'fin.pay': 'p-auditor-fin-pay' } }
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], participants: [auditorOnPay],
      debug: debugWith(CFG, [], { declared: [auditorOnPay] }) })
    await flushPromises()
    expect(w.find('[data-testid="exec-cand-auditor"]').text()).toContain('已在场景里')
    await execSelect(w).setValue('c:auditor')
    expect((bodyQ('[data-testid="exec-pick-display"]') as HTMLInputElement).value).toBe('审核人')
    await clickBody('[data-testid="exec-pick-ok"]')
    expect(emittedParts(w)).toEqual([{
      key: 'auditor', display: '审核人',
      services: { 'fin.pay': 'p-auditor-fin-pay', 'fin.order': 'p-auditor-fin-order' },
    }])
    w.unmount()
  })

  it('同名不同键不合并:显示名与另一位参与者相同 → 仍是两个参与者(不从名字猜同一个人)', async () => {
    const auditorHere: ScenarioParticipant = { key: 'auditor', display: '审核人', services: { 'fin.order': 'p-auditor-fin-order' } }
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], participants: [auditorHere],
      debug: debugWith(CFG, [], { declared: [auditorHere] }) })
    await flushPromises()
    await execSelect(w).setValue('c:creator')
    await setBody('[data-testid="exec-pick-display"]', '审核人')
    await clickBody('[data-testid="exec-pick-ok"]')
    expect(emittedParts(w)).toEqual([
      auditorHere,
      { key: 'creator', display: '审核人', services: { 'fin.order': 'p-creator-fin-order' } },
    ])
    w.unmount()
  })

  it('未保存的场景(没有 scenarioId):同样能按当前配置选人;账户行只说本地结论(配置里指向哪个条目 · 保存后复核)—— 不伪报账户 / 登录 / 预检通过', async () => {
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], debug: debugWith(CFG, [], { ready: false }) })
    await flushPromises()
    // 还没写执行人:这一步没有参与者那一格,仍是「保存场景后可检查」
    expect(w.find('[data-testid="step-account"]').text()).toBe('保存场景后可检查')
    expect(execValues(w)).toEqual(['', 'c:creator', 'c:keeper', 'c:auditor', '__direct__', '__new__'])
    await execSelect(w).setValue('c:keeper')
    await clickBody('[data-testid="exec-pick-ok"]')
    expect(emittedParts(w)).toEqual([{ key: 'keeper', display: 'keeper', services: { 'fin.order': 'p-keeper-fin-order' } }])
    // 父级回写声明之后(挂载夹具镜像生产用法):账户行按当前配置说这一格的本地结论,
    // 不出调整键、「检查此步」仍不可点
    const account = w.find('[data-testid="step-account"]')
    expect(account.classes()).not.toContain('gap')
    expect(account.text()).toBe('配置「SIT 标准」里指向 wms-keeper · 保存后复核账户与登录')
    expect(account.text()).not.toContain('检查通过')
    expect(w.find('[data-testid="step-account-adjust"]').exists()).toBe(false)
    expect(w.find('[data-testid="step-check"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('键不合参与者键形态的候选(存量脏数据):列出但禁选,写明原因', async () => {
    const dirty: ExecConfigRow = { ...CFG, systems: [
      { service: 'fin.order', bindings: {}, carryOverrides: {}, participants: { 'bad-key': 'x' } },
    ] }
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], debug: debugWith(dirty) })
    await flushPromises()
    const opt = w.find('[data-testid="exec-cand-bad-key"]')
    expect(opt.attributes('disabled')).toBeDefined()
    expect(opt.text()).toContain('键不合规')
    w.unmount()
  })

  it('引用的参与者组合读不到:这个服务上不出候选,下拉旁如实说一句(不拿别的东西顶上)', async () => {
    const { w } = mountCanvas({ steps: [stepOn('fin.audit')], debug: debugWith(CFG, []) })
    await flushPromises()
    expect(execValues(w)).toEqual(['', '__direct__', '__new__'])
    expect(w.find('[data-testid="exec-cand-unavailable"]').text()).toContain('引用的参与者组合读不到')
    w.unmount()
  })

  it('当前配置变了(工作选择在别处切了 / 这里临时改选):候选随之变;工作选择在别处切了而配置里没有这一格 = 没有候选', async () => {
    const debug = debugWith(CFG)
    const { w } = mountCanvas({ steps: [stepOn('fin.order')], debug })
    await flushPromises()
    expect(execValues(w)).toContain('c:creator')
    ;(debug as unknown as { currentConfig: { value: ExecConfigRow | null } }).currentConfig.value = {
      id: 4, name: '上海', isDefault: false, revision: 1,
      systems: [{ service: 'fin.order', bindings: {}, carryOverrides: {}, participants: { clerk: 'sh-clerk' } }],
    }
    await flushPromises()
    expect(execValues(w)).toEqual(['', 'c:clerk', '__direct__', '__new__'])
    ;(debug as unknown as { currentConfig: { value: ExecConfigRow | null } }).currentConfig.value = null
    await flushPromises()
    expect(execValues(w)).toEqual(['', '__direct__', '__new__'])
    w.unmount()
  })
})
