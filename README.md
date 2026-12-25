# Trace

Trace 是一个前后端分离项目。前端使用 Vue 3、TypeScript 和 Vite，后端使用 Python 3.12 和 FastAPI。Docker Compose 统一启动两个服务，Nginx 提供前端页面并将 `/api/` 请求转发给后端。

## 快速启动

先启动支持 Linux 容器的 Docker，确认可以运行 `docker compose version`。首次构建需要联网下载镜像和依赖，本机无需单独安装 Node.js 或 Python。

首次获取项目时，执行以下命令。已有代码的同学直接进入项目根目录即可。

```sh
git clone https://github.com/indulge136/Trace.git
cd Trace
```

在包含 `compose.yaml` 的项目根目录构建并启动服务。

```sh
docker compose up -d --build --wait
docker compose ps
```

当 `web` 和 `server` 都显示 `healthy` 时，打开 [Trace 首页](http://127.0.0.1:18080/)。页面显示“前后端已连通”即表示启动成功。

| 入口 | 用途 |
| --- | --- |
| [服务状态页](http://127.0.0.1:18080/) | 查看连接状态，手动重新检测 |
| [Swagger UI](http://127.0.0.1:18080/api/docs) | 查看和调试后端接口 |
| [健康检查](http://127.0.0.1:18080/api/v1/health) | 正常时返回 `{"status":"ok"}` |

如果 `18080` 已被占用，在根目录的 `.env` 文件中设置 `TRACE_PORT=18081`，重新执行启动命令，再访问 [http://127.0.0.1:18081](http://127.0.0.1:18081/)。

### 常用命令

| 操作 | 命令 |
| --- | --- |
| 更新代码后重新构建并启动 | `docker compose up -d --build --wait` |
| 查看最近 100 行服务日志 | `docker compose logs --tail=100 web server` |
| 停止服务并保留容器 | `docker compose stop` |
| 重新启动已停止的容器 | `docker compose start` |
| 停止并移除本项目的容器和网络 | `docker compose down` |

## 目录结构

```text
Trace/
├── packages/
│   ├── web/                     # Vue 前端
│   │   ├── src/
│   │   │   ├── api/             # 后端接口请求
│   │   │   ├── pages/           # 页面组件
│   │   │   ├── App.vue          # 根组件
│   │   │   └── main.ts          # 前端入口
│   │   └── vite.config.ts       # 构建与本地开发代理
│   ├── server/                  # FastAPI 后端
│   │   ├── app/
│   │   │   ├── modules/         # 业务模块与路由
│   │   │   └── main.py          # 应用入口与路由注册
│   │   ├── scripts/             # OpenAPI 导出脚本
│   │   ├── tests/               # 接口与契约测试
│   │   └── pyproject.toml       # Python 依赖与测试配置
│   ├── contracts/               # 自动生成的 OpenAPI 契约与 TypeScript 类型
│   └── integration/             # 经统一入口验证前后端的联调测试
├── docker/                      # 前后端 Dockerfile 与 Nginx 配置
├── doc/                         # 项目文档
│   ├── product-development/     # 需求与架构设计
│   ├── integration/             # 本地开发与联调指南
│   └── operations/              # 部署与排障指南
├── compose.yaml                 # Docker Compose 启动入口
├── package.json                 # 构建、契约生成与联调命令
└── pnpm-workspace.yaml          # pnpm 工作区配置
```

## 项目文档

项目文档统一放在 [doc/](./doc/index.md)。新增文档时，请同步更新文档索引。

- [架构设计与技术选型](./doc/product-development/architecture.md)
- [本地开发、热更新与测试](./doc/integration/development.md)
- [Docker 部署与故障排查](./doc/operations/docker.md)

维护者：πkesong
