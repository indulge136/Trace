# 开发与联调

日常启动见 [Docker 运行指南](../operations/docker.md)。以下命令适用于需要热更新、修改契约或运行测试的开发者，均从仓库根目录执行。

## 本地依赖

使用 Node.js 22.13、Corepack、Python 3.12 和 uv。Corepack 读取根目录指定的 pnpm 版本。

```sh
corepack pnpm install --frozen-lockfile
uv sync --directory packages/server --locked
```

在两个终端分别运行下列命令。访问 Vite 输出的地址，默认是 `http://localhost:5173`，其 `/api` 请求会转发到本机 8000 端口。

```sh
uv run --directory packages/server uvicorn app.main:app --reload
corepack pnpm dev
```

本地 Python 进程自动执行 Alembic 迁移。默认数据库为 `packages/server/data/trace.db`，媒体保存在同级的 `images/` 目录。可通过 `DATABASE_URL=postgresql+psycopg://...` 指向独立 PostgreSQL。开发代理保留原 Host，浏览器的 API 请求需与页面同源。需要手动升级时执行 `uv run --directory packages/server python -m app.migrate`。

## 接口变更

1. 在 FastAPI 模块中修改路由和 Pydantic 模型，并在入口注册新增路由。
2. 执行 `corepack pnpm contracts`，更新 `packages/contracts/openapi.json` 和 `schema.d.ts`。生成过程无需启动服务。
3. 在 `packages/web/src/api/` 引用生成的类型。提交接口代码时一并提交两个生成文件。

## 验证

```sh
uv run --directory packages/server pytest -q
corepack pnpm build
```

启动 Compose 后执行 `corepack pnpm smoke`，检查 HTML、入口脚本、健康接口、OpenAPI 和 Swagger UI。默认使用 18080。若端口配置在根目录的 `.env`，使用 `node --env-file=.env --test packages/integration/smoke.test.mjs` 读取该文件。

pytest 默认使用独立的临时 SQLite。`TRACE_TEST_DATABASE_URL` 仅用于**可丢弃的专用测试数据库**，测试会重建业务表。PostgreSQL 测试实例需有 PostGIS。测试目录 `packages/server/tests/` 覆盖会话与关系、授权与图片、草稿冲突、地点和问答、讨论并发、时区与匹配、治理和契约。

## 浏览器回归

先构建前端，再按以下 PowerShell 命令运行。第一个终端使用临时数据目录在 18083 提供构建产物和接口。

```powershell
corepack pnpm build
$env:TRACE_DATA_DIR=Join-Path $env:TEMP ('trace-e2e-' + [guid]::NewGuid())
$env:DATABASE_URL='sqlite:///' + $env:TRACE_DATA_DIR.Replace('\','/') + '/trace.db'
$env:TRACE_E2E='1'
$env:TRACE_VISITS_MODE='demo'
$env:TRACE_SAMPLE='0'
uv run --directory packages/server uvicorn app.main:app --host 127.0.0.1 --port 18083 --no-access-log
```

第二个终端运行 Playwright。脚本只接受回环地址且会验证 `/api/v1/config` 的 `testing` 标志。默认使用 Edge，可设置 `CHROMIUM_PATH` 为本机 Chromium 或 Chrome 可执行文件完整路径。完成后在第一个终端按 Ctrl+C。

```powershell
$env:TRACE_E2E_ORIGIN='http://127.0.0.1:18083'
corepack pnpm e2e
```

本轮在 Windows 上运行了 SQLite 和独立 PostgreSQL 16 / PostGIS 3.5 测试，以及 Edge 生产构建的 11 项浏览器回归。浏览器通过多个隔离上下文覆盖 360、375、390 像素手机视口和桌面视口。验证了添加好友、分组、聊天、屏蔽、手动补录、底图请求失败、问答、发现卡片与选中预览、地图移动后就近搜索、点赞收藏评论与热度排序、照片与撤回、亲友主页地图和撤权、今日路线方向、高频地点、分色和自定义时间范围、探店委托与模拟积分、按兴趣跨地点找搭子、搭子筛选、引用失效和讨论管理。行程测试用模拟定位与加速时钟。手机实机的相机、定位精度及后台行为需要结合具体设备复核。

另在专用 PostgreSQL 实例建立三账号、好友、定向图文、问答和讨论，执行 `pg_dump`、`pg_restore`、媒体复制与重复迁移。恢复后核对业务表记录数、展示图和缩略图哈希，并以作者、收件人和第三人重读。备份操作见 [运行指南](../operations/docker.md)。

加入探店后的验证范围见[探店第一阶段](./visits.md)。本地 Uvicorn 单进程调试若需自动推进超时，另开同一数据库环境运行 `uv run --directory packages/server python -m app.modules.visits.worker`。Compose 已自动运行此服务。
