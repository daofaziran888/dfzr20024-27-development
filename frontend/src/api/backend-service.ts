import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  OverviewResult,
  PageResult,
  ReviewItem,
  RevisionRow,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function listRevisions(
  params: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(params)
  query.set('size', '200')
  const response = await request(`/api/catalog-revisions?${query}`)
  if (!response.ok) throw new Error('编目沿革读取失败')
  return await response.json()
}

export async function getRevisionReceipt(reference: string): Promise<RevisionRow> {
  const response = await request(`/api/catalog-revisions/${encodeURIComponent(reference)}`)
  if (!response.ok) throw new Error('未找到该编目沿革回执')
  return await response.json()
}

export async function registerRevision(
  entryId: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/catalog/${entryId}/revisions`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function confirmRevision(
  reference: string,
  action: string,
  values: Record<string, string> = {},
): Promise<ActionResult> {
  const response = await request(`/api/catalog-revisions/${reference}/confirm`, {
    method: 'POST',
    body: JSON.stringify({ action, values }),
  })
  return await response.json()
}

export async function supplementRevision(
  reference: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/catalog-revisions/${reference}/supplement`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function listReviewItems(
  params: Record<string, string> = {},
): Promise<ReviewItem[]> {
  const query = new URLSearchParams(params)
  const response = await request(`/api/catalog-review-items?${query}`)
  if (!response.ok) throw new Error('复核事项读取失败')
  const payload = await response.json()
  return payload.items as ReviewItem[]
}

export async function confirmExpertOpinion(
  expertId: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/expert/${expertId}/confirm-opinion`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
