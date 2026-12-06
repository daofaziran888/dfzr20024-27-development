<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'catalog'"
              class="link"
              type="button"
              :data-testid="`revision-open-${row.id}`"
              @click="openRevision(row)"
            >
              登记修订
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="revisionTarget" class="modal-backdrop" data-testid="revision-modal">
      <form class="modal" @submit.prevent="submitRevision">
        <h3>登记编目修订 · {{ revisionTarget['古籍编号'] }}</h3>
        <p class="page-desc">
          现行分类号 {{ revisionTarget['分类号'] }}。本轮修订进入审核后再由编目审核确认，历史沿革不覆盖现行条目。
        </p>
        <label class="create-field">
          <span>修订后分类号</span>
          <input v-model="revisionValues['修订后分类号']" data-testid="revision-after-class" required />
        </label>
        <label class="create-field">
          <span>修订后摘要</span>
          <input v-model="revisionValues['修订后摘要']" data-testid="revision-after-abstract" />
        </label>
        <label class="create-field">
          <span>依据鉴定单</span>
          <input v-model="revisionValues['依据鉴定单']" data-testid="revision-basis" placeholder="同册鉴定单编号，如 2" required />
        </label>
        <label class="create-field">
          <span>编目员</span>
          <input v-model="revisionValues['编目员']" data-testid="revision-librarian" />
        </label>
        <label class="create-field">
          <span>请求编号（提交中断后重试请保持原值）</span>
          <input v-model="revisionValues['请求编号']" data-testid="revision-request-id" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="revisionTarget = null">取消</button>
          <button class="btn primary" type="submit" data-testid="revision-submit">登记修订</button>
        </div>
      </form>
    </div>

    <!-- 编目扩展：修订沿革与专家复核审批事项 -->
    <CatalogRevisionPanel v-if="meta.key === 'catalog'" :book="revisionBook" />
    <ExpertReviewPanel v-if="meta.key === 'expert'" :book="revisionBook" />

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  registerRevision,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'
import CatalogRevisionPanel from '@/views/CatalogRevisionPanel.vue'
import ExpertReviewPanel from '@/views/ExpertReviewPanel.vue'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
// 编目/专家模块按当前筛选的古籍编号联动显示沿革与复核事项。
const revisionBook = computed(() => filters.value['古籍编号'] || undefined)
const revisionTarget = ref<EntryRow | null>(null)
const revisionValues = ref<Record<string, string>>({})
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

function openRevision(row: EntryRow) {
  revisionTarget.value = row
  revisionValues.value = {
    '修订后分类号': String(row['分类号'] ?? ''),
    '修订后摘要': String(row['摘要'] ?? ''),
    '依据鉴定单': '',
    '编目员': String(row['编目员'] ?? ''),
    '请求编号': `REQ-${row['古籍编号']}-${Date.now()}`,
  }
  errorMessage.value = ''
}

async function submitRevision() {
  if (!revisionTarget.value) return
  errorMessage.value = ''
  try {
    const result = await registerRevision(Number(revisionTarget.value.id), revisionValues.value)
    if (!result.ok) throw new Error(result.message)
    revisionTarget.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '修订登记失败'
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
