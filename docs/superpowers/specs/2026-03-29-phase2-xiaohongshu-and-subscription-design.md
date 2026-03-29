# 第二期：小红书抓取 & 订阅通知 设计文档

**日期：** 2026-03-29
**状态：** 已确认
**阶段：** Phase 2 设计

---

## 一、范围

本期新增两个独立功能：

1. **小红书账号主页抓取**：从配置的账号 URL 列表抓取帖子，入库为优惠数据
2. **订阅通知**：用户订阅分类，每天 18:00 推送当日新增优惠摘要

两个功能独立实现，互不依赖，可分别上线。

---

## 二、小红书抓取

### 2.1 架构

沿用现有爬虫模式（`SmzdmCrawler` → `main.py` 调度器），新增：

```
crawler/
  config.yaml          # 账号 URL 列表（运营配置，不改代码）
  cookies.json         # 小红书登录 Cookie（手动维护，约 30 天有效期）
  xiaohongshu.py       # 小红书爬虫主体
  tests/
    test_xiaohongshu.py
```

### 2.2 配置文件格式

`crawler/config.yaml`：

```yaml
xiaohongshu:
  accounts:
    - https://www.xiaohongshu.com/user/profile/xxxxxxxxxxxxxxxxxxxxxxxx
    - https://www.xiaohongshu.com/user/profile/yyyyyyyyyyyyyyyyyyyyyyyy
  max_posts_per_account: 20   # 每个账号每次最多抓取帖子数
```

### 2.3 Cookie 维护

- 手动登录小红书 Web 版，通过浏览器开发者工具导出 Cookie
- 保存为 `crawler/cookies.json`（Playwright 格式）
- 有效期约 30 天，到期重新导出
- `cookies.json` 已在 `.gitignore` 中排除，不提交到代码库

`cookies.json` 格式（Playwright 标准格式）：
```json
[
  {"name": "web_session", "value": "xxx", "domain": ".xiaohongshu.com", "path": "/"}
]
```

### 2.4 抓取流程

```
读取 config.yaml 账号列表
     ↓
Playwright 加载 cookies.json 设置登录态
     ↓
访问每个账号主页（/user/profile/{id}）
     ↓
滚动加载帖子列表，提取标题、封面图、帖子链接
     ↓
parse_deal() 映射到 deals 格式（source: 'xiaohongshu'）
     ↓
is_duplicate() 去重（对比 source_url）
     ↓
db.insert_deal() 入库（status: 'approved'）
```

### 2.5 deals 字段映射

| deals 字段 | 来源 |
|-----------|------|
| `title` | 帖子标题（前 50 字） |
| `description` | 帖子正文摘要（前 100 字，若可抓取） |
| `category1` | 关键词匹配（标题含"银行"→"银行卡"，含"加油"→"加油"，其余→"优惠商品"） |
| `category2` | 空字符串（无法自动判断） |
| `discount_label` | 空字符串（小红书帖子无结构化折扣字段） |
| `images` | 帖子封面图 URL |
| `expire_at` | 空字符串 |
| `source` | `'xiaohongshu'` |
| `source_url` | 帖子详情页 URL |
| `status` | `'approved'`（直接上线） |
| `created_by` | `'system'` |

### 2.6 调度

在 `main.py` 新增独立任务，每 2 小时运行一次（与什么值得买的每小时任务错开）：

```python
scheduler.add_job(run_xiaohongshu, 'interval', hours=2, id='xiaohongshu')
```

### 2.7 错误处理

| 情况 | 处理 |
|------|------|
| Cookie 失效（页面跳转到登录页）| 记录警告日志，跳过本次，发邮件告警 |
| 账号不存在或被封禁 | 记录错误日志，跳过该账号，继续其他账号 |
| 帖子解析失败 | 记录警告，跳过该帖，继续下一条 |
| config.yaml 中无账号配置 | 直接返回，不报错 |

---

## 三、订阅通知

### 3.1 整体流程

```
用户进入个人中心 → 点「我的订阅」Tab
     ↓
首次进入：弹出功能提示气泡（介绍订阅和通知）
     ↓
展示所有一级分类，已订阅高亮
     ↓
点分类：调用云函数 subscribeCategory（切换订阅状态）
     ↓
点「开启通知」：调用 wx.requestSubscribeMessage 弹出授权框
     ↓
用户授权后：前端存储授权状态，后续推送时使用
─────────────────────────────────────
每天 18:00 云函数 dailyNotify 触发
     ↓
查询当天（00:00 - 18:00）新入库的 approved 优惠
     ↓
按 category1 分组，统计各分类新增条数
     ↓
查询所有 subscribed_categories 非空的用户
     ↓
逐用户：取交集（用户订阅分类 ∩ 今日有新优惠的分类）
     ↓
调用微信 subscribeMessage.send 推送订阅消息
```

### 3.2 新增云函数

#### `subscribeCategory`

- 入参：`{ categoryId: string, action: 'subscribe' | 'unsubscribe' }`
- 操作：更新当前用户 `subscribed_categories` 数组（_.push 或 _.pull）
- 出参：`{ subscribed_categories: string[] }`

#### `dailyNotify`

- 触发方式：定时触发器，cron `0 18 * * *`（每天 18:00）
- 逻辑：
  1. 查 deals 集合，`created_at >= 今日 00:00` 且 `status = 'approved'`
  2. 按 `category1` 分组，得到 `{ '银行卡': 3, '加油': 1 }` 等
  3. 查 users 集合，`subscribed_categories` 非空
  4. 对每个用户，计算 `交集 = 用户订阅的分类 ∩ 今日有新优惠的分类`
  5. 若交集非空，调用 `cloud.openapi.subscribeMessage.send` 推送
- 每次执行记录推送日志（推送用户数、成功/失败数）

### 3.3 微信订阅消息

**使用模板：** 微信官方「商品优惠通知」类模板（需在微信公众平台申请）

**消息内容：**
| 字段 | 内容示例 |
|------|---------|
| 标题 | 今日优惠推荐 |
| 分类 | 银行卡、加油 |
| 新增数量 | 共 4 条新优惠 |
| 跳转页面 | `/pages/index/index`（首页，用户自行切换分类） |

**授权机制：**
- 前端调用 `wx.requestSubscribeMessage({ tmplIds: ['模板ID'] })`
- 每次用户点击「开启通知」按钮均可触发，累积授权次数
- 若用户选择「拒绝」，仅影响通知，订阅功能仍正常使用

### 3.4 前端改动

#### 个人中心页（`pages/profile/`）

- 现有两个 Tab（已收藏 / 我的发布）基础上新增第三个 Tab：**我的订阅**
- 订阅 Tab 内容：
  - 顶部「开启通知」按钮（调用 `wx.requestSubscribeMessage`）
  - 按钮下方说明文字："开启后每天 18:00 推送订阅分类的新优惠"
  - 所有一级分类列表，已订阅显示主题色 + 对勾，点击切换

#### 功能提示气泡

- 触发条件：用户**首次**切换到「我的订阅」Tab
- 内容："点击分类即可订阅，开启通知后每天 18:00 收到新优惠推送"
- 实现：自定义气泡浮层（page 内绝对定位 view），显示 3 秒后自动消失（`setTimeout` 控制）
- 状态持久化：用 `wx.setStorageSync('subscription_tip_shown', true)` 记录已展示，下次不再弹出

### 3.5 数据模型变动

无需修改数据模型，MVP 已包含所需字段：
- `users.subscribed_categories`：存储已订阅分类 ID 数组
- `deals.category1`：用于匹配分类
- `deals.created_at`：用于查询当日新增

---

## 四、不在本期范围内

- 小红书帖子正文的完整解析（含多图、视频）
- 订阅二级分类（仅支持一级分类订阅）
- 通知频率自定义（固定每天 18:00）
- 推送失败重试机制

---

## 五、测试要点

### 小红书抓取
- `parse_deal()` 关键词分类映射正确
- Cookie 失效时不抛出未捕获异常
- 无账号配置时静默跳过
- 去重逻辑与 smzdm 一致

### 订阅通知
- `subscribeCategory` 正确更新 subscribed_categories（幂等，重复订阅不重复写入）
- `dailyNotify` 分组逻辑正确（无新优惠的分类不推送）
- 首次进入订阅页弹出提示，第二次不再弹出
- 「开启通知」按钮在已授权状态下仍可点击（追加授权次数）
