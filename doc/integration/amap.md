# Trace 高德地图接入与协作

## 本地运行

没有配置时，`docker compose up -d --build --wait` 仍可启动本地模式。武汉样例按[原有展示环境](../operations/docker.md)启动，个人库与展示库分开。

启用高德时，在仓库根目录的 `.env` 中设置以下变量。已有文件请保留原端口、数据库密码和其他项目配置。

| 变量 | 内容 |
| --- | --- |
| TRACE_MAP_PROVIDER | `amap` 启用，`local` 关闭 |
| AMAP_JS_KEY | Web 端 JS API Key，浏览器需要读取，建议在控制台限制域名 |
| AMAP_SECURITY_CODE | 与 JS Key 配对的安全密钥，仅服务端使用 |
| AMAP_WEB_SERVICE_KEY | Web 服务 Key，仅服务端使用，固定出口可配置 IP 白名单 |

优先使用自己的开发凭据。仓库的 `config/amap.env.cms` 是仅含上述四项的 OpenSSL CMS 加密副本，适用于同一项目的授权协作者。解密文件 `.env.amap.pem` 仅由配置持有人保管，切勿提交仓库、贴入聊天或放入公开下载目录。若已通过受控渠道获得凭据并有对应的解密文件，可以在根目录使用 OpenSSL 3 生成本机专用的覆盖文件。

```sh
openssl cms -decrypt -binary -inform DER -in config/amap.env.cms -inkey .env.amap.pem -out .env.amap
docker compose --env-file .env --env-file .env.amap up -d --build --wait
```

若没有 `.env`，省去第一个 `--env-file .env`。之后的 Compose 操作使用相同的环境文件参数。直接填写根目录 `.env` 时无需额外参数。改动环境变量后重新运行 `up -d --wait`。不要共享展开变量后的 Compose 配置、带 Key 的请求 URL 或完整浏览器网络日志。

PowerShell 下启动独立展示版，已填写根目录 `.env` 时可使用以下命令。

```powershell
$env:TRACE_PORT="18081"
$env:TRACE_SAMPLE="1"
$env:TRACE_VISITS_MODE="demo"
docker compose -p trace-preview up -d --build --wait
```

访问 [帮我看看](http://localhost:18081/visits)。手机访问需部署可访问的 HTTPS 域名并匹配高德白名单，默认 Docker 端口仅绑定本机。浏览器定位遵循授权，用户可以选择手动搜索、点选地图或输入坐标。

## 业务与隐私边界

- 发现、探店、足迹、亲友授权足迹、双人地图册、选点组件使用同一套 GeoMap。高德 JS API 2.0 绘制底图，Leaflet 绘制站内标记和轨迹。原样保留地图版权信息。底图脚本加载失败或初始化超时会尝试原有底图。独立演示模式使用武汉样例，不需要高德凭据。
- 数据库与业务 API 沿用 WGS84，内部点序为纬度、经度。JS 投影和 Python 服务边界用 eviltransform 做近似转换。高德服务参数采用 GCJ-02 经度、纬度。旧坐标不批量改写。高德底图由 Leaflet 同步视野，必须保留高德的程序缩放能力，触摸、鼠标和键盘交互只由上层接收。
- 探店发单和在线路线起终点输入至少两个字，停顿 550 毫秒后向高德查询，选择具体结果后使用。其他搜索入口继续使用站内目录，点击「高德搜地点」发送关键词，「高德搜附近」还会请求浏览器位置并查找附近 3 公里。选中结果可预填地点，确认后再保存。公共目录沿用 provider 和 external_id 去重。私人地点与双人地图册保持原有可见范围。高德地址识别仅在用户点击时发送相应坐标或输入内容。
- 顺路接单支持站内公开地点 ID 或临时坐标作为起终点。每端只允许一种输入。距离按店铺到路线的最短投影计算，按途经顺序推荐。点击估算绕行时以经过该店的两段时间之和减去原路线时间，结果受道路吸附和路况影响，未计入探店停留时间。导航请以实际出行软件为准。
- 双人地图册「计划」支持同一天相邻两个有坐标的地点。手动点击规划才提交所选起终点和方式，不发送照片、备注或整本行程。蓝线表示规划结果，实际到访连线只代表记录顺序。打开在线底图时 SDK 会按当前地图视野请求地图数据。
- 在线路线不可用时显示错误，可重试或在展示版切换为武汉示例路网。不会把示例路网结果标成高德导航。

## 武汉探店展示数据

- 已开启高德服务的展示版启动时，用 `modules/visits/preview.py` 中选定的 23 个 POI 编号分三批请求[高德地点详情](https://lbs.amap.com/api/webservice/guide/api/newpoisearch)。名称、地址和坐标仅用于本次服务运行，重启后重新获取。拖动、缩放和订单轮换不重复请求地点详情。高德不可用或地点不在武汉时，对应示例单会标注「示例地点」，不冒充高德结果。
- 示例单按内置体验员编号对应武汉同类真实地点。原地点编号继续用于查找示意照片，`place.sample_poi` 标识展示用的高德地点。大厅、详情、关键字、附近搜索、路线推荐和到场距离使用同一位置。示例问题与配图不代表真实顾客评价，原有社区内容、私人地点和双人行程不迁移。
- 在线发单只可使用关联高德的公开地点。首次加入目录时，后端核对 POI 编号和名称，以高德返回的坐标为准，重复选择复用原地点。管理员手动更改地点名称或坐标会解除高德关联。未配置高德的环境保留原发单流程。设备当前位置仍需浏览器授权，不用商家坐标替代用户位置。

## 接口与预算

高德 SDK 从站点根路径 `/_AMapService/v3/log/init` 初始化，旧版 `/api/v1/_AMapService/v3/log/init` 仍可用。其余路径相对于 `/api/v1`。搜索和路线走 POST，避免把业务坐标写到 URL。初始化使用受限代理，不接受任意目标地址。

| 方法与路径 | 功能 |
| --- | --- |
| GET /config | 返回 amap_key、amap_services、展示路线端点 visit_example 和原有配置 |
| GET /_AMapService/v3/log/init | 高德 SDK 初始化，服务端补充安全密钥 |
| POST /maps/search | 全国关键词搜索或附近搜索 |
| POST /maps/address、/maps/geocode | 坐标识别地址、按地址标点 |
| POST /maps/places/{place_id} | 关联高德的公共地点按需查询地址、营业时间 |
| POST /maps/route | 一段路线的点列、距离、预计用时 |
| POST /visits/route | 站内订单与真实路线或武汉示例路线匹配 |

预算按自然月和北京时间计算。默认 `AMAP_MAP_BUDGET=1500000`、`AMAP_SEARCH_BUDGET=5000`、`AMAP_LBS_BUDGET=150000`，可根据控制台剩余额度调低，设为 0 暂停对应调用。每秒上限分别为 10、3、3 次。首次、每百次、达到 80% 和耗尽时记录用量日志。计数仅保存各类请求次数，按月写入数据卷 `amap-YYYY-MM.json`。

```powershell
docker compose -p trace-preview logs server | Select-String 'AMap'
```

本地计数适用于单进程 Compose 部署，覆盖经过本站代理的请求及连接重试。不同同学、不同数据卷、浏览器直接访问高德和其他应用的调用不会自动合并。实际计费、总配额、商用许可、地图及地点数据的使用和保存权限以高德控制台和授权协议为准。正式运营前请配置域名、出口 IP、平台用量告警及适合实际部署的访问控制。

参考 [JS API 安全密钥](https://lbs.amap.com/api/javascript-api-v2/guide/abc/jscode)、[路径规划](https://lbs.amap.com/api/webservice/guide/api/newroute)、[地点搜索](https://lbs.amap.com/api/webservice/guide/api/newpoisearch)、[基础服务计费](https://lbs.amap.com/pages/base_service_price)、[服务协议](https://lbs.amap.com/pages/terms)。

## 验收

1. 用无密钥环境运行后端 pytest、前端构建和浏览器回归测试，确保基础流程不依赖外网或共享 Key。
2. 在展示版检查手机、桌面照片气泡与列表双向联动、详情定位、拖动和缩放。阻止加载高德 SDK 后刷新，确认备用地图仍能操作。启动已配置高德的武汉展示版后，运行 `node --test packages/integration/amap.live.mjs`（默认端口 18081，可用 `TRACE_PORT` 修改）。测试会请求真实地图和示例步行路线，检查路线定位、缩放和拖动时可见气泡的锚点与高德投影的偏差是否小于 2 像素。
3. 搜索真实地点，确认能选择临时起终点并显示路线，检查步行、骑行、驾车的距离和时长。使用示例路线检查沿途订单与绕行估算。
4. 在双人地图册的行程中切换到计划，选取同日路段，检查规划和收起路线。切换实际视图不能把规划标成真实到访。
