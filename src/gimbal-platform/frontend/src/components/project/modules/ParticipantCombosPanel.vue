<!-- ParticipantCombosPanel.vue — 参与者组合面板(第四步第二片,2026-12-27;
     台账 §3.179;页面稿 P04)。AccountCombosModule 代次切换里「参与者组合」
     那一代:列表、筛选、新建 / 编辑 / 复制、诊断、删除冲突,与「影响」块。

     参与者组合 = 一个系统、每个基础服务一条 {参与者键: 身份条目名},只给
     项目执行配置的服务条目引用(不绑运行方案、不做默认预选)。

     设计口径:
     · 列表一行一份:名称·描述 / 系统(回包 system)/ 参与者映射摘要 /
       被 N 套配置引用(点开「影响」)/ 修订;编辑、删除读行能力位,缺位即
       只读(授权体系切片 2c)。
     · 新建:系统(主档)→ 该系统的服务 → 每个服务若干「参与者键 → 身份
       条目」行。身份条目候选 = 注册表里基础服务为本服务的条目;存量目标
       已删保留原值并标「已删,请重选」。
     · 保存:新建恒先探测(probe-context,kind = participant,不得 mock)——
       有不可保存的行、或「同名不同内容」拦下;「同名同内容」直接复用那
       一份;再 create。编辑只提交变了的字段。后端 422 / 409 按码给中文
       提示(后端消息原样带出 —— 它点名是哪一条)。
     · 影响块(P04「预览影响」的最小版):引用它的配置 + 各自对这份组合的
       覆盖(详情 configs → 逐套取配置行里的 overrides);某一套读取失败
       只标出,不拦保存。
     · 删掉了被引用配置正覆盖着的参与者 → 保存前确认(「孤立差异失败
       关闭」在编辑侧的对应提示)。
     · 删除被引用的组合 → 409 account_combo_in_use → 冲突面板列出配置
       (链到编辑器),须先改为直接配置或改引用其他组合(禁级联解绑)。 -->
<template>
  <section class="pcb-panel" data-testid="prj-pcb-section">
    <div class="pcb-bar">
      <input v-model="query" class="slib-search pcb-search"
             placeholder="搜索名称、系统、服务、参与者键或条目名"
             data-testid="prj-pcb-search" />
      <select v-model="refFilter" class="pcb-select" data-testid="prj-pcb-ref-filter">
        <option value="all">引用情况:全部</option>
        <option value="referenced">被配置引用</option>
        <option value="unreferenced">未被引用</option>
      </select>
      <span class="hint" data-testid="prj-pcb-count">
        共 {{ rows.length }} 份{{ filtered.length !== rows.length ? `,筛出 ${filtered.length} 份` : '' }}
      </span>
      <span class="pcb-spacer" />
      <button v-if="canCreate" type="button" class="act-btn primary"
              data-testid="prj-pcb-new" @click="openCreate">新建参与者组合</button>
    </div>
    <p class="hint pcb-lede">
      参与者组合 = 一个系统内「服务 → 参与者 → 身份条目」的映射,给项目执行
      配置的服务条目引用(不绑运行方案)。它是共享的一份:改了,引用它的配置
      都跟随新修订。
    </p>

    <!-- 删除冲突(409 in_use):引用它的执行配置清单,禁级联解绑 -->
    <div v-if="deleteConflict" class="pcb-conflict" data-testid="prj-pcb-inuse">
      <p class="conflict-title">
        「{{ deleteConflict.name }}」被 {{ deleteConflict.configs.length }} 套执行配置引用,须先把这些配置改为直接配置或改引用其他组合后再删除。
      </p>
      <ul class="conflict-list">
        <li v-for="c in deleteConflict.configs" :key="c.configId">
          <RouterLink class="pcb-link" :data-testid="`prj-pcb-inuse-link-${c.configId}`"
                      :to="configLink(c.configId)" target="_blank" rel="noopener">{{ c.configName }}</RouterLink>
          <span class="muted"> · {{ c.services.join('、') }}</span>
        </li>
      </ul>
      <button type="button" class="act-btn" data-testid="prj-pcb-inuse-dismiss"
              @click="deleteConflict = null">知道了</button>
    </div>

    <!-- 列表体:固定骨架的滑轨体(客户端分页) -->
    <div v-if="loading" class="hint list-frame__state">加载中…</div>
    <ListBody v-else card class="pcb-rail" :reset-key="page">
      <table v-if="filtered.length" class="slib-table">
        <thead><tr>
          <th>组合</th>
          <th>系统</th>
          <th>参与者映射(服务: 参与者键 → 身份条目)</th>
          <th style="width:8.5rem">引用</th>
          <th style="width:5.5rem">修订</th>
          <th style="width:18rem" class="c-center">操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in paged" :key="r.id" class="slib-row" :data-testid="`prj-pcb-${r.id}`">
            <td>
              <div class="sl-name">{{ r.name }}</div>
              <div v-if="r.description" class="muted pcb-desc">{{ r.description }}</div>
            </td>
            <td>{{ r.system ?? '—' }}</td>
            <td class="muted">
              <span v-if="r.entries.length" class="pcb-entries" :data-testid="`prj-pcb-summary-${r.id}`">
                <span v-for="e in r.entries" :key="e.service" class="pcb-entry">
                  <code>{{ e.service }}</code>:
                  <span v-for="(target, key) in e.participants" :key="key" class="pcb-map">
                    {{ key }} → {{ target }}<template v-if="key !== lastKeyOf(e.participants)">;</template>
                  </span>
                </span>
              </span>
              <span v-else>—(空组合)</span>
            </td>
            <td class="c-center">
              <button v-if="(r.configReferenceCount ?? 0) > 0" type="button" class="pcb-chip"
                      :data-testid="`prj-pcb-refs-${r.id}`" @click="openImpact(r)">
                被 {{ r.configReferenceCount }} 套配置引用
              </button>
              <span v-else class="muted">—</span>
              <!-- 被配置引用的组合归项目管理员改(改造计划 S09 评审项):这一行没有
                   改的权限(成员)时说明一句 —— 编辑键按能力位不出,光少了键不知道为什么 -->
              <span v-if="(r.configReferenceCount ?? 0) > 0 && !rowActs(r).edit"
                    class="muted pcb-locked" :data-testid="`prj-pcb-locked-${r.id}`">
                被配置引用的组合只有项目管理员能改
              </span>
            </td>
            <td class="mono muted">r{{ r.revision }}</td>
            <td class="c-center" @click.stop>
              <!-- 编辑 / 删除读行能力位(缺位即只读);诊断只读不加门;
                   复制 = 新建的一份(读项目级 content.create) -->
              <!-- 删除在途时编辑 / 复制也不可点:给刚删掉的组合存,只会得到一次
                   莫名其妙的失败(自评审整改;台账 §3.182) -->
              <button v-if="rowActs(r).edit" type="button" class="act-btn" :disabled="busy"
                      :data-testid="`prj-pcb-edit-${r.id}`" @click="openEdit(r)">编辑</button>
              <button type="button" class="act-btn"
                      :data-testid="`prj-pcb-diag-${r.id}`" @click="openDiag(r)">诊断</button>
              <button v-if="canCreate" type="button" class="act-btn" :disabled="busy"
                      :data-testid="`prj-pcb-copy-${r.id}`" @click="openCopy(r)">复制</button>
              <button v-if="rowActs(r).delete" type="button" class="act-btn danger"
                      :disabled="busy" :data-testid="`prj-pcb-del-${r.id}`"
                      @click="deleteCombo(r)">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else-if="rows.length" class="hint list-frame__state" data-testid="prj-pcb-filter-empty">
        没有符合筛选的参与者组合。
      </p>
      <p v-else class="hint list-frame__state" data-testid="prj-pcb-empty">
        项目还没有参与者组合{{ canCreate ? ' —— 新建后在执行配置的服务条目里引用' : '' }}。
      </p>
    </ListBody>
    <div v-if="!loading" class="list-frame__foot">
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="filtered.length"
        bar
        show-page-size
        show-jump
      />
    </div>

    <!-- ══ 新建 / 编辑 / 复制 对话框 ══════════════════════════════ -->
    <div v-if="dialog" class="pcb-mask" @click.self="closeDialog">
      <div class="pcb-dialog" data-testid="prj-pcb-dialog">
        <h3>{{ dialogTitle }}</h3>
        <p class="hint">
          一个组合一个系统;每个服务一条「参与者键 → 身份条目」映射;只给项目
          执行配置的服务条目引用,不绑运行方案。
        </p>

        <label class="f-row">名称
          <input v-model="form.name" class="slib-search" maxlength="64"
                 placeholder="组合名称(项目内唯一,≤64 字)" data-testid="prj-pcb-name" />
        </label>
        <label class="f-row">描述
          <input v-model="form.description" class="slib-search" maxlength="2048"
                 placeholder="可选" data-testid="prj-pcb-desc" />
        </label>
        <label class="f-row">系统
          <select :value="form.system" class="pcb-select" data-testid="prj-pcb-system"
                  @change="onSystemPick">
            <option value="" disabled>— 选择系统 —</option>
            <!-- 存量系统的主档行已缺:disabled option 保值可见 -->
            <option v-if="systemDegraded" :value="form.system" disabled>
              {{ form.system }}(主档缺失)
            </option>
            <option v-for="s in systems" :key="s" :value="s">{{ s }}</option>
          </select>
        </label>
        <!-- 主档不可达 ≠ 没有系统:显性成错误行 + 就地重试(§3.88 同款②) -->
        <p v-if="catalogError" class="pcb-err" data-testid="prj-pcb-catalog-err">
          服务主档读取失败({{ catalogError }})—— 选不了系统与服务。
          <button type="button" class="pcb-err-retry" data-testid="prj-pcb-catalog-retry"
                  @click="loadCatalog">重试</button>
        </p>
        <!-- 注册表不可达 ≠ 条目已删:显性成错误行 + 就地重试(候选为空;保存由后端把关) -->
        <p v-if="aliasFailed" class="pcb-err" data-testid="prj-pcb-alias-err">
          身份条目注册表读取失败 —— 身份条目的候选列表为空、已有条目没法核对(保存由后端把关)。
          <button type="button" class="pcb-err-retry" data-testid="prj-pcb-alias-retry"
                  @click="loadAliases">重试</button>
        </p>

        <div class="f-row">
          <span>服务与参与者映射</span>
          <select :value="svcPick" class="pcb-select pcb-pick" :disabled="!form.system"
                  data-testid="prj-pcb-svc-pick" @change="onServicePick">
            <option value="" disabled>{{ form.system ? '— 选择本系统的服务 —' : '— 先选系统 —' }}</option>
            <option v-for="s in pickableServices" :key="s" :value="s">{{ s }}</option>
          </select>
          <div class="pcb-entry-rows" data-testid="prj-pcb-entries">
            <div v-for="(e, i) in form.entries" :key="e.service" class="pcb-entry-block"
                 :data-testid="`prj-pcb-entry-${i}`">
              <div class="pcb-entry-head">
                <code>{{ e.service }}</code>
                <span v-if="!serviceInCatalog(e.service)" class="muted">(主档缺失)</span>
                <button type="button" class="act-btn danger"
                        :data-testid="`prj-pcb-entry-del-${i}`" @click="removeEntry(i)">移除服务</button>
              </div>
              <div v-for="(row, j) in e.rows" :key="j" class="pcb-row"
                   :data-testid="`prj-pcb-part-${i}-${j}`">
                <input v-model="row.key" class="slib-search pcb-key" maxlength="32"
                       placeholder="参与者键" :data-testid="`prj-pcb-key-${i}-${j}`" />
                <span class="muted">→</span>
                <select v-model="row.target" class="pcb-select" :data-testid="`prj-pcb-target-${i}-${j}`">
                  <option value="" disabled>— 选择身份条目 —</option>
                  <!-- 已删条目:disabled option 保值可见(重选即恢复);注册表读不到时
                       不冒充「已删」—— 那时候谁都没核对 -->
                  <option v-if="degradedTarget(row)" :value="row.target" disabled>
                    {{ row.target }}{{ aliasFailed ? '(注册表读取失败,未核对)' : '(已删,请重选)' }}
                  </option>
                  <option v-for="a in aliasCandidates(e.service)" :key="a" :value="a">{{ a }}</option>
                </select>
                <button type="button" class="act-btn danger" tabindex="-1"
                        :data-testid="`prj-pcb-row-del-${i}-${j}`" @click="removeFormRow(i, j)">删行</button>
              </div>
              <button type="button" class="act-btn" :data-testid="`prj-pcb-row-add-${i}`"
                      @click="addFormRow(i)">+ 加一个参与者</button>
            </div>
            <p v-if="!form.entries.length" class="hint" data-testid="prj-pcb-entries-empty">
              {{ form.system ? '还没有选服务 —— 从上面选一个本系统的服务。' : '先选系统,再选它下面的服务。' }}
            </p>
          </div>
        </div>

        <!-- 影响(编辑被引用的组合):哪些配置跟随、哪些格已覆盖。按**读回来的**引用
             情况摆,不按列表行上那份数 —— 列表是打开页面时装的,之后别的页签 / 别人
             新建了引用,行上的计数就是旧的(自评审整改;台账 §3.182) -->
        <template v-if="dialog === 'edit' && editImpactState !== 'off'">
          <div v-if="editImpactState === 'some' || editImpactState === 'failed'"
               class="f-row" data-testid="prj-pcb-impact-wrap">
            <span>保存会影响</span>
            <p v-if="impact?.failed" class="pcb-err" data-testid="prj-pcb-impact-err">
              引用它的配置读取失败,覆盖情况未知(不拦保存)。
              <button type="button" class="pcb-err-retry" data-testid="prj-pcb-impact-retry"
                      @click="reloadImpact">重试</button>
            </p>
            <ParticipantComboImpact v-else-if="impact"
              :project-id="projectId" :items="impact.items" :loading="impact.loading" />
            <p class="hint">
              这是共享的一份:条目改动使修订 +1,引用它的配置都跟随新修订;各
              配置里已覆盖的格不变。
            </p>
          </div>
          <p v-else-if="editImpactState === 'none'" class="hint" data-testid="prj-pcb-no-refs">
            没有执行配置引用它 —— 这次修改只影响这份组合本身。
          </p>
          <p v-else class="hint" data-testid="prj-pcb-impact-loading">正在读取引用它的执行配置…</p>
        </template>

        <!-- 探测上下文(新建 / 复制;切片 7 真实端点:逐行诊断 + 同名候选) -->
        <div v-if="probe" class="pcb-probe" data-testid="prj-pcb-probe">
          <p v-if="probeBlocked" class="probe-block" data-testid="prj-pcb-probe-block">{{ probeBlocked }}</p>
          <p v-else-if="nameBlock" class="probe-block" data-testid="prj-pcb-name-block">{{ nameBlock }}</p>
          <table v-if="probe.entries.length" class="probe-table">
            <thead><tr>
              <th>服务</th><th>参与者</th><th>条目</th><th>注册</th><th>同基</th>
              <th>系统/实例</th><th>我的账户</th><th v-if="isNormal">项目池</th>
            </tr></thead>
            <tbody>
              <tr v-for="(d, i) in probe.entries" :key="i" :class="{ 'is-bad': !d.ok }"
                  :data-testid="`prj-pcb-probe-entry-${i}`">
                <td><code>{{ d.service }}</code></td>
                <td>{{ d.participantKey ?? '' }}</td>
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
        </div>
        <p v-if="dialog === 'create'" class="hint">
          保存前会探测上下文(只读,草稿不落库):有不可保存的行、或项目里已有
          同名但内容不同的组合,都会拦下;同名同内容直接复用那一份。
        </p>

        <p v-if="formError" class="pcb-formerror" data-testid="prj-pcb-formerror">{{ formError }}</p>
        <div class="f-actions">
          <button type="button" class="act-btn" data-testid="prj-pcb-cancel"
                  :disabled="flowBusy" @click="closeDialog">取消</button>
          <button type="button" class="act-btn primary" data-testid="prj-pcb-save"
                  :disabled="flowBusy || impactBusy" @click="onSave">
            {{ dialog === 'create' ? '创建组合' : '保存修改' }}
          </button>
        </div>
      </div>
    </div>

    <!-- ══ 影响(列表上点「被 N 套配置引用」)═══════════════════════ -->
    <div v-if="impactDialog" class="pcb-mask" @click.self="closeImpact">
      <div class="pcb-dialog" data-testid="prj-pcb-impact-dialog">
        <h3>影响:{{ impactDialog.name }}</h3>
        <p class="hint">
          引用这份组合的执行配置,与它们各自对这份组合的覆盖 —— 改这份组合,
          它们都跟随新修订;已覆盖的格不变。
        </p>
        <p v-if="impactDialog.failed" class="pcb-err" data-testid="prj-pcb-impact-err">
          引用情况读取失败,请重试。
          <button type="button" class="pcb-err-retry" data-testid="prj-pcb-impact-retry"
                  @click="reloadImpact">重试</button>
        </p>
        <ParticipantComboImpact v-else :project-id="projectId"
                                :items="impactDialog.items" :loading="impactDialog.loading" />
        <div class="f-actions">
          <button type="button" class="act-btn" data-testid="prj-pcb-impact-close"
                  @click="closeImpact">关闭</button>
        </div>
      </div>
    </div>

    <!-- ══ 诊断对话框(既有组合;聚合布尔零明文)═══════════════════ -->
    <div v-if="diagRow" class="pcb-mask" @click.self="closeDiag">
      <div class="pcb-dialog" data-testid="prj-pcb-diag-dialog">
        <h3>诊断:{{ diagRow.name }}</h3>
        <p class="hint">条目注册事实与解析信号(查看者 = 本人池;项目池仅协作项目)——
          不含任何账号信息。</p>
        <div v-if="diagLoading" class="hint">加载中…</div>
        <table v-else-if="diag?.entries.length" class="probe-table">
          <thead><tr>
            <th>服务</th><th>参与者</th><th>条目</th><th>注册</th><th>同基</th>
            <th>系统/实例</th><th>我的账户</th><th v-if="isNormal">项目池</th>
          </tr></thead>
          <tbody>
            <tr v-for="(d, i) in diag.entries" :key="i" :class="{ 'is-bad': !d.ok }"
                :data-testid="`prj-pcb-diag-entry-${i}`">
              <td><code>{{ d.service }}</code></td>
              <td>{{ d.participantKey ?? '' }}</td>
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
        <p v-else-if="diag" class="hint" data-testid="prj-pcb-diag-empty">空组合 —— 无条目可诊断。</p>
        <p v-else class="hint" data-testid="prj-pcb-diag-err">诊断读取失败。
          <button type="button" class="act-btn" data-testid="prj-pcb-diag-retry"
                  @click="retryDiag">重试</button>
        </p>
        <div class="f-actions">
          <button type="button" class="act-btn" data-testid="prj-pcb-diag-close"
                  @click="closeDiag">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import {
  createAccountCombo, deleteAccountCombo, getAccountCombo, getComboDiagnosis,
  probeComboContext, updateAccountCombo,
  type AccountComboConfigRef, type AccountComboUpdateInput, type ComboProbeContext,
  type ParticipantComboRow,
} from '@/api/accountCombos'
import { getProjectExecConfig, type SystemSubConfig } from '@/api/execConfigs'
import { ApiError } from '@/api/httpError'
import { listAllAliases } from '@/api/service-aliases'
import { listServices, type ServiceRow } from '@/api/services'
import { useClientPager } from '@/composables/useClientPager'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import { confirmAction } from '@/utils/confirmAction'
import { accountComboRowActions } from '@/utils/rowCaps'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import type { ProjectContext } from '@/api/projects'
import ParticipantComboImpact from './ParticipantComboImpact.vue'
import {
  comboEditRemoves, entriesToForm, formToEntries, loadComboImpact, overrideHitsOf, pComboCopyName,
  pComboFormError, pComboMatches, pComboRow, participantComboWriteReject,
  removedOverriddenKeys, removedReferencedServices, submitParticipantCombo,
  type ComboImpactItem, type PComboEntry, type PComboRefFilter, type PComboRow,
  type ParticipantComboSubmitDeps,
} from '@/utils/participant-combos'

const props = defineProps<{
  context: ProjectContext
  rows: ParticipantComboRow[]
  loading: boolean
}>()
/** 列表数据在父模块(两代一起取);这里的写动作完成后请父模块重取 */
const emit = defineEmits<{ changed: [] }>()

const projectId = computed(() => props.context.id)
/** 新建(含复制)读项目级 content.create(与后端门同键;原模块同款)。 */
const canCreate = computed(() =>
  props.context.effectivePermissions['content.create'] === true)
/** 项目池信号仅 normal 项目(§7:私有凭证池关闭;后端同样只算 normal)。 */
const isNormal = computed(() => props.context.kind === 'normal')

/** 行上的动作只读行能力位(适配在 utils/rowCaps.ts):缺位一律只读。 */
function rowActs(r: ParticipantComboRow) {
  return accountComboRowActions(r.capabilities, { isDefault: false })
}
/** 摘要里最后一个参与者键(它与前几个之间用「;」隔开,末尾不留)。 */
function lastKeyOf(participants: Record<string, string>): string | undefined {
  const keys = Object.keys(participants)
  return keys[keys.length - 1]
}

/** 执行配置编辑器的项目变体(新标签页:当前页的对话框不丢)。 */
function configLink(configId: number) {
  return {
    path: '/profile/exec-configs',
    query: { projectId: String(projectId.value), configId: String(configId) },
  }
}

// ── 列表与筛选 ────────────────────────────────────────────────────
const query = ref('')
const refFilter = ref<PComboRefFilter>('all')
const filtered = computed(() =>
  props.rows.filter((r) => pComboMatches(r, query.value, refFilter.value)))
/** 客户端分页(一次拉全,切片在端上);筛选一变回第 1 页。 */
const { page, pageSize, paged } = useClientPager(
  () => filtered.value, 20, 'prj-participant-combos',
  () => `${refFilter.value}\u0000${query.value.trim().toLowerCase()}`)

// ── 主档 / 注册表自取(候选面)──────────────────────────────────────
const serviceRows = ref<ServiceRow[]>([])
const catalogError = ref('')
const aliasRows = ref<{ aliasName: string; baseService: string }[]>([])
/** 注册表读不到:候选为空、已有条目没核对 —— 不冒充「已删」 */
const aliasFailed = ref(false)

const systems = computed(() =>
  [...new Set(serviceRows.value.map((s) => s.system).filter(Boolean))].sort())
function servicesOf(system: string): string[] {
  return serviceRows.value
    .filter((s) => s.system === system).map((s) => s.name).sort()
}
function serviceInCatalog(name: string): boolean {
  return serviceRows.value.some((s) => s.name === name)
}

/** 主档不可达 → 显性错误 + 就地重试(选不了系统与服务,不当「没有系统」)。 */
async function loadCatalog(): Promise<void> {
  catalogError.value = ''
  try {
    serviceRows.value = (await listServices()).services
  } catch (e) {
    serviceRows.value = []
    catalogError.value = (e as Error).message || '未知错误'
  }
}

/** 注册表不可达 → 候选空、已有条目标「未核对」,不阻塞编辑(保存面仍由后端
 *  把关);显性成错误行 + 就地重试(§3.88 同款)。 */
async function loadAliases(): Promise<void> {
  aliasFailed.value = false
  try {
    aliasRows.value = await listAllAliases()
  } catch {
    aliasRows.value = []
    aliasFailed.value = true
  }
}

onMounted(() => {
  void loadCatalog()
  void loadAliases()
})

function aliasCandidates(service: string): string[] {
  const s = service.trim()
  if (!s) return []
  return aliasRows.value.filter((a) => a.baseService === s).map((a) => a.aliasName)
}
/** 存量目标已不在注册表(被删)→ disabled option 保值可见可存。 */
function degradedTarget(row: PComboRow): boolean {
  // select v-model 在无匹配 option 时(selectedIndex=-1)写 undefined —— 守卫
  const t = (row.target ?? '').trim()
  return t !== '' && !aliasRows.value.some((r) => r.aliasName === t)
}

// ── 新建 / 编辑 / 复制 对话框 ─────────────────────────────────────
type DialogMode = 'create' | 'edit'
const dialog = ref<DialogMode | null>(null)
const editTarget = ref<ParticipantComboRow | null>(null)
/** 复制的来源(只用于标题;走新建流) */
const copyFrom = ref<ParticipantComboRow | null>(null)

interface PComboForm {
  name: string
  description: string
  system: string
  entries: PComboEntry[]
}
const form = ref<PComboForm>({ name: '', description: '', system: '', entries: [] })
/** 「选择本系统的服务」的下拉当前值(选完即归位) */
const svcPick = ref('')

const dialogTitle = computed(() => {
  if (dialog.value === 'edit') return `编辑:${editTarget.value?.name ?? ''}`
  return copyFrom.value ? `复制:${copyFrom.value.name}` : '新建参与者组合'
})

const systemDegraded = computed(() =>
  !!form.value.system && !systems.value.includes(form.value.system))
/** 还可以加进来的服务 = 本系统的、尚未在表里的 */
const pickableServices = computed(() => {
  if (!form.value.system) return []
  const used = new Set(form.value.entries.map((e) => e.service))
  return servicesOf(form.value.system).filter((s) => !used.has(s))
})

const probe = ref<ComboProbeContext | null>(null)
const probeBlocked = ref('')
const nameBlock = ref('')
const formError = ref('')
const probing = ref(false)
const saving = ref(false)
const flowBusy = computed(() => probing.value || saving.value)

/** 「影响」块的数据(编辑对话框 / 列表的影响对话框共用形状);
 *  failed = 引用清单读取失败 → 覆盖情况未知(只标出,不拦保存)。 */
interface ImpactState { items: ComboImpactItem[]; loading: boolean; failed: boolean }
const impact = ref<ImpactState | null>(null)
const impactDialog = ref<(ImpactState & { id: number; name: string }) | null>(null)
/** 影响读取中不许保存:说不出有没有覆盖会失效(等一下就好) */
const impactBusy = computed(() => dialog.value === 'edit' && impact.value?.loading === true)
/** 影响请求的序号:关了再开、换了目标 → 前一次的晚到响应作废 */
let impactSeq = 0

/** 编辑对话框里「保存会影响」那一段的摆法(按读回来的引用情况,不按列表行上的计数):
 *  off = 不在编辑态;loading = 还没读回来、也不知道有没有;none = 读回来是空;
 *  some = 有配置引用;failed = 引用情况读取失败 */
const editImpactState = computed<'off' | 'loading' | 'none' | 'some' | 'failed'>(() => {
  const st = impact.value
  if (dialog.value !== 'edit' || !st) return 'off'
  if (st.failed) return 'failed'
  if (st.items.length) return 'some'
  return st.loading ? 'loading' : 'none'
})

function fetchSystemsOf(configId: number): Promise<SystemSubConfig[]> {
  return getProjectExecConfig(projectId.value, configId).then((r) => r.systems)
}

async function loadImpact(
  comboId: number, put: (s: ImpactState) => void,
): Promise<void> {
  const mine = ++impactSeq
  put({ items: [], loading: true, failed: false })
  let configs: AccountComboConfigRef[]
  try {
    configs = (await getAccountCombo(projectId.value, comboId)).configs ?? []
  } catch {
    if (mine === impactSeq) put({ items: [], loading: false, failed: true })
    return
  }
  const items = await loadComboImpact(configs, comboId, fetchSystemsOf)
  if (mine === impactSeq) put({ items, loading: false, failed: false })
}

function loadEditImpact(): void {
  if (!editTarget.value) return
  const id = editTarget.value.id
  void loadImpact(id, (s) => {
    if (editTarget.value?.id !== id) return   // 期间换了目标:这一次作废
    impact.value = s
  })
}
function reloadImpact(): void {
  if (dialog.value === 'edit') loadEditImpact()
  else if (impactDialog.value) {
    const id = impactDialog.value.id
    void loadImpact(id, (s) => {
      if (impactDialog.value?.id !== id) return
      impactDialog.value = { ...impactDialog.value, ...s }
    })
  }
}

function resetDialogState(): void {
  probe.value = null
  probeBlocked.value = ''
  nameBlock.value = ''
  formError.value = ''
  svcPick.value = ''
  impact.value = null
}

function openCreate(): void {
  editTarget.value = null
  copyFrom.value = null
  form.value = { name: '', description: '', system: '', entries: [] }
  resetDialogState()
  dialog.value = 'create'
}

/** 复制 = 用原条目预填的新建(名称加「副本」;项目内名称唯一,撞名由探测拦下)。 */
function openCopy(r: ParticipantComboRow): void {
  editTarget.value = null
  copyFrom.value = r
  form.value = {
    name: pComboCopyName(r.name), description: r.description,
    system: r.system ?? '', entries: entriesToForm(r.entries),
  }
  resetDialogState()
  dialog.value = 'create'
}

function openEdit(r: ParticipantComboRow): void {
  editTarget.value = r
  copyFrom.value = null
  form.value = {
    name: r.name, description: r.description,
    system: r.system ?? '', entries: entriesToForm(r.entries),
  }
  resetDialogState()
  dialog.value = 'edit'
  // 总是读一次:列表行上的计数可能是旧的(之后才有配置开始引用它)
  loadEditImpact()
}

function closeDialog(): void {
  if (flowBusy.value) return
  dialog.value = null
  editTarget.value = null
  copyFrom.value = null
}

function closeDialogAfterSuccess(): void {
  dialog.value = null
  editTarget.value = null
  copyFrom.value = null
}

/** 换系统:已填的服务与映射不属于新系统,清掉;有填过内容的行先确认
 *  (取消 = 不换,下拉回到原值)。 */
async function onSystemPick(ev: Event): Promise<void> {
  const el = ev.target as HTMLSelectElement
  const next = el.value
  const prev = form.value.system
  if (next === prev) return
  const filled = form.value.entries.some(
    (e) => e.rows.some((r) => r.key.trim() || r.target.trim()))
  if (filled) {
    const ok = await confirmAction(
      `切换系统会清掉已选的服务与参与者映射(${prev || '未选'} → ${next}),继续?`,
      '切换系统', { type: 'warning', confirmButtonText: '清掉并切换' })
    if (!ok) { el.value = prev; return }
  }
  form.value.system = next
  form.value.entries = []
  svcPick.value = ''
}

/** 选一个本系统的服务 → 加一条(带一个空参与者行);选完下拉归位。 */
function onServicePick(ev: Event): void {
  const el = ev.target as HTMLSelectElement
  const service = el.value
  el.value = ''
  svcPick.value = ''
  if (!service || form.value.entries.some((e) => e.service === service)) return
  form.value.entries.push({ service, rows: [pComboRow()] })
}

function addFormRow(i: number): void {
  form.value.entries[i]?.rows.push(pComboRow())
}
function removeFormRow(i: number, j: number): void {
  form.value.entries[i]?.rows.splice(j, 1)
}
function removeEntry(i: number): void {
  form.value.entries.splice(i, 1)
}

/** 提交用的两个接口(切片 7 真实端点,不得 mock)。提交的纪律 —— 先探测、
 *  同名同内容复用、同名不同内容拦、再创建 —— 在 utils/participant-combos.ts
 *  的 submitParticipantCombo,与执行配置的「提取为组合」共用同一份。 */
const SUBMIT_DEPS: ParticipantComboSubmitDeps = {
  probe: (pid, draft) => probeComboContext(pid, draft),
  create: createAccountCombo,
}

/** 保存流(create / 复制):本地校验 → 提交(探测拦坏行与「同名不同内容」,
 *  「同名同内容」直接复用;再创建)。 */
async function saveCreate(): Promise<void> {
  if (flowBusy.value) return
  formError.value = ''
  probeBlocked.value = ''
  nameBlock.value = ''
  const name = form.value.name.trim()
  if (!name) { formError.value = '组合名称必填'; return }
  const entries = formToEntries(form.value.entries)
  const invalid = pComboFormError(form.value.entries)
  if (invalid) { formError.value = invalid; return }

  const out = await submitParticipantCombo(
    projectId.value, { name, description: form.value.description, entries }, SUBMIT_DEPS,
    (phase) => {
      probing.value = phase === 'probe'
      saving.value = phase === 'create'
    })
  probing.value = false
  saving.value = false
  if (!out.ok) {
    if (out.kind === 'bad-entry') {
      probe.value = out.probe
      probeBlocked.value = out.message
    } else if (out.kind === 'name-conflict') {
      // 同名但内容不同 → 不得误复用;项目内名称唯一,继续创建只会 409
      probe.value = out.probe
      nameBlock.value = out.message
    } else if (out.kind === 'probe-failed') {
      showError('探测上下文', undefined, out.message)
    } else if (out.message != null) {
      formError.value = `创建失败:${out.message}`
    } else {
      showError('创建组合', undefined, (out.error as Error).message)
    }
    return
  }
  toast.success(out.reused
    ? `已复用同名同内容的组合「${name}」`
    : `已创建参与者组合「${name}」`)
  emit('changed')
  closeDialogAfterSuccess()
}

/** 编辑保存(PATCH 整体替换式:只提交变了的字段)。删掉了被引用配置正覆盖
 *  着的参与者 → 先点名确认;引用情况读取失败 → 说不出有没有,确认后再存。 */
async function saveEdit(): Promise<void> {
  if (flowBusy.value || !editTarget.value) return
  formError.value = ''
  const t = editTarget.value
  const name = form.value.name.trim()
  if (!name) { formError.value = '组合名称必填'; return }
  const entries = formToEntries(form.value.entries)
  const invalid = pComboFormError(form.value.entries)
  if (invalid) { formError.value = invalid; return }

  const body: AccountComboUpdateInput = {}
  if (name !== t.name) body.name = name
  if (form.value.description !== t.description) body.description = form.value.description
  if (JSON.stringify(entries) !== JSON.stringify(t.entries)) body.entries = entries
  if (Object.keys(body).length === 0) {
    toast.info('没有变更')
    closeDialogAfterSuccess()
    return
  }

  if (body.entries) {
    // 不按列表行上的计数决定要不要看:行上的数可能是旧的,读回来的才算
    const st = impact.value
    // 覆盖情况未知的配置:整份读不到 = 全部未知;某一套读不到 = 那一套未知(其余照常点名)
    const unknownAll = !st || st.failed
    const unknownNames = st && !st.failed
      ? st.items.filter((i) => i.failed).map((i) => i.configName) : []
    const known = st && !st.failed ? st.items.filter((i) => !i.failed) : []
    // 只增不删的改动不会让谁的覆盖失效:未知的那部分不必按未知确认
    const removes = comboEditRemoves(t.entries, entries)
    let ok = true
    if (unknownAll) {
      // 引用情况读取失败:说不出有没有覆盖 / 整条映射受影响 —— 不拦,确认后再存
      if (removes) {
        ok = await confirmAction(
          '引用这份组合的配置读取失败,无法确认有没有配置的覆盖或整条映射会因这次改动失效。仍要保存?',
          '引用情况未知', { type: 'warning', confirmButtonText: '仍要保存' })
      }
    } else {
      if (removes && unknownNames.length) {
        ok = await confirmAction(
          `引用这份组合的配置里,${unknownNames.map((n) => `「${n}」`).join('、')} 读取失败,`
          + '无法确认它们有没有覆盖、或整条映射会因这次改动失效。仍要保存?',
          '部分配置的引用情况未知', { type: 'warning', confirmButtonText: '仍要保存' })
      }
      const hits = ok ? removedOverriddenKeys(t.entries, entries, overrideHitsOf(known)) : []
      if (ok && hits.length) {
        ok = await confirmAction(
          '这次改动删掉了被引用配置正覆盖着的参与者:' + hits.map(
            (h) => `配置「${h.configName}」对 ${h.service} 的 ${h.keys.join('、')}`).join(';')
            + ' —— 保存后那些覆盖成为孤立差异,运行时按未匹配拦下(失败关闭)。仍要保存?',
          '有覆盖会失效', { type: 'warning', confirmButtonText: '仍要保存' })
      }
      // 删掉了整个服务条目、而引用它的配置正在这个服务上用它:那一条的参与者
      // 全部落缺口(连覆盖都没有)—— 同样先点名(台账 §3.177 补记 ⑥)
      const gone = ok ? removedReferencedServices(t.entries, entries, known) : []
      if (ok && gone.length) {
        ok = await confirmAction(
          '这次改动删掉了引用它的配置正在用的服务条目:' + gone.map(
            (g) => `配置「${g.configName}」在服务 ${g.services.join('、')} 上引用这份组合`).join(';')
          + ' —— 保存后那一条的参与者全部落缺口,运行时按未匹配拦下。仍要保存?',
          '有配置会整条落缺口', { type: 'warning', confirmButtonText: '仍要保存' })
      }
    }
    if (!ok) return
  }

  saving.value = true
  try {
    await updateAccountCombo(projectId.value, t.id, body)
  } catch (e) {
    saving.value = false
    const why = participantComboWriteReject(e)
    if (why) formError.value = `保存失败:${why}`
    else showError('保存组合', undefined, (e as Error).message)
    return
  }
  saving.value = false
  toast.success(`已保存:${name}`)
  emit('changed')
  closeDialogAfterSuccess()
}

// 保存按钮分派:create / 复制走探测流,edit 走 PATCH
function onSave(): void {
  if (dialog.value === 'edit') void saveEdit()
  else void saveCreate()
}

// ── 影响对话框(列表入口)──────────────────────────────────────────
function openImpact(r: ParticipantComboRow): void {
  impactDialog.value = { id: r.id, name: r.name, items: [], loading: true, failed: false }
  void loadImpact(r.id, (s) => {
    if (impactDialog.value?.id !== r.id) return
    impactDialog.value = { ...impactDialog.value, ...s }
  })
}
function closeImpact(): void {
  impactDialog.value = null
}

// ── 删除 ──────────────────────────────────────────────────────────
/** 删除冲突(409 in_use):引用它的执行配置清单内联展示,禁级联解绑。 */
const deleteConflict = ref<{ name: string; configs: AccountComboConfigRef[] } | null>(null)
const busy = ref(false)

async function deleteCombo(r: ParticipantComboRow): Promise<void> {
  const ok = await confirmAction(
    `删除参与者组合「${r.name}」?引用它的执行配置将失去这份映射(仍被引用时后端会拦下)。`,
    '删除参与者组合',
    { danger: true, confirmButtonText: '删除' },
  )
  if (!ok) return
  busy.value = true
  deleteConflict.value = null
  try {
    await deleteAccountCombo(projectId.value, r.id)
    toast.success(`已删除:${r.name}`)
    emit('changed')
  } catch (e) {
    if (e instanceof ApiError && e.hasCode('account_combo_in_use')) {
      const raw = Array.isArray(e.detail?.configs) ? e.detail.configs : []
      deleteConflict.value = { name: r.name, configs: raw as AccountComboConfigRef[] }
    } else {
      showError('删除组合', undefined, (e as Error).message)
    }
  } finally {
    busy.value = false
  }
}

// ── 诊断对话框(既有组合;GET /{id}/diagnosis 只读,零明文)────────
const diagRow = ref<ParticipantComboRow | null>(null)
const diag = ref<ComboProbeContext | null>(null)
const diagLoading = ref(false)

/** 诊断请求的序号:关了再点另一份,前一份晚到的回包不落(落了就是「标题是乙、
 *  表是甲」,还会把乙的「加载中」提前收掉) */
let diagSeq = 0

async function openDiag(r: ParticipantComboRow): Promise<void> {
  const mine = ++diagSeq
  diagRow.value = r
  diag.value = null
  diagLoading.value = true
  try {
    const d = await getComboDiagnosis(projectId.value, r.id)
    if (mine !== diagSeq) return
    diag.value = d
  } catch { /* diag 保持 null → 错误态 */ } finally {
    if (mine === diagSeq) diagLoading.value = false
  }
}
function retryDiag(): void {
  if (diagRow.value) void openDiag(diagRow.value)
}
function closeDiag(): void {
  diagSeq += 1            // 在途的那一次作废
  diagRow.value = null
  diag.value = null
  diagLoading.value = false
}
</script>

<style scoped>
.pcb-panel { display: flex; flex-direction: column; gap: 0.875rem; }
.pcb-panel .pcb-rail { border: 0; box-shadow: none; background: transparent; border-radius: 0; margin-top: 0.375rem; }
.pcb-bar { display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap; }
.pcb-search { max-width: 20rem; }
.pcb-spacer { flex: 1; }
.pcb-lede { margin: 0; }
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.muted { color: var(--sl-ink-3); }
.mono { font-family: var(--font-mono, monospace); }
.c-center { text-align: center !important; }
.pcb-panel code, .pcb-dialog code {
  font-family: var(--font-mono, monospace);
  background: var(--soft-neutral-bg);
  padding: 0 0.25rem; border-radius: 0.1875rem;
}
.pcb-select {
  height: 1.6875rem;
  border: 1px solid var(--color-border-secondary, var(--sl-line));
  border-radius: 0.25rem;
  padding: 0 0.5rem; font-size: 0.8125rem; min-width: 0;
  background: var(--c-surface); color: var(--color-text-primary, var(--sl-ink));
}
.pcb-desc {
  font-size: 0.71875rem;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 20rem;
}
.pcb-entries { display: flex; flex-direction: column; gap: 0.125rem; }
.pcb-entry { font-size: 0.75rem; }
.pcb-map { margin-right: 0.5rem; }
.pcb-chip {
  font-size: 0.71875rem;
  padding: 0.0625rem 0.5625rem;
  border-radius: 62.4375rem;
  color: var(--sl-accent);
  background: var(--sl-accent-soft);
  border: 1px solid var(--sl-accent-soft-border, var(--sl-accent));
  cursor: pointer;
}
.pcb-chip:hover { text-decoration: underline; }
.pcb-locked { display: block; margin-top: 0.15rem; font-size: 0.75rem; }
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
.pcb-link { color: var(--sl-accent); text-decoration: none; }
.pcb-link:hover { text-decoration: underline; }

/* 删除冲突面板 */
.pcb-conflict {
  border: 1px solid rgb(var(--proof-rgb-failed) / 0.4); background: var(--proof-failed-bg);
  border-radius: 0.5rem; padding: 0.625rem 0.75rem;
  display: flex; flex-direction: column; gap: 0.375rem;
}
.conflict-title { margin: 0; font-size: 0.8125rem; color: var(--proof-failed); font-weight: 600; }
.conflict-list { margin: 0; padding-left: 1.125rem; font-size: 0.75rem; color: var(--sl-ink-2, var(--sl-ink)); }
.conflict-list li { line-height: 1.6; }

/* 对话框 */
.pcb-mask {
  position: fixed; inset: 0; z-index: 60;
  background: rgba(15, 23, 42, 0.45);
  display: flex; align-items: flex-start; justify-content: center;
  padding: 4rem 1rem 2rem;
}
.pcb-dialog {
  width: min(46rem, 100%);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  padding: 1rem 1.125rem;
  display: flex; flex-direction: column; gap: 0.625rem;
  max-height: 80vh; overflow: auto;
}
.pcb-dialog h3 { margin: 0; font-size: 0.9375rem; color: var(--sl-ink); }
.f-row { display: flex; flex-direction: column; gap: 0.3125rem; font-size: 0.8125rem; color: var(--sl-ink); }
.pcb-pick { max-width: 20rem; }
.pcb-entry-rows { display: flex; flex-direction: column; gap: 0.5rem; }
.pcb-entry-block {
  display: flex; flex-direction: column; gap: 0.3125rem;
  border: 1px solid var(--soft-neutral-bg);
  border-radius: 0.375rem;
  padding: 0.5rem 0.625rem;
}
.pcb-entry-head { display: flex; align-items: center; gap: 0.5rem; font-size: 0.8125rem; }
.pcb-entry-head .act-btn { margin-left: auto; }
.pcb-row { display: grid; grid-template-columns: 10rem auto 1fr auto; gap: 0.375rem; align-items: center; }
.pcb-key { max-width: 10rem; }

/* 探测/诊断表 */
.pcb-probe, .pcb-dialog .probe-table { display: flex; flex-direction: column; gap: 0.375rem; }
.probe-table { width: 100%; border-collapse: collapse; font-size: 0.75rem; }
.probe-table th, .probe-table td {
  border-bottom: 1px solid var(--soft-neutral-bg);
  padding: 0.3125rem 0.5rem; text-align: left;
}
.probe-table th { color: var(--sl-ink-3); font-weight: 600; }
.probe-table tr.is-bad td { background: var(--proof-failed-bg); }
.probe-table td.bad { color: var(--proof-failed); font-weight: 600; }
.probe-table td.warn { color: var(--proof-warning); }

.pcb-formerror { margin: 0; color: var(--proof-failed); font-size: 0.75rem; }
.pcb-err { margin: 0; color: var(--proof-failed); font-size: 0.6875rem; }
.pcb-err-retry { border: none; background: none; padding: 0; font: inherit; color: inherit; cursor: pointer; text-decoration: underline; }
.probe-block { margin: 0; color: var(--proof-failed); font-size: 0.8125rem; }

.f-actions { display: flex; justify-content: flex-end; gap: 0.5rem; margin-top: 0.25rem; }
</style>
