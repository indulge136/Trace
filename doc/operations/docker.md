# Docker 运行指南

在仓库根目录执行，需先启动支持 Linux 容器的 Docker 和 Compose v2 或以上版本。首次构建需要访问镜像仓库、npm 和 PyPI。宿主机无需安装 Node.js 或 Python。

```sh
docker compose up -d --build --wait
docker compose ps
```

打开[服务状态页](http://127.0.0.1:18080/)，页面应显示“前后端已连通”。[健康检查](http://127.0.0.1:18080/api/v1/health) 应返回 `{"status":"ok"}`。可在 [Swagger UI](http://127.0.0.1:18080/api/docs) 调试接口，或直接查看 [OpenAPI JSON](http://127.0.0.1:18080/api/openapi.json)。

默认仅监听本机。改端口时可在根目录创建 `.env`，写入 `TRACE_PORT=18081`，再执行启动命令。使用新端口访问网页。修改源码后重新执行启动命令来构建镜像。

| 操作 | 命令 |
| --- | --- |
| 校验配置 | `docker compose config --quiet` |
| 查看服务日志 | `docker compose logs --tail=100 web server` |
| 暂停服务并保留容器 | `docker compose stop` |
| 删除本项目容器及网络 | `docker compose down` |

若 server 未通过健康检查，先看 server 日志。若页面可访问但接口返回 502，查看 web 日志并检查 server 状态。Swagger UI 默认从外部 CDN 加载资源，离线时可直接访问 OpenAPI JSON。
