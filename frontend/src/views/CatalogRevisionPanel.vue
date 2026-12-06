<template>
  <section class="panel" data-testid="catalog-revision-panel">
    <header class="panel-head">
      <div>
        <h3>编目修订沿革</h3>
        <p class="page-desc">每轮修订单独留档修改前后的分类号、摘要与依据鉴定单；历史条目不覆盖成现行条目。</p>
      </div>
      <div class="panel-actions">
        <input
          v-model="lookupNo"
          data-testid="revision-lookup-no"
          placeholder="输入修订编号回查"
          class="lookup-input"
        />
        <button class="btn" data-testid="revision-lookup" type="button" @click="lookupReceipt">
          回查沿革回执
        </button>
      </div>
    </header>

    <p v-if="message" class="panel-message" :class="{ 'error-text': messageError }" data-testid="revision-message">
      {{ message }}
    </p>

    <div v-if="receipt" class="receipt-card" data-testid="revision-receipt">
      <span class="receipt-tag">{{ receipt.回执编号 }}</span>
      <span>修订编号：{{ receipt.修订编号 }}（第 {{ receipt.轮次 }} 轮）</span>
      <span>状态：{{ receipt.状态 }}</span>
      <span>处置：{{ receipt.处置 }}</span>
      <span>依据鉴定单：{{ receipt.依据鉴定单 }}</span>
      <span>原申请生效：{{ receipt.回执?.原申请生效 ? '是' : '否' }}</span>
      <span>需补充核对：{{ receipt.回执?.需补充核对 ? '是' : '否' }}</span>
      <span v-if="receipt.回执?.复核事项编号.length">复核事项：{{ receipt.回执?.复核事项编号.join('、') }}</span>
    </div>

    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>修订编号</th>
            <th>轮次</th>
            <th>分类号（前 → 后）</th>
            <th>摘要（前 → 后）</th>
            <th>依据鉴定单</th>
            <th>状态</th>
            <th>处置</th>
            <th>可执行动作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in revisions" :key="row.修订编号" :data-testid="`revision-${row.修订编号}`">
            <td>{{ row.修订编号 }}</td>
            <td>{{ row.轮次 }}</td>
            <td>{{ row.修订前分类号 }} → {{ row.修订后分类号 }}</td>
            <td>{{ row.修订前摘要 }} → {{ row.修订后摘要 }}</td>
            <td>{{ row.依据鉴定单 }}</td>
            <td>{{ row.状态 }}</td>
            <td>{{ row.处置 }}</td>
            <td class="row-actions">
              <button
                v-if="row.状态 !== '已确认' && row.状态 !== '已退回'"
                class="link"
                :data-testid="`revision-confirm-${row.修订编号}`"
                type="button"
                @click="confirm(row, '确认')"
              >审核确认</button>
              <button
                v-if="row.状态 !== '已确认' && row.状态 !== '已退回'"
                class="link"
                :data-testid="`revision-return-${row.修订编号}`"
                type="button"
                @click="confirm(row, '退回')"
              >退回</button>
              <button
                v-if="row.状态 === '需补充核对'"
                class="link"
                :data-testid="`revision-supplement-${row.修订编号}`"
                type="button"
                @click="supplement(row)"
              >补充核对</button>
            </td>
          </tr>
          <tr v-if="!revisions.length">
            <td colspan="8" class="empty-state">暂无编目修订沿革，可从编目条目登记修订</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="supplementing" class="modal-backdrop" data-testid="supplement-modal">
      <form class="modal" @submit.prevent="submitSupplement">
        <h3>补充核对 {{ supplementing.修订编号 }}</h3>
        <p class="page-desc">原文鉴定意见指出版本归属变化，需补充核对后重新核定分类号。</p>
        <label class="create-field">
          <span>补充核对结论</span>
          <input v-model="supplementValues['补充核对结论']" data-testid="supplement-note" required />
        </label>
        <label class="create-field">
          <span>复核后分类号（留空沿用拟修订号）</span>
          <input v-model="supplementValues['修订后分类号']" data-testid="supplement-class" />
        </label>
        <label class="create-field">
          <span>复核后摘要（留空沿用拟修订摘要）</span>
          <input v-model="supplementValues['修订后摘要']" data-testid="supplement-abstract" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="supplementing = null">取消</button>
          <button class="btn primary" type="submit">保存补充核对</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  confirmRevision,
  getRevisionReceipt,
  listRevisions,
  supplementRevision,
} from '@/api/backend-service'
import type { RevisionRow } from '@/data/types'

const props = defineProps<{ book?: string }>()
const revisions = ref<RevisionRow[]>([])
const receipt = ref<RevisionRow | null>(null)
const lookupNo = ref('')
const message = ref('')
const messageError = ref(false)
const supplementing = ref<RevisionRow | null>(null)
const supplementValues = ref<Record<string, string>>({})

function notify(text: string, isError = false) {
  message.value = text
  messageError.value = isError
}

async function reload() {
  try {
    const params: Record<string, string> = props.book ? { book: props.book } : {}
    const payload = await listRevisions(params)
    revisions.value = payload.items as unknown as RevisionRow[]
  } catch (error) {
    notify(error instanceof Error ? error.message : '编目沿革读取失败', true)
  }
}

async function lookupReceipt() {
  const reference = lookupNo.value.trim()
  if (!reference) {
    notify('请输入修订编号', true)
    return
  }
  try {
    receipt.value = await getRevisionReceipt(reference)
    notify(`已按修订编号 ${reference} 找回原记录`)
  } catch (error) {
    receipt.value = null
    notify(error instanceof Error ? error.message : '回查失败', true)
  }
}

async function confirm(row: RevisionRow, action: string) {
  try {
    const result = await confirmRevision(row.修订编号, action, { 审核人: '主任编目师' })
    notify(result.message, !result.ok)
    await reload()
  } catch (error) {
    notify(error instanceof Error ? error.message : '审核失败', true)
  }
}

function supplement(row: RevisionRow) {
  supplementValues.value = {
    '补充核对结论': row.补充核对结论 ?? '',
    '修订后分类号': row.修订后分类号,
    '修订后摘要': '',
  }
  supplementing.value = row
}

async function submitSupplement() {
  if (!supplementing.value) return
  try {
    const values: Record<string, string> = { '补充核对结论': supplementValues.value['补充核对结论'] }
    if (supplementValues.value['修订后分类号']) values['修订后分类号'] = supplementValues.value['修订后分类号']
    if (supplementValues.value['修订后摘要']) values['修订后摘要'] = supplementValues.value['修订后摘要']
    const result = await supplementRevision(supplementing.value.修订编号, values)
    notify(result.message, !result.ok)
    if (result.ok) supplementing.value = null
    await reload()
  } catch (error) {
    notify(error instanceof Error ? error.message : '补充核对失败', true)
  }
}

onMounted(reload)
</script>

<style scoped>
.panel {
  margin-top: 22px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px;
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}
.panel-head h3 { margin: 0 0 4px; }
.panel-actions { display: flex; gap: 8px; align-items: center; }
.lookup-input {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
}
.panel-message { font-size: 13px; margin: 10px 0; }
.receipt-card {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 18px;
  font-size: 13px;
  background: #f3f7f2;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 12px;
}
.receipt-tag { font-weight: 700; color: var(--brand); }
</style>
