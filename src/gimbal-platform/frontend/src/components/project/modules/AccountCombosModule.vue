<!-- AccountCombosModule.vue — 账户组合模块(UPC M4 切片 11 模块表
     第 3 行,切片 13 从零交付;能力门 = account_combo 由 registry
     判定,Public 关闭 → 模块不可见)。

     设计口径(冻结设计 §5.1/§10 + 组合 v4):
     · 归属 = 当前路径项目,不设归属单选;私有 = 属主写,normal =
       admin/member 写(WRITER_ROLES),Public 模块整体不可见。
     · 区块:①组合列表(默认标记/条目摘要/引用计数/版本)
       ②新建与编辑(服务 → 身份条目;保存前探测上下文 —— 切片 7
         真实端点,不得 mock:条目逐条诊断 + 同名候选)
       ③绑定方案(组合创建与方案绑定分两笔事务:tx1 = POST 组合,
         tx2 = PUT /scenarios/{sid}/run-schemes/{schemeId} 携带
         accountComboId;失败 UI 分别显示「组合已创建」「绑定未保存」,
         草稿不显示为已保存)
       ④诊断(既有组合只读诊断,聚合布尔零明文)
       ⑤删除(被引用 409 account_combo_in_use + 引用方案清单,禁级联解绑)
     · 重试语义(验收钉):保存流恒先探测 —— 同名候选按 service 排序
       比较 {service, alias} 对,完全一致才复用组合进入绑定步;相同
       名称但条目不同不得误复用(项目内名称唯一,后端 409 兜底)。

     两代分清(第四步第二片,2026-12-27;台账 §3.179):组合表里两代并存 ——
     原有组合(service_alias,服务 → 身份条目,运行方案绑定;本模块的
     编辑器按它工作)与参与者组合(participant,一个系统内「服务 → 参与者
     → 身份条目」,只给项目执行配置的服务条目引用;界面在
     ParticipantCombosPanel)。顶部代次切换各带份数;落点规则:有参与者
     组合落参与者组合,只有原有组合落原有组合(老用户打开还是原样),都没有
     落参与者组合(新建入口在那一侧)。原有组合那一段的行为不变。 -->
<template>
  <section class="acb-section list-frame__fill" data-testid="prj-acb-section">
    <header class="acb-head">
      <h2>账户组合</h2>
      <p class="hint">
        项目内共享的身份映射,归属当前项目,分两代:原有组合 =「服务 → 身份
        条目」,运行方案经 accountComboId 绑定(默认项仅作新方案预选提示);
        参与者组合 = 一个系统内「服务 → 参与者 → 身份条目」,给项目执行配置的
        服务条目引用。两代并存期间列表一直分清,旧组合不自动转换。
      </p>
    </header>

    <div v-if="loading && gen === 'legacy'" class="hint list-frame__state">加载中…</div>
    <p v-else-if="listError" class="hint list-frame__state" data-testid="prj-acb-err">
      账户组合读取失败 —— 不代表项目没有组合,刷新重试。
    </p>
    <template v-else>
      <!-- 代次切换:两边各带份数;切换是纯端上状态(两代一起取过了) -->
      <div class="acb-gen" role="tablist" aria-label="组合代次">
        <button type="button" class="acb-gen-btn" role="tab"
                :class="{ 'is-on': gen === 'legacy' }" :aria-selected="gen === 'legacy'"
                data-testid="prj-acb-gen-legacy" @click="pickGen('legacy')">
          原有组合 <span class="acb-gen-n">{{ rows.length }}</span>
        </button>
        <button type="button" class="acb-gen-btn" role="tab"
                :class="{ 'is-on': gen === 'participant' }" :aria-selected="gen === 'participant'"
                data-testid="prj-acb-gen-participant" @click="pickGen('participant')">
          参与者组合 <span class="acb-gen-n">{{ participantRows.length }}</span>
        </button>
      </div>

      <template v-if="gen === 'legacy'">
      <div v-if="canCreate" class="acb-actions">
        <button type="button" class="act-btn primary" data-testid="prj-acb-new"
                @click="openCreate">新建组合</button>
      </div>

      <!-- 删除冲突(409 in_use):引用方案清单,禁级联解绑(§5.1) -->
      <div v-if="deleteConflict" class="acb-conflict" data-testid="prj-acb-inuse">
        <p class="conflict-title">
          「{{ deleteConflict.name }}」被 {{ deleteConflict.schemes.length }} 个方案引用,须先解绑或换绑后再删除。
        </p>
        <ul class="conflict-list">
          <li v-for="s in deleteConflict.schemes" :key="`${s.scenarioId}/${s.schemeId}`">
            方案「{{ s.schemeName }}」· 场景「{{ s.scenarioName }}」
          </li>
        </ul>
        <button type="button" class="act-btn" data-testid="prj-acb-inuse-dismiss"
                @click="deleteConflict = null">知道了</button>
      </div>

      <!-- 列表体:固定骨架的滑轨体(客户端分页);区块卡即列表卡,不再叠卡底 -->
      <ListBody card class="acb-rail" :reset-key="page">
      <table v-if="rows.length" class="slib-table">
          <thead><tr>
            <th>组合</th>
            <th>条目(服务 → 身份条目)</th>
            <th style="width:6rem">默认</th>
            <th style="width:7rem">引用方案</th>
            <th style="width:5.5rem">版本</th>
            <th style="width:21rem" class="c-center">操作</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in paged" :key="r.id" class="slib-row"
                :data-testid="`prj-acb-${r.id}`">
              <td>
                <div class="sl-name">{{ r.name }}</div>
                <div v-if="r.description" class="muted acb-desc">{{ r.description }}</div>
              </td>
              <td class="muted">
                <span v-if="r.entries.length" class="acb-entries">
                  <span v-for="(e, i) in r.entries" :key="`${e.service}/${e.alias}`"
                        class="acb-entry"><code>{{ e.service }}</code> → {{ e.alias }}<template v-if="i < r.entries.length - 1">;</template></span>
                </span>
                <span v-else>—(空组合)</span>
              </td>
              <td><span v-if="r.isDefault" class="acb-default">默认</span><span v-else class="muted">—</span></td>
              <td class="mono muted">{{ r.referenceCount }}</td>
              <td class="mono muted">r{{ r.revision }}</td>
              <td class="c-center" @click.stop>
                <!-- 绑定方案写在方案那一侧(组合行上没有这一位),读项目级的键;
                     编辑 / 设默认 / 删除读行能力位(授权体系切片 2c,缺位即只读) -->
                <button v-if="canWrite" type="button" class="act-btn"
                        :data-testid="`prj-acb-bind-${r.id}`"
                        @click="openBind(r)">绑定方案</button>
                <button v-if="rowActs(r).edit" type="button" class="act-btn"
                        :data-testid="`prj-acb-edit-${r.id}`"
                        @click="openEdit(r)">编辑</button>
                <button type="button" class="act-btn"
                        :data-testid="`prj-acb-diag-${r.id}`"
                        @click="openDiag(r)">诊断</button>
                <button v-if="rowActs(r).setDefault" type="button" class="act-btn"
                        :disabled="busy" :data-testid="`prj-acb-default-${r.id}`"
                        @click="setDefaultRow(r)">设为默认</button>
                <button v-if="rowActs(r).delete" type="button" class="act-btn danger"
                        :disabled="busy" :data-testid="`prj-acb-del-${r.id}`"
                        @click="removeRow(r)">删除</button>
              </td>
            </tr>
          </tbody>
      </table>
      <p v-else class="hint list-frame__state" data-testid="prj-acb-empty">
        项目还没有账户组合{{ canCreate ? ' —— 新建后在方案工作台绑定使用' : '' }}。
      </p>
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
      </template>

      <!-- 参与者组合那一代(第四步第二片):列表与编辑器在面板里;写动作完成后
           经 changed 请本模块重取两代 -->
      <ParticipantCombosPanel
        v-else
        :context="context"
        :rows="participantRows"
        :loading="loading"
        @changed="reload"
      />
    </template>

    <!-- ══ 新建 / 编辑 / 绑定 对话框(单容器三态;原有组合)═════════ -->
    <div v-if="dialog" class="acb-mask" @click.self="closeDialog">
      <div class="acb-dialog" data-testid="prj-acb-dialog">
        <h3>{{ dialog === 'create' ? '新建账户组合' : dialog === 'edit' ? `编辑:${editTarget?.name}` : `绑定方案:${bindTarget?.name}` }}</h3>
        <p v-if="dialog !== 'bind'" class="hint">
          归属 = 当前项目(不设归属单选);条目 = 服务键 → 已登记身份条目,
          一条一服务。
        </p>

        <!-- 组合表单(create / edit)-->
        <template v-if="dialog !== 'bind'">
          <label class="f-row">名称
            <input v-model="form.name" class="slib-search" maxlength="64"
                   placeholder="组合名称(项目内唯一,≤64 字)"
                   data-testid="prj-acb-name" />
          </label>
          <label class="f-row">描述
            <input v-model="form.description" class="slib-search" maxlength="2048"
                   placeholder="可选"
                   data-testid="prj-acb-desc" />
          </label>
          <div class="f-row">
            <span>条目</span>
            <div class="acb-entry-rows" data-testid="prj-acb-entries">
              <div v-for="(e, i) in form.entries" :key="i" class="acb-entry-row">
                <input v-model="e.service" class="slib-search acb-svc" maxlength="128"
                       list="acb-service-options" placeholder="服务键"
                       :data-testid="`prj-acb-svc-${i}`" />
                <datalist id="acb-service-options">
                  <option v-for="s in serviceNames" :key="s" :value="s" />
                </datalist>
                <select v-model="e.alias" class="acb-alias"
                        :data-testid="`prj-acb-alias-${i}`">
                  <option value="" disabled>— 选择身份条目 —</option>
                  <!-- 已删别名:disabled option 保值可见(重选即恢复)-->
                  <option v-if="degradedAlias(e)" :value="e.alias" disabled>
                    {{ e.alias }}(已删,请重选)
                  </option>
                  <option v-for="a in aliasCandidates(e.service)" :key="a"
                          :value="a">{{ a }}</option>
                </select>
                <button type="button" class="act-btn danger" tabindex="-1"
                        :data-testid="`prj-acb-entry-del-${i}`"
                        @click="removeEntry(i)">移除</button>
              </div>
              <p v-if="!form.entries.length" class="hint">暂无条目 —— 空组合可先建后补。</p>
            </div>
            <button type="button" class="act-btn" data-testid="prj-acb-entry-add"
                    @click="addEntry">+ 加一条</button>
          </div>
          <label v-if="dialog === 'create'" class="f-check">
            <input v-model="form.isDefault" type="checkbox"
                   data-testid="prj-acb-isdefault" /> 设为项目默认(仅作新方案预选提示)
          </label>

          <!-- ① 探测上下文(切片 7 真实端点;条目逐条诊断 + 同名候选)-->
          <div v-if="probe" class="acb-probe" data-testid="prj-acb-probe">
            <p v-if="probeBlocked" class="probe-block" data-testid="prj-acb-probe-block">
              {{ probeBlocked }}
            </p>
            <p v-else-if="nameBlock" class="probe-block" data-testid="prj-acb-name-block">
              {{ nameBlock }}
            </p>
            <table v-if="probe.entries.length" class="probe-table">
              <thead><tr><th>服务</th><th>条目</th><th>注册</th><th>同基</th><th>系统/实例</th><th>我的账户</th><th v-if="isNormal">项目池</th></tr></thead>
              <tbody>
                <tr v-for="(d, i) in probe.entries" :key="i"
                    :class="{ 'is-bad': !d.ok }"
                    :data-testid="`prj-acb-probe-entry-${i}`">
                  <td><code>{{ d.service }}</code></td>
                  <td>{{ d.alias }}</td>
                  <td :class="{ bad: !d.aliasRegistered }">{{ d.aliasRegistered ? '✓' : '未登记' }}</td>
                  <td :class="{ bad: d.aliasRegistered && !d.baseMatch }">{{ d.baseMatch ? '✓' : '异基' }}</td>
                  <td class="muted">{{ d.system ?? '—' }} / {{ d.instanceCount }}</td>
                  <td :class="{ warn: !d.myAccountsLoaded }">
                    {{ d.myAccountsLoaded ? '已装载' : '未装载(执行前需装载)' }}
                  </td>
                  <td v-if="isNormal" class="muted">
                    {{ d.projectAccountsAvailable ? '可用' : '—' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="hint">
            探测上下文为只读(草稿不落库);「已装载」为运行信号 —— 执行池
            按 credentialSource 链取账户,组合不决定凭证来源。
          </p>
        </template>

        <!-- ② 绑定方案(create 可选 / bind 主体):同项目场景 → 方案 -->
        <div v-if="showBind" class="f-row acb-bind" data-testid="prj-acb-bindzone">
          <span>绑定方案(可选{{ dialog === 'bind' ? '' : ',保存组合后绑定' }})</span>
          <div class="acb-bind-rows">
            <select v-model="bindScenarioId" class="acb-alias" data-testid="prj-acb-bind-scenario"
                    :disabled="scenarioLoading" @change="onBindScenarioChange">
              <option value="" disabled>— 选择同项目场景 —</option>
              <option v-for="s in scenarioOptions" :key="s.scenarioId"
                      :value="s.scenarioId">{{ s.name }}</option>
            </select>
            <select v-model="bindSchemeId" class="acb-alias" data-testid="prj-acb-bind-scheme"
                    :disabled="!bindScenarioId || schemeLoading">
              <option value="" disabled>{{ schemeLoading ? '加载方案中…' : '— 选择运行方案 —' }}</option>
              <!-- 改造计划 S11(退役清单「原有 service_alias 组合及方案绑定:S11 转兼容区,组合页
                   「绑定到方案」只对旧兼容方案保留」):新方案不带账户组合(参与者与映射来自执行
                   配置),禁选并说明;blocked 的照旧禁选 -->
              <option v-for="s in schemeOptions" :key="s.schemeId" :value="s.schemeId"
                      :disabled="s.repairStatus === 'blocked' || !schemeIsCompat(s)">
                {{ s.name }}{{ s.isDefault ? '(默认)' : '' }}{{ s.repairStatus === 'blocked' ? '(待修复,不可改绑)' : (!schemeIsCompat(s) ? '(新方案,不绑组合)' : '') }}
              </option>
            </select>
            <p v-if="bindScenarioId && !schemeLoading && !schemeLoadError && !schemeOptions.length"
               class="hint">该场景暂无运行方案。</p>
            <!-- 失败不当「没有方案」:错误行 + 就地重试(§3.88 同款②) -->
            <p v-if="schemeLoadError" class="acb-err" data-testid="prj-acb-bind-scheme-err">
              方案加载失败({{ schemeLoadError }})
              <button type="button" class="acb-err-retry"
                      data-testid="prj-acb-bind-scheme-retry"
                      @click="onBindScenarioChange">重试</button>
            </p>
            <p v-if="scenarioLoadError" class="acb-err" data-testid="prj-acb-bind-scenario-err">
              场景候选加载失败({{ scenarioLoadError }})
              <button type="button" class="acb-err-retry"
                      data-testid="prj-acb-bind-scenario-retry"
                      @click="loadBindSources">重试</button>
            </p>
          </div>
          <p class="hint">组合与方案父场景须同项目(硬同区);blocked 方案须经
            方案工作台修复命令改绑。方案层的组合绑定只对旧兼容方案保留(改造计划 S11):
            新方案的参与者与映射来自执行配置,不绑组合。</p>
        </div>

        <!-- ══ 两笔事务的状态横幅(验收钉:分别显示,草稿不显示为已保存)-->
        <div v-if="createdCombo" class="acb-created" data-testid="prj-acb-created">
          组合已创建:{{ createdCombo.name }}<span v-if="createdCombo.reused">(复用同名同条目组合)</span>
        </div>
        <div v-if="bindError" class="acb-binderror" data-testid="prj-acb-binderror">
          绑定未保存:{{ bindError }}
        </div>
        <p v-if="formError" class="acb-formerror" data-testid="prj-acb-formerror">{{ formError }}</p>

        <div class="f-actions">
          <button type="button" class="act-btn" data-testid="prj-acb-cancel"
                  :disabled="flowBusy" @click="closeDialog">取消</button>
          <!-- 重试:createdCombo 在场且绑定失败 → 重试保存(先探测复用)-->
          <button v-if="createdCombo && bindError" type="button" class="act-btn primary"
                  data-testid="prj-acb-retry" :disabled="flowBusy" @click="saveCreate">重试保存</button>
          <button v-else-if="dialog !== 'bind'" type="button" class="act-btn primary"
                  data-testid="prj-acb-save" :disabled="flowBusy" @click="onSave">
            {{ dialog === 'create' ? (hasBindTarget ? '创建并绑定' : '创建组合') : '保存修改' }}
          </button>
          <button v-else type="button" class="act-btn primary"
                  data-testid="prj-acb-save" :disabled="flowBusy || !hasBindTarget"
                  @click="saveBindOnly">绑定到方案</button>
        </div>
      </div>
    </div>

    <!-- ══ 诊断对话框(既有组合;聚合布尔零明文)═════════════════ -->
    <div v-if="diagRow" class="acb-mask" @click.self="closeDiag">
      <div class="acb-dialog" data-testid="prj-acb-diag-dialog">
        <h3>诊断:{{ diagRow.name }}</h3>
        <p class="hint">条目注册事实与解析信号(查看者 = 本人池;项目池仅协作项目)——
          不含任何账号信息。</p>
        <div v-if="diagLoading" class="hint">加载中…</div>
        <table v-else-if="diag?.entries.length" class="probe-table">
          <thead><tr><th>服务</th><th>条目</th><th>注册</th><th>同基</th><th>系统/实例</th><th>我的账户</th><th v-if="isNormal">项目池</th></tr></thead>
          <tbody>
            <tr v-for="(d, i) in diag.entries" :key="i" :class="{ 'is-bad': !d.ok }"
                :data-testid="`prj-acb-diag-entry-${i}`">
              <td><code>{{ d.service }}</code></td>
              <td>{{ d.alias }}</td>
              <td :class="{ bad: !d.aliasRegistered }">{{ d.aliasRegistered ? '✓' : '未登记' }}</td>
              <td :class="{ bad: d.aliasRegistered && !d.baseMatch }">{{ d.baseMatch ? '✓' : '异基' }}</td>
              <td class="muted">{{ d.system ?? '—' }} / {{ d.instanceCount }}</td>
              <td :class="{ warn: !d.myAccountsLoaded }">
                {{ d.myAccountsLoaded ? '已装载' : '未装载(执行前需装载)' }}
              </td>
              <td v-if="isNormal" class="muted">{{ d.projectAccountsAvailable ? '可用' : '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else-if="diag" class="hint" data-testid="prj-acb-diag-empty">空组合 —— 无条目可诊断。</p>
        <p v-else class="hint" data-testid="prj-acb-diag-err">诊断读取失败,请重试。</p>
        <div class="f-actions">
          <button type="button" class="act-btn" data-testid="prj-acb-diag-close"
                  @click="closeDiag">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  createAccountCombo, deleteAccountCombo, getComboDiagnosis,
  listAccountCombos, probeComboContext, setDefaultAccountCombo,
  updateAccountCombo,
  type AccountComboEntry, type ParticipantComboRow, type ServiceAliasComboRow,
  type ComboProbeContext,
} from '@/api/accountCombos'
import { listAllAliases } from '@/api/service-aliases'
import { listServices } from '@/api/services'
import {
  listProjectScenarios, listRunSchemes, updateRunScheme,
  type SchemeV2,
} from '@/api/scenario-composer'
import { ApiError } from '@/api/httpError'
import { useProjectStore } from '@/stores/project'
import { useClientPager } from '@/composables/useClientPager'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import { confirmAction } from '@/utils/confirmAction'
import { accountComboRowActions } from '@/utils/rowCaps'
import { landingGeneration } from '@/utils/participant-combos'
import { schemeIsCompat, schemeSaveBody } from '@/utils/scheme-workbench'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import type { ProjectContext } from '@/api/projects'
import ParticipantCombosPanel from './ParticipantCombosPanel.vue'

const props = defineProps<{ context: ProjectContext }>()

const projectId = computed(() => props.context.id)
/** 没有行可读的两处读表 C 的键(与后端门同键):新建 = content.create;绑定
 *  方案写在方案那一侧,组合行上没有这一位 = content.write。行上的编辑 / 设
 *  默认 / 删除读行能力位(上界 content.write / content.delete;私有属主 /
 *  normal 可写角色,归档即关)。 */
const canCreate = computed(() =>
  props.context.effectivePermissions['content.create'] === true)
const canWrite = computed(() =>
  props.context.effectivePermissions['content.write'] === true)

/** 行上的动作只读行能力位(适配在 utils/rowCaps.ts):缺位一律只读。 */
function rowActs(r: ServiceAliasComboRow) {
  return accountComboRowActions(r.capabilities, { isDefault: r.isDefault })
}
/** 项目池信号仅 normal 项目(§7:私有凭证池关闭;后端同样只算 normal)。 */
const isNormal = computed(() => props.context.kind === 'normal')

const store = useProjectStore()
/** 原有组合(service_alias)—— 本模块列表与编辑器的那一代 */
const rows = ref<ServiceAliasComboRow[]>([])
/** 参与者组合(participant)—— 交给 ParticipantCombosPanel(第四步第二片) */
const participantRows = ref<ParticipantComboRow[]>([])
/** 列表客户端分页(一次拉全,切片在端上);每页行数走用户偏好。 */
const { page, pageSize, paged } = useClientPager(() => rows.value, 20, 'prj-account-combos')

// ── 两代分清:代次切换与落点 ──────────────────────────────────────
type Gen = 'participant' | 'legacy'
const gen = ref<Gen>('participant')
/** 装载中用户点过切换:落点规则不再覆盖用户的选择 */
let genTouched = false
let landed = false

function pickGen(g: Gen): void {
  genTouched = true
  gen.value = g
}

const loading = ref(true)
/** 读失败(FE-02:失败≠空态);404 not_found(project 寻址)上报
 *  reportFailure → 项目级失效进错误态,其余局部提示。 */
const listError = ref(false)
const busy = ref(false)

async function reload(): Promise<void> {
  loading.value = true
  listError.value = false
  try {
    // 两代一起取(不带 kind = 全部),端上按 kind 分开 —— 份数、落点、
    // 两张列表都靠这一次;存量行不带 kind 按原有组合
    const all = await listAccountCombos(projectId.value)
    const legacy: ServiceAliasComboRow[] = []
    const participant: ParticipantComboRow[] = []
    for (const r of all) {
      if (r.kind === 'participant') participant.push(r as ParticipantComboRow)
      else legacy.push(r as ServiceAliasComboRow)
    }
    rows.value = legacy
    participantRows.value = participant
    if (!landed) {
      landed = true
      if (!genTouched) {
        gen.value = landingGeneration(participant.length > 0, legacy.length > 0)
      }
    }
  } catch (e) {
    store.reportFailure(projectId.value, e, 'project')
    if (store.entryOf(projectId.value)?.state !== 'error') listError.value = true
  } finally {
    loading.value = false
  }
}

onMounted(() => { void reload() })

// ── 条目编辑辅助(注册表候选;注册表不可达 → 候选空,不阻塞编辑)──
const serviceNames = ref<string[]>([])
const aliasRows = ref<{ aliasName: string; baseService: string }[]>([])

function aliasCandidates(service: string): string[] {
  const s = service.trim()
  if (!s) return []
  return aliasRows.value.filter((a) => a.baseService === s)
    .map((a) => a.aliasName)
}

/** 存量别名已不在注册表(被删)→ disabled option 保值可见可存。 */
function degradedAlias(e: AccountComboEntry): boolean {
  // select v-model 在无匹配 option 时(selectedIndex=-1)写 undefined —— 守卫
  const a = (e.alias ?? '').trim()
  return a !== '' && !aliasRows.value.some((r) => r.aliasName === a)
}

// ── 新建 / 编辑 / 绑定对话框(单容器三态)────────────────────────
type DialogMode = 'create' | 'edit' | 'bind'
const dialog = ref<DialogMode | null>(null)
const editTarget = ref<ServiceAliasComboRow | null>(null)
const bindTarget = ref<ServiceAliasComboRow | null>(null)

const form = ref<{
  name: string; description: string
  entries: AccountComboEntry[]; isDefault: boolean
}>({ name: '', description: '', entries: [], isDefault: false })

/** 探测上下文(保存流与重试共用的判定源;切片 7 真实端点)。 */
const probe = ref<ComboProbeContext | null>(null)
const probeBlocked = ref('')
const nameBlock = ref('')
const formError = ref('')

/** tx1 产物:「组合已创建」横幅的数据(reused = 探测复用,未再创建)。 */
const createdCombo = ref<{ id: number; name: string; reused: boolean } | null>(null)
/** tx2 失败:「绑定未保存」横幅。 */
const bindError = ref('')
const probing = ref(false)
const saving = ref(false)
const binding = ref(false)
const flowBusy = computed(() => probing.value || saving.value || binding.value)

/** create 模式下绑定区随表单出现;bind 模式只有绑定区。 */
const showBind = computed(() => dialog.value === 'bind' || dialog.value === 'create')
const bindScenarioId = ref('')
const bindSchemeId = ref('')
const scenarioOptions = ref<{ scenarioId: string; name: string }[]>([])
const scenarioLoading = ref(false)
const scenarioLoadError = ref('')
const schemeOptions = ref<SchemeV2[]>([])
const schemeLoading = ref(false)
const schemeLoadError = ref('')
/** 方案候选请求的序号:响应按发起时的场景归位,只认最近一次 */
let schemeSeq = 0
const hasBindTarget = computed(() => bindScenarioId.value !== '' && bindSchemeId.value !== '')

function resetDialogState(): void {
  probe.value = null
  probeBlocked.value = ''
  nameBlock.value = ''
  formError.value = ''
  createdCombo.value = null
  bindError.value = ''
  bindScenarioId.value = ''
  bindSchemeId.value = ''
  schemeOptions.value = []
  scenarioLoadError.value = ''
  schemeLoadError.value = ''
}

function openCreate(): void {
  editTarget.value = null
  bindTarget.value = null
  form.value = { name: '', description: '', entries: [emptyEntry()], isDefault: false }
  resetDialogState()
  dialog.value = 'create'
  void loadBindSources()
}

function openEdit(r: ServiceAliasComboRow): void {
  editTarget.value = r
  bindTarget.value = null
  form.value = {
    name: r.name, description: r.description,
    entries: r.entries.map((e) => ({ ...e })), isDefault: r.isDefault,
  }
  resetDialogState()
  dialog.value = 'edit'
}

function openBind(r: ServiceAliasComboRow): void {
  bindTarget.value = r
  editTarget.value = null
  resetDialogState()
  dialog.value = 'bind'
  void loadBindSources()
}

function closeDialog(): void {
  if (flowBusy.value) return
  dialog.value = null
  editTarget.value = null
  bindTarget.value = null
}

function emptyEntry(): AccountComboEntry {
  return { service: '', alias: '' }
}
function addEntry(): void {
  form.value.entries.push(emptyEntry())
}
function removeEntry(i: number): void {
  form.value.entries.splice(i, 1)
}

/** 绑定候选:同项目场景(硬同区,跨项目后端 422 scope_mismatch 兜底)
 *  → 场景的运行方案(blocked 不可改绑,§20.3)。失败不当「没有候选」:
 *  显性成错误行 + 就地重试(§3.88 同款②;修前 catch 落空,失败显示成
 *  「该场景暂无运行方案」)。 */
async function loadBindSources(): Promise<void> {
  if (scenarioOptions.value.length || scenarioLoading.value) return
  scenarioLoading.value = true
  scenarioLoadError.value = ''
  try {
    const page = await listProjectScenarios(projectId.value, { page: 1, page_size: 100 })
    scenarioOptions.value = page.items.map((it) => ({
      scenarioId: it.meta.scenarioId, name: it.meta.name,
    }))
  } catch (e) {
    scenarioLoadError.value = (e as Error).message || '未知错误'
  } finally {
    scenarioLoading.value = false
  }
}

/** 方案候选按发起时的场景归位:切换后前一次的晚到响应作废(与
 *  useSchemeLists 同一纪律)。 */
async function onBindScenarioChange(): Promise<void> {
  bindSchemeId.value = ''
  schemeOptions.value = []
  schemeLoadError.value = ''
  const sid = bindScenarioId.value
  if (!sid) return
  const mine = ++schemeSeq
  schemeLoading.value = true
  try {
    const list = await listRunSchemes(sid)
    if (schemeSeq !== mine) return             // 期间又切过场景:这一次作废
    schemeOptions.value = list
  } catch (e) {
    if (schemeSeq !== mine) return
    schemeOptions.value = []
    schemeLoadError.value = (e as Error).message || '未知错误'
  } finally {
    if (schemeSeq === mine) schemeLoading.value = false
  }
}

/** 保存流(create):探测 → (复用 ∨ 创建)= tx1 → 绑定 = tx2。
 *  恒先探测 —— 这就是重试语义:同名同条目(exactMatch)才复用组合,
 *  相同名称条目不同不得误复用(项目内名称唯一)。 */
async function saveCreate(): Promise<void> {
  if (flowBusy.value) return
  bindError.value = ''
  formError.value = ''
  probeBlocked.value = ''
  nameBlock.value = ''

  const name = form.value.name.trim()
  if (!name) { formError.value = '组合名称必填'; return }
  const entries = form.value.entries
    .map((e) => ({ service: (e.service ?? '').trim(), alias: (e.alias ?? '').trim() }))
  if (entries.some((e) => !e.service || !e.alias)) {
    formError.value = '每条条目须同时填写服务键与身份条目'
    return
  }
  const services = new Set(entries.map((e) => e.service))
  if (services.size !== entries.length) {
    formError.value = '一条一服务:同一服务键不得重复'
    return
  }

  // ① 探测上下文(切片 7 真实端点,不得 mock;草稿不落库)
  probing.value = true
  let ctx: ComboProbeContext
  try {
    ctx = await probeComboContext(projectId.value, { name, entries })
  } catch (e) {
    probing.value = false
    showError('探测上下文', undefined, (e as Error).message)
    return
  }
  probing.value = false
  probe.value = ctx

  const bad = ctx.entries.find((d) => !d.ok)
  if (bad) {
    probeBlocked.value = `条目 ${bad.service} → ${bad.alias} 不可保存:` +
      (bad.aliasRegistered ? '别名与服务键不同基,须同基础服务' : '身份条目未登记')
    return
  }
  if (ctx.nameExists && !ctx.exactMatch) {
    // 相同名称但 {service, alias} 对不完全一致 → 不得误复用(重试改了
    // 条目同样拦下);项目内名称唯一,继续创建只会 409 —— 在此指路改名。
    nameBlock.value = '项目内已有同名组合但条目不同 —— 不得复用;' +
      '组合名称项目内唯一,请修改名称或条目'
    return
  }

  // ② tx1:复用(探测 exactMatch)或创建
  if (!createdCombo.value) {
    if (ctx.exactMatch && ctx.matchingComboId != null) {
      createdCombo.value = { id: ctx.matchingComboId, name, reused: true }
    } else {
      saving.value = true
      // 创建回包是两代通用的行;这里只取 id 与名称(本模块只建原有组合)
      let row: { id: number; name: string }
      try {
        row = await createAccountCombo(projectId.value, {
          name, description: form.value.description, entries,
          isDefault: form.value.isDefault,
        })
      } catch (e) {
        saving.value = false
        if (e instanceof ApiError && e.hasCode('account_combo_name_exists')) {
          formError.value = '创建失败:组合名称项目内唯一,请改名'
        } else if (e instanceof ApiError && e.hasCode('account_combo_entry_invalid')) {
          formError.value = '创建失败:条目形状或重复服务不合法'
        } else {
          showError('创建组合', undefined, (e as Error).message)
        }
        return
      }
      saving.value = false
      createdCombo.value = { id: row.id, name: row.name, reused: false }
    }
  }
  // tx1 落定(「组合已创建」横幅由 createdCombo 呈现);组合已在库,刷新列表
  await reload()

  // ③ tx2:绑定(可选;失败时组合保持已创建,UI 显示「绑定未保存」)
  if (dialog.value === 'create' && hasBindTarget.value) {
    binding.value = true
    try {
      await doBind(createdCombo.value.id, bindScenarioId.value, bindSchemeId.value)
      binding.value = false
      toast.success(`组合「${createdCombo.value.name}」已绑定方案`)
      closeDialogAfterSuccess()
      return
    } catch (e) {
      binding.value = false
      // 两笔事务各自反馈:组合已创建 + 绑定未保存;草稿保持原样(不清表单、
      // 不显示为已保存),「重试保存」先探测复用再重绑。
      bindError.value = e instanceof Error ? e.message : String(e)
      return
    }
  }
  toast.success(createdCombo.value.reused
    ? `已复用组合「${createdCombo.value.name}」`
    : `已创建组合「${createdCombo.value.name}」`)
  closeDialogAfterSuccess()
}

/** bind 模式:既有组合绑定方案(单笔事务;失败显示「绑定未保存」)。 */
async function saveBindOnly(): Promise<void> {
  if (flowBusy.value || !bindTarget.value || !hasBindTarget.value) return
  bindError.value = ''
  formError.value = ''
  binding.value = true
  try {
    await doBind(bindTarget.value.id, bindScenarioId.value, bindSchemeId.value)
    binding.value = false
    toast.success(`组合「${bindTarget.value.name}」已绑定方案`)
    await reload()
    closeDialogAfterSuccess()
  } catch (e) {
    binding.value = false
    bindError.value = e instanceof Error ? e.message : String(e)
  }
}

/** 绑定写面(组合 v4 §5.2:复用 /run-schemes,零新端点):整包回传方案
 *  现值 + accountComboId + expectedRevision CAS;每次尝试重取方案列表
 *  (fresh revision,并发保存不静默覆盖)。写入体走 utils/scheme-workbench 的
 *  schemeSaveBody 单源(不回传读面事实,含兼容判定)。改造计划 S11:只对旧兼容
 *  方案开放 —— 下拉里新方案已禁选,这里按重取到的现值再拦一道(下拉选好之后方案
 *  在别处被清成新方案的,不把它重新写成兼容方案)。 */
async function doBind(comboId: number, scenarioId: string, schemeId: string): Promise<void> {
  const schemes = await listRunSchemes(scenarioId)
  const scheme = schemes.find((s) => s.schemeId === schemeId)
  if (!scheme) throw new Error('方案不存在或已被删除,请重新选择')
  if (scheme.repairStatus === 'blocked') {
    throw new Error('方案组合依赖待修复(blocked),须经方案工作台修复命令改绑')
  }
  if (!schemeIsCompat(scheme)) {
    throw new Error('新方案不绑账户组合:参与者与映射来自执行配置。方案的组合绑定只对旧兼容方案保留,请换一个方案')
  }
  await updateRunScheme(scenarioId, schemeId, {
    ...schemeSaveBody(scheme),
    accountComboId: comboId,
    expectedRevision: scheme.revision,
  })
}

function closeDialogAfterSuccess(): void {
  dialog.value = null
  editTarget.value = null
  bindTarget.value = null
}

// ── 编辑保存(PATCH 整体替换式:变更域显式给值)───────────────────
async function saveEdit(): Promise<void> {
  if (flowBusy.value || !editTarget.value) return
  formError.value = ''
  const name = form.value.name.trim()
  if (!name) { formError.value = '组合名称必填'; return }
  const entries = form.value.entries
    .map((e) => ({ service: (e.service ?? '').trim(), alias: (e.alias ?? '').trim() }))
  if (entries.some((e) => !e.service || !e.alias)) {
    formError.value = '每条条目须同时填写服务键与身份条目'
    return
  }
  if (new Set(entries.map((e) => e.service)).size !== entries.length) {
    formError.value = '一条一服务:同一服务键不得重复'
    return
  }
  const t = editTarget.value
  const body: Parameters<typeof updateAccountCombo>[2] = {}
  if (name !== t.name) body.name = name
  if (form.value.description !== t.description) body.description = form.value.description
  if (JSON.stringify(entries) !== JSON.stringify(t.entries)) body.entries = entries
  if (Object.keys(body).length === 0) {
    toast.info('没有变更')
    closeDialogAfterSuccess()
    return
  }
  saving.value = true
  try {
    await updateAccountCombo(projectId.value, t.id, body)
    saving.value = false
    toast.success('组合已保存')
    await reload()
    closeDialogAfterSuccess()
  } catch (e) {
    saving.value = false
    if (e instanceof ApiError && e.hasCode('account_combo_name_exists')) {
      formError.value = '保存失败:组合名称项目内唯一,请改名'
    } else if (e instanceof ApiError && e.hasCode('account_combo_entry_invalid')) {
      formError.value = '保存失败:条目形状或重复服务不合法'
    } else {
      showError('保存组合', undefined, (e as Error).message)
    }
  }
}

// 保存按钮分派:create/bind 走两笔事务流,edit 走 PATCH
function onSave(): void {
  if (dialog.value === 'edit') void saveEdit()
  else void saveCreate()
}

// ── 设默认 / 删除 ────────────────────────────────────────────────
/** 删除冲突(409 in_use):引用方案清单内联展示,禁级联解绑(§5.1)。 */
interface InUseSchemeRef {
  schemeId: string; schemeName: string
  scenarioId: string; scenarioName: string
}
const deleteConflict = ref<{ name: string; schemes: InUseSchemeRef[] } | null>(null)

async function setDefaultRow(r: ServiceAliasComboRow): Promise<void> {
  busy.value = true
  try {
    await setDefaultAccountCombo(projectId.value, r.id)
    toast.success(`已设为默认:${r.name}`)
    await reload()
  } catch (e) {
    showError('设为默认', undefined, (e as Error).message)
  } finally {
    busy.value = false
  }
}

async function removeRow(r: ServiceAliasComboRow): Promise<void> {
  const ok = await confirmAction(
    `删除账户组合「${r.name}」?引用它的方案将失去组合映射(执行按层序回退)。`,
    '删除账户组合',
    { danger: true, confirmButtonText: '删除' },
  )
  if (!ok) return
  busy.value = true
  deleteConflict.value = null
  try {
    await deleteAccountCombo(projectId.value, r.id)
    toast.success(`已删除:${r.name}`)
    await reload()
  } catch (e) {
    if (e instanceof ApiError && e.hasCode('account_combo_in_use')) {
      const raw = Array.isArray(e.detail?.schemes) ? e.detail?.schemes : []
      deleteConflict.value = { name: r.name, schemes: raw as InUseSchemeRef[] }
    } else {
      showError('删除组合', undefined, (e as Error).message)
    }
  } finally {
    busy.value = false
  }
}

// ── 诊断对话框(既有组合;GET /{id}/diagnosis 只读,零明文)────────
const diagRow = ref<ServiceAliasComboRow | null>(null)
const diag = ref<ComboProbeContext | null>(null)
const diagLoading = ref(false)

async function openDiag(r: ServiceAliasComboRow): Promise<void> {
  diagRow.value = r
  diag.value = null
  diagLoading.value = true
  try {
    diag.value = await getComboDiagnosis(projectId.value, r.id)
  } catch { /* diag 保持 null → 错误态 */ } finally {
    diagLoading.value = false
  }
}
function closeDiag(): void {
  diagRow.value = null
  diag.value = null
}

// ── 注册表/目录自取(候选面;不可达静默 —— 候选空,不阻塞编辑)────
onMounted(() => {
  try {
    listServices()
      .then((l) => { serviceNames.value = l.services.map((s) => s.name) })
      .catch(() => { /* 目录不可达 → 自由填写 */ })
    listAllAliases()
      .then((rs) => { aliasRows.value = rs })
      .catch(() => { /* 注册表不可达 → 候选空 */ })
  } catch { /* 同上 */ }
})
</script>

<style scoped>
.acb-section {
  display: flex;
  flex-direction: column;
  gap: 0.875rem;
  padding: 0.875rem 1rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
}
.acb-head h2 { margin: 0; font-size: 0.9375rem; font-weight: 600; color: var(--sl-ink); }
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
/* 固定骨架内区块卡本身就是列表卡:滑轨体保留 .lib-card 的表头钉顶规则,
   不再叠一层卡底 / 描边;末行固定区与列表之间 0.875(容器 gap)+0.375=1.25rem */
.acb-section .acb-rail { border: 0; box-shadow: none; background: transparent; border-radius: 0; margin-top: 0.375rem; }
.muted { color: var(--sl-ink-3); }
.mono { font-family: var(--font-mono, monospace); }
.acb-actions { display: flex; gap: 0.5rem; }
/* 代次切换(两代分清):页签式,各带份数 */
.acb-gen { display: flex; gap: 0.25rem; border-bottom: 1px solid var(--sl-line); }
.acb-gen-btn {
  padding: 0.3125rem 0.75rem; margin-bottom: -1px;
  font-size: 0.8125rem; color: var(--sl-ink-3);
  background: none; border: none; border-bottom: 2px solid transparent;
  cursor: pointer;
}
.acb-gen-btn:hover { color: var(--sl-ink); }
.acb-gen-btn.is-on {
  color: var(--sl-accent); border-bottom-color: var(--sl-accent); font-weight: 600;
}
.acb-gen-n {
  font-size: 0.6875rem; padding: 0 0.375rem; margin-left: 0.125rem;
  border-radius: 62.4375rem;
  background: var(--soft-neutral-bg); color: var(--sl-ink-3);
}
.acb-gen-btn.is-on .acb-gen-n { background: var(--sl-accent-soft); color: var(--sl-accent); }
.acb-desc {
  font-size: 0.71875rem;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 24rem;
}
.acb-entries { display: flex; flex-direction: column; gap: 0.125rem; }
.acb-entry { font-size: 0.75rem; }
.acb-entry code {
  font-family: var(--font-mono, monospace);
  background: var(--soft-neutral-bg);
  padding: 0 0.25rem; border-radius: 0.1875rem;
}
.acb-default {
  font-size: 0.71875rem;
  padding: 0.0625rem 0.5625rem;
  border-radius: 62.4375rem;
  color: var(--sl-accent);
  background: var(--sl-accent-soft);
  border: 1px solid var(--sl-accent-soft-border, var(--sl-accent));
}
.c-center { text-align: center !important; }
.act-btn {
  height: 1.6875rem;
  padding: 0 0.625rem;
  margin-right: 0.375rem;
  font-size: 0.75rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  cursor: pointer;
  white-space: nowrap;
}
.act-btn:hover:not(:disabled) { border-color: var(--sl-accent); color: var(--sl-accent); }
.act-btn.danger:hover:not(:disabled) { border-color: var(--sl-bad); color: var(--sl-bad); }
.act-btn.primary { border-color: var(--sl-accent); color: var(--sl-accent); }
.act-btn:disabled { opacity: 0.5; cursor: not-allowed; }

/* 删除冲突面板 */
.acb-conflict {
  border: 1px solid rgb(var(--proof-rgb-failed) / 0.4); background: var(--proof-failed-bg);
  border-radius: 0.5rem; padding: 0.625rem 0.75rem;
  display: flex; flex-direction: column; gap: 0.375rem;
}
.conflict-title { margin: 0; font-size: 0.8125rem; color: var(--proof-failed); font-weight: 600; }
.conflict-list { margin: 0; padding-left: 1.125rem; font-size: 0.75rem; color: var(--sl-ink-2, var(--sl-ink)); }
.conflict-list li { line-height: 1.6; }

/* 对话框 */
.acb-mask {
  position: fixed; inset: 0; z-index: 60;
  background: rgba(15, 23, 42, 0.45);
  display: flex; align-items: flex-start; justify-content: center;
  padding: 4rem 1rem 2rem;
}
.acb-dialog {
  width: min(46rem, 100%);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  padding: 1rem 1.125rem;
  display: flex; flex-direction: column; gap: 0.625rem;
  max-height: 80vh; overflow: auto;
}
.acb-dialog h3 { margin: 0; font-size: 0.9375rem; color: var(--sl-ink); }
.f-row { display: flex; flex-direction: column; gap: 0.3125rem; font-size: 0.8125rem; color: var(--sl-ink); }
.f-check { display: flex; align-items: center; gap: 0.375rem; font-size: 0.8125rem; color: var(--sl-ink); }
.acb-entry-rows { display: flex; flex-direction: column; gap: 0.375rem; }
.acb-entry-row { display: grid; grid-template-columns: 1fr 1fr auto; gap: 0.375rem; align-items: center; }
.acb-svc, .acb-alias {
  border: 1px solid var(--color-border-secondary, var(--sl-line));
  border-radius: 0.25rem;
  padding: 0.25rem 0.5rem; font-size: 0.8125rem; min-width: 0;
  background: var(--c-surface); color: var(--color-text-primary, var(--sl-ink));
}
.acb-bind-rows { display: grid; grid-template-columns: 1fr 1fr; gap: 0.375rem; }
.acb-bind .hint { font-size: 0.6875rem; }

/* 探测/诊断表 */
.acb-probe, .acb-dialog .probe-table { display: flex; flex-direction: column; gap: 0.375rem; }
.probe-table { width: 100%; border-collapse: collapse; font-size: 0.75rem; }
.probe-table th, .probe-table td {
  border-bottom: 1px solid var(--soft-neutral-bg);
  padding: 0.3125rem 0.5rem; text-align: left;
}
.probe-table th { color: var(--sl-ink-3); font-weight: 600; }
.probe-table tr.is-bad td { background: var(--proof-failed-bg); }
.probe-table td.bad { color: var(--proof-failed); font-weight: 600; }
.probe-table td.warn { color: var(--proof-warning); }
.probe-table code {
  font-family: var(--font-mono, monospace);
  background: var(--soft-neutral-bg);
  padding: 0 0.25rem; border-radius: 0.1875rem;
}

/* 两笔事务横幅 */
.acb-created {
  border: 1px solid var(--sl-accent); background: var(--sl-accent-soft);
  color: var(--sl-accent);
  border-radius: 0.375rem; padding: 0.4375rem 0.625rem; font-size: 0.8125rem; font-weight: 600;
}
.acb-binderror {
  border: 1px solid rgb(var(--proof-rgb-failed) / 0.4); background: var(--proof-failed-bg);
  color: var(--proof-failed);
  border-radius: 0.375rem; padding: 0.4375rem 0.625rem; font-size: 0.8125rem; font-weight: 600;
}
.acb-formerror { margin: 0; color: var(--proof-failed); font-size: 0.75rem; }
.acb-err { margin: 0; color: var(--proof-failed); font-size: 0.6875rem; }
.acb-err-retry { border: none; background: none; padding: 0; font: inherit; color: inherit; cursor: pointer; text-decoration: underline; }
.probe-block { margin: 0; color: var(--proof-failed); font-size: 0.8125rem; }

.f-actions { display: flex; justify-content: flex-end; gap: 0.5rem; margin-top: 0.25rem; }
</style>
