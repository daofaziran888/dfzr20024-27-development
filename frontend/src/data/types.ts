/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: RevisionRow | ReviewItem | null
}

export type RevisionRow = {
  id: number
  status?: string
  修订编号: string
  轮次: number
  古籍编号: string
  修订前分类号: string
  修订后分类号: string
  修订前摘要: string
  修订后摘要: string
  依据鉴定单: string
  状态: string
  处置: string
  冲突?: boolean
  冲突鉴定单?: string
  冲突鉴定结论?: string
  补充核对结论?: string
  原拟分类号?: string
  编目员?: string
  审核人?: string
  确认结果?: string
  确认日期?: string
  复核岗位?: string
  复核责任人?: string
  复核事项?: ReviewItem[]
  回执编号?: string
  回执?: RevisionReceipt
}

export type RevisionReceipt = {
  回执编号: string
  修订编号: string
  状态: string
  处置: string
  原申请生效: boolean
  需补充核对: boolean
  复核事项编号: string[]
}

export type ReviewItem = {
  id?: number
  复核编号: string
  事项类型: string
  古籍编号: string
  修订编号: string
  触发鉴定单: string
  触发鉴定结论?: string
  复核事项: string
  复核责任: string
  责任岗位: string
  责任人: string
  状态: string
  原申请状态: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
