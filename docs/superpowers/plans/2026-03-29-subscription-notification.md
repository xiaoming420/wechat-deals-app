# 订阅通知 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用户在个人中心订阅感兴趣的分类，每天 18:00 推送当日新增优惠摘要到微信订阅消息。

**Architecture:** 新增两个云函数（`subscribeCategory` 切换订阅状态、`dailyNotify` 定时推送），个人中心页新增第三个 Tab「我的订阅」，首次进入时展示功能提示气泡。`users.subscribed_categories` 字段已在 MVP 数据模型中存在，无需改动 schema。

**Tech Stack:** 微信云开发（云函数 Node.js, wx-server-sdk），微信订阅消息 API（`cloud.openapi.subscribeMessage.send`），WXML/WXSS/JS

---

## 文件结构

| 文件 | 操作 | 说明 |
|------|------|------|
| `cloudfunctions/subscribeCategory/index.js` | 新增 | 切换订阅/取消订阅某分类 |
| `cloudfunctions/subscribeCategory/package.json` | 新增 | 云函数依赖声明 |
| `cloudfunctions/dailyNotify/index.js` | 新增 | 定时触发，批量推送订阅消息 |
| `cloudfunctions/dailyNotify/package.json` | 新增 | 云函数依赖声明 |
| `miniprogram/pages/profile/profile.js` | 修改 | 新增订阅 Tab 逻辑、气泡提示、开启通知 |
| `miniprogram/pages/profile/profile.wxml` | 修改 | 新增第三个 Tab 及订阅分类列表 UI |
| `miniprogram/pages/profile/profile.wxss` | 修改 | 新增订阅相关样式 |

---

### Task 1: 云函数 subscribeCategory

**Files:**
- Create: `cloudfunctions/subscribeCategory/index.js`
- Create: `cloudfunctions/subscribeCategory/package.json`

- [ ] **Step 1: 创建 `cloudfunctions/subscribeCategory/package.json`**

```json
{
  "name": "subscribeCategory",
  "version": "1.0.0",
  "description": "",
  "main": "index.js",
  "dependencies": {
    "wx-server-sdk": "~2.6.3"
  }
}
```

- [ ] **Step 2: 创建 `cloudfunctions/subscribeCategory/index.js`**

```javascript
const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext()
  const { categoryId, action } = event   // action: 'subscribe' | 'unsubscribe'

  if (!categoryId || !action) {
    throw new Error('缺少参数 categoryId 或 action')
  }

  try {
    if (action === 'subscribe') {
      await db.collection('users').doc(OPENID).update({
        data: { subscribed_categories: _.addToSet(categoryId) }
      })
    } else {
      await db.collection('users').doc(OPENID).update({
        data: { subscribed_categories: _.pull(categoryId) }
      })
    }
    const { data: user } = await db.collection('users').doc(OPENID).get()
    return { subscribed_categories: user.subscribed_categories || [] }
  } catch (err) {
    console.error('subscribeCategory error', err)
    throw err
  }
}
```

> 注意：`_.addToSet` 是幂等操作，重复订阅同一分类不会写入重复值。

- [ ] **Step 3: 在微信开发者工具上传并部署云函数**

右键 `cloudfunctions/subscribeCategory` → **上传并部署（云端安装依赖）**

在云开发控制台验证：手动调用，传入 `{ categoryId: 'test-id', action: 'subscribe' }`，确认 users 集合对应文档的 `subscribed_categories` 数组包含 `'test-id'`。

- [ ] **Step 4: 提交**

```bash
git add cloudfunctions/subscribeCategory/
git commit -m "feat: add subscribeCategory cloud function"
```

---

### Task 2: 云函数 dailyNotify

**Files:**
- Create: `cloudfunctions/dailyNotify/index.js`
- Create: `cloudfunctions/dailyNotify/package.json`

- [ ] **Step 1: 创建 `cloudfunctions/dailyNotify/package.json`**

```json
{
  "name": "dailyNotify",
  "version": "1.0.0",
  "description": "",
  "main": "index.js",
  "dependencies": {
    "wx-server-sdk": "~2.6.3"
  }
}
```

- [ ] **Step 2: 创建 `cloudfunctions/dailyNotify/index.js`**

```javascript
const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

// 在微信公众平台申请后填入真实模板 ID
const TMPL_ID = 'YOUR_SUBSCRIBE_TEMPLATE_ID'

exports.main = async () => {
  // 1. 计算今日 00:00 时间戳
  const now = new Date()
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0)

  // 2. 查询今日新增的已审核优惠
  const { data: todayDeals } = await db.collection('deals')
    .where({
      status: 'approved',
      created_at: _.gte(todayStart.toISOString()),
    })
    .field({ category1: true })
    .limit(500)
    .get()

  if (todayDeals.length === 0) {
    console.log('今日无新增优惠，跳过推送')
    return { sent: 0, skipped: 0 }
  }

  // 3. 按 category1 分组统计新增数量
  const categoryCount = {}
  for (const deal of todayDeals) {
    const cat = deal.category1 || '其他'
    categoryCount[cat] = (categoryCount[cat] || 0) + 1
  }
  const activeCategories = Object.keys(categoryCount)  // 今日有新优惠的分类名列表

  // 4. 查询所有订阅了分类的用户（subscribed_categories 非空数组）
  const { data: users } = await db.collection('users')
    .where({ subscribed_categories: _.exists(true) })
    .field({ _id: true, subscribed_categories: true })
    .limit(1000)
    .get()

  // 5. 逐用户推送
  let sent = 0
  let skipped = 0
  for (const user of users) {
    const subscribed = user.subscribed_categories || []
    if (subscribed.length === 0) { skipped++; continue }

    // 查询用户订阅的分类名称（subscribed_categories 存的是 category _id）
    const { data: cats } = await db.collection('categories')
      .where({ _id: _.in(subscribed) })
      .field({ name: true })
      .get()
    const subscribedNames = cats.map(c => c.name)

    // 取交集：用户订阅的分类 ∩ 今日有新优惠的分类
    const matchedCategories = subscribedNames.filter(name => activeCategories.includes(name))
    if (matchedCategories.length === 0) { skipped++; continue }

    // 构建推送文案
    const totalNew = matchedCategories.reduce((sum, cat) => sum + (categoryCount[cat] || 0), 0)
    const categoryText = matchedCategories.join('、')

    try {
      await cloud.openapi.subscribeMessage.send({
        touser: user._id,
        templateId: TMPL_ID,
        page: '/pages/index/index',
        data: {
          thing1: { value: '今日优惠推荐' },
          thing2: { value: categoryText.slice(0, 20) },
          number3: { value: String(totalNew) },
        },
      })
      sent++
    } catch (e) {
      console.warn(`推送失败 openid=${user._id}:`, e.message)
      skipped++
    }
  }

  console.log(`dailyNotify 完成：推送 ${sent} 人，跳过 ${skipped} 人`)
  return { sent, skipped }
}
```

- [ ] **Step 3: 在微信开发者工具上传并部署云函数**

右键 `cloudfunctions/dailyNotify` → **上传并部署（云端安装依赖）**

- [ ] **Step 4: 在云开发控制台设置定时触发器**

进入 **云开发控制台 → 云函数 → dailyNotify → 触发器** → 新建触发器：
- 触发方式：定时触发
- Cron 表达式：`0 18 * * *`（每天 18:00）
- 备注：每日优惠订阅通知

- [ ] **Step 5: 在云开发控制台申请订阅消息模板**

进入 **微信公众平台 → 功能 → 订阅消息** → 选择「商品优惠通知」类模板，申请审核通过后将模板 ID 填入 `cloudfunctions/dailyNotify/index.js` 的 `TMPL_ID` 常量，重新部署。

- [ ] **Step 6: 提交**

```bash
git add cloudfunctions/dailyNotify/
git commit -m "feat: add dailyNotify cloud function with subscribe message push"
```

---

### Task 3: 个人中心页新增「我的订阅」Tab

**Files:**
- Modify: `miniprogram/pages/profile/profile.js`
- Modify: `miniprogram/pages/profile/profile.wxml`
- Modify: `miniprogram/pages/profile/profile.wxss`

- [ ] **Step 1: 修改 `miniprogram/pages/profile/profile.js`**

完整替换为：

```javascript
const { call } = require('../../utils/api')
const { ensureLogin } = require('../../utils/auth')

Page({
  data: {
    userInfo: null,
    myDeals: [],
    savedDeals: [],
    activeTab: 'saved',
    // 订阅相关
    allCategories: [],           // 所有一级分类
    subscribedIds: [],           // 用户已订阅的分类 ID 数组（原始数组，供云函数调用）
    subscribedMap: {},           // { [categoryId]: true } 供 WXML 条件判断（WXML 不支持 Array.includes）
    showSubscribeTip: false,     // 首次进入订阅 Tab 时显示气泡提示
    notifyEnabled: false,        // 是否已授权订阅消息
  },

  async onLoad() {
    const app = getApp()
    if (app.globalData.userInfo) {
      this.setData({ userInfo: app.globalData.userInfo })
      await this.loadMyData()
    }
  },

  async onLogin() {
    try {
      await ensureLogin()
      const app = getApp()
      this.setData({ userInfo: app.globalData.userInfo })
      await this.loadMyData()
    } catch {
      wx.showToast({ title: '登录失败，请重试', icon: 'none' })
    }
  },

  async loadMyData() {
    const [savedRes, myRes, catRes] = await Promise.all([
      call('getDeals', { savedByMe: true, page: 1, pageSize: 50 }),
      call('getDeals', { publishedByMe: true, page: 1, pageSize: 50 }),
      call('getCategories'),
    ])
    const app = getApp()
    const user = app.globalData.userInfo || {}
    this.setData({
      savedDeals: savedRes.deals || [],
      myDeals: myRes.deals || [],
      allCategories: (catRes.categories || []).filter(c => c.level === 1),
      subscribedIds: user.subscribed_categories || [],
      subscribedMap: _toMap(user.subscribed_categories || []),
    })
  },

  onTabSwitch(e) {
    const tab = e.currentTarget.dataset.tab
    this.setData({ activeTab: tab })
    if (tab === 'subscription') {
      this._maybeShowSubscribeTip()
    }
  },

  _maybeShowSubscribeTip() {
    const shown = wx.getStorageSync('subscription_tip_shown')
    if (!shown) {
      this.setData({ showSubscribeTip: true })
      setTimeout(() => {
        this.setData({ showSubscribeTip: false })
        wx.setStorageSync('subscription_tip_shown', true)
      }, 3000)
    }
  },

  async onCategoryToggle(e) {
    const { id } = e.currentTarget.dataset
    if (!this.data.userInfo) {
      await this.onLogin()
      if (!this.data.userInfo) return
    }
    const isSubscribed = this.data.subscribedIds.includes(id)
    const action = isSubscribed ? 'unsubscribe' : 'subscribe'
    try {
      const res = await call('subscribeCategory', { categoryId: id, action })
      const newIds = res.subscribed_categories || []
      this.setData({
        subscribedIds: newIds,
        subscribedMap: _toMap(newIds),
      })
      // 同步更新 globalData
      const app = getApp()
      if (app.globalData.userInfo) {
        app.globalData.userInfo.subscribed_categories = res.subscribed_categories || []
      }
    } catch {
      wx.showToast({ title: '操作失败，请重试', icon: 'none' })
    }
  },

  onEnableNotify() {
    // TMPL_ID 需替换为申请到的真实模板 ID
    const TMPL_ID = 'YOUR_SUBSCRIBE_TEMPLATE_ID'
    wx.requestSubscribeMessage({
      tmplIds: [TMPL_ID],
      success: (res) => {
        if (res[TMPL_ID] === 'accept') {
          this.setData({ notifyEnabled: true })
          wx.showToast({ title: '通知已开启', icon: 'success' })
        } else {
          wx.showToast({ title: '已取消，可随时重新开启', icon: 'none' })
        }
      },
      fail: () => {
        wx.showToast({ title: '开启失败，请重试', icon: 'none' })
      },
    })
  },

  onDealTap(e) {
    wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` })
  },

  onLogout() {
    const { logout } = require('../../utils/auth')
    logout()
    this.setData({ userInfo: null, myDeals: [], savedDeals: [], subscribedIds: [], subscribedMap: {} })
  },
})

// 辅助函数：数组转对象 map，供 WXML 条件判断
function _toMap(arr) {
  const map = {}
  for (const id of arr) map[id] = true
  return map
}
```

- [ ] **Step 2: 修改 `miniprogram/pages/profile/profile.wxml`**

完整替换为：

```xml
<view class="container">
  <view class="login-section" wx:if="{{!userInfo}}">
    <view class="avatar-placeholder">👤</view>
    <view class="login-tip">登录后查看收藏和发布记录</view>
    <button class="btn-login" bindtap="onLogin">微信一键登录</button>
  </view>

  <view wx:else>
    <view class="user-info-card">
      <image class="avatar" src="{{userInfo.avatarUrl || ''}}" mode="aspectFill"/>
      <view class="user-text">
        <view class="nickname">{{userInfo.nickName || '微信用户'}}</view>
        <view class="deal-count">已发布 {{myDeals.length}} 条优惠</view>
      </view>
      <view class="logout-btn" bindtap="onLogout">退出</view>
    </view>

    <view class="tab-bar">
      <view class="tab {{activeTab === 'saved' ? 'active' : ''}}" data-tab="saved" bindtap="onTabSwitch">
        我的收藏 ({{savedDeals.length}})
      </view>
      <view class="tab {{activeTab === 'published' ? 'active' : ''}}" data-tab="published" bindtap="onTabSwitch">
        我的发布 ({{myDeals.length}})
      </view>
      <view class="tab {{activeTab === 'subscription' ? 'active' : ''}}" data-tab="subscription" bindtap="onTabSwitch">
        我的订阅
      </view>
    </view>

    <!-- 已收藏 -->
    <view class="deal-list" wx:if="{{activeTab === 'saved'}}">
      <view wx:for="{{savedDeals}}" wx:key="_id" class="deal-item" data-id="{{item._id}}" bindtap="onDealTap">
        <view class="deal-title">{{item.title}}</view>
        <view class="deal-meta">{{item.category1}} · {{item.discount_label}}</view>
      </view>
      <view class="empty" wx:if="{{savedDeals.length === 0}}">暂无收藏</view>
    </view>

    <!-- 我的发布 -->
    <view class="deal-list" wx:if="{{activeTab === 'published'}}">
      <view wx:for="{{myDeals}}" wx:key="_id" class="deal-item" data-id="{{item._id}}" bindtap="onDealTap">
        <view class="deal-title">{{item.title}}</view>
        <view class="deal-meta">
          {{item.category1}} ·
          <text class="status status-{{item.status}}">
            {{item.status === 'pending' ? '审核中' : item.status === 'approved' ? '已上线' : '未通过'}}
          </text>
        </view>
      </view>
      <view class="empty" wx:if="{{myDeals.length === 0}}">暂无发布记录</view>
    </view>

    <!-- 我的订阅 -->
    <view class="subscription-panel" wx:if="{{activeTab === 'subscription'}}">
      <!-- 功能提示气泡 -->
      <view class="subscribe-tip-bubble" wx:if="{{showSubscribeTip}}">
        💡 点击分类即可订阅，开启通知后每天 18:00 收到新优惠推送
      </view>

      <!-- 开启通知按钮 -->
      <view class="notify-section">
        <view class="notify-desc">开启后每天 18:00 推送订阅分类的新优惠</view>
        <button class="btn-notify" bindtap="onEnableNotify">🔔 开启通知</button>
      </view>

      <!-- 分类列表 -->
      <view class="category-grid">
        <view
          wx:for="{{allCategories}}"
          wx:key="_id"
          class="category-item {{subscribedMap[item._id] ? 'subscribed' : ''}}"
          data-id="{{item._id}}"
          bindtap="onCategoryToggle"
        >
          <view class="category-icon">{{item.icon}}</view>
          <view class="category-name">{{item.name}}</view>
          <view class="subscribed-badge" wx:if="{{subscribedMap[item._id]}}">✓</view>
        </view>
      </view>
      <view class="empty" wx:if="{{allCategories.length === 0}}">分类加载中...</view>
    </view>

  </view>
</view>
```

- [ ] **Step 3: 修改 `miniprogram/pages/profile/profile.wxss`**

在文件末尾追加以下样式：

```css
/* 退出按钮 */
.logout-btn { margin-left: auto; color: rgba(255,255,255,0.8); font-size: 24rpx; padding: 8rpx 20rpx; border: 1rpx solid rgba(255,255,255,0.4); border-radius: 24rpx; }

/* 订阅面板 */
.subscription-panel { padding: 24rpx; position: relative; }

/* 功能提示气泡 */
.subscribe-tip-bubble {
  position: fixed;
  bottom: 180rpx;
  left: 50%;
  transform: translateX(-50%);
  background: rgba(0,0,0,0.75);
  color: #fff;
  font-size: 24rpx;
  padding: 16rpx 28rpx;
  border-radius: 12rpx;
  width: 560rpx;
  text-align: center;
  z-index: 999;
  line-height: 1.6;
}

/* 开启通知区域 */
.notify-section { background: var(--white); border-radius: var(--radius); padding: 24rpx; margin-bottom: 24rpx; display: flex; align-items: center; justify-content: space-between; box-shadow: var(--shadow); }
.notify-desc { font-size: 24rpx; color: var(--text-sub); flex: 1; margin-right: 16rpx; }
.btn-notify { background: var(--primary); color: var(--white); border-radius: 32rpx; font-size: 26rpx; padding: 14rpx 28rpx; white-space: nowrap; }

/* 分类网格 */
.category-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16rpx; }
.category-item {
  background: var(--white);
  border-radius: var(--radius);
  padding: 24rpx 16rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
  box-shadow: var(--shadow);
  position: relative;
  border: 2rpx solid transparent;
}
.category-item.subscribed { border-color: var(--primary); background: var(--primary-light); }
.category-icon { font-size: 48rpx; }
.category-name { font-size: 24rpx; color: var(--text-main); text-align: center; }
.subscribed-badge {
  position: absolute;
  top: 8rpx;
  right: 12rpx;
  color: var(--primary);
  font-size: 22rpx;
  font-weight: bold;
}
```

- [ ] **Step 4: 在微信开发者工具预览，走通以下路径**

1. 登录后点击「我的订阅」Tab
2. 气泡提示出现 3 秒后消失，刷新页面不再出现
3. 点击一个分类，出现 ✓ 徽章和橙色边框
4. 再次点击同一分类，取消订阅，徽章消失
5. 点击「🔔 开启通知」，弹出微信原生订阅授权框

- [ ] **Step 5: 提交**

```bash
git add miniprogram/pages/profile/
git commit -m "feat: add subscription tab with category toggle and notify button"
```

---

### Task 4: 更新 SETUP.md 补充部署说明

**Files:**
- Modify: `docs/SETUP.md`

- [ ] **Step 1: 在 `docs/SETUP.md` 第二步云函数列表中追加两个新云函数**

在 `expireDeals` 行后追加：

```
| `cloudfunctions/subscribeCategory` | 切换订阅/取消订阅分类 |
| `cloudfunctions/dailyNotify` | 每日 18:00 推送订阅通知 |
```

- [ ] **Step 2: 在第三步「定时触发器」章节追加 dailyNotify 的说明**

在 expireDeals 触发器配置后追加：

```markdown
### dailyNotify 触发器

1. 进入 **云开发控制台 → 云函数 → dailyNotify → 触发器**
2. 点击「新建触发器」
3. 填写：
   - Cron 表达式：`0 18 * * *`（每天 18:00）
   - 备注：每日优惠订阅推送

### 订阅消息模板 ID

1. 进入 **微信公众平台 → 功能 → 订阅消息**，申请「商品优惠通知」类模板
2. 审核通过后，将模板 ID 填入：
   - `cloudfunctions/dailyNotify/index.js` 中的 `TMPL_ID` 常量
   - `miniprogram/pages/profile/profile.js` 中的 `TMPL_ID` 常量
3. 重新部署 `dailyNotify` 云函数
```

- [ ] **Step 3: 提交**

```bash
git add docs/SETUP.md
git commit -m "docs: update SETUP.md with subscription notification deployment steps"
```
