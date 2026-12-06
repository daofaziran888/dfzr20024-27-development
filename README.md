# 古籍数字化修复管理平台

图书馆登记古籍、管理修复工序与扫描批次，追踪每册从入库到数字化的全流程。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/catalog_revision.py  编目修订沿革与专家复核事项接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/catalog_revision.py  编目修订沿革/复核事项领域服务
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          持久化数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 古籍登记 | `book` | 古籍 | 书名、著者、版本年代 |
| 修复工序 | `restore` | 修复单 | 古籍编号、损坏描述、修复方案 |
| 纸页检测 | `paper_test` | 检测记录 | 古籍编号、页号、纤维成分 |
| 扫描批次 | `scan_batch` | 扫描批 | 古籍编号、扫描页数、分辨率 |
| 版本比对 | `version_diff` | 比对记录 | 古籍编号、对照版本、异文条数 |
| 库房管理 | `storage` | 库房位置 | 库房编号、架号、层号 |
| 调阅记录 | `lend` | 调阅单 | 古籍编号、调阅人、调阅目的 |
| 专家鉴定 | `expert` | 鉴定单 | 古籍编号、鉴定领域、指派专家 |
| 损坏报告 | `damage` | 损坏记录 | 古籍编号、损坏类型、发现日期 |
| 数字发布 | `publish` | 数字版本 | 古籍编号、文件大小、开放范围 |
| 编目扩展 | `catalog` | 编目条目 | 古籍编号、分类号、主题词 |
| 读者反馈 | `feedback` | 反馈记录 | 古籍编号、反馈内容、反馈人 |
| 经费项目 | `grant` | 项目档案 | 项目名称、经费来源、金额 |
| 展览策划 | `exhibit` | 展览活动 | 展览主题、展品数量、开展日期 |
| 保险登记 | `insurance` | 保险单 | 古籍编号、保险公司、保额 |
| 释读记录 | `transcript` | 释读稿 | 古籍编号、原文段落、释读结果 |
| 温湿度监控 | `temp_monitor` | 环境数据 | 库房编号、记录时间、温度 |
| 缩微拍摄 | `microfilm` | 缩微胶卷 | 古籍编号、胶卷编号、拍摄帧数 |
| 装帧修复 | `bind_repair` | 装帧记录 | 古籍编号、装帧类型、修复材料 |
| 应急方案 | `emergency` | 应急记录 | 方案名称、适用场景、演练日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 编目修订沿革与专家复核

编目扩展在通用 `catalog` 条目之外，另有两份持久化留档：

| 数据 | 模块 key | 说明 |
| --- | --- | --- |
| 编目修订沿革 | `catalog_revision` | 每轮修订一条，留存修改前后分类号、摘要、依据鉴定单 |
| 编目复核事项 | `catalog_review` | 专家确认新鉴定意见后生成的待复核事项 |

这两份是编目扩展下的辅助记录，不另计业务模块，健康检查与概览仍为 20 个模块。

### 接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `POST` | `/api/catalog/{entry_id}/revisions` | 从现有编目条目登记一轮修订，返回沿革回执 |
| `GET` | `/api/catalog-revisions` | 按古籍编号/状态/修订编号查询沿革 |
| `GET` | `/api/catalog-revisions/{修订编号}` | 按实际修订编号回查原始回执 |
| `POST` | `/api/catalog-revisions/{修订编号}/confirm` | 编目审核确认或退回（每轮仅一份结果） |
| `POST` | `/api/catalog-revisions/{修订编号}/supplement` | 冲突后补充核对版本归属，可更正拟修订号 |
| `GET` | `/api/catalog-review-items` | 查询复核事项与责任岗位 |
| `POST` | `/api/expert/{entry_id}/confirm-opinion` | 专家提交新的确认意见并生成复核事项 |
| `POST` | `/api/expert/{entry_id}/review-items/{复核编号}/confirm` | 确认鉴定审批事项并同步复核责任 |

### 关键约束

- 修订一律先入 `待审核`，只有编目审核确认后才写入现行条目；沿革记录本身不被覆盖。
- 登记修订必须引用同一册的鉴定单，乙册的鉴定意见不能作为甲册依据。
- 同一册同一轮只允许一份在办申请、一份确认结果；带 `请求编号` 的重复提交沿用原沿革编号。
- 专家确认会改变版本归属的鉴定意见时，未办结修订转为 `需补充核对` 并生成具体复核事项；
  已确认的旧修订不追溯修改，只生成「另行修订」事项由编目员另立新一轮。
- 回执 `回执.原申请生效` / `回执.需补充核对` 明确重启后原申请的状态。
