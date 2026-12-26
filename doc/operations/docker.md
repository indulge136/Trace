# Docker 运行指南

在仓库根目录运行。首次构建需要可访问的 Docker Hub、npm 和 PyPI。使用支持 Linux 容器的 Docker 和 Compose v2 或以上版本。

```sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps -a
```

`db` 就绪后 `migrate` 执行 `python -m app.migrate`，成功退出码为 0。`server` 启动后由 `web` 在回环地址提供网页和 API。源码或镜像变更后重复启动命令即可升级。检查 [首页](http://127.0.0.1:18080/)、[服务状态](http://127.0.0.1:18080/status)、[健康检查](http://127.0.0.1:18080/api/v1/health) 与 [OpenAPI](http://127.0.0.1:18080/api/openapi.json)。Swagger UI 从外部 CDN 加载资源。

## 配置

可将根目录的 `.env.example` 复制为 `.env`。Compose 环境变量优先于这个文件。个人版项目名为 `trace`。另一个终端可按 [README](../../README.md) 启动 `trace-preview`。这两个项目分别保存数据库和媒体。浏览器跨端口共享同主机 Cookie，建议个人版使用 `127.0.0.1`，展示版使用 `localhost`。

| 变量 | 默认值和语义 |
| --- | --- |
| `TRACE_VISITS_MODE` | 留空或 `community` 开放免费互助和模拟积分悬赏。设为 `off` 暂停新单和接单，存量订单仍可处理。`demo` 仅限样例和隔离测试环境。无现金模式 |
| `TRACE_PORT` | `18080`，只绑定 127.0.0.1 |
| `TRACE_DB_PASSWORD` | 本机初始值 `trace-local`。新环境可在第一次启动前设置随机字母数字密码。已经初始化的 PostgreSQL 需要同时在库中轮换密码 |
| `TRACE_SAMPLE` | `0`。设为 `1` 后初始化空库或补充旧版武汉样例，导入后提供一键登录展示账号。重启保留已有内容 |
| `TRACE_SECURE_COOKIE` | 本地 HTTP 为 `0`，在 HTTPS 下设为 `1`。每次登录的会话凭证使用系统随机数独立生成 |
| `TRACE_MAP_PROVIDER` | 默认 `local`。使用 `amap` 时需配置三项高德凭据，详见[高德接入与团队配置](../integration/amap.md) |
| `TRACE_TILE_URL` | `default` 使用 OpenStreetMap。留空显示点位示意，也可以填写兼容 WGS84 的 XYZ URL 模板，需包含 `{z}`、`{x}`、`{y}`，按供应商要求调整署名 |
| `TRACE_NPM_REGISTRY` | 构建前端时的 npm 源，默认 `https://registry.npmjs.org` |
| `DATABASE_URL`、`TRACE_DATA_DIR` | Compose 为 API 配置内部 PostgreSQL 和 `/srv/data` 媒体卷。单独启动 Python 时可自定义，默认在 `packages/server/data` 下保存 SQLite 和图片 |

## 日常操作

「帮我看看」的 `visit-worker` 与 API 使用同一镜像，迁移完成后每 30 秒处理到期、权限变化与样例补充。使用 `docker compose -p trace-preview logs --tail=50 visit-worker` 检查异常。健康检查依据最近一次完整扫描成功时写入的心跳文件。具体启动与验证见[帮我看看](../integration/visits.md)。

```sh
docker compose logs --tail=100 migrate server web
docker compose stop
docker compose up -d --wait
```

只移除容器和网络时使用 `docker compose down`。保留数据库与媒体需要保留两个命名卷。出现 502 先查看 `server` 和 `migrate` 日志。升级数据库前先备份。管理权限需指定已注册账号，例如 `docker compose exec server python -m app.modules.social.promote your_handle`。

## 一致性备份与恢复

以下在 PowerShell 中执行，根目录为当前工作目录。示例把备份放到仓库的同级目录，使用新的时间戳，暂停写入直到两份数据都复制完成。备份含用户照片和会话数据，请存放在仅授权人员可访问的位置。

```powershell
$archive = Join-Path (Split-Path -Parent $PWD.Path) ('trace-backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $archive
New-Item -ItemType Directory -Path (Join-Path $archive 'data')
docker compose stop web server
try {
    docker compose exec -T db pg_dump -U trace -d trace -Fc -f /tmp/trace.dump
    if ($LASTEXITCODE) { throw '数据库备份失败' }
    docker compose cp db:/tmp/trace.dump "$archive/trace.dump"
    if ($LASTEXITCODE) { throw '数据库复制失败' }
    docker compose cp server:/srv/data/. "$archive/data"
    if ($LASTEXITCODE) { throw '图片复制失败' }
} finally {
    docker compose up -d --wait
}
```

恢复到独立的全新项目。保留上一步的 `$archive` 或设成已有备份的完整路径。选择未用过的项目名和端口。先用备份对应版本验证，再用目标版本执行相同的升级命令。

```powershell
$restoreProject = 'trace-restore-' + (Get-Date -Format 'yyyyMMddHHmmss')
$env:TRACE_PORT='18082'
$env:TRACE_SAMPLE='0'
docker compose -p $restoreProject build server
docker compose -p $restoreProject up -d --wait db
docker compose -p $restoreProject cp "$archive/trace.dump" db:/tmp/trace.dump
docker compose -p $restoreProject exec -T db pg_restore --exit-on-error --no-owner -U trace -d trace /tmp/trace.dump
if ($LASTEXITCODE) { throw '恢复失败，先检查数据库日志' }
docker compose -p $restoreProject run --rm --no-deps -v "${archive}/data:/backup:ro" server python -c "import shutil; shutil.copytree('/backup','/srv/data',dirs_exist_ok=True,copy_function=shutil.copyfile)"
if ($LASTEXITCODE) { throw '恢复媒体失败' }
docker compose -p $restoreProject up -d --build --wait
```

使用独立浏览器会话打开恢复站点，核对账号、好友、足迹与照片、他人可见范围、问答和搭子讨论。使用 `docker compose -p $restoreProject exec db psql -U trace -d trace -c 'SELECT * FROM alembic_version'` 查看迁移版本。验证后关闭该 PowerShell 窗口，切回日常运行环境。
