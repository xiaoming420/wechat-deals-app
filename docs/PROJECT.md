# 省钱优惠 - 项目技术文档

> 最后更新：2026-05-10
> 本文档由源码自动分析生成，适合 AI 快速理解项目结构与业务逻辑。

---

## 1. 项目概述

### 技术栈

| 层次 | 技术 |
|------|------|
| 前端 | 微信小程序（原生 WXML/WXSS/JS） |
| 后端 | 微信云开发（云函数 + 云数据库 + 云存储） |
| 数据采集 | Python 爬虫（Playwright）+ UI 自动化（chrome_ext_clicker） |
| 运行时 | Node.js（云函数）、Python 3.x（爬虫） |

### 核心功能

一个基于微信云开发的优惠信息聚合小程序，支持用户发布/浏览/收藏优惠帖子、管理员审核、分类订阅推送、积分兑换徽章/礼品，并通过爬虫自动从什么值得买抓取优惠内容。

### 关键常量

- **云环境 ID**：`cloud1-6gevfgkbd6d143ea`（定义于 `miniprogram/config.js`）
- **管理员 OPENID**：`ou4JO5a64Fz5EeKnVKjvD12NrqAE`（hardcode 于多处云函数及前端页面）
- **系统用户 ID**：`system`（对应"优惠君"，爬虫数据的发布者）

---

## 2. 目录结构

```
wechat-deals-app/
├── miniprogram/                  # 小程序前端
│   ├── app.js                    # App 入口，初始化云环境，全局 globalData
│   ├── app.wxss                  # 全局 CSS 变量与基础样式
│   ├── config.js                 # 云环境 ID 配置
│   ├── utils/
│   │   ├── api.js                # 封装 wx.cloud.callFunction
│   │   └── auth.js               # ensureLogin / logout
│   └── pages/
│       ├── index/                # 首页（瀑布流列表）
│       ├── detail/               # 优惠详情页
│       ├── publish/              # 发布优惠页
│       ├── profile/              # 个人中心页
│       ├── category/             # 分类浏览 & 订阅页
│       ├── user/                 # 用户主页
│       └── admin/                # 管理员审核页
├── cloudfunctions/               # 云函数（Node.js）
│   ├── login/                    # 登录 / 注册 / 更新资料
│   ├── getDeals/                 # 查询优惠列表（含推广插入）
│   ├── getDealDetail/            # 查询单条优惠详情（+浏览计数）
│   ├── publishDeal/              # 用户发布优惠
│   ├── reviewDeal/               # 管理员审核（approve/reject/delete）
│   ├── getComments/              # 查询评论列表
│   ├── addComment/               # 新增评论
│   ├── toggleSave/               # 收藏 / 取消收藏
│   ├── getUserProfile/           # 查询用户主页信息
│   ├── updateHotScore/           # 定时更新热度分
│   ├── expireDeals/              # 定时将过期优惠标记为 expired
│   ├── dailyNotify/              # 每日分类订阅消息推送
│   ├── subscribeCategory/        # 订阅 / 取消订阅分类
│   ├── redeemPoints/             # 积分兑换（徽章 / 礼品）
│   ├── getCategories/            # 查询两级分类树
│   ├── insertDeal/               # 爬虫专用：插入单条优惠
│   ├── updateDeal/               # 爬虫专用：按 source_url 更新字段
│   ├── getExistingUrls/          # 爬虫专用：查询已存在的 source_url
│   └── migrateSystemDeals/       # 运维脚本：补全系统帖子作者信息
├── crawler/                      # Python 爬虫 & UI 自动化
│   ├── smzdm.py                  # 什么值得买爬虫（Playwright）
│   ├── xiaohongshu.py            # 小红书爬虫（Playwright）
│   ├── xhs_ui_crawler.py         # 小红书 UI 自动化爬虫（chrome_ext_clicker）
│   ├── main.py                   # 调度入口（集成三种采集方式）
│   ├── db.py                     # 云函数调用封装
│   ├── dedup.py                  # 去重逻辑
│   ├── import_xhs_json.py        # 小红书 JSON 导入工具
│   ├── auto_export_xhs.py        # 小红书自动导出工具（macOS 版）
│   ├── config.yaml               # 爬虫配置
│   ├── requirements.txt          # Python 依赖
│   ├── cookies.json              # 登录 Cookie（本地，不提交）
│   ├── templates/                # UI 自动化用模板图片
│   │   └── xhs_export_btn.png    # 小红书导出按钮截图
│   └── chrome_ext_clicker/       # Chrome 扩展 UI 自动化核心库
│       ├── __init__.py           # 公共 API（懒加载）
│       ├── clicker.py            # ChromeExtensionClicker 主 Facade
│       ├── browser.py            # Chrome 窗口发现/激活
│       ├── toolbar.py            # 工具栏 + 拼图菜单点击
│       ├── popup.py              # popup 检测 + 交互
│       ├── extensions.py         # manifest 解析 + 扩展名匹配
│       ├── platform_paths.py     # 跨平台路径解析
│       ├── image_match.py        # OpenCV 多尺度模板匹配
│       ├── ocr.py                # pytesseract OCR 封装
│       ├── humanize.py           # 反检测/拟人化输入
│       ├── config.py             # Config 配置数据类
│       ├── exceptions.py         # 自定义异常体系
│       └── cli.py                # 命令行接口
└── docs/
    ├── PROJECT.md                # 本文档
    └── categories-init.json      # 分类初始化数据（NDJSON 格式）
```

---

## 3. 数据库集合设计

### 3.1 `deals` — 优惠帖子

| 字段 | 类型 | 说明 |
|------|------|------|
| `_id` | string | 自动生成文档 ID |
| `title` | string | 优惠标题（必填） |
| `description` | string | 详细描述 |
| `category1` | string | 一级分类名称，如"银行卡"、"加油" |
| `category2` | string | 二级分类名称（可为空） |
| `discount_label` | string | 折扣标签，如"满300减50" |
| `images` | string[] | 图片 fileID 或外链数组 |
| `expire_at` | string | 有效期（`YYYY-MM-DD` 字符串，空表示永久） |
| `source` | string | 来源：`'user'`（用户发布）或 `'smzdm'`（爬虫） |
| `source_url` | string | 原始链接（爬虫数据用，去重依据） |
| `author_nickname` | string | 作者昵称（爬虫数据直接写入，避免联表查询） |
| `author_avatar` | string | 作者头像（同上） |
| `status` | string | `'pending'`（待审核）/ `'approved'`（已发布）/ `'rejected'`（已拒绝）/ `'expired'`（已过期）/ `'deleted'`（已删除） |
| `created_by` | string | 发布者 openid，爬虫数据为 `'system'` |
| `created_at` | Date/string | 创建时间（云函数用 `db.serverDate()`，爬虫用 ISO 字符串） |
| `view_count` | number | 浏览次数（getDealDetail 时 +1） |
| `save_count` | number | 收藏次数（toggleSave 时 ±1） |
| `hot_score` | number | 热度分，由 `updateHotScore` 定时计算 |
| `is_promoted` | boolean | 是否推广内容（默认 false） |
| `promoted_rank` | number | 推广排序权重（is_promoted=true 时有效） |
| `points_granted` | boolean | 审核通过积分是否已发放（防止重复发放） |

### 3.2 `users` — 用户信息

| 字段 | 类型 | 说明 |
|------|------|------|
| `_id` | string | 等于用户 openid（特殊：系统账号为 `'system'`） |
| `nickname` | string | 昵称（默认"微信用户"） |
| `avatar` | string | 头像 fileID（云存储路径） |
| `phone` | string | 手机号（预留字段） |
| `phone_verified` | boolean | 手机号是否已验证 |
| `saved_deals` | string[] | 已收藏的 deal._id 数组 |
| `subscribed_categories` | string[] | 已订阅的 category._id 数组 |
| `created_at` | string | 注册时间（ISO 字符串） |
| `last_login_at` | string | 最后登录时间（ISO 字符串） |
| `deal_count` | number | 发布优惠总数（每次 publishDeal 时 +1） |
| `points` | number | 积分余额 |
| `badge` | string | 当前徽章 key（`''`/`'newcomer'`/`'hunter'`/`'expert'`/`'master'`） |

### 3.3 `comments` — 评论

| 字段 | 类型 | 说明 |
|------|------|------|
| `_id` | string | 自动生成 |
| `deal_id` | string | 对应 deal._id |
| `created_by` | string | 评论者 openid |
| `content` | string | 评论正文（已 trim） |
| `created_at` | Date | 服务器时间 |

### 3.4 `categories` — 分类

| 字段 | 类型 | 说明 |
|------|------|------|
| `_id` | string | 自动生成 |
| `name` | string | 分类名称，如"银行卡"、"加油" |
| `level` | number | 层级：`1`（一级）或 `2`（二级） |
| `parent_id` | string/null | 父级 category._id（一级分类为 null） |
| `icon` | string | Emoji 图标 |
| `sort_order` | number | 排序序号（升序） |

**初始化数据（一级分类）**：

| name | icon | sort_order |
|------|------|-----------|
| 银行卡 | 🏦 | 1 |
| 加油 | ⛽ | 2 |
| 优惠商品 | 🛒 | 3 |
| 餐饮 | 🍔 | 4 |
| 出行 | 🚗 | 5 |
| 其他 | 🎁 | 6 |

### 3.5 `redemption_requests` — 积分兑换申请

| 字段 | 类型 | 说明 |
|------|------|------|
| `_id` | string | 自动生成 |
| `user_id` | string | 申请者 openid |
| `type` | string | `'badge'`（兑换徽章）或 `'gift'`（兑换礼品） |
| `target` | string | 目标 key：徽章如 `'hunter'`，礼品如 `'京东E卡50元'` |
| `points_cost` | number | 消耗积分数 |
| `status` | string | `'pending'`（待处理，后续可扩展为 completed/rejected） |
| `created_at` | Date | 申请时间（`new Date()`，不用 serverDate，因为在事务内） |

---

## 4. 云函数 API

### 4.1 `login`

**功能**：登录/注册/更新用户资料。首次调用自动创建用户记录，后续调用更新 `last_login_at`；传入 `nickname` 时同步更新昵称和头像。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| nickname | string | 否 | 传入则更新昵称（≤20字符） |
| avatar | string | 否 | 传入则更新头像（≤500字符，云存储 fileID） |

**出参**：

| 字段 | 类型 | 说明 |
|------|------|------|
| openid | string | 当前用户 openid |
| isNewUser | boolean | 是否首次注册 |
| nickname | string | 最新昵称 |
| avatar | string | 最新头像 |
| subscribed_categories | string[] | 已订阅分类 ID 数组 |
| points | number | 积分余额 |
| badge | string | 当前徽章 key |

**关键逻辑**：
1. 通过 `cloud.getWXContext()` 获取 OPENID（OPENID 为空则抛错）
2. 用 `where({_id: OPENID}).get()` 查询用户（不依赖错误码）
3. 新用户：用默认值创建记录（nickname='微信用户'，points=0）
4. 老用户 + 传入 nickname：更新昵称/头像；老用户无 nickname：仅更新 `last_login_at`
5. 返回最新用户数据

---

### 4.2 `getDeals`

**功能**：分页查询优惠列表，支持按分类、关键词、排序筛选，并在结果中按每5条插入1条推广内容。

**入参**：

| 字段 | 类型 | 默认 | 说明 |
|------|------|------|------|
| category1 | string | '' | 一级分类名，空或'全部'则不过滤 |
| category2 | string | '' | 二级分类名 |
| keyword | string | '' | 标题关键词（正则搜索，忽略大小写） |
| page | number | 1 | 页码 |
| pageSize | number | 20 | 每页条数 |
| sort | string | 'newest' | `'newest'`（按 created_at 降序）或 `'hottest'`（按 hot_score 降序） |
| savedByMe | boolean | false | 只返回当前用户收藏的帖子 |
| publishedByMe | boolean | false | 只返回当前用户发布的帖子 |
| status | string | 'approved' | 非管理员强制为 approved；管理员可传 'pending' |

**出参**：

| 字段 | 类型 | 说明 |
|------|------|------|
| deals | object[] | 优惠列表（已合并 author_nickname/author_avatar） |
| hasMore | boolean | 是否还有更多（根据 normalDeals.length === pageSize 判断） |
| error | string | 异常时返回错误信息 |

**关键逻辑**：
1. 管理员（ADMIN_OPENIDS）可查 pending 状态，普通用户强制查 approved
2. `savedByMe`：先查用户 saved_deals 数组，再用 `_.in` 过滤；空数组直接返回空
3. 普通内容与推广内容分两次查询，每5条普通内容后插入1条推广内容（循环取 `promotedDeals`）
4. 批量查询 users 表补全 `author_nickname`/`author_avatar`；已有 `author_nickname` 的（爬虫数据）直接跳过

---

### 4.3 `getDealDetail`

**功能**：查询单条优惠详情，同时将 `view_count` +1，并补全作者信息。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| id | string | 是 | deal._id |

**出参**：deal 文档全部字段（含 `author_nickname`、`author_avatar`）。

**关键逻辑**：
1. 先 `update({ view_count: _.inc(1) })`，再 `.get()` 读取最新数据
2. 无 `author_nickname` 且 `created_by` 非 system：查 users 表补全；查不到则为"匿名用户"

---

### 4.4 `publishDeal`

**功能**：用户发布新优惠，写入 pending 状态，并对潜在重复帖做前置检测。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| title | string | 是 | 标题 |
| description | string | 否 | 描述 |
| category1 | string | 是 | 一级分类 |
| category2 | string | 否 | 二级分类 |
| discount_label | string | 否 | 折扣标签 |
| images | string[] | 否 | 图片 fileID 数组 |
| expire_at | string | 否 | 有效期 YYYY-MM-DD |
| force | boolean | 否 | true 时跳过重复检测强制提交 |

**出参**：

| 字段 | 类型 | 说明 |
|------|------|------|
| success | boolean | 发布成功 |
| id | string | 新帖 _id |
| warning | string | 疑似重复时返回警告文案 |
| duplicate_id | string | 疑似重复的已有帖子 _id |

**关键逻辑**：
1. `force=false` 时：查同分类下 pending/approved 帖子，匹配标题前10字符，若有重复则返回 warning
2. 写入 deals 时 status='pending'，`created_by=OPENID`，`source='user'`
3. 同时 `users.deal_count +1`

---

### 4.5 `reviewDeal`

**功能**：管理员审核优惠帖子，支持通过（approve）、拒绝（reject）、删除（delete）三种操作。审核通过时给发布者奖励 10 积分并更新徽章。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| dealId | string | 是 | deal._id |
| action | string | 是 | `'approve'`/`'reject'`/`'delete'` |

**出参**：`{ success: true, action }`

**关键逻辑**：
1. 验证 OPENID 在 ADMIN_OPENIDS 白名单中，否则抛"无权限"
2. `approve`：用事务原子操作同时更新 `users.points += 10`、`users.badge`（重新计算）和 `deals.status='approved'`、`deals.points_granted=true`；`points_granted=true` 防止重复发放
3. `reject`：仅更新 `status='rejected'`
4. `delete`：更新 `status='deleted'`
5. 每次操作打印审计日志

**徽章等级（calcBadge）**：

| 积分阈值 | badge key |
|---------|-----------|
| ≥ 600 | master |
| ≥ 300 | expert |
| ≥ 100 | hunter |
| ≥ 30 | newcomer |
| < 30 | ''（无徽章） |

---

### 4.6 `getComments`

**功能**：查询某优惠的评论列表，按创建时间降序，最多返回 50 条，并批量补全评论者信息。

**入参**：

| 字段 | 类型 | 必填 |
|------|------|------|
| dealId | string | 是 |

**出参**：评论对象数组（含 `author_nickname`、`author_avatar`）。

---

### 4.7 `addComment`

**功能**：为指定优惠添加评论。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| dealId | string | 是 | deal._id |
| content | string | 是 | 评论内容（trim 后不能为空） |

**出参**：`{ success: true }` 或 `{ error: '评论内容不能为空' }`

---

### 4.8 `toggleSave`

**功能**：切换当前用户对某优惠的收藏状态（已收藏则取消，未收藏则添加）。

**入参**：

| 字段 | 类型 | 必填 |
|------|------|------|
| dealId | string | 是 |

**出参**：`{ saved: boolean }` — 操作后的收藏状态。

**关键逻辑**：
1. 查用户 `saved_deals` 数组判断是否已收藏
2. 已收藏：`users.saved_deals` pull，`deals.save_count -1`
3. 未收藏：`users.saved_deals` push，`deals.save_count +1`

---

### 4.9 `getUserProfile`

**功能**：查询用户主页信息（含已发布的 approved 帖子列表）。支持查询系统用户"优惠君"（`_id='system'`）。

**入参**：

| 字段 | 类型 | 必填 |
|------|------|------|
| userId | string | 是 |

**出参**：`{ user: { _id, nickname, avatar, badge, badgeLabel, deal_count }, deals: deal[] }` 或 `{ error }`

---

### 4.10 `updateHotScore`

**功能**：定时任务。遍历所有 approved 帖子，重新计算并写入 `hot_score`。

**入参**：无（定时触发）

**出参**：`{ updated: number }`

**热度算法**：
```
hot_score = view_count / (ageHours + 2) ^ 1.5
```
- `ageHours`：帖子从创建到现在的小时数
- 每次拉取 100 条，分批（20条/批）并发写入
- save_count 未参与计算（注意：文档要求中提到 save_count×2，但实际代码仅用 view_count）

---

### 4.11 `expireDeals`

**功能**：定时任务。将 `expire_at` 非空且早于今日的 approved 帖子批量标记为 `expired`。

**入参**：无（定时触发）

**出参**：`{ updated: number }`

---

### 4.12 `dailyNotify`

**功能**：定时任务。每日推送当天有新优惠的分类消息给订阅了对应分类的用户。

**入参**：无（定时触发）

**出参**：`{ sent: number, skipped: number }`

**关键逻辑**：
1. 查询今日 00:00 后新增的 approved 帖子，按 `category1` 统计数量
2. 查询所有 `subscribed_categories` 非空的用户（最多 1000 人）
3. 逐用户：查分类名称 → 取交集（订阅 ∩ 今日有新优惠）→ 调用 `cloud.openapi.subscribeMessage.send`
4. 推送模板 ID：`c4TmLnyx1mijGIvaLT3AMjcnt6wemKnexyli4hk5O48`
5. 跳转页面：`/pages/index/index`

---

### 4.13 `subscribeCategory`

**功能**：订阅或取消订阅某分类。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| categoryId | string | 是 | category._id |
| action | string | 是 | `'subscribe'` 或 `'unsubscribe'` |

**出参**：`{ subscribed_categories: string[] }` — 操作后用户最新的订阅列表。

**关键逻辑**：
- subscribe：`_.addToSet(categoryId)`（集合语义，防重复）
- unsubscribe：`_.pull(categoryId)`

---

### 4.14 `redeemPoints`

**功能**：积分兑换徽章或实物礼品。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | `'badge'` 或 `'gift'` |
| target | string | 是 | 徽章 key 或礼品名称 |

**出参**：`{ success: true, remaining_points: number }`

**兑换价格表**：

| type | target | points_cost |
|------|--------|------------|
| badge | newcomer | 30 |
| badge | hunter | 100 |
| badge | expert | 300 |
| badge | master | 600 |
| gift | 京东E卡50元 | 200 |
| gift | 京东E卡100元 | 380 |

**关键逻辑**：
- `badge`：检查是否已有 pending 申请（防重复）→ 写入 redemption_requests（不扣积分，等人工审批）
- `gift`：在数据库事务内检查余额 → 扣积分 → 写入 redemption_requests（防并发超扣）

---

### 4.15 `getCategories`

**功能**：查询所有分类并组装成两级树结构。

**入参**：无

**出参**：一级分类数组，每项含 `children`（对应的二级分类数组）。

---

### 4.16 `insertDeal`（爬虫专用）

**功能**：向 deals 集合插入单条优惠数据。

**入参**：

| 字段 | 类型 | 必填 |
|------|------|------|
| deal | object | 是 |

**出参**：`{ id: string }` — 新插入文档的 _id。

---

### 4.17 `updateDeal`（爬虫专用）

**功能**：按 `source_url` 更新已有优惠的指定字段。

**入参**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| source_url | string | 是 | 用于定位文档 |
| fields | object | 是 | 要更新的字段，如 `{ images: [...] }` |

**出参**：`{ updated: number }`

---

### 4.18 `getExistingUrls`（爬虫专用）

**功能**：查询指定来源（source）的所有 `source_url`，用于去重判断。

**入参**：

| 字段 | 类型 | 必填 |
|------|------|------|
| source | string | 是 |

**出参**：`{ data: [{ source_url }] }`（最多 1000 条）

---

### 4.19 `migrateSystemDeals`（运维脚本）

**功能**：确保 users 集合中存在 `_id='system'` 的"优惠君"记录，并批量补全 deals 中缺失 `author_nickname` 的系统帖子。

**入参**：无（手动触发一次）

**出参**：`{ success: boolean, dealsUpdated: number }`

---

## 5. 前端页面

### 5.1 `pages/index` — 首页（瀑布流列表）

**功能描述**：应用主页，展示优惠瀑布流列表。支持分类 Tab 切换、最新/最热排序、下拉刷新、上拉加载更多。

**关键 data 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| categories | array | 分类 Tab 列表（首项为"全部"） |
| activeCategory | string | 当前选中分类名 |
| leftColumn / rightColumn | array | 瀑布流左/右列数据（含 cardHeight） |
| deals | array | 完整数据（用于 hasMore 判断） |
| page | number | 当前页码 |
| hasMore | boolean | 是否有更多数据 |
| loading | boolean | 加载中标志 |
| sortBy | string | `'newest'` 或 `'hottest'` |

**主要方法**：

| 方法 | 说明 |
|------|------|
| `onLoad` | 并行加载分类和帖子列表；支持从分类页携带 category1 参数跳入 |
| `loadCategories` | 调用 getCategories，首项插入"全部" |
| `loadDeals(reset)` | 分页加载，reset=true 时清空列；loading 期间的切换请求用 `_pendingReset` 标记延后执行 |
| `_distributeDeals` | 按左右列高度贪心分配，图片高度用 4:3 比例估算 |
| `onTabChange` | 切换分类 Tab |
| `onSortChange` | 切换排序方式 |
| `onDealTap` | 跳转 detail 页 |
| `onAuthorTap` | 跳转 user 页 |
| `onReachBottom` | 触底加载下一页 |
| `onPullDownRefresh` | 下拉刷新 |

---

### 5.2 `pages/detail` — 优惠详情页

**功能描述**：展示优惠详情（标题、描述、图片、分类、有效期、浏览/收藏数），支持收藏、分享、查看/发表评论，管理员可删除帖子。

**关键 data 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| deal | object | 优惠详情（含格式化后的 `created_at_fmt`） |
| isSaved | boolean | 当前用户是否已收藏 |
| isAdmin | boolean | 当前用户是否为管理员 |
| comments | array | 评论列表（`created_at` 已格式化为 MM-DD HH:mm） |
| commentInput | string | 评论输入框内容 |
| submittingComment | boolean | 防重复提交标志 |

**主要方法**：

| 方法 | 说明 |
|------|------|
| `onLoad` | 加载详情 + 评论，判断收藏状态和管理员身份 |
| `onToggleSave` | 先 ensureLogin，再调用 toggleSave |
| `onSubmitComment` | 先 ensureLogin，再调用 addComment，成功后刷新评论列表 |
| `onDelete` | 管理员操作，二次确认后调用 reviewDeal(delete) |
| `onAuthorTap` | 跳转作者主页 |
| `onShareAppMessage` | 自定义转发标题和路径 |

---

### 5.3 `pages/publish` — 发布优惠页

**功能描述**：用户填写并提交新优惠（标题、描述、分类、折扣标签、图片、有效期）。

**关键 data 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| categories | array | 一级分类列表 |
| subCategories | array | 当前一级分类对应的二级分类 |
| form | object | 表单对象（title/description/category1/category2/discount_label/images/expire_at） |
| uploading | boolean | 图片上传中标志 |
| submitting | boolean | 表单提交中标志 |

**主要方法**：

| 方法 | 说明 |
|------|------|
| `onLoad` | 加载分类数据（过滤掉"全部"） |
| `onCategory1Change` | 切换一级分类，清空二级，加载 children |
| `onChooseImage` | 选图（最多3张）并上传到云存储（路径 `deals/{timestamp}_{random}.jpg`） |
| `onRemoveImage` | 删除已选图片 |
| `onSubmit` | 表单校验（标题/分类/至少1张图/有效期不早于今天）→ 调用 publishDeal；有 warning 时弹确认框强制提交 |

---

### 5.4 `pages/profile` — 个人中心页

**功能描述**：展示用户信息、我的收藏/发布列表、积分与徽章商城，支持修改昵称头像、积分兑换、登录登出，管理员可跳转审核页。

**关键 data 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| userInfo | object | 当前用户信息（含 points、badge） |
| myDeals | array | 我发布的帖子 |
| savedDeals | array | 我收藏的帖子 |
| activeTab | string | `'saved'`（我的收藏）或 `'my'`（我的发布） |
| editNickname | string/null | null 表示未修改，string 为编辑中的值 |
| editAvatar / editAvatarPath | string | 新头像预览地址 / 上传路径 |
| hasProfileChange | boolean | 资料是否有未保存的改动 |
| showSetupModal | boolean | 首次登录设置资料弹窗 |
| BADGE_MAP | object | 徽章 key → 中文标签映射 |
| BADGE_TIERS | array | 徽章兑换配置（key/label/cost） |
| GIFTS | array | 礼品兑换配置（name/cost） |
| redeemingKey | string | 正在兑换的 key（防重复点击） |
| isAdmin | boolean | 是否管理员 |

**主要方法**：

| 方法 | 说明 |
|------|------|
| `onLoad` / `onShow` | 读取 globalData.userInfo，刷新页面数据 |
| `onLogin` | 调用 ensureLogin；新用户或未设置昵称时弹出 setupModal |
| `onSaveProfile` | 上传头像到 `avatars/{openid}.{ext}`，调用 login 云函数更新资料 |
| `onSetupSave` | 首次登录设置昵称/头像，流程同 onSaveProfile |
| `loadMyData` | 并行查询收藏帖子、发布帖子、最新登录数据（刷新积分/徽章） |
| `onRedeemBadge` | 积分充足时调用 redeemPoints(badge)，显示申请成功 |
| `onRedeemGift` | 积分充足时二次确认，调用 redeemPoints(gift)，事务内扣积分 |
| `onLogout` | 调用 logout()，清空所有本地状态 |
| `onGoAdmin` | 跳转 admin 页（管理员可见） |

---

### 5.5 `pages/category` — 分类浏览 & 订阅页

**功能描述**：展示所有一级/二级分类，支持按分类筛选帖子、关键词搜索、分类订阅/取消订阅，已订阅分类以胶囊标签展示。

**关键 data 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| categories | array | 一级分类列表（含 children） |
| activeLevel1 | object/null | 当前展开的一级分类 |
| keyword | string | 搜索关键词 |
| deals | array | 搜索结果帖子 |
| loading / page / hasMore | - | 分页加载控制 |
| subscribedIds | string[] | 已订阅分类 ID 数组 |
| subscribedMap | object | `{id: true}` 映射，用于快速判断订阅状态 |
| subscribedCategories | array | 已订阅分类对象数组（用于胶囊栏渲染） |

**主要方法**：

| 方法 | 说明 |
|------|------|
| `onLoad` | 加载分类，从 globalData 初始化订阅状态 |
| `onLevel1Tap` | 展开一级分类，触发 searchDeals |
| `onLevel2Tap` | 点击二级分类，navigate 到首页并携带分类参数 |
| `onSearchConfirm` | 关键词搜索帖子 |
| `onCategorySubscribeTap` | 订阅分类（同时调用 requestSubscribeMessage 申请消息订阅权限） |
| `onCategoryLongPress` | 长按切换订阅/取消订阅 |
| `onCapsuleRemove` | 从胶囊栏移除（取消订阅） |

---

### 5.6 `pages/user` — 用户主页

**功能描述**：展示指定用户的公开资料（昵称、头像、徽章、发帖数）及其所有已审核帖子。

**关键 data 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| user | object | 用户信息（含 badgeLabel） |
| deals | array | 该用户已审核帖子列表 |
| loading | boolean | 加载状态 |

**主要方法**：

| 方法 | 说明 |
|------|------|
| `onLoad(options)` | 从 URL 参数取 `id`，调用 getUserProfile，失败则返回上一页 |
| `onDealTap` | 跳转 detail 页 |

---

### 5.7 `pages/admin` — 管理员审核页

**功能描述**：仅管理员可见。展示所有 pending 状态帖子列表，支持逐条展开详情、通过/拒绝审核。

**关键 data 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| isAdmin | boolean | 是否管理员（非管理员进入则页面为空） |
| pendingDeals | array | 待审核帖子列表 |
| loading | boolean | 加载中 |
| expandedId | string | 当前展开详情的帖子 ID |
| processingId | string | 正在处理（防重复点击） |

**主要方法**：

| 方法 | 说明 |
|------|------|
| `onLoad` | 验证管理员身份，加载 pending 列表 |
| `loadPendingDeals` | 调用 getDeals({status:'pending', pageSize:50}) |
| `onToggleDetail` | 展开/折叠帖子详情（含图片预览） |
| `onApprove` | 调用 reviewDeal(approve)，成功后从列表移除 |
| `onReject` | 调用 reviewDeal(reject)，成功后从列表移除 |

---

## 6. 工具函数

### `utils/api.js` — `call(name, data)`

```js
call(name: string, data?: object): Promise<result>
```

封装 `wx.cloud.callFunction`，统一处理成功/失败：
- 成功：resolve `res.result`（云函数 return 的值）
- 失败：console.error + `wx.showToast('请求失败，请重试')` + reject

**使用示例**：
```js
const { call } = require('../../utils/api')
const res = await call('getDeals', { page: 1, pageSize: 20 })
```

---

### `utils/auth.js`

#### `ensureLogin(): Promise<openid>`

- 检查 `app.globalData.userInfo.openid` 是否已存在，有则直接 resolve
- 否则调用 `wx.login()` → `云函数 login` → 将结果写入 `app.globalData.userInfo` 和 `app.globalData.isLoggedIn=true`
- 全局数据写入字段：`openid`、`nickname`、`avatar`、`subscribed_categories`、`points`、`badge`
- 若 `isNewUser=true`，auth.js 本身不跳转（由调用方 profile.js 判断后弹 setupModal）

#### `logout()`

- 将 `app.globalData.userInfo = null`，`app.globalData.isLoggedIn = false`
- 不调用任何接口，纯本地清除

---

## 7. 全局配置与常量

### 7.1 云环境 ID

```js
// miniprogram/config.js
export const CLOUD_ENV_ID = 'cloud1-6gevfgkbd6d143ea'
```

### 7.2 ADMIN_OPENIDS

以下常量分散 hardcode 于多处，修改时需同步更新所有位置：

| 文件 | 常量 |
|------|------|
| `cloudfunctions/reviewDeal/index.js` | `ADMIN_OPENIDS = ['ou4JO5a64Fz5EeKnVKjvD12NrqAE']` |
| `cloudfunctions/getDeals/index.js` | 同上 |
| `miniprogram/pages/detail/detail.js` | 同上 |
| `miniprogram/pages/profile/profile.js` | 同上 |
| `miniprogram/pages/admin/admin.js` | 同上 |

### 7.3 CSS 全局变量（`app.wxss`）

| 变量名 | 值 | 用途 |
|--------|----|------|
| `--primary` | `#ff6b35` | 主色调（橙红） |
| `--primary-light` | `#fff3ee` | 主色浅背景 |
| `--text-main` | `#222222` | 主要文字色 |
| `--text-sub` | `#999999` | 次要文字色 |
| `--bg` | `#f5f5f5` | 页面背景色 |
| `--white` | `#ffffff` | 白色 |
| `--border` | `#eeeeee` | 分隔线/边框色 |
| `--success` | `#07c160` | 成功绿（微信绿） |
| `--danger` | `#fa5151` | 危险红 |
| `--radius` | `16rpx` | 圆角大小 |
| `--shadow` | `0 2rpx 8rpx rgba(0,0,0,0.06)` | 卡片阴影 |

全局字体：`"PingFang SC", sans-serif`，基础字号 `28rpx`。

### 7.4 徽章等级定义

| key | 标签 | 所需积分（兑换价格） | calcBadge 自动升级阈值 |
|-----|------|---------------------|----------------------|
| `newcomer` | 🌱 新手探店 | 30 | 30 |
| `hunter` | 🔍 优惠猎手 | 100 | 100 |
| `expert` | ⭐ 资深达人 | 300 | 300 |
| `master` | 👑 优惠大师 | 600 | 600 |

> 注：`reviewDeal` 审核通过时自动调用 `calcBadge(newPoints)` 计算并更新徽章；`redeemPoints(badge)` 是手动申请徽章（创建 pending 申请，不立即生效，需人工处理）。

### 7.5 订阅消息模板

| 常量 | 值 |
|------|----|
| `TMPL_ID`（dailyNotify / category 页） | `c4TmLnyx1mijGIvaLT3AMjcnt6wemKnexyli4hk5O48` |

---

## 8. 爬虫模块

### `crawler/smzdm.py` — SmzdmCrawler

**功能**：抓取什么值得买「好价」频道的优惠数据，转换为 deals 集合格式，通过 `insertDeal` 云函数写入数据库。

**运行方式**：
```bash
cd crawler
pip install -r requirements.txt
# 安装 Playwright 浏览器
playwright install chromium
# 运行主入口
python main.py
```

**核心类**：
```python
class SmzdmCrawler:
    API_URL = 'https://www.smzdm.com/json_more?filter=by_good&timeshift=0&page={page}'

    def fetch_deals(self, max_pages: int = 3) -> list:
        # 使用 Playwright headless Chromium 发起请求（规避反爬）
        # 解析 response.json() 中的 data.articleList
        # 每页请求后 sleep(2) 降低频率
```

**数据转换（`parse_deal`）**：

| 原始字段 | 映射到 deals 集合 | 说明 |
|---------|-----------------|------|
| `article_title` | `title` | |
| `article_price` | `discount_label` | |
| `article_img` | `images[0]` | 单张图片 |
| `article_url` | `source_url` | 去重依据 |
| `article_channel` | → `category1` | 通过 CATEGORY_MAP 映射 |
| - | `source = 'smzdm'` | 固定值 |
| - | `created_by = 'system'` | 归属系统用户 |
| - | `author_nickname = '优惠君'` | 固定昵称 |
| - | `status = 'approved'` | 直接发布，无需审核 |
| - | `created_at` | `datetime.utcnow().isoformat()` |

**分类映射表（CATEGORY_MAP）**：

| 原始 article_channel | 映射 category1 |
|---------------------|----------------|
| 银行卡、信用卡 | 银行卡 |
| 优惠券、超市、电商 | 优惠商品 |
| 加油、油卡 | 加油 |
| 餐饮、美食 | 餐饮 |
| （其他） | 优惠商品 |

**去重逻辑**：爬取前调用 `getExistingUrls({source:'smzdm'})` 获取已存在的 URL 集合，跳过已存在的条目（由 `dedup.py` / `db.py` 实现）。

---

## 9. 关键业务流程

### 9.1 用户注册 / 登录

1. 用户进入小程序，`app.js` 初始化云环境（`wx.cloud.init`）
2. 访问需要登录的功能时，`ensureLogin()` 被调用
3. 检查 `app.globalData.userInfo.openid` 是否存在：
   - 已存在 → 直接返回 openid（免重复请求）
   - 不存在 → 调用 `wx.login()` 获取 code（实际 cloud 环境不需要 code，自动获取 OPENID）
4. 调用云函数 `login`（无参数）
5. `login` 云函数通过 `getWXContext().OPENID` 获取 openid，查询 users 集合
6. **首次登录**：创建用户记录（默认昵称"微信用户"，points=0，badge=''）
7. **非首次**：更新 `last_login_at`
8. 返回用户数据，`ensureLogin()` 写入 `app.globalData.userInfo`
9. profile 页面检测到 `!u.avatar || u.nickname === '微信用户'` → 弹出 setupModal
10. 用户设置昵称/头像后，上传头像到云存储（路径 `avatars/{openid}.{ext}`），再次调用 `login({nickname, avatar})` 更新资料

### 9.2 发布优惠（含审核奖励）

1. 用户在 publish 页填写表单（标题、分类必填，至少1张图）
2. 图片上传到云存储（路径 `deals/{timestamp}_{random}.jpg`），获取 fileID
3. 调用 `publishDeal`，云函数进行重复检测（标题前10字符 + 同分类匹配）
   - 发现疑似重复 → 返回 warning，前端弹确认框 → 用户确认后携带 `force:true` 重试
4. 写入 deals（status='pending'），`users.deal_count +1`
5. **管理员审核**：admin 页面拉取 pending 列表，管理员点击"通过"
6. `reviewDeal(approve)` 在事务中：
   - `users.points += 10`
   - `users.badge = calcBadge(newPoints)`（积分达阈值自动升级徽章）
   - `deals.status = 'approved'`
   - `deals.points_granted = true`（防止重复发放）
7. 帖子对普通用户可见

### 9.3 积分兑换

**兑换徽章（badge）**：
1. 用户在 profile 页积分商城点击徽章兑换按钮
2. 前端校验积分余额（积分不足则直接提示）
3. 调用 `redeemPoints({type:'badge', target:'hunter'})`
4. 云函数检查是否已有 pending 申请（防重复）→ 写入 redemption_requests
5. **注意**：徽章兑换不立即扣积分，需管理员后台手动处理（当前代码未实现自动处理）
6. 用户看到"申请已提交！"

**兑换实物礼品（gift）**：
1. 用户点击礼品，前端校验积分，弹二次确认框
2. 调用 `redeemPoints({type:'gift', target:'京东E卡50元'})`
3. 云函数在事务中：读取当前积分 → 校验 → 扣积分 → 写入 redemption_requests
4. 返回 `remaining_points`，前端更新显示
5. 工作人员 3 个工作日内联系用户

### 9.4 分类订阅与每日推送

**订阅**：
1. 用户在 category 页点击分类的订阅按钮
2. 前端**同步**调用 `wx.requestSubscribeMessage({tmplIds:[TMPL_ID]})` 申请消息推送权限（必须在用户点击事件中调用）
3. 调用 `subscribeCategory({categoryId, action:'subscribe'})`
4. 云函数用 `_.addToSet` 将 categoryId 加入 `users.subscribed_categories`
5. 返回最新订阅列表，前端更新胶囊标签

**每日推送（定时任务）**：
1. `dailyNotify` 云函数由定时触发器每日执行
2. 查询今日（00:00 以后）新增的 approved 帖子，按 category1 统计数量
3. 查询所有有订阅的用户（最多 1000 人）
4. 逐用户：查询订阅的分类名称，与今日有新优惠的分类取交集
5. 交集非空 → 调用 `cloud.openapi.subscribeMessage.send` 推送消息
6. 推送内容：标题"今日优惠推荐"、分类列表（前20字符）、新增数量

---

## 10. 开发规范与注意事项

### 10.1 云数据库权限

- **所有写操作（insert/update/delete）必须在云函数中执行**，前端不直接操作数据库
- 云函数使用 `cloud.DYNAMIC_CURRENT_ENV` 自动匹配当前环境，无需硬编码
- 读操作部分在前端直接查询（受数据库权限规则约束），但核心业务数据读取也走云函数

### 10.2 系统用户"优惠君"

- `users._id = 'system'`：专用系统账号，不对应真实 openid
- 所有爬虫导入的数据 `created_by = 'system'`，`author_nickname = '优惠君'`
- `migrateSystemDeals` 云函数用于确保该记录存在并补全历史数据
- `getUserProfile({userId:'system'})` 可正常查询"优惠君"主页

### 10.3 热度算法

```
hot_score = view_count / (ageHours + 2) ^ 1.5
```

- `ageHours`：帖子创建至今的小时数（`(now - createdAt) / 3600000`）
- 分母加 2 避免新帖除零，指数 1.5 控制衰减速度
- 由 `updateHotScore` 定时任务批量计算（每次 100 条，分批 20 条并发写入）
- 前端选择"最热"排序时，getDeals 按 `hot_score desc` 排序

### 10.4 推广内容插入逻辑

```
normalDeals[0..4] → promotedDeals[0]（第5条后插入）
normalDeals[5..9] → promotedDeals[1 % promotedDeals.length]（第10条后插入）
...
```

- 推广帖子 `is_promoted = true`，按 `promoted_rank desc` 排序，最多取 5 条
- 普通内容分页（pageSize=20），每5条普通帖子后插入1条推广帖子
- 推广帖子不计入 hasMore 判断

### 10.5 重复帖检测

- `publishDeal` 未传 `force:true` 时，取标题前10字符与同分类（pending/approved）帖子比对
- 发现匹配则返回 `warning` 和 `duplicate_id`，由前端二次确认

### 10.6 积分发放的幂等性

- `deals.points_granted = true` 标志防止重复发放（网络重试场景）
- 礼品兑换在数据库事务内扣积分，防止并发超扣
- 徽章兑换检查 `redemption_requests` 中是否有 pending 记录

### 10.7 ADMIN_OPENIDS 维护

当前管理员 openid 分散 hardcode 于 5 处代码中。扩展管理员时需同步修改所有位置：
- `cloudfunctions/reviewDeal/index.js`
- `cloudfunctions/getDeals/index.js`
- `miniprogram/pages/detail/detail.js`
- `miniprogram/pages/profile/profile.js`
- `miniprogram/pages/admin/admin.js`

建议后续重构为从数据库动态读取。

### 10.8 图片存储路径规范

| 类型 | 云存储路径 |
|------|-----------|
| 用户头像 | `avatars/{openid}.{ext}` |
| 优惠图片 | `deals/{timestamp}_{random}.jpg` |
| 系统用户头像 | `avatars/ou4JO5a64Fz5EeKnVKjvD12NrqAE.jpeg`（固定） |
