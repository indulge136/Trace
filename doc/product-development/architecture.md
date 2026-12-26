# Trace 工程架构

## 产品入口与模块

网页共用账号、地点、主题、媒体和通知。各项业务可从空账号开始，浏览、提问、写足迹、发搭子帖均有直接入口。帖子与地点详情按主题提供找搭子提示。前端从标签、正文、公开地点及其公开帖子提取兴趣词，点击后跳转到 `/mates?q=兴趣词`，由用户决定是否追加区域和时间条件。

| 功能 | Web 路由 | 服务端目录（相对 `packages/server/app/`） |
| --- | --- | --- |
| [我们的地图册、共同心愿、旅行计划、双人相册和跨旅行书签](../integration/atlas.md) | `/me/atlas` | `modules/atlas/`、`media.py`、`modules/social/` |
| [探店委托、沿途推荐、报告、模拟积分和争议](../integration/visits.md) | `/visits`、`/me/visits`、`/visits/new`、`/visits/:id`、`/visits/:id/report`、`/visits/wallet`、`/admin/visits` | `modules/visits/`、`media.py`、`modules/social/` |
| 发现、检索、地点、私人地点簿、问答 | `/home/discover`、`/search`、`/places/:id`、`/me/places`、`/questions/new`、`/me/questions` | `modules/places/` |
| 日常与体验、草稿、受众、个人/亲友时间线、行程 | `/record`、`/records/:id`、`/me/drafts`、`/me/records`、`/home/friends`、`/day/:userId`、`/me/journey` | `modules/records.py`、`modules/record_engagement.py`、`media.py` |
| 搭子检索、发布、管理、讨论 | `/mates`、`/mates/new`、`/me/mates` | `modules/mates/` |
| 账号、分组、消息、收藏、治理和导出 | `/me`、`/me/friends`、`/inbox`、`/me/settings`、`/me/favorites`、`/admin` | `modules/social/` |

## 请求与数据

- `packages/web/src/main.ts` 注册 Vue Router 与 Pinia。组件位于 `pages/` 与 `components/`。`api/client.ts` 通过同源 `/api/v1` 发起 fetch 请求。Vite 开发代理和 Nginx 保留浏览器的 Host。路由变化或登录主体变更时按用户和路径重建页面。
- `app/main.py` 组装 FastAPI、校验来源、限频并记录请求编号、路由模板、状态和耗时。`core.py` 提供 SQLAlchemy 会话、授权与游标。PostgreSQL 的写入使用事务、行锁和唯一约束。轻量开发模式使用 SQLite WAL 和显式写事务。版本更新用 `If-Match` 检测冲突，带幂等键的内容创建和回执在同一事务内提交。
- Compose 使用 PostgreSQL 16 与 PostGIS 3.5。`migrations/versions/` 提供初始结构和 PostGIS、pg_trgm 索引。地点树允许城市、嵌套区域、独立地点和本人私有点。地理坐标为 WGS84，按范围查询使用递归层级和经纬度，半径查询在 PostgreSQL 中先通过 GiST 筛选，再计算球面距离。
- 未配置高德时浏览器通过 Leaflet 请求 OpenStreetMap 瓦片。启用[高德模式](../integration/amap.md)后使用地图 JS API 2.0 绘制底图，Leaflet 继续处理站内图层和事件。底图关闭或请求失败时仍保留坐标点位、文字目录、手动选址和列表。地点名称与内容来自站内目录，允许补录和纠错。普通「附近」使用设备定位或手选地点。展示版从 `/home/discover?sort=nearby&demo=campus` 直接进入样例时，使用 `/api/v1/config` 的 `nearby_demo` 公开地点坐标，点「定位到我」时再请求位置权限。
- `POST /discovery/feed` 按独立帖子分页，同一地点可以有多条公开内容。「热门」按当前访问者可见的互动计算，分数为 `(1 + 赞数 + 2 × 收藏数 + 3 × 评论数) / (1 + 周龄)^1.4`。周龄按记录时间计算，精确到秒。「最新」按记录时间倒序。展示模式下第四项「探店」使用 `/visits` 委托数据，与热门、附近和最新共用 `DiscoveryLayout.vue` 和地图组件。问答保留在地点页和个人问答页。
- 地图标记只取公开展示的具体地点。邻近点聚合后可以展开查看每条帖子的类型、作者和内容。发现页按可见像素面积控制同屏图钉，每 10,500 平方像素对应一个名额，上限随尺寸在 6 至 24 之间变化，选中帖优先显示。缩放「热门」地图停稳 220 毫秒后使用当前视野的经纬度边界重新查询，将热帖与新近足迹穿插排列，每个地点先出一条再轮到下一条。
- 「附近」按用户位置或手选中心点查询，默认只收录其他用户公开的日常足迹，范围可选 500 米或 1、3、5 公里。后端按展示地点计算球面距离，先筛选半径和可见范围，再按记录过去的小时数、距离占半径的比例乘 24、已有互动数乘 0.5（最多加 6 小时）之和升序排列。
- 在「热门」或「最新」移动地图后点「搜索此区域」，请求携带地图中心和半径，默认 3 公里，可改为 1、5、10 公里。「热门」在此模式按距离优先排序，距离相同时按热度排序。「附近」搜索此区域时沿用已选半径。
- 详情与卡片共用点赞、收藏、评论状态。点赞与收藏使用 PUT / DELETE，评论创建使用幂等键。评论范围与发布评论时的帖子范围绑定。指定亲友的评论只对评论者与帖子作者可见，公开评论支持举报。撤销分享、屏蔽或删除后，访问权限在服务器重新校验，收藏和通知按当前权限返回。
- 搭子页支持自填主题、别名、正文、方式、地理范围、人数和可组合的时间条件。先校验条件再排序，每个周期时段单独保留星期、起始分钟、时长、时区和有效期。一次性时间按 UTC 做区间交集。开启个性化后可使用近期公开足迹的主题。`/mates/interpret` 用本地规则给出可修改的候选条件，用户确认后应用。
- 地点问答允许多个答案及多项有帮助标记。贡献反馈为答主当前收到的感谢数。站内消息随业务写入，客户端轮询会话和未读变化。临时媒体由 API 进程按小时清理。外部大模型、宿主账号、现金结算、系统推送均为后续可独立接入的服务。

## 共享和数据生命周期

1. 注册用 Argon2 哈希口令。服务端为每次登录生成独立随机令牌，库内保存哈希，浏览器以 HttpOnly Cookie 持有令牌。普通 Cookie `trace_logged_in` 只决定是否初始化会话。会话有效期 30 天，用户可查看设备会话并主动退出。
2. 新足迹默认仅自己。选组时展开成好友 ID 快照，额外加入或移除某人后提交。服务端验证关系，收件人需同时满足当前好友关系、未屏蔽和单条授权。取消好友与屏蔽会撤掉旧授权。联系人同意仅开启私聊。
3. 实际地点和展示地点独立。公开地图、检索、收藏和搭子来源按当前权限读取展示字段。区域级分享隐藏实际点，公开时间按日期返回。日路线仅连当前有权查看的具体点，跨当地日期、城市或相邻点相距超过 50 公里时分段。单人日视图按记录时区，亲友综合页按查看者时区。
4. 上传支持 JPEG、PNG、WebP，每张最多 12 MiB、3200 万像素，每条最多 9 张。Pillow 校正方向、移除 EXIF，生成长边最多 2400 像素的展示图与 600 像素的缩略图。两种图均从鉴权 API 返回。移除的图片解除绑定，临时资产满两天清理。草稿图片与已发布图片分别管理。导出内容包括本人足迹与其处理后的照片，下载窗口为 10 分钟。
5. 「本次行程」只在前台运行。每分钟请求一个定位，过滤精度超过 100 米的读数，半径 100 米内持续 15 分钟生成候选。确认后才创建私密记录，可选已知地点或命名私人点。暂停后重新计时，结束、离开、撤权或满 12 小时清空未保存候选。浏览器后台持续采样需要额外的宿主能力。
6. 注销撤销登录、清理关系、取消授权和隐藏账号内容。数据库保留已失效的用户号、业务行及关联图片，备份由部署者管理。管理员可以处理举报、限制账号和管理地点、主题、模板。

## 个人主页与足迹地图

- 登录后进入 `/me` 默认展示今日路线。`GET /api/v1/records/routes?since=YYYY-MM-DD&until=YYYY-MM-DD` 默认查询当前账号的记录，日期范围包含两端，以各条记录的当地日期判断。返回记录总数、有效坐标点及按发生时间正序排列的分段。未标记具体坐标的记录可从足迹列表查看。
- 访问 `/users/:id` 时，封面优先使用公开足迹中的照片。主页统计公开记录数、公开展示的具体地点去重数和当前访问者可见的公开获赞数。`viewer_groups` 只列出查看者自己为该好友设置的分组名称。
- `/records/routes` 传入好友的 `author_id` 时，服务端核实好友关系、账号状态与屏蔽状态，只返回指定分享给当前查看者且允许展示具体位置的足迹，坐标取自展示地点。`latest=true` 选择范围内最近有可定位分享的一天。亲友动态按头像筛选时展示同一张地图。
- 高频路线保留范围内至少两个不同记录日到访的地点。同一段内按时间连接这些点，同一方向合并重复的连线。标记数字为到访天数，蓝绿、紫、橙色分别代表单向经过 1 次、2 次、至少 3 次。
- 全部路线保留每段的每次移动，按日期循环分色。相同起终点用不同弧度的细实线错开。今日地图和单日详情共用带箭头的曲线，方向由各次记录时间决定。弧线用于表示打卡顺序，定位精度以记录点为准。
- 武汉展示库为「微小派」补入跨日私密路线，并为「肥小丸」等六位亲友补入定向分享的足迹。重启保留用户对样例的编辑和删除。

## 样例来源

展示版的 `packages/web/src/assets/wuhan.json` 是独立的武汉示例区简化地理数据集。在在线瓦片下方绘制道路、轨道、水系、绿地和行政区标注。数据通过 Overpass API 获取，选取范围约为北纬 30.474 至 30.682、东经 114.17 至 114.432。经坐标取整和折线简化，按图层存为纬度、经度数组，作为示意底图使用。该数据集以 ODbL 1.0 发布。© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)

展示版的 `packages/server/app/campus.json` 包含虚构校区、昵称、足迹和互动。首次导入前，可按同一格式在该目录放置 `campus.local.json` 定制校园，`center` 必须对应 `on_campus` 中的地点名。`packages/web/src/assets/campus-map.local.json` 可选，用 `bounds` 标记范围，用 `water`、`courts`、`buildings` 和 `paths` 存储纬度、经度数组。展示版从 14 级起按需加载校内示意图层。两个本机文件由 Git 忽略，构建出的展示版会向其访问者提供相应的示例内容。已有校园数据按区域 ID 保留用户编辑。

`app/samples.py` 在 `TRACE_SAMPLE=1` 环境下初始化空库，也能识别并补充上一版武汉样例。展示版的 `POST /auth/demo` 仅为已导入的普通展示账号创建会话。演示账号、图文和互动是模拟内容，作者、关系和评论使用与常规账号相同的数据表。新增配图与出处见[图片清单](./sample-credits.md)。图片缓存于 `app/sample_media/`，根据 [Unsplash License](https://unsplash.com/license) 用于示例内容。原图链接如下。

[cafe.jpg](https://images.unsplash.com/photo-1509042239860-f550ce710b93) · [noodles.jpg](https://images.unsplash.com/photo-1569718212165-3a8278d5f624) · [book.jpg](https://images.unsplash.com/photo-1507842217343-583bb7270b66) · [pizza.jpg](https://images.unsplash.com/photo-1513104890138-7c749659a591) · [cat.jpg](https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba) · [bread.jpg](https://images.unsplash.com/photo-1509440159596-0249088772ff) · [bike.jpg](https://images.unsplash.com/photo-1485965120184-e220f721d03e) · [game.jpg](https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09) · [river.jpg](https://images.unsplash.com/photo-1500530855697-b586d89ba3ee)
