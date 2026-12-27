# Trace

Trace 是一个面向手机与桌面浏览器的生活分享平台。访客可以直接查地点、读问答、看公开足迹和饭约。登录后可以独立使用以下功能。

- 在「热门」放大地图能看到街区中的小事。「附近」默认展示 500 米内其他人公开的日常足迹，可切换到 1、3、5 公里。「最新」按记录时间排列。点地图标记查看帖子摘要，点卡片里的地点名进入地点页。帖子可点赞、收藏和评论。拖动地图后点「搜索此区域」，按地图中心查找附近的帖子。
- 在地点页查看问答、提出新问题，也可以补录地点。题主可以给多位答主标记「有帮助」。
- 在「记录方式」设置随手记、提醒我、智能到访和专注行程，也可用「整理今天」从相册补记。足迹可按好友或分组分享，支持限时展示、隐藏位置和撤回。
- 在「我的」查看今日路线、人生地图与足迹回忆。在「好友」选中一位好友，点「两人回看」按时间播放自己的足迹和对方分享给你的足迹。
- 在「发现 → 帮我看看」请人顺路核实现场情况。可选免费互助或 1–20 模拟积分悬赏，双方在「我的 → 我的互助」跟进。
- 在地点或自己的足迹下写一封「地点时光胶囊」，设定时间或等下次记录该地点再拆信。「我的」里能找到所有自己的胶囊。
- 在「我们的地图册 → 时空重叠」各自选择足迹，找出两人都去过的公共地点，查看分别到访的日期，还可以加入想去。
- 在「饭搭子」按餐次、区域、时段、菜系和相处偏好发布或筛选饭约，也能从餐饮帖子或地点进入同类菜系的搜索。饭约支持多人回应，双方确认联系后可以私聊。

前端使用 Vue 3、TypeScript 和 Vite，后端使用 Python 3.12 和 FastAPI，数据存入 PostgreSQL 与独立图片卷。Nginx 提供页面并代理 `/api/` 请求。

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

当 `db`、`server`、`web` 都显示 `healthy` 时，打开 [Trace 首页](http://127.0.0.1:18080/)。首次启动是空白社区。选「登录 → 创建账号」，可以直接记一条私密足迹，或在地图点「+」添加地点。用另一个浏览器或隐私窗口注册第二个账号，按完整用户号互加好友，就能体验定向分享与收回。

需要带图文内容的演示时，在独立的 PowerShell 窗口从仓库根目录执行以下命令。展示实例使用独立的数据库与图片卷。地点、人物与互动均为模拟数据。使用下面给出的不同主机名，浏览器会分别保存会话。

```powershell
$env:TRACE_PORT='18081'
$env:TRACE_SAMPLE='1'
docker compose -p trace-preview up -d --build --wait
```

| 入口 | 用途 |
| --- | --- |
| [个人使用](http://127.0.0.1:18080/) | 自己注册，数据持久保存 |
| [武汉样例](http://localhost:18081/) | 已启动 trace-preview 时可用，含 156 个点位、265 条公开帖子、18 个问题和 30 条搭子帖 |
| [服务状态页](http://127.0.0.1:18080/status) | 查看连接状态，手动重新检测 |
| [Swagger UI](http://127.0.0.1:18080/api/docs) | 查看和调试后端接口 |
| [健康检查](http://127.0.0.1:18080/api/v1/health) | 正常时返回 `{"status":"ok"}` |

在「发现」点「附近」，可授权定位或手动选择地点。展示版可在右上角地点选择器中点「体验江城大学」，也可以直接打开[校园样例](http://localhost:18081/home/discover?sort=nearby&demo=campus)。以虚构的江城大学青柠广场为中心，500 米内能看到课后自习、操场弹唱和食堂带饭等虚构学生日常。切换到 1 公里，还能看到单车社广场、大学城图书馆等地的足迹。点「定位到我」切换到设备位置。

在[展示版登录页](http://localhost:18081/login)点「一键登录展示账号」，以「微小派」身份查看「好友」和「我的」。打开「我的」直接查看今日足迹，点选地图标记可以查看对应记录。可切换高频路线和全部路线，按近 7、30、90 天或自定义日期查看。两天及以上有记录的地点会进入高频路线。点「足迹列表」进入原有时间线。

在「好友」中选中「肥小丸」可直接查看恋人分享的足迹地图。点「个人主页」或帖子头像，可以查看对方的地图和公开图文。好友地图只显示分享给你的具体地点，今天没有可定位的分享时会打开最近有记录的一天。展示账号由访客共用，登录后产生的修改会保存到展示库。也可以注册独立账号。

如果 `18080` 已被占用，在根目录的 `.env` 文件中设置 `TRACE_PORT=18082`，重新执行启动命令，再访问 [http://127.0.0.1:18082](http://127.0.0.1:18082/)。

管理权限通过本机命令授予已注册的用户号。把 `your_handle` 替换为目标用户号并执行 `docker compose exec server python -m app.modules.social.promote your_handle`，刷新网页后从「我的 → 管理中心」进入。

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

- [帮我看看、地点时光胶囊与时空重叠演示指南](./doc/integration/love.md)
- [架构设计与技术选型](./doc/product-development/architecture.md)
- [本地开发、热更新与测试](./doc/integration/development.md)
- [Docker 部署与故障排查](./doc/operations/docker.md)

维护者：πkesong
