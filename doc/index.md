# Trace 项目文档

初次体验可以从 [README 快速启动](../README.md#快速启动)进入武汉展示版。准备路演时，可以先读主题讲稿，再按演示指南体验地图上的故事。

## 产品与演示

| 主题 | 入口 |
| --- | --- |
| 「我爱你」黑客松路演稿、竞品对照与功能优先级 | [让「下次一起」有个后来](./product-development/hackathon-love.md) |
| 免费互助与积分悬赏、写信给自己或好友、双人授权与撤回 | [帮我看看、地点时光胶囊与时空重叠](./integration/love.md) |
| 双人地图册入口、武汉示例、两账号联调与权限验收 | [我们的地图册演示](./integration/atlas.md) |
| 发布需求、接单、现场反馈与验收 | [帮我看看演示](./integration/visits.md) |
| 武汉展示版照片与来源 | [图片清单](./product-development/sample-credits.md) |

## 设计与调研

「帮我看看」的早期设计沿用「探店」名称。当前版本支持免费互助和模拟积分悬赏，具体流程见[帮我看看演示](./integration/visits.md)。

| 主题 | 入口 |
| --- | --- |
| 双人愿望地图、旅行照片成册、跨行程书签与竞品调研 | [我们的地图册](./product-development/couples-atlas.md) |
| 探店委托、现场反馈、赏金结算与开发验收 | [探店功能设计](./product-development/shop-exploration.md) |
| 探店产品汇报、五项创新、外部证据与武汉试点方案 | [探店产品优势与验证方案](./product-development/shop-exploration-value.md) |

## 开发与部署

| 主题 | 入口 |
| --- | --- |
| 功能、权限、存储、地图及样例来源 | [架构设计](./product-development/architecture.md) |
| 本地开发、契约、端到端测试和验证范围 | [联调指南](./integration/development.md) |
| 高德密钥配置、本地模式切换与协作 | [高德地图接入](./integration/amap.md) |
| Docker 启停、配置、备份与恢复 | [运行指南](./operations/docker.md) |

所有项目文档和文档附件统一归入 `doc/`。需求与设计放在 `product-development/`，接口联调放在 `integration/`，部署与排障放在 `operations/`。新增用户手册、发布记录时分别使用 `user-manual/` 和 `release-notes/`，并在本页添加入口。
