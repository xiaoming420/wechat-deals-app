# 发布积分系统 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为审核通过的优惠发布行为添加积分激励，积分可在商城兑换徽章和实物奖励，管理员通过专用页面执行审核。

**Architecture:** 新建 `reviewDeal` 和 `redeemPoints` 两个云函数分别处理审核发分和兑换；profile 页面新增积分展示和"积分商城" Tab；新建 admin 页面供管理员审核待发布优惠。

**Tech Stack:** 微信小程序、wx-server-sdk、微信云数据库（无 npm 测试框架，用开发工具手动验证）

---

## File Structure

**新建文件：**
- `cloudfunctions/reviewDeal/index.js` — 审核云函数（审核+发分）
- `cloudfunctions/reviewDeal/package.json`
- `cloudfunctions/redeemPoints/index.js` — 兑换云函数
- `cloudfunctions/redeemPoints/package.json`
- `miniprogram/pages/admin/admin.js`
- `miniprogram/pages/admin/admin.wxml`
- `miniprogram/pages/admin/admin.wxss`
- `miniprogram/pages/admin/admin.json`

**修改文件：**
- `cloudfunctions/login/index.js` — 新用户默认字段加 `points: 0, badge: ''`
- `miniprogram/app.json` — 注册 admin 页面
- `miniprogram/pages/profile/profile.js` — 积分/徽章展示、商城数据、兑换调用、isAdmin 判断
- `miniprogram/pages/profile/profile.wxml` — 积分行、商城 Tab、管理员入口
- `miniprogram/pages/profile/profile.wxss` — 商城相关样式

---

### Task 1: reviewDeal 云函数

**Files:**
- Create: `cloudfunctions/reviewDeal/index.js`
- Create: `cloudfunctions/reviewDeal/package.json`

**背景：** 云函数模式参考 `cloudfunctions/toggleSave/index.js`。所有云函数都是 `exports.main = async (event) => {}` 结构，用 `cloud.getWXContext()` 获取 OPENID，用 `db.command.inc()` 做原子加法。

- [ ] **Step 1: 创建 package.json**

```json
{
  "name": "reviewDeal",
  "version": "1.0.0",
  "description": "",
  "main": "index.js",
  "dependencies": {
    "wx-server-sdk": "~2.6.3"
  }
}
```

保存到 `cloudfunctions/reviewDeal/package.json`

- [ ] **Step 2: 创建 index.js**

```js
const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

// 管理员 openid 白名单 — 替换为真实 openid
const ADMIN_OPENIDS = ['YOUR_OPENID_HERE']

function calcBadge(points) {
  if (points >= 600) return 'master'
  if (points >= 300) return 'expert'
  if (points >= 100) return 'hunter'
  if (points >= 30)  return 'newcomer'
  return ''
}

exports.main = async (event, context) => {
  const { OPENID } = cloud.getWXContext()
  const { dealId, action } = event

  if (!ADMIN_OPENIDS.includes(OPENID)) {
    throw new Error('无权限')
  }
  if (!dealId || !['approve', 'reject'].includes(action)) {
    throw new Error('参数错误')
  }

  try {
    const { data: deal } = await db.collection('deals').doc(dealId).get()
    if (!deal) throw new Error('优惠不存在')
    if (deal.status !== 'pending') throw new Error('该优惠已处理')

    if (action === 'approve') {
      await db.collection('deals').doc(dealId).update({
        data: { status: 'approved', points_granted: false }
      })
      if (!deal.points_granted) {
        const { data: user } = await db.collection('users').doc(deal.created_by).get()
        const newPoints = (user.points || 0) + 10
        const newBadge = calcBadge(newPoints)
        await db.collection('users').doc(deal.created_by).update({
          data: { points: _.inc(10), badge: newBadge }
        })
        await db.collection('deals').doc(dealId).update({
          data: { points_granted: true }
        })
      }
    } else {
      await db.collection('deals').doc(dealId).update({
        data: { status: 'rejected' }
      })
    }

    return { success: true, action }
  } catch (err) {
    console.error('reviewDeal error', err)
    throw err
  }
}
```

- [ ] **Step 3: 在微信开发工具中上传部署 reviewDeal 云函数**

右键 `cloudfunctions/reviewDeal` → 「上传并部署：云端安装依赖」

- [ ] **Step 4: 在云函数控制台测试**

在微信开发者工具「云开发控制台」→「云函数」→ `reviewDeal` → 「测试」，传入：
```json
{ "dealId": "已有的pending deal id", "action": "approve" }
```
预期：返回 `{ success: true, action: "approve" }`，对应 deal status 变为 `approved`，用户 points +10

- [ ] **Step 5: commit**

```bash
git add cloudfunctions/reviewDeal/
git commit -m "feat: 新增 reviewDeal 云函数，审核通过时发放积分"
```

---

### Task 2: redeemPoints 云函数

**Files:**
- Create: `cloudfunctions/redeemPoints/index.js`
- Create: `cloudfunctions/redeemPoints/package.json`

**背景：** 徽章兑换不扣分（积分达门槛即可解锁），实物兑换扣除积分。两种情况都写入 `redemption_requests` 集合。徽章门槛：newcomer=30, hunter=100, expert=300, master=600。实物价格：京东E卡50元=200分，京东E卡100元=380分。

- [ ] **Step 1: 创建 package.json**

```json
{
  "name": "redeemPoints",
  "version": "1.0.0",
  "description": "",
  "main": "index.js",
  "dependencies": {
    "wx-server-sdk": "~2.6.3"
  }
}
```

保存到 `cloudfunctions/redeemPoints/package.json`

- [ ] **Step 2: 创建 index.js**

```js
const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

const BADGE_COSTS = { newcomer: 30, hunter: 100, expert: 300, master: 600 }
const GIFT_COSTS = { '京东E卡50元': 200, '京东E卡100元': 380 }

exports.main = async (event, context) => {
  const { OPENID } = cloud.getWXContext()
  const { type, target } = event

  if (!type || !target) throw new Error('参数错误')
  if (!['badge', 'gift'].includes(type)) throw new Error('type 参数错误')

  try {
    const { data: user } = await db.collection('users').doc(OPENID).get()
    const currentPoints = user.points || 0

    if (type === 'badge') {
      const cost = BADGE_COSTS[target]
      if (!cost) throw new Error('无效的徽章')
      if (currentPoints < cost) throw new Error(`积分不足，需要 ${cost} 分`)
      await db.collection('redemption_requests').add({
        data: {
          user_id: OPENID,
          type: 'badge',
          target,
          points_cost: cost,
          status: 'pending',
          created_at: db.serverDate(),
        }
      })
      return { success: true, remaining_points: currentPoints }
    }

    if (type === 'gift') {
      const cost = GIFT_COSTS[target]
      if (!cost) throw new Error('无效的商品')
      if (currentPoints < cost) throw new Error(`积分不足，需要 ${cost} 分`)
      await db.collection('users').doc(OPENID).update({
        data: { points: _.inc(-cost) }
      })
      await db.collection('redemption_requests').add({
        data: {
          user_id: OPENID,
          type: 'gift',
          target,
          points_cost: cost,
          status: 'pending',
          created_at: db.serverDate(),
        }
      })
      return { success: true, remaining_points: currentPoints - cost }
    }
  } catch (err) {
    console.error('redeemPoints error', err)
    throw err
  }
}
```

- [ ] **Step 3: 在微信开发工具中上传部署 redeemPoints 云函数**

右键 `cloudfunctions/redeemPoints` → 「上传并部署：云端安装依赖」

- [ ] **Step 4: commit**

```bash
git add cloudfunctions/redeemPoints/
git commit -m "feat: 新增 redeemPoints 云函数，支持徽章和实物兑换"
```

---

### Task 3: login 云函数补充默认字段

**Files:**
- Modify: `cloudfunctions/login/index.js:29-42`

**背景：** 新用户创建时需要初始化 `points: 0` 和 `badge: ''`，否则后续 `_.inc(10)` 在字段不存在时会报错。现有代码中 `userRecord` 对象在第 31-42 行。

- [ ] **Step 1: 在 userRecord 对象中加入 points 和 badge**

在 `cloudfunctions/login/index.js` 中，找到新用户创建部分（`isNewUser` 分支），在 `userRecord` 对象里补充两个字段：

```js
userRecord = {
  _id: OPENID,
  nickname: '微信用户',
  avatar: '',
  phone: '',
  phone_verified: false,
  saved_deals: [],
  subscribed_categories: [],
  created_at: now,
  last_login_at: now,
  deal_count: 0,
  points: 0,       // 新增
  badge: '',       // 新增
}
```

- [ ] **Step 2: 在开发工具中重新部署 login 云函数**

右键 `cloudfunctions/login` → 「上传并部署：云端安装依赖」

- [ ] **Step 3: commit**

```bash
git add cloudfunctions/login/index.js
git commit -m "feat: login 云函数新用户记录加入 points 和 badge 默认字段"
```

---

### Task 4: 注册 admin 页面并创建骨架

**Files:**
- Modify: `miniprogram/app.json`
- Create: `miniprogram/pages/admin/admin.json`
- Create: `miniprogram/pages/admin/admin.js`
- Create: `miniprogram/pages/admin/admin.wxml`
- Create: `miniprogram/pages/admin/admin.wxss`

**背景：** admin 页面不是 tabBar 页面，只通过 `wx.navigateTo` 进入。`app.json` 的 pages 数组里加入路径即可注册。页面 json 只需设置导航栏标题。

- [ ] **Step 1: 在 app.json 的 pages 数组末尾加入 admin 页面**

```json
{
  "pages": [
    "pages/index/index",
    "pages/category/category",
    "pages/publish/publish",
    "pages/profile/profile",
    "pages/detail/detail",
    "pages/admin/admin"
  ],
  ...
}
```

- [ ] **Step 2: 创建 admin.json**

```json
{
  "navigationBarTitleText": "审核管理",
  "navigationBarBackgroundColor": "#ff6b35",
  "navigationBarTextStyle": "white"
}
```

- [ ] **Step 3: 创建 admin.wxml 骨架**

```xml
<view class="container">
  <!-- 无权限提示 -->
  <view class="no-permission" wx:if="{{!isAdmin}}">
    <view class="no-permission-text">无权限访问</view>
  </view>

  <!-- 管理员内容 -->
  <view wx:else>
    <view class="empty" wx:if="{{pendingDeals.length === 0 && !loading}}">暂无待审核优惠</view>
    <view class="deal-list" wx:else>
      <view
        wx:for="{{pendingDeals}}"
        wx:key="_id"
        class="deal-card"
        data-id="{{item._id}}"
        bindtap="onToggleDetail"
      >
        <view class="deal-header">
          <view class="deal-title">{{item.title}}</view>
          <view class="deal-meta">{{item.category1}} · {{item.created_at}}</view>
        </view>
        <!-- 展开详情 -->
        <view class="deal-detail" wx:if="{{expandedId === item._id}}">
          <view class="detail-row" wx:if="{{item.discount_label}}">优惠标签：{{item.discount_label}}</view>
          <view class="detail-row" wx:if="{{item.description}}">描述：{{item.description}}</view>
          <view class="detail-images" wx:if="{{item.images.length > 0}}">
            <image
              wx:for="{{item.images}}"
              wx:for-item="img"
              wx:key="*this"
              src="{{img}}"
              mode="aspectFill"
              class="detail-image"
            />
          </view>
        </view>
        <!-- 操作按钮 -->
        <view class="deal-actions">
          <button class="btn-approve" data-id="{{item._id}}" bindtap="onApprove" loading="{{processingId === item._id}}">✅ 通过</button>
          <button class="btn-reject" data-id="{{item._id}}" bindtap="onReject" loading="{{processingId === item._id}}">❌ 拒绝</button>
        </view>
      </view>
    </view>
  </view>
</view>
```

- [ ] **Step 4: 创建 admin.wxss**

```css
.container { background: #f5f5f5; min-height: 100vh; padding: 16rpx; }
.no-permission { display: flex; align-items: center; justify-content: center; padding: 200rpx 0; }
.no-permission-text { font-size: 32rpx; color: #999; }
.empty { text-align: center; color: #999; padding: 80rpx; font-size: 28rpx; }
.deal-card { background: #fff; border-radius: 16rpx; padding: 24rpx; margin-bottom: 16rpx; box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06); }
.deal-header { margin-bottom: 16rpx; }
.deal-title { font-size: 30rpx; font-weight: bold; color: #333; margin-bottom: 8rpx; }
.deal-meta { font-size: 24rpx; color: #999; }
.deal-detail { padding: 16rpx 0; border-top: 1rpx solid #f0f0f0; margin-bottom: 16rpx; }
.detail-row { font-size: 26rpx; color: #555; margin-bottom: 8rpx; line-height: 1.5; }
.detail-images { display: flex; gap: 12rpx; flex-wrap: wrap; margin-top: 12rpx; }
.detail-image { width: 160rpx; height: 160rpx; border-radius: 8rpx; }
.deal-actions { display: flex; gap: 16rpx; }
.btn-approve { flex: 1; background: #07c160; color: #fff; border-radius: 40rpx; font-size: 28rpx; padding: 16rpx 0; border: none; }
.btn-approve::after { border: none; }
.btn-reject { flex: 1; background: #ee0a24; color: #fff; border-radius: 40rpx; font-size: 28rpx; padding: 16rpx 0; border: none; }
.btn-reject::after { border: none; }
```

- [ ] **Step 5: 创建 admin.js 骨架（仅数据和加载，暂不含交互）**

```js
const { call } = require('../../utils/api')

// 管理员 openid 白名单 — 与 reviewDeal 云函数保持一致
const ADMIN_OPENIDS = ['YOUR_OPENID_HERE']

Page({
  data: {
    isAdmin: false,
    pendingDeals: [],
    loading: false,
    expandedId: '',
    processingId: '',
  },

  async onLoad() {
    const app = getApp()
    const openid = app.globalData.userInfo && app.globalData.userInfo.openid
    const isAdmin = ADMIN_OPENIDS.includes(openid)
    this.setData({ isAdmin })
    if (isAdmin) {
      await this.loadPendingDeals()
    }
  },

  async loadPendingDeals() {
    this.setData({ loading: true })
    try {
      const res = await call('getDeals', { status: 'pending', page: 1, pageSize: 50 })
      this.setData({ pendingDeals: res.deals || [] })
    } finally {
      this.setData({ loading: false })
    }
  },

  onToggleDetail(e) {
    const id = e.currentTarget.dataset.id
    this.setData({ expandedId: this.data.expandedId === id ? '' : id })
  },

  async onApprove(e) {
    const id = e.currentTarget.dataset.id
    if (this.data.processingId) return
    this.setData({ processingId: id })
    try {
      await call('reviewDeal', { dealId: id, action: 'approve' })
      this.setData({
        pendingDeals: this.data.pendingDeals.filter(d => d._id !== id),
        expandedId: '',
      })
      wx.showToast({ title: '已通过', icon: 'success' })
    } catch {
      wx.showToast({ title: '操作失败', icon: 'none' })
    } finally {
      this.setData({ processingId: '' })
    }
  },

  async onReject(e) {
    const id = e.currentTarget.dataset.id
    if (this.data.processingId) return
    this.setData({ processingId: id })
    try {
      await call('reviewDeal', { dealId: id, action: 'reject' })
      this.setData({
        pendingDeals: this.data.pendingDeals.filter(d => d._id !== id),
        expandedId: '',
      })
      wx.showToast({ title: '已拒绝', icon: 'none' })
    } catch {
      wx.showToast({ title: '操作失败', icon: 'none' })
    } finally {
      this.setData({ processingId: '' })
    }
  },
})
```

- [ ] **Step 6: commit**

```bash
git add miniprogram/app.json miniprogram/pages/admin/
git commit -m "feat: 新增管理员审核页面（admin）"
```

---

### Task 5: getDeals 云函数支持 pending 状态查询

**Files:**
- Modify: `cloudfunctions/getDeals/index.js`

**背景：** 当前 `getDeals` 固定只查 `status: 'approved'`，admin 页面需要查 `pending`。只有管理员才允许查 pending，普通用户调用时仍默认 approved。

- [ ] **Step 1: 查看 getDeals 当前代码**

```bash
cat cloudfunctions/getDeals/index.js
```

- [ ] **Step 2: 修改 getDeals 支持 status 参数**

在 `getDeals/index.js` 中，找到 `const query = { status: 'approved' }` 这行，改为：

```js
const { OPENID } = cloud.getWXContext()
const ADMIN_OPENIDS = ['YOUR_OPENID_HERE']

// 非管理员只能查 approved
const requestedStatus = event.status || 'approved'
const status = (requestedStatus === 'pending' && ADMIN_OPENIDS.includes(OPENID))
  ? 'pending'
  : 'approved'

const query = { status }
```

注意：`ADMIN_OPENIDS` 里的 openid 与 `reviewDeal` 保持一致。

- [ ] **Step 3: 部署 getDeals**

右键 `cloudfunctions/getDeals` → 「上传并部署：云端安装依赖」

- [ ] **Step 4: commit**

```bash
git add cloudfunctions/getDeals/index.js
git commit -m "feat: getDeals 支持管理员查询 pending 状态优惠"
```

---

### Task 6: profile 页面展示积分和徽章

**Files:**
- Modify: `miniprogram/pages/profile/profile.js`
- Modify: `miniprogram/pages/profile/profile.wxml`
- Modify: `miniprogram/pages/profile/profile.wxss`

**背景：** 用户信息从 `app.globalData.userInfo` 读取，login 云函数返回的字段现在包含 `points` 和 `badge`。徽章 key 到显示文字的映射需要在前端维护。

- [ ] **Step 1: 在 profile.js 的 data 中加入辅助字段**

在 `profile.js` 的 `data` 对象里加入：

```js
// 积分商城
BADGE_MAP: {
  newcomer: '🌱 新手探店',
  hunter: '🔍 优惠猎手',
  expert: '⭐ 资深达人',
  master: '👑 优惠大师',
},
isAdmin: false,
```

- [ ] **Step 2: 在 onLoad 中加入 isAdmin 判断**

在 `onLoad` 方法里，`app.globalData.userInfo` 读取完之后加入：

```js
const ADMIN_OPENIDS = ['YOUR_OPENID_HERE']
const isAdmin = ADMIN_OPENIDS.includes(app.globalData.userInfo && app.globalData.userInfo.openid)
this.setData({ isAdmin })
```

同样在 `onShow` 的 `setData` 中加入 `isAdmin` 更新（放在已有的 setData 里）：

```js
this.setData({
  userInfo: app.globalData.userInfo,
  editNickname: null,
  editAvatar: '',
  hasProfileChange: false,
  isAdmin: ADMIN_OPENIDS.includes(app.globalData.userInfo.openid),
})
```

在文件顶部加入常量：

```js
const ADMIN_OPENIDS = ['YOUR_OPENID_HERE']
```

- [ ] **Step 3: 在 profile.wxml 用户信息卡片中加入积分行**

找到 `<view class="deal-count">已发布 {{myDeals.length}} 条优惠</view>` 这行，在其下方加入：

```xml
<view class="points-row">
  <text wx:if="{{userInfo.badge}}">{{BADGE_MAP[userInfo.badge]}} · </text>积分 {{userInfo.points || 0}}
</view>
```

- [ ] **Step 4: 在 profile.wxml 底部加入管理员入口**

在 `</view>` 闭合标签（`wx:else` 块的末尾，tab 内容之后）加入：

```xml
<!-- 管理员入口 -->
<view class="admin-entry" wx:if="{{isAdmin}}" bindtap="onGoAdmin">
  🔧 进入管理后台
</view>
```

- [ ] **Step 5: 在 profile.js 加入 onGoAdmin 方法**

```js
onGoAdmin() {
  wx.navigateTo({ url: '/pages/admin/admin' })
},
```

- [ ] **Step 6: 在 profile.wxss 加入样式**

```css
.points-row { font-size: 22rpx; color: rgba(255,255,255,0.85); margin-top: 4rpx; }
.admin-entry { text-align: center; padding: 32rpx; font-size: 26rpx; color: var(--text-sub); }
```

- [ ] **Step 7: 验证**

在开发工具中打开 profile 页面，登录后确认：
- 用户卡片昵称下方显示"积分 0"（新用户）
- 已有积分的用户正确显示积分数和徽章

- [ ] **Step 8: commit**

```bash
git add miniprogram/pages/profile/
git commit -m "feat: profile 页面展示积分、徽章和管理员入口"
```

---

### Task 7: profile 页面积分商城 Tab

**Files:**
- Modify: `miniprogram/pages/profile/profile.js`
- Modify: `miniprogram/pages/profile/profile.wxml`
- Modify: `miniprogram/pages/profile/profile.wxss`

**背景：** 商城是第四个 Tab（已有 saved/published/subscription 三个 Tab）。徽章门槛常量和实物商品目录硬编码在前端，兑换时调用 `redeemPoints` 云函数。

- [ ] **Step 1: 在 profile.js data 中加入商城数据**

在 `data` 对象里加入：

```js
BADGE_TIERS: [
  { key: 'newcomer', label: '🌱 新手探店', cost: 30 },
  { key: 'hunter',   label: '🔍 优惠猎手', cost: 100 },
  { key: 'expert',   label: '⭐ 资深达人', cost: 300 },
  { key: 'master',   label: '👑 优惠大师', cost: 600 },
],
GIFTS: [
  { name: '京东E卡50元',  cost: 200 },
  { name: '京东E卡100元', cost: 380 },
],
redeemingKey: '',   // 防止重复点击
```

- [ ] **Step 2: 在 profile.js 加入兑换方法**

```js
async onRedeemBadge(e) {
  const { key, cost } = e.currentTarget.dataset
  const points = (this.data.userInfo && this.data.userInfo.points) || 0
  if (points < cost) {
    wx.showToast({ title: `积分不足，还差 ${cost - points} 分`, icon: 'none' })
    return
  }
  if (this.data.redeemingKey) return
  this.setData({ redeemingKey: key })
  try {
    await call('redeemPoints', { type: 'badge', target: key })
    wx.showToast({ title: '申请已提交！', icon: 'success' })
  } catch {
    wx.showToast({ title: '兑换失败，请重试', icon: 'none' })
  } finally {
    this.setData({ redeemingKey: '' })
  }
},

async onRedeemGift(e) {
  const { name, cost } = e.currentTarget.dataset
  const points = (this.data.userInfo && this.data.userInfo.points) || 0
  if (points < cost) {
    wx.showToast({ title: `积分不足，还差 ${cost - points} 分`, icon: 'none' })
    return
  }
  wx.showModal({
    title: '确认兑换',
    content: `消耗 ${cost} 积分兑换「${name}」，工作人员将在3个工作日内联系你`,
    success: async (res) => {
      if (!res.confirm) return
      if (this.data.redeemingKey) return
      this.setData({ redeemingKey: name })
      try {
        const result = await call('redeemPoints', { type: 'gift', target: name })
        const app = getApp()
        if (app.globalData.userInfo) {
          app.globalData.userInfo.points = result.remaining_points
          this.setData({ userInfo: { ...this.data.userInfo, points: result.remaining_points } })
        }
        wx.showToast({ title: '申请已提交！', icon: 'success' })
      } catch {
        wx.showToast({ title: '兑换失败，请重试', icon: 'none' })
      } finally {
        this.setData({ redeemingKey: '' })
      }
    }
  })
},
```

- [ ] **Step 3: 在 profile.wxml 加入第四个 Tab 标签**

找到 `我的订阅` 那行之后，加入：

```xml
<view class="tab {{activeTab === 'shop' ? 'active' : ''}}" data-tab="shop" bindtap="onTabSwitch">
  积分商城
</view>
```

- [ ] **Step 4: 在 profile.wxml 加入商城 Tab 内容**

在订阅面板（`<!-- 我的订阅 -->`）之后加入：

```xml
<!-- 积分商城 -->
<view class="shop-panel" wx:if="{{activeTab === 'shop'}}">
  <!-- 积分余额 -->
  <view class="points-card">
    <view class="points-label">我的积分</view>
    <view class="points-value">{{userInfo.points || 0}}</view>
  </view>

  <!-- 徽章兑换 -->
  <view class="shop-section-title">徽章兑换</view>
  <view class="badge-grid">
    <view
      wx:for="{{BADGE_TIERS}}"
      wx:key="key"
      class="badge-card {{(userInfo.points || 0) >= item.cost ? 'unlocked' : 'locked'}}"
    >
      <view class="badge-label">{{item.label}}</view>
      <view class="badge-cost">{{item.cost}} 积分</view>
      <button
        wx:if="{{(userInfo.points || 0) >= item.cost}}"
        class="btn-redeem"
        data-key="{{item.key}}"
        data-cost="{{item.cost}}"
        bindtap="onRedeemBadge"
        loading="{{redeemingKey === item.key}}"
      >兑换</button>
      <view wx:else class="badge-locked-tip">还差 {{item.cost - (userInfo.points || 0)}} 分</view>
    </view>
  </view>

  <!-- 实物兑换 -->
  <view class="shop-section-title">实物兑换</view>
  <view class="gift-list">
    <view wx:for="{{GIFTS}}" wx:key="name" class="gift-card">
      <view class="gift-name">{{item.name}}</view>
      <view class="gift-cost">{{item.cost}} 积分</view>
      <button
        class="btn-redeem-gift {{(userInfo.points || 0) < item.cost ? 'disabled' : ''}}"
        data-name="{{item.name}}"
        data-cost="{{item.cost}}"
        bindtap="onRedeemGift"
        disabled="{{(userInfo.points || 0) < item.cost}}"
        loading="{{redeemingKey === item.name}}"
      >{{(userInfo.points || 0) >= item.cost ? '立即兑换' : '积分不足'}}</button>
    </view>
  </view>
</view>
```

- [ ] **Step 5: 在 profile.wxss 加入商城样式**

```css
/* 积分商城 */
.shop-panel { padding: 24rpx; }
.points-card { background: var(--primary); border-radius: var(--radius); padding: 40rpx; text-align: center; margin-bottom: 32rpx; }
.points-label { font-size: 26rpx; color: rgba(255,255,255,0.8); margin-bottom: 12rpx; }
.points-value { font-size: 80rpx; font-weight: bold; color: var(--white); line-height: 1; }
.shop-section-title { font-size: 28rpx; font-weight: bold; color: var(--text-main); margin: 24rpx 0 16rpx; }
.badge-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16rpx; margin-bottom: 24rpx; }
.badge-card { background: var(--white); border-radius: var(--radius); padding: 24rpx; text-align: center; box-shadow: var(--shadow); border: 2rpx solid transparent; }
.badge-card.unlocked { border-color: var(--primary); }
.badge-card.locked { opacity: 0.6; }
.badge-label { font-size: 28rpx; font-weight: bold; margin-bottom: 8rpx; }
.badge-cost { font-size: 22rpx; color: var(--text-sub); margin-bottom: 16rpx; }
.btn-redeem { background: var(--primary); color: var(--white); border-radius: 32rpx; font-size: 24rpx; padding: 10rpx 0; border: none; width: 100%; }
.btn-redeem::after { border: none; }
.badge-locked-tip { font-size: 22rpx; color: var(--text-sub); }
.gift-list { display: flex; flex-direction: column; gap: 16rpx; }
.gift-card { background: var(--white); border-radius: var(--radius); padding: 24rpx 28rpx; display: flex; align-items: center; justify-content: space-between; box-shadow: var(--shadow); }
.gift-name { font-size: 28rpx; font-weight: bold; color: var(--text-main); }
.gift-cost { font-size: 24rpx; color: var(--primary); font-weight: bold; }
.btn-redeem-gift { background: var(--primary); color: var(--white); border-radius: 32rpx; font-size: 24rpx; padding: 14rpx 28rpx; border: none; white-space: nowrap; }
.btn-redeem-gift::after { border: none; }
.btn-redeem-gift.disabled { background: #ccc; }
```

- [ ] **Step 6: 验证**

在开发工具 profile 页面，点击「积分商城」Tab，确认：
- 积分余额卡正确显示
- 4个徽章卡片显示，积分不足时灰色+显示差多少分
- 2个实物商品显示，积分不足时按钮灰色

- [ ] **Step 7: commit**

```bash
git add miniprogram/pages/profile/
git commit -m "feat: profile 页面新增积分商城 Tab"
```

---

### Task 8: 整体联调验证

**背景：** 将所有模块串联起来做端到端验证。需要准备一个真实的 pending 优惠和管理员 openid。

- [ ] **Step 1: 替换所有的 YOUR_OPENID_HERE**

需要替换以下3个文件中的占位符为真实管理员 openid：
- `cloudfunctions/reviewDeal/index.js` 第4行 `ADMIN_OPENIDS`
- `cloudfunctions/getDeals/index.js` 的 `ADMIN_OPENIDS`
- `miniprogram/pages/admin/admin.js` 第4行 `ADMIN_OPENIDS`
- `miniprogram/pages/profile/profile.js` 顶部 `ADMIN_OPENIDS`

管理员 openid 可以在云开发控制台「数据库」→ `users` 集合中找到自己的记录，`_id` 字段即为 openid。

- [ ] **Step 2: 重新部署所有修改过的云函数**

- reviewDeal（Task 1 完成的）
- redeemPoints（Task 2 完成的）
- login（Task 3 完成的）
- getDeals（Task 5 完成的）

- [ ] **Step 3: 端到端验证流程**

1. 用普通用户账号发布一条优惠，状态为 pending
2. 用管理员账号打开小程序，进入 profile 页面，点击底部「进入管理后台」
3. 在 admin 页面看到刚发布的待审核优惠，展开详情确认信息正确
4. 点击「✅ 通过」，确认该优惠从列表消失
5. 回到 profile 页面，确认积分从 0 变为 10
6. 进入积分商城，确认「新手探店」仍为灰色（需30分），实物兑换按钮灰色（需200分）

- [ ] **Step 4: commit**

```bash
git add cloudfunctions/reviewDeal/index.js cloudfunctions/getDeals/index.js miniprogram/pages/admin/admin.js miniprogram/pages/profile/profile.js
git commit -m "chore: 填入管理员 openid，完成积分系统联调"
```
