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
