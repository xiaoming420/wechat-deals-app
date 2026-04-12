# 发布积分系统 Design

## Goal

鼓励用户发布高质量优惠信息。用户每发布一条审核通过的优惠即可获得积分，积分可展示荣誉、兑换徽章和实物奖励。

## Architecture

三个独立部分协作：
1. **积分发放**：新建 `reviewDeal` 云函数，管理员调用后实时发分
2. **前端展示**：profile 页面展示积分和徽章，新增"积分商城" Tab
3. **管理员审核**：新建 admin 页面，白名单 openid 才能进入，列出 pending 优惠并执行审核

## Data Model

### users 集合（新增字段）

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `points` | number | 0 | 累计积分 |
| `badge` | string | `''` | 当前徽章 key，见徽章表 |

### deals 集合（新增字段）

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `points_granted` | boolean | false | 是否已发过积分，防重复 |

### redemption_requests 集合（新建）

| 字段 | 类型 | 说明 |
|------|------|------|
| `_id` | string | 自动生成 |
| `user_id` | string | openid |
| `type` | `'badge'` \| `'gift'` | 兑换类型 |
| `target` | string | 徽章 key 或商品名称 |
| `points_cost` | number | 消耗积分 |
| `status` | `'pending'` \| `'done'` | 处理状态 |
| `created_at` | date | 申请时间 |

## Points Rules

- 每条审核通过的优惠：**+10 分**
- 积分只增不减（兑换不扣分，徽章是解锁而非购买）
- 实物兑换扣除积分

## Badge Tiers

| 徽章 | Key | 所需积分 | 对应发布量 |
|------|-----|---------|----------|
| 🌱 新手探店 | `newcomer` | 30 | 3 条 |
| 🔍 优惠猎手 | `hunter` | 100 | 10 条 |
| ⭐ 资深达人 | `expert` | 300 | 30 条 |
| 👑 优惠大师 | `master` | 600 | 60 条 |

徽章随积分自动升级，取当前积分能达到的最高等级。

## Gift Catalog（初始）

| 商品 | 积分价格 |
|------|---------|
| 京东E卡 50元 | 200 分 |
| 京东E卡 100元 | 380 分 |

实物兑换：扣除积分 + 写入 `redemption_requests`，人工3个工作日内处理。

## Cloud Functions

### reviewDeal（新建）

**入参：**
```js
{ dealId: string, action: 'approve' | 'reject' }
```

**逻辑：**
1. 校验调用者 openid 在管理员白名单中，否则抛错
2. 查询 deal，校验状态为 `pending`
3. `approve`：
   - 将 deal `status` 改为 `approved`
   - 若 `points_granted` 为 false：给 `created_by` 用户 `points +10`，更新 `badge`，设 `points_granted = true`
4. `reject`：将 deal `status` 改为 `rejected`，不发分

**徽章判断逻辑：**
```js
function calcBadge(points) {
  if (points >= 600) return 'master'
  if (points >= 300) return 'expert'
  if (points >= 100) return 'hunter'
  if (points >= 30)  return 'newcomer'
  return ''
}
```

### redeemPoints（新建）

**入参：**
```js
{ type: 'badge' | 'gift', target: string }
```

**逻辑：**
1. 查询当前用户积分
2. `badge` 兑换：校验积分达到门槛，写入 `redemption_requests`（不扣分）
3. `gift` 兑换：校验积分足够，扣除积分，写入 `redemption_requests`

## Frontend

### profile 页面改动

用户信息卡片（`user-info-card`）：
- 昵称下方新增一行：`{{badge_label}} • 积分 {{points}}`
- 无徽章时只显示：`积分 {{points}}`
- 新增第四个 Tab：「积分商城」

### 积分商城 Tab（新增）

布局从上到下：
1. **积分余额卡**：大字显示当前积分
2. **徽章区**：4个徽章卡片，已解锁绿色边框 + 可兑换按钮，未达到灰色 + 显示"还差 N 分"
3. **实物区**：商品卡片，显示名称、积分价格，积分够则按钮可点击，不够则灰色

### admin 页面（新建 `/pages/admin/admin`）

- `onLoad` 时校验 openid 是否在白名单，不是则直接显示"无权限"
- 列出所有 `status: 'pending'` 的优惠：标题、分类、发布者、发布时间
- 点击列表项展开详情（描述、图片、优惠标签）
- 每条优惠有「✅ 通过」和「❌ 拒绝」按钮，点击调用 `reviewDeal`

### 管理员入口

profile 页面底部，仅当 `isAdmin` 为 true 时显示「进入管理后台」入口。

## Admin Whitelist

管理员 openid 列表硬编码在 `reviewDeal` 云函数中（小型项目无需数据库管理）。

## Files

**新建：**
- `cloudfunctions/reviewDeal/index.js`
- `cloudfunctions/reviewDeal/package.json`
- `cloudfunctions/redeemPoints/index.js`
- `cloudfunctions/redeemPoints/package.json`
- `miniprogram/pages/admin/admin.js`
- `miniprogram/pages/admin/admin.wxml`
- `miniprogram/pages/admin/admin.wxss`
- `miniprogram/pages/admin/admin.json`

**修改：**
- `cloudfunctions/login/index.js` — 新增 `points: 0, badge: ''` 默认字段
- `miniprogram/pages/profile/profile.js` — 展示积分/徽章，加载商城数据，处理兑换
- `miniprogram/pages/profile/profile.wxml` — 积分显示 + 商城 Tab UI
- `miniprogram/pages/profile/profile.wxss` — 积分商城样式
- `miniprogram/app.json` — 注册 admin 页面
