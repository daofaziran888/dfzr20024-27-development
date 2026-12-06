<template>
  <section class="panel" data-testid="expert-review-panel">
    <header class="panel-head">
      <div>
        <h3>编目复核审批事项</h3>
        <p class="page-desc">专家确认新的鉴定意见后，依据编目沿革回执生成需要复核的具体编目事项。</p>
      </div>
    </header>

    <p v-if="message" class="panel-message" :class="{ 'error-text': messageError }" data-testid="expert-message">
      {{ message }}
    </p>

    <form class="confirm-form" @submit.prevent="submitOpinion">
      <label class="create-field">
        <span>鉴定单编号</span>
        <input v-model="opinionForm['鉴定单编号']" data-testid="opinion-expert-id" placeholder="如 2 或 EXP-0002" />
      </label>
      <label class="create-field wide">
        <span>新的鉴定结论</span>
        <input v-model="opinionForm['鉴定结论']" data-testid="opinion-conclusion" placeholder="如：版本归属发生变化，应为元刻本" />
      </label>
      <button class="btn primary" data-testid="opinion-submit" type="submit">提交确认意见</button>
    </form>

    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>复核编号</th>
            <th>事项类型</th>
            <th>修订编号</th>
            <th>复核事项</th>
            <th>复核责任</th>
            <th>状态</th>
            <th>责任人</th>
            <th>可执行动作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in items" :key="item.复核编号" :data-testid="`review-${item.复核编号}`">
            <td>{{ item.复核编号 }}</td>
            <td>{{ item.事项类型 }}</td>
            <td>{{ item.修订编号 }}</td>
            <td class="wide-cell">{{ item.复核事项 }}</td>
            <td>{{ item.复核责任 }}</td>
            <td>{{ item.状态 }}</td>
            <td>{{ item.责任人 }}</td>
            <td>
              <button
                v-if="item.状态 === '待专家确认'"
                class="link"
                :data-testid="`review-confirm-${item.复核编号}`"
                type="button"
                @click="confirmItem(item)"
              >确认鉴定意见</button>
            </td>
          </tr>
          <tr v-if="!items.length">
            <td colspan="8" class="empty-state">暂无待复核的编目事项</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { confirmExpertOpinion, listReviewItems } from '@/api/backend-service'
import { request } from '@/api/client'
import type { ReviewItem } from '@/data/types'

const props = defineProps<{ book?: string }>()
const items = ref<ReviewItem[]>([])
const message = ref('')
const messageError = ref(false)
const opinionForm = ref<Record<string, string>>({ '鉴定单编号': '', '鉴定结论': '' })

function notify(text: string, isError = false) {
  message.value = text
  messageError.value = isError
}

async function reload() {
  try {
    const params: Record<string, string> = props.book ? { book: props.book } : {}
    items.value = await listReviewItems(params)
  } catch (error) {
    notify(error instanceof Error ? error.message : '复核事项读取失败', true)
  }
}

async function submitOpinion() {
  const raw = opinionForm.value['鉴定单编号'].trim()
  const expertId = Number(raw.replace(/\D/g, ''))
  if (!expertId) {
    notify('请输入有效的鉴定单编号', true)
    return
  }
  const conclusion = opinionForm.value['鉴定结论'].trim()
  if (!conclusion) {
    notify('请填写新的鉴定结论', true)
    return
  }
  try {
    const result = await confirmExpertOpinion(expertId, { 鉴定结论: conclusion })
    notify(result.message, !result.ok)
    await reload()
  } catch (error) {
    notify(error instanceof Error ? error.message : '提交确认意见失败', true)
  }
}

async function confirmItem(item: ReviewItem) {
  try {
    const response = await request(
      `/api/expert/${item.触发鉴定单}/review-items/${item.复核编号}/confirm`,
      { method: 'POST', body: JSON.stringify({ values: { 鉴定结论: item.触发鉴定结论 ?? '' } }) },
    )
    const result = await response.json()
    notify(result.message, !result.ok)
    await reload()
  } catch (error) {
    notify(error instanceof Error ? error.message : '确认审批事项失败', true)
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
.panel-head h3 { margin: 0 0 4px; }
.confirm-form { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 12px 0; }
.confirm-form .wide { flex: 1 1 260px; }
.confirm-form .create-field { margin-bottom: 0; }
.panel-message { font-size: 13px; margin: 10px 0; }
.wide-cell { min-width: 260px; }
</style>
