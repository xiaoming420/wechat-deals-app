# 项目进度记录

**最后更新：** 2026-03-29
**项目路径：** `/Users/kaiming/Code/wechat-deals-app`

---

## 已完成

### Phase 1 — MVP（全部完成 ✅）

| # | 内容 | 状态 |
|---|------|------|
| 1 | 项目脚手架 & 云开发初始化 | ✅ |
| 2 | 云函数 getCategories & getDeals | ✅ |
| 3 | 云函数 login & 前端工具（api.js / auth.js） | ✅ |
| 4 | 首页（分类Tab + 优惠列表） | ✅ |
| 5 | 优惠详情页 | ✅ |
| 6 | 发布优惠页 | ✅ |
| 7 | 分类搜索页 | ✅ |
| 8 | 个人中心页 | ✅ |
| 9 | 爬虫初始化（dedup + db + 测试） | ✅ |
| 10 | 什么值得买爬虫（smzdm.py） | ✅ |
| 11 | 调度器 & 云函数（getExistingUrls / insertDeal / expireDeals） | ✅ |
| 12 | 全量测试 & 最终检查 | ✅ |

### Phase 2 — 小红书抓取 & 订阅通知（全部完成 ✅）

| # | 内容 | 状态 |
|---|------|------|
| XHS-1 | xiaohongshu parse_post + config.yaml + 测试 | ✅ |
| XHS-2 | XiaohongshuCrawler 爬虫主体 | ✅ |
| XHS-3 | 集成到调度器 main.py（每2小时） | ✅ |
| SUB-1 | 云函数 subscribeCategory | ✅ |
| SUB-2 | 云函数 dailyNotify（每天18:00推送） | ✅ |
| SUB-3 | 个人中心新增「我的订阅」Tab | ✅ |
| SUB-4 | 更新 SETUP.md 部署说明 | ✅ |

**测试状态：** 19/19 通过

---

## 待完成 — 部署前手动操作

以下步骤需要人工完成，详细说明见 `docs/SETUP.md`：

- [ ] `miniprogram/config.js` 填入真实云环境 ID
- [ ] `crawler/.env` 填入腾讯云 API 密钥
- [ ] `crawler/config.yaml` 填入小红书账号主页 URL
- [ ] `crawler/cookies.json` 导出小红书登录 Cookie（约30天有效期）
- [ ] 微信开发者工具部署全部 **13 个**云函数
- [ ] CloudBase 控制台设置 `expireDeals` 定时触发器（`0 2 * * *`）
- [ ] CloudBase 控制台设置 `dailyNotify` 定时触发器（`0 18 * * *`）
- [ ] 微信公众平台申请订阅消息模板，填入两处 `YOUR_SUBSCRIBE_TEMPLATE_ID`
- [ ] 云数据库 `categories` 集合导入初始分类数据（见 SETUP.md 第四步）
- [ ] 服务器部署爬虫服务（`python main.py`）

---

## 待开发 — Phase 3（未开始）

按设计文档规划，第三期包含：

- [ ] 商家付费推广后台
- [ ] 用户信誉体系（老用户免审直发）
- [ ] AI 辅助审核
- [ ] 数据统计后台

---

## 关键文件位置

| 文件 | 说明 |
|------|------|
| `docs/SETUP.md` | 完整部署手册 |
| `docs/superpowers/specs/2026-03-29-wechat-deals-miniapp-design.md` | MVP 设计文档 |
| `docs/superpowers/specs/2026-03-29-phase2-xiaohongshu-and-subscription-design.md` | Phase 2 设计文档 |
| `docs/superpowers/plans/2026-03-29-wechat-deals-miniapp.md` | MVP 实施计划 |
| `docs/superpowers/plans/2026-03-29-xiaohongshu-crawler.md` | 小红书爬虫实施计划 |
| `docs/superpowers/plans/2026-03-29-subscription-notification.md` | 订阅通知实施计划 |
