# Trace 工程架构

## 目录与职责

采用单仓库管理两个独立构建的应用。沿用参考项目的四个包名，前端使用 pnpm，后端使用 uv，根目录的 Compose 文件负责编排。

```text
Trace/
├── packages/
│   ├── web/                       Vue 应用
│   │   ├── src/
│   │   │   ├── api/               HTTP 请求与接口类型
│   │   │   ├── pages/             页面，当前为服务状态页
│   │   │   ├── App.vue            根组件
│   │   │   └── main.ts            应用入口
│   │   ├── index.html
│   │   ├── package.json
│   │   ├── tsconfig.json
│   │   └── vite.config.ts         构建与开发代理
│   ├── server/                    FastAPI 应用
│   │   ├── app/
│   │   │   ├── main.py            应用组装和路由注册
│   │   │   └── modules/           按业务模块组织，当前只有 health.py
│   │   ├── scripts/               导出 OpenAPI
│   │   ├── tests/                 接口与契约测试
│   │   ├── pyproject.toml
│   │   └── uv.lock
│   ├── contracts/                 自动生成的接口契约，随源码提交
│   │   ├── openapi.json
│   │   └── schema.d.ts
│   └── integration/               经统一入口访问前后端的联调测试
│       └── smoke.test.mjs
├── docker/
│   ├── web.Dockerfile             构建 Vue，使用 Nginx 提供静态文件
│   ├── server.Dockerfile          构建 Python 运行环境，启动 Uvicorn
│   └── nginx.conf                 页面路由与 API 反向代理
├── doc/                           项目文档
│   ├── index.md
│   ├── product-development/
│   ├── integration/
│   └── operations/
├── compose.yaml                   Docker Compose 入口
├── package.json                   前端构建、契约生成与联调命令
├── pnpm-workspace.yaml
└── pnpm-lock.yaml
```

## 请求路径

```text
浏览器 → 127.0.0.1:18080 → web (Nginx)
                          ├── /          → Vue 静态文件
                          └── /api/*     → server:8000 (FastAPI)
```

前端统一请求相对路径。容器内由 Nginx 转发，本地开发由 Vite 转发。仅 web 映射宿主机端口。接口从 `/api/v1` 开始版本管理，FastAPI 的请求与响应模型生成 OpenAPI，再生成 TypeScript 声明。详见[联调指南](../integration/development.md)。

## 选型与扩展时机

| 范围 | 当前实现 | 何时扩展 |
| --- | --- | --- |
| 前端 | Vue 3、TypeScript、Vite、原生 fetch | 多页面接入 Vue Router。出现跨页面共享状态时引入 Pinia。表单和表格密集的管理端可选 Element Plus |
| 后端 | Python 3.12、FastAPI、Pydantic 2、Uvicorn | 多环境配置引入 pydantic-settings。先保持单个服务，按业务模块拆分代码 |
| 数据持久化 | 健康检查无持久化需求 | 首个需要存储的业务模块优先考虑 PostgreSQL、SQLAlchemy 2、Alembic 和 psycopg 3，并为数据库配置独立数据卷 |
| 缓存与任务 | 无额外服务 | 明确缓存热点或跨进程共享需求后评估 Redis。需要持久化重试和独立扩容的任务再引入任务队列 |
| 测试 | pytest、HTTPX、Node.js 联调测试 | 有交互逻辑后用 Vitest 覆盖组件，用 Playwright 覆盖关键用户流程 |

## 新增业务模块

以订单为例，前端在 `pages/orders/` 放页面，在 `api/orders.ts` 封装请求。模块内部组件就近放置，跨页面复用后提取到 `src/components/`。

后端从 `app/modules/orders/` 开始，按职责增加 `router.py`（HTTP）、`schemas.py`（输入输出）、`service.py`（业务规则）和 `repository.py`（数据访问）。共享配置放在 `app/core/`，数据库连接放在 `app/db/`，迁移脚本放在 `packages/server/migrations/`。这些目录随实际需求创建。
