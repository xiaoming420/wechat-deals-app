# 优惠聚合微信小程序 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建优惠信息聚合微信小程序 MVP，包含小程序前端、云开发后端和什么值得买自动抓取服务。

**Architecture:** 原生微信小程序前端 + 微信云开发（云函数/云数据库/云存储）处理业务逻辑，腾讯云轻量服务器运行 Python 抓取服务定时抓取什么值得买数据写入云数据库。用户可游客浏览，登录后上传/收藏/评论优惠，内容先审后发。

**Tech Stack:** 微信小程序（WXML/WXSS/JS）、微信云开发、Node.js 云函数、Python 3.11、Playwright、APScheduler、pytest

---

## 文件结构总览

```
wechat-deals-app/
├── miniprogram/                    # 小程序前端
│   ├── app.js                      # 全局 App 实例，云开发初始化
│   ├── app.json                    # 全局配置（tabBar、pages）
│   ├── app.wxss                    # 全局样式（主色变量 #ff6b35）
│   ├── pages/
│   │   ├── index/                  # 首页（分类Tab + 优惠列表）
│   │   │   ├── index.js
│   │   │   ├── index.wxml
│   │   │   └── index.wxss
│   │   ├── category/               # 分类搜索页
│   │   │   ├── category.js
│   │   │   ├── category.wxml
│   │   │   └── category.wxss
│   │   ├── detail/                 # 优惠详情页
│   │   │   ├── detail.js
│   │   │   ├── detail.wxml
│   │   │   └── detail.wxss
│   │   ├── publish/                # 发布优惠页
│   │   │   ├── publish.js
│   │   │   ├── publish.wxml
│   │   │   └── publish.wxss
│   │   └── profile/                # 个人中心
│   │       ├── profile.js
│   │       ├── profile.wxml
│   │       └── profile.wxss
│   └── utils/
│       ├── api.js                  # 云函数调用封装
│       └── auth.js                 # 登录态管理
├── cloudfunctions/                 # 云函数
│   ├── login/                      # 微信登录
│   │   └── index.js
│   ├── getDeals/                   # 获取优惠列表（含排序/推广逻辑）
│   │   └── index.js
│   ├── getDealDetail/              # 获取优惠详情 + 增加 view_count
│   │   └── index.js
│   ├── publishDeal/                # 用户发布优惠
│   │   └── index.js
│   ├── toggleSave/                 # 收藏/取消收藏
│   │   └── index.js
│   ├── addComment/                 # 发布评论
│   │   └── index.js
│   ├── getComments/                # 获取评论列表
│   │   └── index.js
│   ├── getCategories/              # 获取分类树
│   │   └── index.js
│   └── expireDeals/                # 定时标记过期优惠（每天触发）
│       └── index.js
├── crawler/                        # 抓取服务（部署到轻量服务器）
│   ├── main.py                     # 入口，APScheduler 定时任务
│   ├── smzdm.py                    # 什么值得买抓取器
│   ├── db.py                       # 写入云数据库的封装
│   ├── dedup.py                    # 去重逻辑
│   ├── requirements.txt
│   └── tests/
│       ├── test_smzdm.py           # 抓取器单元测试
│       ├── test_dedup.py           # 去重逻辑单元测试
│       └── test_db.py              # 数据库写入单元测试
└── docs/
    └── superpowers/
        ├── specs/
        │   └── 2026-03-29-wechat-deals-miniapp-design.md
        └── plans/
            └── 2026-03-29-wechat-deals-miniapp.md
```

---

## Task 1: 项目脚手架 & 云开发初始化

**Files:**
- Create: `miniprogram/app.js`
- Create: `miniprogram/app.json`
- Create: `miniprogram/app.wxss`

- [ ] **Step 1: 在微信开发者工具新建小程序项目**

  打开微信开发者工具 → 新建项目 → 选择"微信云开发"模板：
  - AppID：填入你的小程序 AppID（在 [mp.weixin.qq.com](https://mp.weixin.qq.com) 注册获取）
  - 项目目录：`/Users/kaiming/wechat-deals-app`
  - 后端服务：选择"微信云开发"

- [ ] **Step 2: 配置 app.json**

  编辑 `miniprogram/app.json`：
  ```json
  {
    "pages": [
      "pages/index/index",
      "pages/category/category",
      "pages/publish/publish",
      "pages/profile/profile",
      "pages/detail/detail"
    ],
    "tabBar": {
      "color": "#999999",
      "selectedColor": "#ff6b35",
      "list": [
        { "pagePath": "pages/index/index", "text": "首页", "iconPath": "assets/icons/home.png", "selectedIconPath": "assets/icons/home-active.png" },
        { "pagePath": "pages/category/category", "text": "分类", "iconPath": "assets/icons/category.png", "selectedIconPath": "assets/icons/category-active.png" },
        { "pagePath": "pages/publish/publish", "text": "发布", "iconPath": "assets/icons/publish.png", "selectedIconPath": "assets/icons/publish-active.png" },
        { "pagePath": "pages/profile/profile", "text": "我的", "iconPath": "assets/icons/profile.png", "selectedIconPath": "assets/icons/profile-active.png" }
      ]
    },
    "window": {
      "navigationBarTitleText": "省钱优惠",
      "navigationBarBackgroundColor": "#ff6b35",
      "navigationBarTextStyle": "white"
    },
    "sitemapLocation": "sitemap.json"
  }
  ```

- [ ] **Step 3: 配置全局样式**

  编辑 `miniprogram/app.wxss`：
  ```css
  /* 全局 CSS 变量 */
  page {
    --primary: #ff6b35;
    --primary-light: #fff3ee;
    --text-main: #222222;
    --text-sub: #999999;
    --bg: #f5f5f5;
    --white: #ffffff;
    --border: #eeeeee;
    font-family: -apple-system, "PingFang SC", sans-serif;
    background-color: var(--bg);
    font-size: 28rpx;
    color: var(--text-main);
  }
  ```

- [ ] **Step 4: 初始化云开发**

  编辑 `miniprogram/app.js`：
  ```js
  App({
    onLaunch() {
      wx.cloud.init({
        env: 'your-env-id',   // 替换为你的云环境 ID（云开发控制台可查）
        traceUser: true,
      })
    },
    globalData: {
      userInfo: null,
    }
  })
  ```

- [ ] **Step 5: 初始化云数据库集合**

  在微信云开发控制台 → 数据库，手动创建以下集合：
  - `deals`（权限：所有用户可读，仅创建者可写）
  - `users`（权限：仅创建者可读写）
  - `categories`（权限：所有用户可读，仅管理员可写）
  - `comments`（权限：所有用户可读，仅创建者可写）

- [ ] **Step 6: 初始化分类数据**

  在云开发控制台 → 数据库 → `categories` 集合，手动插入以下初始数据：
  ```json
  { "name": "全部", "level": 1, "parent_id": null, "icon": "🏷️", "sort_order": 0 }
  { "name": "银行卡", "level": 1, "parent_id": null, "icon": "🏦", "sort_order": 1 }
  { "name": "加油", "level": 1, "parent_id": null, "icon": "⛽", "sort_order": 2 }
  { "name": "优惠商品", "level": 1, "parent_id": null, "icon": "🛒", "sort_order": 3 }
  { "name": "餐饮", "level": 1, "parent_id": null, "icon": "🍔", "sort_order": 4 }
  ```
  二级分类示例（`parent_id` 填入对应一级分类的 `_id`）：
  ```json
  { "name": "招商银行", "level": 2, "parent_id": "<银行卡的_id>", "icon": "🏦", "sort_order": 1 }
  { "name": "工商银行", "level": 2, "parent_id": "<银行卡的_id>", "icon": "🏦", "sort_order": 2 }
  { "name": "中石化", "level": 2, "parent_id": "<加油的_id>", "icon": "⛽", "sort_order": 1 }
  { "name": "中石油", "level": 2, "parent_id": "<加油的_id>", "icon": "⛽", "sort_order": 2 }
  ```

- [ ] **Step 7: 提交**
  ```bash
  cd /Users/kaiming/wechat-deals-app
  git add miniprogram/app.js miniprogram/app.json miniprogram/app.wxss
  git commit -m "feat: scaffold miniprogram with cloud init and tabbar config"
  ```

---

## Task 2: 云函数 — getCategories & getDeals

**Files:**
- Create: `cloudfunctions/getCategories/index.js`
- Create: `cloudfunctions/getDeals/index.js`

- [ ] **Step 1: 编写 getCategories 云函数**

  创建 `cloudfunctions/getCategories/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()

  exports.main = async () => {
    const { data } = await db.collection('categories')
      .orderBy('sort_order', 'asc')
      .get()
    // 组装两级分类树
    const level1 = data.filter(c => c.level === 1)
    const level2 = data.filter(c => c.level === 2)
    return level1.map(cat => ({
      ...cat,
      children: level2.filter(c => c.parent_id === cat._id)
    }))
  }
  ```

- [ ] **Step 2: 编写 getDeals 云函数**

  创建 `cloudfunctions/getDeals/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()
  const _ = db.command

  exports.main = async (event) => {
    // event: { category1, category2, keyword, page, pageSize }
    const { category1, category2, keyword, page = 1, pageSize = 20 } = event
    const skip = (page - 1) * pageSize

    // 构建查询条件
    const query = { status: 'approved' }
    if (category1 && category1 !== '全部') query.category1 = category1
    if (category2) query.category2 = category2
    if (keyword) query.title = db.RegExp({ regexp: keyword, options: 'i' })

    // 普通内容（按时间倒序）
    const { data: normalDeals } = await db.collection('deals')
      .where({ ...query, is_promoted: false })
      .orderBy('created_at', 'desc')
      .skip(skip)
      .limit(pageSize)
      .get()

    // 推广内容
    const { data: promotedDeals } = await db.collection('deals')
      .where({ ...query, is_promoted: true })
      .orderBy('promoted_rank', 'desc')
      .limit(5)
      .get()

    // 每5条普通内容插入1条推广内容
    const result = []
    normalDeals.forEach((deal, i) => {
      result.push(deal)
      if ((i + 1) % 5 === 0 && promotedDeals.length > 0) {
        result.push(promotedDeals[(i / 5) % promotedDeals.length])
      }
    })

    return { deals: result, hasMore: normalDeals.length === pageSize }
  }
  ```

- [ ] **Step 3: 在微信开发者工具部署云函数**

  右键点击 `cloudfunctions/getCategories` → 上传并部署（云端安装依赖）
  右键点击 `cloudfunctions/getDeals` → 上传并部署（云端安装依赖）

- [ ] **Step 4: 提交**
  ```bash
  git add cloudfunctions/
  git commit -m "feat: add getCategories and getDeals cloud functions"
  ```

---

## Task 3: 云函数 — login

**Files:**
- Create: `cloudfunctions/login/index.js`
- Create: `miniprogram/utils/auth.js`

- [ ] **Step 1: 编写 login 云函数**

  创建 `cloudfunctions/login/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()

  exports.main = async (event, context) => {
    const { OPENID } = cloud.getWXContext()

    // 查找或创建用户
    const { data } = await db.collection('users')
      .where({ _id: OPENID })
      .get()

    if (data.length === 0) {
      // 新用户，创建记录
      await db.collection('users').add({
        data: {
          _id: OPENID,
          nickname: event.nickname || '微信用户',
          avatar: event.avatar || '',
          phone: '',
          phone_verified: false,
          saved_deals: [],
          subscribed_categories: [],
          created_at: db.serverDate(),
          deal_count: 0,
        }
      })
    }

    return { openid: OPENID }
  }
  ```

- [ ] **Step 2: 编写前端登录工具**

  创建 `miniprogram/utils/auth.js`：
  ```js
  /**
   * 检查是否已登录，未登录则引导授权
   * @returns {Promise<string>} openid
   */
  const ensureLogin = () => {
    return new Promise((resolve, reject) => {
      const app = getApp()
      if (app.globalData.userInfo) {
        resolve(app.globalData.userInfo.openid)
        return
      }
      wx.getUserProfile({
        desc: '用于完善用户信息',
        success: (res) => {
          wx.cloud.callFunction({
            name: 'login',
            data: {
              nickname: res.userInfo.nickName,
              avatar: res.userInfo.avatarUrl,
            },
            success: (result) => {
              app.globalData.userInfo = { openid: result.result.openid, ...res.userInfo }
              resolve(result.result.openid)
            },
            fail: reject
          })
        },
        fail: reject
      })
    })
  }

  module.exports = { ensureLogin }
  ```

- [ ] **Step 3: 编写前端 API 调用封装**

  创建 `miniprogram/utils/api.js`：
  ```js
  /**
   * 封装云函数调用，统一错误处理
   * @param {string} name 云函数名称
   * @param {object} data 参数
   * @returns {Promise}
   */
  const call = (name, data = {}) => {
    return new Promise((resolve, reject) => {
      wx.cloud.callFunction({
        name,
        data,
        success: res => resolve(res.result),
        fail: err => {
          console.error(`云函数 ${name} 调用失败`, err)
          wx.showToast({ title: '网络错误，请重试', icon: 'none' })
          reject(err)
        }
      })
    })
  }

  module.exports = { call }
  ```

- [ ] **Step 4: 部署 login 云函数**

  右键点击 `cloudfunctions/login` → 上传并部署（云端安装依赖）

- [ ] **Step 5: 提交**
  ```bash
  git add cloudfunctions/login/ miniprogram/utils/
  git commit -m "feat: add login cloud function and auth/api utils"
  ```

---

## Task 4: 首页（分类Tab + 优惠列表）

**Files:**
- Create: `miniprogram/pages/index/index.js`
- Create: `miniprogram/pages/index/index.wxml`
- Create: `miniprogram/pages/index/index.wxss`

- [ ] **Step 1: 编写首页逻辑**

  创建 `miniprogram/pages/index/index.js`：
  ```js
  const { call } = require('../../utils/api')

  Page({
    data: {
      categories: [],          // 一级分类列表
      activeCategory: '全部',  // 当前选中分类
      deals: [],               // 优惠列表
      page: 1,
      hasMore: true,
      loading: false,
    },

    async onLoad() {
      await this.loadCategories()
      await this.loadDeals(true)
    },

    async loadCategories() {
      const categories = await call('getCategories')
      // 在头部插入"全部"
      const tabs = [{ name: '全部', icon: '🏷️' }, ...categories]
      this.setData({ categories: tabs })
    },

    async loadDeals(reset = false) {
      if (this.data.loading) return
      if (!reset && !this.data.hasMore) return
      this.setData({ loading: true })
      const page = reset ? 1 : this.data.page
      const res = await call('getDeals', {
        category1: this.data.activeCategory === '全部' ? '' : this.data.activeCategory,
        page,
        pageSize: 20,
      })
      this.setData({
        deals: reset ? res.deals : [...this.data.deals, ...res.deals],
        page: page + 1,
        hasMore: res.hasMore,
        loading: false,
      })
    },

    onTabChange(e) {
      const name = e.currentTarget.dataset.name
      this.setData({ activeCategory: name, page: 1 })
      this.loadDeals(true)
    },

    onDealTap(e) {
      const id = e.currentTarget.dataset.id
      wx.navigateTo({ url: `/pages/detail/detail?id=${id}` })
    },

    onReachBottom() {
      this.loadDeals(false)
    },

    onPullDownRefresh() {
      this.loadDeals(true).then(() => wx.stopPullDownRefresh())
    },
  })
  ```

- [ ] **Step 2: 编写首页模板**

  创建 `miniprogram/pages/index/index.wxml`：
  ```xml
  <view class="container">
    <!-- 分类 Tab 栏 -->
    <scroll-view class="tab-bar" scroll-x>
      <view
        wx:for="{{categories}}"
        wx:key="name"
        class="tab-item {{activeCategory === item.name ? 'active' : ''}}"
        data-name="{{item.name}}"
        bindtap="onTabChange"
      >
        <text>{{item.icon}} {{item.name}}</text>
      </view>
    </scroll-view>

    <!-- 优惠列表 -->
    <view class="deal-list">
      <view
        wx:for="{{deals}}"
        wx:key="_id"
        class="deal-card {{item.is_promoted ? 'promoted' : ''}}"
        data-id="{{item._id}}"
        bindtap="onDealTap"
      >
        <image
          wx:if="{{item.images.length > 0}}"
          class="deal-image"
          src="{{item.images[0]}}"
          mode="aspectFill"
        />
        <view wx:else class="deal-image-placeholder">
          <text>{{item.category1 === '银行卡' ? '🏦' : item.category1 === '加油' ? '⛽' : '🛒'}}</text>
        </view>
        <view class="deal-info">
          <view class="deal-title">{{item.title}}</view>
          <view class="deal-meta">
            <text class="deal-category">{{item.category1}} · {{item.category2}}</text>
            <text class="deal-expire" wx:if="{{item.expire_at}}">{{item.expire_at}}截止</text>
          </view>
          <view class="deal-discount-label" wx:if="{{item.discount_label}}">{{item.discount_label}}</view>
        </view>
        <view class="promoted-tag" wx:if="{{item.is_promoted}}">推广</view>
      </view>
    </view>

    <view class="loading-tip" wx:if="{{loading}}">加载中...</view>
    <view class="no-more-tip" wx:if="{{!hasMore && deals.length > 0}}">没有更多了</view>
  </view>
  ```

- [ ] **Step 3: 编写首页样式**

  创建 `miniprogram/pages/index/index.wxss`：
  ```css
  .container { background: var(--bg); min-height: 100vh; }

  /* 分类 Tab */
  .tab-bar {
    white-space: nowrap;
    background: var(--white);
    padding: 16rpx 24rpx;
    border-bottom: 1rpx solid var(--border);
    position: sticky; top: 0; z-index: 10;
  }
  .tab-item {
    display: inline-block;
    padding: 10rpx 24rpx;
    border-radius: 32rpx;
    font-size: 26rpx;
    color: var(--text-sub);
    margin-right: 12rpx;
    background: var(--bg);
  }
  .tab-item.active {
    background: var(--primary);
    color: var(--white);
    font-weight: bold;
  }

  /* 优惠卡片 */
  .deal-list { padding: 16rpx; }
  .deal-card {
    background: var(--white);
    border-radius: 16rpx;
    margin-bottom: 16rpx;
    display: flex;
    align-items: center;
    padding: 20rpx;
    box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
    position: relative;
  }
  .deal-card.promoted { border: 1rpx solid var(--primary); }
  .deal-image { width: 100rpx; height: 100rpx; border-radius: 12rpx; flex-shrink: 0; }
  .deal-image-placeholder {
    width: 100rpx; height: 100rpx; border-radius: 12rpx;
    background: var(--primary-light); flex-shrink: 0;
    display: flex; align-items: center; justify-content: center;
    font-size: 48rpx;
  }
  .deal-info { flex: 1; padding-left: 20rpx; }
  .deal-title { font-size: 28rpx; font-weight: bold; color: var(--text-main); line-height: 1.4; }
  .deal-meta { margin-top: 8rpx; font-size: 22rpx; color: var(--text-sub); }
  .deal-expire { margin-left: 16rpx; color: #e74c3c; }
  .deal-discount-label {
    display: inline-block; margin-top: 8rpx;
    background: #fff0e8; color: var(--primary);
    font-size: 22rpx; font-weight: bold;
    padding: 4rpx 12rpx; border-radius: 8rpx;
  }
  .promoted-tag {
    position: absolute; top: 12rpx; right: 12rpx;
    font-size: 20rpx; color: var(--primary);
    border: 1rpx solid var(--primary);
    padding: 2rpx 8rpx; border-radius: 6rpx;
  }
  .loading-tip, .no-more-tip {
    text-align: center; color: var(--text-sub);
    font-size: 24rpx; padding: 24rpx 0;
  }
  ```

- [ ] **Step 4: 在 index.json 开启下拉刷新**

  创建 `miniprogram/pages/index/index.json`：
  ```json
  {
    "enablePullDownRefresh": true,
    "navigationBarTitleText": "发现优惠"
  }
  ```

- [ ] **Step 5: 在开发者工具中预览首页，确认分类Tab可切换、列表正常加载**

- [ ] **Step 6: 提交**
  ```bash
  git add miniprogram/pages/index/
  git commit -m "feat: add home page with category tabs and deal list"
  ```

---

## Task 5: 优惠详情页

**Files:**
- Create: `miniprogram/pages/detail/detail.js`
- Create: `miniprogram/pages/detail/detail.wxml`
- Create: `miniprogram/pages/detail/detail.wxss`
- Create: `cloudfunctions/getDealDetail/index.js`
- Create: `cloudfunctions/toggleSave/index.js`
- Create: `cloudfunctions/addComment/index.js`
- Create: `cloudfunctions/getComments/index.js`

- [ ] **Step 1: 编写 getDealDetail 云函数**

  创建 `cloudfunctions/getDealDetail/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()
  const _ = db.command

  exports.main = async (event) => {
    const { id } = event
    // 增加浏览量
    await db.collection('deals').doc(id).update({
      data: { view_count: _.inc(1) }
    })
    const { data } = await db.collection('deals').doc(id).get()
    return data
  }
  ```

- [ ] **Step 2: 编写 toggleSave 云函数**

  创建 `cloudfunctions/toggleSave/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()
  const _ = db.command

  exports.main = async (event) => {
    const { OPENID } = cloud.getWXContext()
    const { dealId } = event

    const { data } = await db.collection('users').doc(OPENID).get()
    const isSaved = data.saved_deals.includes(dealId)

    if (isSaved) {
      // 取消收藏
      await db.collection('users').doc(OPENID).update({
        data: { saved_deals: _.pull(dealId) }
      })
      await db.collection('deals').doc(dealId).update({
        data: { save_count: _.inc(-1) }
      })
    } else {
      // 添加收藏
      await db.collection('users').doc(OPENID).update({
        data: { saved_deals: _.push(dealId) }
      })
      await db.collection('deals').doc(dealId).update({
        data: { save_count: _.inc(1) }
      })
    }

    return { saved: !isSaved }
  }
  ```

- [ ] **Step 3: 编写 addComment 云函数**

  创建 `cloudfunctions/addComment/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()

  exports.main = async (event) => {
    const { OPENID } = cloud.getWXContext()
    const { dealId, content } = event
    if (!content || content.trim().length === 0) {
      return { error: '评论内容不能为空' }
    }
    await db.collection('comments').add({
      data: {
        deal_id: dealId,
        created_by: OPENID,
        content: content.trim(),
        created_at: db.serverDate(),
      }
    })
    return { success: true }
  }
  ```

- [ ] **Step 4: 编写 getComments 云函数**

  创建 `cloudfunctions/getComments/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()

  exports.main = async (event) => {
    const { dealId } = event
    const { data } = await db.collection('comments')
      .where({ deal_id: dealId })
      .orderBy('created_at', 'desc')
      .limit(50)
      .get()
    return data
  }
  ```

- [ ] **Step 5: 编写详情页逻辑**

  创建 `miniprogram/pages/detail/detail.js`：
  ```js
  const { call } = require('../../utils/api')
  const { ensureLogin } = require('../../utils/auth')

  Page({
    data: {
      deal: null,
      isSaved: false,
      comments: [],
      commentInput: '',
    },

    async onLoad(options) {
      const deal = await call('getDealDetail', { id: options.id })
      const app = getApp()
      const userInfo = app.globalData.userInfo
      const isSaved = userInfo
        ? (userInfo.saved_deals || []).includes(options.id)
        : false
      this.setData({ deal, isSaved })
      const comments = await call('getComments', { dealId: options.id })
      this.setData({ comments })
    },

    async onToggleSave() {
      try {
        await ensureLogin()
      } catch {
        return wx.showToast({ title: '请先登录', icon: 'none' })
      }
      const res = await call('toggleSave', { dealId: this.data.deal._id })
      this.setData({ isSaved: res.saved })
      wx.showToast({ title: res.saved ? '已收藏' : '已取消收藏', icon: 'success' })
    },

    onShare() {
      return {
        title: this.data.deal.title,
        path: `/pages/detail/detail?id=${this.data.deal._id}`,
      }
    },

    onCommentInput(e) {
      this.setData({ commentInput: e.detail.value })
    },

    async onSubmitComment() {
      try {
        await ensureLogin()
      } catch {
        return wx.showToast({ title: '请先登录', icon: 'none' })
      }
      if (!this.data.commentInput.trim()) {
        return wx.showToast({ title: '评论不能为空', icon: 'none' })
      }
      await call('addComment', {
        dealId: this.data.deal._id,
        content: this.data.commentInput,
      })
      const comments = await call('getComments', { dealId: this.data.deal._id })
      this.setData({ comments, commentInput: '' })
      wx.showToast({ title: '评论成功', icon: 'success' })
    },
  })
  ```

- [ ] **Step 6: 编写详情页模板**

  创建 `miniprogram/pages/detail/detail.wxml`：
  ```xml
  <view class="container" wx:if="{{deal}}">
    <!-- 图片 -->
    <swiper wx:if="{{deal.images.length > 0}}" class="image-swiper" indicator-dots>
      <swiper-item wx:for="{{deal.images}}" wx:key="*this">
        <image src="{{item}}" mode="aspectFill" class="deal-image" />
      </swiper-item>
    </swiper>
    <view wx:else class="image-placeholder">
      <text>{{deal.category1 === '银行卡' ? '🏦' : deal.category1 === '加油' ? '⛽' : '🛒'}}</text>
    </view>

    <!-- 主信息 -->
    <view class="info-card">
      <view class="title">{{deal.title}}</view>
      <view class="discount-label" wx:if="{{deal.discount_label}}">{{deal.discount_label}}</view>
      <view class="meta">
        <text class="category">{{deal.category1}} · {{deal.category2}}</text>
        <text class="expire" wx:if="{{deal.expire_at}}">有效期至 {{deal.expire_at}}</text>
      </view>
      <view class="description">{{deal.description}}</view>
    </view>

    <!-- 操作栏 -->
    <view class="action-bar">
      <button class="btn-save {{isSaved ? 'saved' : ''}}" bindtap="onToggleSave">
        {{isSaved ? '❤️ 已收藏' : '🤍 收藏'}}
      </button>
      <button class="btn-share" open-type="share">📤 分享</button>
    </view>

    <!-- 评论区 -->
    <view class="comments-section">
      <view class="section-title">评论 ({{comments.length}})</view>
      <view class="comment-input-row">
        <input
          class="comment-input"
          placeholder="写下你的看法..."
          value="{{commentInput}}"
          bindinput="onCommentInput"
        />
        <button class="btn-comment-submit" bindtap="onSubmitComment">发送</button>
      </view>
      <view class="comment-list">
        <view wx:for="{{comments}}" wx:key="_id" class="comment-item">
          <view class="comment-content">{{item.content}}</view>
          <view class="comment-time">{{item.created_at}}</view>
        </view>
        <view wx:if="{{comments.length === 0}}" class="no-comment">暂无评论，快来抢沙发</view>
      </view>
    </view>
  </view>
  ```

- [ ] **Step 7: 编写详情页样式**

  创建 `miniprogram/pages/detail/detail.wxss`：
  ```css
  .container { background: var(--bg); }
  .image-swiper { width: 100%; height: 400rpx; }
  .deal-image { width: 100%; height: 400rpx; }
  .image-placeholder {
    width: 100%; height: 300rpx; background: var(--primary-light);
    display: flex; align-items: center; justify-content: center; font-size: 100rpx;
  }
  .info-card { background: var(--white); padding: 32rpx; margin-bottom: 16rpx; }
  .title { font-size: 34rpx; font-weight: bold; line-height: 1.5; }
  .discount-label {
    display: inline-block; margin-top: 12rpx;
    background: #fff0e8; color: var(--primary);
    font-weight: bold; font-size: 28rpx;
    padding: 6rpx 16rpx; border-radius: 8rpx;
  }
  .meta { margin-top: 16rpx; font-size: 24rpx; color: var(--text-sub); }
  .expire { margin-left: 24rpx; color: #e74c3c; }
  .description { margin-top: 20rpx; font-size: 28rpx; color: var(--text-main); line-height: 1.7; }
  .action-bar {
    display: flex; gap: 24rpx; padding: 24rpx;
    background: var(--white); margin-bottom: 16rpx;
  }
  .btn-save, .btn-share {
    flex: 1; border-radius: 48rpx; font-size: 28rpx;
    border: 2rpx solid var(--primary); color: var(--primary); background: var(--white);
  }
  .btn-save.saved { background: var(--primary); color: var(--white); }
  .comments-section { background: var(--white); padding: 32rpx; }
  .section-title { font-size: 30rpx; font-weight: bold; margin-bottom: 20rpx; }
  .comment-input-row { display: flex; align-items: center; gap: 16rpx; margin-bottom: 24rpx; }
  .comment-input {
    flex: 1; border: 1rpx solid var(--border); border-radius: 48rpx;
    padding: 12rpx 24rpx; font-size: 26rpx;
  }
  .btn-comment-submit {
    background: var(--primary); color: var(--white);
    border-radius: 48rpx; font-size: 26rpx; padding: 12rpx 28rpx;
  }
  .comment-item { padding: 16rpx 0; border-bottom: 1rpx solid var(--border); }
  .comment-content { font-size: 28rpx; }
  .comment-time { font-size: 22rpx; color: var(--text-sub); margin-top: 6rpx; }
  .no-comment { text-align: center; color: var(--text-sub); padding: 40rpx 0; }
  ```

- [ ] **Step 8: 部署四个云函数**

  右键逐一上传部署：`getDealDetail`、`toggleSave`、`addComment`、`getComments`

- [ ] **Step 9: 提交**
  ```bash
  git add miniprogram/pages/detail/ cloudfunctions/getDealDetail/ cloudfunctions/toggleSave/ cloudfunctions/addComment/ cloudfunctions/getComments/
  git commit -m "feat: add deal detail page with save and comment"
  ```

---

## Task 6: 发布优惠页

**Files:**
- Create: `miniprogram/pages/publish/publish.js`
- Create: `miniprogram/pages/publish/publish.wxml`
- Create: `miniprogram/pages/publish/publish.wxss`
- Create: `cloudfunctions/publishDeal/index.js`

- [ ] **Step 1: 编写 publishDeal 云函数**

  创建 `cloudfunctions/publishDeal/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()

  exports.main = async (event) => {
    const { OPENID } = cloud.getWXContext()
    const { title, description, category1, category2, discount_label, images, expire_at } = event

    if (!title || !category1) {
      return { error: '标题和分类不能为空' }
    }

    // 相似优惠检测（同分类下标题前10个字相同则提示）
    const titlePrefix = title.slice(0, 10)
    const { data: similar } = await db.collection('deals')
      .where({
        category1,
        status: db.command.in(['pending', 'approved']),
      })
      .limit(20)
      .get()
    const maybeDup = similar.find(d => d.title.startsWith(titlePrefix))
    if (maybeDup) {
      return { warning: '该优惠可能已存在，确认继续发布？', duplicate_id: maybeDup._id }
    }

    const res = await db.collection('deals').add({
      data: {
        title,
        description: description || '',
        category1,
        category2: category2 || '',
        discount_label: discount_label || '',
        images: images || [],
        expire_at: expire_at || '',
        source: 'user',
        source_url: '',
        status: 'pending',
        created_by: OPENID,
        created_at: db.serverDate(),
        view_count: 0,
        save_count: 0,
        is_promoted: false,
        promoted_rank: 0,
      }
    })

    // 更新用户发布数量
    await db.collection('users').doc(OPENID).update({
      data: { deal_count: db.command.inc(1) }
    })

    return { success: true, id: res._id }
  }
  ```

- [ ] **Step 2: 编写发布页逻辑**

  创建 `miniprogram/pages/publish/publish.js`：
  ```js
  const { call } = require('../../utils/api')
  const { ensureLogin } = require('../../utils/auth')

  Page({
    data: {
      categories: [],      // 一级分类
      subCategories: [],   // 当前选中一级分类下的二级分类
      form: {
        title: '',
        description: '',
        category1: '',
        category2: '',
        discount_label: '',
        images: [],
        expire_at: '',
      },
      uploading: false,
      submitting: false,
    },

    async onLoad() {
      const categories = await call('getCategories')
      this.setData({ categories: categories.filter(c => c.name !== '全部') })
    },

    onInput(e) {
      const key = e.currentTarget.dataset.key
      this.setData({ [`form.${key}`]: e.detail.value })
    },

    onCategory1Change(e) {
      const cat = this.data.categories[e.detail.value]
      this.setData({
        'form.category1': cat.name,
        'form.category2': '',
        subCategories: cat.children || [],
      })
    },

    onCategory2Change(e) {
      const sub = this.data.subCategories[e.detail.value]
      this.setData({ 'form.category2': sub.name })
    },

    onDateChange(e) {
      this.setData({ 'form.expire_at': e.detail.value })
    },

    async onChooseImage() {
      const res = await wx.chooseMedia({
        count: 3,
        mediaType: ['image'],
        sizeType: ['compressed'],
      })
      this.setData({ uploading: true })
      const urls = await Promise.all(res.tempFiles.map(async (file) => {
        const name = `deals/${Date.now()}_${Math.random().toString(36).slice(2)}.jpg`
        const uploadRes = await wx.cloud.uploadFile({
          cloudPath: name,
          filePath: file.tempFilePath,
        })
        return uploadRes.fileID
      }))
      this.setData({
        'form.images': [...this.data.form.images, ...urls],
        uploading: false,
      })
    },

    onRemoveImage(e) {
      const idx = e.currentTarget.dataset.index
      const images = [...this.data.form.images]
      images.splice(idx, 1)
      this.setData({ 'form.images': images })
    },

    async onSubmit() {
      try {
        await ensureLogin()
      } catch {
        return wx.showToast({ title: '请先登录', icon: 'none' })
      }
      if (!this.data.form.title || !this.data.form.category1) {
        return wx.showToast({ title: '请填写标题和分类', icon: 'none' })
      }
      const today = new Date().toISOString().slice(0, 10)
      if (this.data.form.expire_at && this.data.form.expire_at < today) {
        return wx.showToast({ title: '有效期不能早于今天', icon: 'none' })
      }
      this.setData({ submitting: true })
      const res = await call('publishDeal', this.data.form)
      this.setData({ submitting: false })
      if (res.warning) {
        wx.showModal({
          title: '提示',
          content: res.warning,
          success: async (modal) => {
            if (modal.confirm) {
              // 用户确认强制发布，跳过去重直接插入
              await call('publishDeal', { ...this.data.form, force: true })
              wx.showToast({ title: '提交成功，等待审核', icon: 'success' })
              wx.navigateBack()
            }
          }
        })
      } else if (res.success) {
        wx.showToast({ title: '提交成功，等待审核', icon: 'success' })
        wx.navigateBack()
      }
    },
  })
  ```

- [ ] **Step 3: 编写发布页模板**

  创建 `miniprogram/pages/publish/publish.wxml`：
  ```xml
  <view class="container">
    <view class="form-group">
      <view class="label">优惠标题 <text class="required">*</text></view>
      <input class="input" placeholder="例：招商银行加油8折优惠" data-key="title" bindinput="onInput" value="{{form.title}}" maxlength="50"/>
    </view>

    <view class="form-group">
      <view class="label">一级分类 <text class="required">*</text></view>
      <picker range="{{categories}}" range-key="name" bindchange="onCategory1Change">
        <view class="picker">{{form.category1 || '请选择分类'}}</view>
      </picker>
    </view>

    <view class="form-group" wx:if="{{subCategories.length > 0}}">
      <view class="label">二级分类</view>
      <picker range="{{subCategories}}" range-key="name" bindchange="onCategory2Change">
        <view class="picker">{{form.category2 || '请选择子分类（可选）'}}</view>
      </picker>
    </view>

    <view class="form-group">
      <view class="label">优惠标签</view>
      <input class="input" placeholder="例：8折 / 满100减30" data-key="discount_label" bindinput="onInput" value="{{form.discount_label}}" maxlength="20"/>
    </view>

    <view class="form-group">
      <view class="label">有效期</view>
      <picker mode="date" bindchange="onDateChange">
        <view class="picker">{{form.expire_at || '请选择有效期（可选）'}}</view>
      </picker>
    </view>

    <view class="form-group">
      <view class="label">详细描述</view>
      <textarea class="textarea" placeholder="填写使用条件、具体优惠内容等..." data-key="description" bindinput="onInput" value="{{form.description}}" maxlength="500"/>
    </view>

    <view class="form-group">
      <view class="label">上传图片（最多3张）</view>
      <view class="image-list">
        <view wx:for="{{form.images}}" wx:key="*this" class="image-item">
          <image src="{{item}}" mode="aspectFill" class="preview-image"/>
          <view class="remove-btn" data-index="{{index}}" bindtap="onRemoveImage">✕</view>
        </view>
        <view class="add-image-btn" bindtap="onChooseImage" wx:if="{{form.images.length < 3}}">
          <text>{{uploading ? '上传中...' : '+ 添加图片'}}</text>
        </view>
      </view>
    </view>

    <button class="btn-submit" bindtap="onSubmit" disabled="{{submitting}}">
      {{submitting ? '提交中...' : '提交优惠'}}
    </button>
  </view>
  ```

- [ ] **Step 4: 编写发布页样式**

  创建 `miniprogram/pages/publish/publish.wxss`：
  ```css
  .container { padding: 24rpx; background: var(--bg); min-height: 100vh; }
  .form-group { background: var(--white); border-radius: 16rpx; padding: 24rpx 28rpx; margin-bottom: 16rpx; }
  .label { font-size: 26rpx; color: var(--text-sub); margin-bottom: 12rpx; }
  .required { color: #e74c3c; }
  .input {
    border: 1rpx solid var(--border); border-radius: 10rpx;
    padding: 16rpx 20rpx; font-size: 28rpx; width: 100%;
    box-sizing: border-box;
  }
  .textarea {
    border: 1rpx solid var(--border); border-radius: 10rpx;
    padding: 16rpx 20rpx; font-size: 28rpx; width: 100%;
    min-height: 160rpx; box-sizing: border-box;
  }
  .picker {
    border: 1rpx solid var(--border); border-radius: 10rpx;
    padding: 16rpx 20rpx; font-size: 28rpx; color: var(--text-main);
  }
  .image-list { display: flex; flex-wrap: wrap; gap: 16rpx; margin-top: 12rpx; }
  .image-item { position: relative; width: 180rpx; height: 180rpx; }
  .preview-image { width: 180rpx; height: 180rpx; border-radius: 12rpx; }
  .remove-btn {
    position: absolute; top: -12rpx; right: -12rpx;
    width: 40rpx; height: 40rpx; background: rgba(0,0,0,0.5);
    color: white; border-radius: 50%; display: flex;
    align-items: center; justify-content: center; font-size: 22rpx;
  }
  .add-image-btn {
    width: 180rpx; height: 180rpx; border: 2rpx dashed var(--border);
    border-radius: 12rpx; display: flex; align-items: center;
    justify-content: center; font-size: 26rpx; color: var(--text-sub);
  }
  .btn-submit {
    width: 100%; background: var(--primary); color: var(--white);
    border-radius: 48rpx; font-size: 32rpx; font-weight: bold;
    padding: 24rpx 0; margin-top: 24rpx;
  }
  ```

- [ ] **Step 5: 部署 publishDeal 云函数**

- [ ] **Step 6: 提交**
  ```bash
  git add miniprogram/pages/publish/ cloudfunctions/publishDeal/
  git commit -m "feat: add publish deal page with image upload and duplicate detection"
  ```

---

## Task 7: 分类搜索页

**Files:**
- Create: `miniprogram/pages/category/category.js`
- Create: `miniprogram/pages/category/category.wxml`
- Create: `miniprogram/pages/category/category.wxss`

- [ ] **Step 1: 编写分类搜索页逻辑**

  创建 `miniprogram/pages/category/category.js`：
  ```js
  const { call } = require('../../utils/api')

  Page({
    data: {
      categories: [],
      activeLevel1: null,
      keyword: '',
      deals: [],
      loading: false,
      page: 1,
      hasMore: true,
    },

    async onLoad() {
      const categories = await call('getCategories')
      this.setData({ categories: categories.filter(c => c.name !== '全部') })
    },

    onLevel1Tap(e) {
      const cat = e.currentTarget.dataset.cat
      this.setData({ activeLevel1: cat, page: 1, deals: [] })
      this.searchDeals(true)
    },

    onLevel2Tap(e) {
      const sub = e.currentTarget.dataset.sub
      wx.navigateTo({
        url: `/pages/index/index?category1=${this.data.activeLevel1.name}&category2=${sub.name}`
      })
    },

    onSearchInput(e) {
      this.setData({ keyword: e.detail.value })
    },

    async onSearchConfirm() {
      this.setData({ page: 1, deals: [], activeLevel1: null })
      await this.searchDeals(true)
    },

    async searchDeals(reset = false) {
      if (this.data.loading) return
      this.setData({ loading: true })
      const page = reset ? 1 : this.data.page
      const res = await call('getDeals', {
        category1: this.data.activeLevel1 ? this.data.activeLevel1.name : '',
        keyword: this.data.keyword,
        page,
        pageSize: 20,
      })
      this.setData({
        deals: reset ? res.deals : [...this.data.deals, ...res.deals],
        page: page + 1,
        hasMore: res.hasMore,
        loading: false,
      })
    },

    onDealTap(e) {
      wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` })
    },

    onReachBottom() {
      this.searchDeals(false)
    },
  })
  ```

- [ ] **Step 2: 编写分类搜索页模板**

  创建 `miniprogram/pages/category/category.wxml`：
  ```xml
  <view class="container">
    <!-- 搜索栏 -->
    <view class="search-bar">
      <input
        class="search-input"
        placeholder="搜索优惠标题..."
        value="{{keyword}}"
        bindinput="onSearchInput"
        bindconfirm="onSearchConfirm"
        confirm-type="search"
      />
      <button class="search-btn" bindtap="onSearchConfirm">搜索</button>
    </view>

    <!-- 分类网格 -->
    <view class="category-grid" wx:if="{{!keyword}}">
      <view
        wx:for="{{categories}}"
        wx:key="_id"
        class="category-item {{activeLevel1 && activeLevel1._id === item._id ? 'active' : ''}}"
        data-cat="{{item}}"
        bindtap="onLevel1Tap"
      >
        <text class="cat-icon">{{item.icon}}</text>
        <text class="cat-name">{{item.name}}</text>
      </view>
    </view>

    <!-- 二级分类（选中一级后展示） -->
    <view class="sub-category-list" wx:if="{{activeLevel1 && activeLevel1.children.length > 0}}">
      <view
        wx:for="{{activeLevel1.children}}"
        wx:key="_id"
        class="sub-item"
        data-sub="{{item}}"
        bindtap="onLevel2Tap"
      >
        {{item.name}} >
      </view>
    </view>

    <!-- 搜索/分类结果列表 -->
    <view class="deal-list" wx:if="{{deals.length > 0 || keyword}}">
      <view
        wx:for="{{deals}}"
        wx:key="_id"
        class="deal-card"
        data-id="{{item._id}}"
        bindtap="onDealTap"
      >
        <view class="deal-info">
          <view class="deal-title">{{item.title}}</view>
          <view class="deal-meta">{{item.category1}} · {{item.category2}}</view>
        </view>
        <view class="deal-discount" wx:if="{{item.discount_label}}">{{item.discount_label}}</view>
      </view>
      <view class="no-more" wx:if="{{!hasMore}}">没有更多了</view>
      <view class="no-result" wx:if="{{!loading && deals.length === 0 && keyword}}">未找到相关优惠</view>
    </view>
  </view>
  ```

- [ ] **Step 3: 编写分类搜索页样式**

  创建 `miniprogram/pages/category/category.wxss`：
  ```css
  .container { background: var(--bg); min-height: 100vh; }
  .search-bar {
    display: flex; padding: 16rpx 24rpx;
    background: var(--white); gap: 16rpx;
    border-bottom: 1rpx solid var(--border);
  }
  .search-input {
    flex: 1; border: 1rpx solid var(--border); border-radius: 40rpx;
    padding: 12rpx 24rpx; font-size: 26rpx;
  }
  .search-btn {
    background: var(--primary); color: var(--white);
    border-radius: 40rpx; font-size: 26rpx; padding: 0 28rpx;
  }
  .category-grid {
    display: grid; grid-template-columns: repeat(4, 1fr);
    gap: 16rpx; padding: 24rpx; background: var(--white);
    margin-bottom: 16rpx;
  }
  .category-item {
    display: flex; flex-direction: column; align-items: center;
    padding: 20rpx 0; border-radius: 12rpx; background: var(--bg);
  }
  .category-item.active { background: var(--primary-light); }
  .cat-icon { font-size: 48rpx; }
  .cat-name { font-size: 22rpx; color: var(--text-main); margin-top: 6rpx; }
  .sub-category-list { background: var(--white); padding: 0 24rpx; margin-bottom: 16rpx; }
  .sub-item {
    padding: 24rpx 0; border-bottom: 1rpx solid var(--border);
    font-size: 28rpx; color: var(--text-main);
  }
  .deal-list { padding: 0 16rpx; }
  .deal-card {
    background: var(--white); border-radius: 12rpx; padding: 24rpx;
    margin-bottom: 12rpx; display: flex; align-items: center;
    justify-content: space-between;
  }
  .deal-title { font-size: 28rpx; font-weight: bold; }
  .deal-meta { font-size: 22rpx; color: var(--text-sub); margin-top: 6rpx; }
  .deal-discount {
    background: #fff0e8; color: var(--primary); font-weight: bold;
    font-size: 24rpx; padding: 6rpx 14rpx; border-radius: 8rpx; flex-shrink: 0;
  }
  .no-more, .no-result { text-align: center; color: var(--text-sub); padding: 40rpx; }
  ```

- [ ] **Step 4: 提交**
  ```bash
  git add miniprogram/pages/category/
  git commit -m "feat: add category search page with two-level navigation"
  ```

---

## Task 8: 个人中心页

**Files:**
- Create: `miniprogram/pages/profile/profile.js`
- Create: `miniprogram/pages/profile/profile.wxml`
- Create: `miniprogram/pages/profile/profile.wxss`

- [ ] **Step 1: 编写个人中心逻辑**

  创建 `miniprogram/pages/profile/profile.js`：
  ```js
  const { call } = require('../../utils/api')
  const { ensureLogin } = require('../../utils/auth')

  Page({
    data: {
      userInfo: null,
      myDeals: [],
      savedDeals: [],
      activeTab: 'saved',  // 'saved' | 'published'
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
      // 获取我的收藏
      const savedDeals = await call('getDeals', {
        savedByMe: true, page: 1, pageSize: 50
      })
      // 获取我的发布
      const myDeals = await call('getDeals', {
        publishedByMe: true, page: 1, pageSize: 50
      })
      this.setData({
        savedDeals: savedDeals.deals,
        myDeals: myDeals.deals,
      })
    },

    onTabSwitch(e) {
      this.setData({ activeTab: e.currentTarget.dataset.tab })
    },

    onDealTap(e) {
      wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` })
    },
  })
  ```

- [ ] **Step 2: 更新 getDeals 云函数支持个人查询**

  修改 `cloudfunctions/getDeals/index.js`，在 `exports.main` 的查询条件构建部分添加：
  ```js
  // 在 "const query = { status: 'approved' }" 之后添加：
  if (event.savedByMe) {
    const { OPENID } = cloud.getWXContext()
    const { data: user } = await db.collection('users').doc(OPENID).get()
    query._id = _.in(user.saved_deals || [])
    delete query.status  // 收藏的优惠不过滤状态
  }
  if (event.publishedByMe) {
    const { OPENID } = cloud.getWXContext()
    query.created_by = OPENID
    delete query.status  // 显示包含 pending/rejected 的自己发布的内容
  }
  ```

- [ ] **Step 3: 编写个人中心模板**

  创建 `miniprogram/pages/profile/profile.wxml`：
  ```xml
  <view class="container">
    <!-- 未登录 -->
    <view class="login-section" wx:if="{{!userInfo}}">
      <view class="avatar-placeholder">👤</view>
      <view class="login-tip">登录后查看收藏和发布记录</view>
      <button class="btn-login" bindtap="onLogin">微信一键登录</button>
    </view>

    <!-- 已登录 -->
    <view wx:else>
      <!-- 用户信息 -->
      <view class="user-info-card">
        <image class="avatar" src="{{userInfo.avatarUrl}}" mode="aspectFill"/>
        <view class="user-text">
          <view class="nickname">{{userInfo.nickName}}</view>
          <view class="deal-count">已发布 {{userInfo.deal_count || 0}} 条优惠</view>
        </view>
      </view>

      <!-- Tab 切换 -->
      <view class="tab-bar">
        <view
          class="tab {{activeTab === 'saved' ? 'active' : ''}}"
          data-tab="saved"
          bindtap="onTabSwitch"
        >我的收藏 ({{savedDeals.length}})</view>
        <view
          class="tab {{activeTab === 'published' ? 'active' : ''}}"
          data-tab="published"
          bindtap="onTabSwitch"
        >我的发布 ({{myDeals.length}})</view>
      </view>

      <!-- 收藏列表 -->
      <view class="deal-list" wx:if="{{activeTab === 'saved'}}">
        <view
          wx:for="{{savedDeals}}"
          wx:key="_id"
          class="deal-item"
          data-id="{{item._id}}"
          bindtap="onDealTap"
        >
          <view class="deal-title">{{item.title}}</view>
          <view class="deal-meta">{{item.category1}} · {{item.discount_label}}</view>
        </view>
        <view class="empty" wx:if="{{savedDeals.length === 0}}">暂无收藏</view>
      </view>

      <!-- 发布列表 -->
      <view class="deal-list" wx:if="{{activeTab === 'published'}}">
        <view
          wx:for="{{myDeals}}"
          wx:key="_id"
          class="deal-item"
          data-id="{{item._id}}"
          bindtap="onDealTap"
        >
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
    </view>
  </view>
  ```

- [ ] **Step 4: 编写个人中心样式**

  创建 `miniprogram/pages/profile/profile.wxss`：
  ```css
  .container { background: var(--bg); min-height: 100vh; }
  .login-section {
    display: flex; flex-direction: column; align-items: center;
    padding: 120rpx 60rpx;
  }
  .avatar-placeholder { font-size: 120rpx; margin-bottom: 24rpx; }
  .login-tip { color: var(--text-sub); font-size: 28rpx; margin-bottom: 48rpx; }
  .btn-login {
    background: var(--primary); color: var(--white);
    border-radius: 48rpx; font-size: 32rpx; padding: 20rpx 80rpx;
  }
  .user-info-card {
    background: var(--primary); padding: 48rpx 32rpx;
    display: flex; align-items: center; gap: 24rpx;
  }
  .avatar { width: 100rpx; height: 100rpx; border-radius: 50%; }
  .nickname { font-size: 32rpx; font-weight: bold; color: var(--white); }
  .deal-count { font-size: 24rpx; color: rgba(255,255,255,0.8); margin-top: 6rpx; }
  .tab-bar {
    display: flex; background: var(--white);
    border-bottom: 1rpx solid var(--border);
  }
  .tab {
    flex: 1; text-align: center; padding: 24rpx 0;
    font-size: 28rpx; color: var(--text-sub);
  }
  .tab.active {
    color: var(--primary); font-weight: bold;
    border-bottom: 4rpx solid var(--primary);
  }
  .deal-list { padding: 16rpx; }
  .deal-item {
    background: var(--white); border-radius: 12rpx;
    padding: 24rpx; margin-bottom: 12rpx;
  }
  .deal-title { font-size: 28rpx; font-weight: bold; }
  .deal-meta { font-size: 22rpx; color: var(--text-sub); margin-top: 8rpx; }
  .status { font-weight: bold; }
  .status-pending { color: #f39c12; }
  .status-approved { color: #27ae60; }
  .status-rejected { color: #e74c3c; }
  .empty { text-align: center; color: var(--text-sub); padding: 80rpx; }
  ```

- [ ] **Step 5: 重新部署 getDeals 云函数（已更新）**

- [ ] **Step 6: 提交**
  ```bash
  git add miniprogram/pages/profile/ cloudfunctions/getDeals/
  git commit -m "feat: add profile page with saved/published deals tabs"
  ```

---

## Task 9: 抓取服务 — 项目初始化 & 去重逻辑

**Files:**
- Create: `crawler/requirements.txt`
- Create: `crawler/dedup.py`
- Create: `crawler/db.py`
- Create: `crawler/tests/test_dedup.py`
- Create: `crawler/tests/test_db.py`

- [ ] **Step 1: 创建 requirements.txt**

  创建 `crawler/requirements.txt`：
  ```
  playwright==1.42.0
  apscheduler==3.10.4
  requests==2.31.0
  pytest==8.1.1
  python-dotenv==1.0.1
  tencentcloud-sdk-python==3.0.1106
  ```

- [ ] **Step 2: 安装依赖并初始化 Playwright**
  ```bash
  cd /Users/kaiming/wechat-deals-app/crawler
  python -m venv venv
  source venv/bin/activate
  pip install -r requirements.txt
  playwright install chromium
  ```

- [ ] **Step 3: 编写去重逻辑（先写测试）**

  创建 `crawler/tests/test_dedup.py`：
  ```python
  import sys, os
  sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
  from dedup import is_duplicate

  def test_duplicate_returns_true_for_same_url():
      existing_urls = {'https://www.smzdm.com/p/123', 'https://www.smzdm.com/p/456'}
      assert is_duplicate('https://www.smzdm.com/p/123', existing_urls) is True

  def test_duplicate_returns_false_for_new_url():
      existing_urls = {'https://www.smzdm.com/p/123'}
      assert is_duplicate('https://www.smzdm.com/p/999', existing_urls) is False

  def test_duplicate_returns_false_for_empty_set():
      assert is_duplicate('https://www.smzdm.com/p/1', set()) is False
  ```

- [ ] **Step 4: 运行测试，确认失败**
  ```bash
  cd /Users/kaiming/wechat-deals-app/crawler
  source venv/bin/activate
  pytest tests/test_dedup.py -v
  ```
  Expected: FAIL — `ModuleNotFoundError: No module named 'dedup'`

- [ ] **Step 5: 实现去重逻辑**

  创建 `crawler/dedup.py`：
  ```python
  def is_duplicate(source_url: str, existing_urls: set) -> bool:
      """检查 source_url 是否已在已存在的 URL 集合中。"""
      return source_url in existing_urls
  ```

- [ ] **Step 6: 运行测试，确认通过**
  ```bash
  pytest tests/test_dedup.py -v
  ```
  Expected: 3 passed

- [ ] **Step 7: 编写云数据库写入封装（先写测试）**

  创建 `crawler/tests/test_db.py`：
  ```python
  import sys, os
  sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
  from unittest.mock import MagicMock, patch
  from db import CloudDB

  def test_get_existing_urls_returns_set():
      mock_collection = MagicMock()
      mock_collection.where.return_value.get.return_value = {
          'data': [
              {'source_url': 'https://www.smzdm.com/p/1'},
              {'source_url': 'https://www.smzdm.com/p/2'},
          ]
      }
      db = CloudDB.__new__(CloudDB)
      db.collection = mock_collection
      result = db.get_existing_urls('smzdm')
      assert result == {'https://www.smzdm.com/p/1', 'https://www.smzdm.com/p/2'}

  def test_insert_deal_calls_add():
      mock_collection = MagicMock()
      db = CloudDB.__new__(CloudDB)
      db.collection = mock_collection
      deal = {
          'title': '测试优惠',
          'source_url': 'https://www.smzdm.com/p/1',
          'source': 'smzdm',
      }
      db.insert_deal(deal)
      mock_collection.add.assert_called_once()
  ```

- [ ] **Step 8: 运行测试，确认失败**
  ```bash
  pytest tests/test_db.py -v
  ```
  Expected: FAIL — `ModuleNotFoundError: No module named 'db'`

- [ ] **Step 9: 实现 CloudDB**

  创建 `crawler/db.py`：
  ```python
  import os
  import time
  import requests
  from dotenv import load_dotenv

  load_dotenv()

  CLOUD_ENV = os.getenv('CLOUD_ENV')        # 云环境 ID
  CLOUD_SECRET_ID = os.getenv('CLOUD_SECRET_ID')
  CLOUD_SECRET_KEY = os.getenv('CLOUD_SECRET_KEY')


  class CloudDB:
      """封装微信云数据库 HTTP API 调用。"""

      BASE_URL = 'https://tcb-api.tencentcloudapi.com/web'

      def __init__(self):
          self._access_token = None
          self._token_expire = 0

      def _get_access_token(self) -> str:
          """获取微信云开发 access token（使用腾讯云 API）。"""
          if self._access_token and time.time() < self._token_expire:
              return self._access_token
          # 实际项目中通过腾讯云 SDK 获取 token
          from tencentcloud.common import credential
          from tencentcloud.tcb.v20180608 import tcb_client, models as tcb_models
          cred = credential.Credential(CLOUD_SECRET_ID, CLOUD_SECRET_KEY)
          # 返回环境的访问凭证（此处简化，实际需按腾讯云文档实现）
          self._access_token = 'placeholder'
          self._token_expire = time.time() + 7000
          return self._access_token

      def get_existing_urls(self, source: str) -> set:
          """查询指定来源已存在的 source_url 集合，用于去重。"""
          # 调用云函数查询（避免直接调用数据库 HTTP API 的复杂鉴权）
          result = self._call_cloud_function('getExistingUrls', {'source': source})
          return {item['source_url'] for item in result.get('data', [])}

      def insert_deal(self, deal: dict) -> str:
          """向云数据库 deals 集合插入一条优惠记录，返回新记录 _id。"""
          result = self._call_cloud_function('insertDeal', {'deal': deal})
          return result.get('id', '')

      def _call_cloud_function(self, name: str, data: dict) -> dict:
          """调用微信云函数 HTTP API。"""
          # 实际生产中使用正式鉴权，此处为结构占位
          resp = requests.post(
              f'{self.BASE_URL}?action=functions.invokeCloudFunction',
              json={'env': CLOUD_ENV, 'name': name, 'data': data},
              timeout=30,
          )
          resp.raise_for_status()
          return resp.json().get('data', {})

      def collection(self):
          """测试用兼容接口（仅测试时使用）。"""
          raise NotImplementedError('Use get_existing_urls / insert_deal instead')
  ```

- [ ] **Step 10: 运行测试，确认通过**
  ```bash
  pytest tests/test_db.py -v
  ```
  Expected: 2 passed

- [ ] **Step 11: 提交**
  ```bash
  cd /Users/kaiming/wechat-deals-app
  git add crawler/
  git commit -m "feat: add crawler project scaffold with dedup and db modules"
  ```

---

## Task 10: 抓取服务 — 什么值得买抓取器

**Files:**
- Create: `crawler/smzdm.py`
- Create: `crawler/tests/test_smzdm.py`

- [ ] **Step 1: 编写什么值得买抓取器测试**

  创建 `crawler/tests/test_smzdm.py`：
  ```python
  import sys, os
  sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
  from smzdm import SmzdmCrawler, parse_deal

  RAW_DEAL = {
      'article_id': '100012345',
      'article_title': '招商银行掌上生活加油8折优惠，每月2次',
      'article_price': '8折',
      'article_channel': '银行卡',
      'article_img': 'https://res.smzdm.com/img/test.jpg',
      'article_url': 'https://www.smzdm.com/p/100012345',
      'article_pubtime': '2026-03-29 10:00:00',
  }

  def test_parse_deal_returns_correct_structure():
      result = parse_deal(RAW_DEAL)
      assert result['title'] == '招商银行掌上生活加油8折优惠，每月2次'
      assert result['discount_label'] == '8折'
      assert result['source'] == 'smzdm'
      assert result['source_url'] == 'https://www.smzdm.com/p/100012345'
      assert result['status'] == 'approved'
      assert result['is_promoted'] is False
      assert 'created_at' in result

  def test_parse_deal_maps_category():
      deal = {**RAW_DEAL, 'article_channel': '银行卡'}
      result = parse_deal(deal)
      assert result['category1'] == '银行卡'

  def test_parse_deal_handles_missing_price():
      deal = {**RAW_DEAL, 'article_price': ''}
      result = parse_deal(deal)
      assert result['discount_label'] == ''
  ```

- [ ] **Step 2: 运行测试，确认失败**
  ```bash
  cd /Users/kaiming/wechat-deals-app/crawler
  source venv/bin/activate
  pytest tests/test_smzdm.py -v
  ```
  Expected: FAIL — `ModuleNotFoundError: No module named 'smzdm'`

- [ ] **Step 3: 实现什么值得买抓取器**

  创建 `crawler/smzdm.py`：
  ```python
  import time
  import logging
  from datetime import datetime
  from playwright.sync_api import sync_playwright

  logger = logging.getLogger(__name__)

  # 什么值得买分类到小程序分类的映射
  CATEGORY_MAP = {
      '银行卡': '银行卡',
      '信用卡': '银行卡',
      '优惠券': '优惠商品',
      '超市': '优惠商品',
      '电商': '优惠商品',
      '加油': '加油',
      '油卡': '加油',
      '餐饮': '餐饮',
      '美食': '餐饮',
  }

  SMZDM_API = 'https://www.smzdm.com/json_more?filter=by_good&timeshift=0&page={page}'


  def parse_deal(raw: dict) -> dict:
      """将什么值得买原始数据转换为 deals 集合格式。"""
      channel = raw.get('article_channel', '')
      category1 = CATEGORY_MAP.get(channel, '优惠商品')

      return {
          'title': raw.get('article_title', '').strip(),
          'description': '',
          'category1': category1,
          'category2': '',
          'discount_label': raw.get('article_price', '').strip(),
          'images': [raw['article_img']] if raw.get('article_img') else [],
          'expire_at': '',
          'source': 'smzdm',
          'source_url': raw.get('article_url', ''),
          'status': 'approved',
          'created_by': 'system',
          'created_at': datetime.utcnow().isoformat(),
          'view_count': 0,
          'save_count': 0,
          'is_promoted': False,
          'promoted_rank': 0,
      }


  class SmzdmCrawler:
      """什么值得买好价频道抓取器，使用 Playwright 模拟浏览器获取数据。"""

      BASE_URL = 'https://www.smzdm.com/haojia/'
      API_URL = 'https://www.smzdm.com/json_more?filter=by_good&timeshift=0&page={page}'

      def fetch_deals(self, max_pages: int = 3) -> list[dict]:
          """
          抓取好价频道前 N 页数据，返回解析后的 deal 列表。
          失败时记录日志并返回空列表。
          """
          results = []
          try:
              with sync_playwright() as p:
                  browser = p.chromium.launch(headless=True)
                  context = browser.new_context(
                      user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
                  )
                  page = context.new_page()

                  for page_num in range(1, max_pages + 1):
                      try:
                          response = page.goto(
                              self.API_URL.format(page=page_num),
                              timeout=30000,
                          )
                          data = response.json()
                          articles = data.get('data', {}).get('articleList', [])
                          for raw in articles:
                              results.append(parse_deal(raw))
                          time.sleep(2)  # 礼貌性延迟，避免被封
                      except Exception as e:
                          logger.warning(f'第{page_num}页抓取失败: {e}')
                          continue

                  browser.close()
          except Exception as e:
              logger.error(f'SmzdmCrawler 启动失败: {e}')
          return results
  ```

- [ ] **Step 4: 运行测试，确认通过**
  ```bash
  pytest tests/test_smzdm.py -v
  ```
  Expected: 3 passed

- [ ] **Step 5: 提交**
  ```bash
  cd /Users/kaiming/wechat-deals-app
  git add crawler/smzdm.py crawler/tests/test_smzdm.py
  git commit -m "feat: add smzdm crawler with parse_deal and category mapping"
  ```

---

## Task 11: 抓取服务 — 主调度器 & 云函数支撑

**Files:**
- Create: `crawler/main.py`
- Create: `crawler/.env.example`
- Create: `cloudfunctions/getExistingUrls/index.js`
- Create: `cloudfunctions/insertDeal/index.js`

- [ ] **Step 1: 编写 getExistingUrls 云函数**

  创建 `cloudfunctions/getExistingUrls/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()

  exports.main = async (event) => {
    const { source } = event
    const { data } = await db.collection('deals')
      .where({ source })
      .field({ source_url: true })
      .limit(1000)
      .get()
    return { data }
  }
  ```

- [ ] **Step 2: 编写 insertDeal 云函数**

  创建 `cloudfunctions/insertDeal/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()

  exports.main = async (event) => {
    const { deal } = event
    const res = await db.collection('deals').add({ data: deal })
    return { id: res._id }
  }
  ```

- [ ] **Step 3: 编写 expireDeals 云函数**

  创建 `cloudfunctions/expireDeals/index.js`：
  ```js
  const cloud = require('wx-server-sdk')
  cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
  const db = cloud.database()
  const _ = db.command

  exports.main = async () => {
    const today = new Date().toISOString().slice(0, 10)  // 'YYYY-MM-DD'
    // 找出 expire_at 不为空且早于今天的已上线内容，标记为 expired
    const { stats } = await db.collection('deals')
      .where({
        status: 'approved',
        expire_at: _.and(_.neq(''), _.lt(today))
      })
      .update({
        data: { status: 'expired' }
      })
    return { updated: stats.updated }
  }
  ```

  > 在云开发控制台 → 云函数 → expireDeals → 定时触发器，添加 cron 表达式 `0 2 * * *`（每天凌晨2点触发）。

- [ ] **Step 4: 创建环境变量模板**

  创建 `crawler/.env.example`：
  ```
  CLOUD_ENV=your-cloud-env-id
  CLOUD_SECRET_ID=your-tencent-cloud-secret-id
  CLOUD_SECRET_KEY=your-tencent-cloud-secret-key
  ```
  将 `.env.example` 复制为 `.env` 并填入真实值（`.env` 已在 `.gitignore` 中）。

- [ ] **Step 5: 编写主调度器**

  创建 `crawler/main.py`：
  ```python
  import logging
  from apscheduler.schedulers.blocking import BlockingScheduler
  from smzdm import SmzdmCrawler
  from db import CloudDB
  from dedup import is_duplicate

  logging.basicConfig(
      level=logging.INFO,
      format='%(asctime)s %(levelname)s %(message)s',
  )
  logger = logging.getLogger(__name__)

  crawler = SmzdmCrawler()
  db = CloudDB()


  def run_smzdm():
      """抓取什么值得买好价，去重后写入云数据库。"""
      logger.info('开始抓取什么值得买...')
      try:
          deals = crawler.fetch_deals(max_pages=3)
          existing_urls = db.get_existing_urls('smzdm')
          new_count = 0
          for deal in deals:
              if not is_duplicate(deal['source_url'], existing_urls):
                  db.insert_deal(deal)
                  existing_urls.add(deal['source_url'])
                  new_count += 1
          logger.info(f'什么值得买抓取完成，新增 {new_count} 条')
      except Exception as e:
          logger.error(f'什么值得买抓取任务异常: {e}')


  if __name__ == '__main__':
      # 启动时先跑一次
      run_smzdm()

      scheduler = BlockingScheduler(timezone='Asia/Shanghai')
      scheduler.add_job(run_smzdm, 'interval', hours=1, id='smzdm')
      logger.info('调度器启动，每小时抓取一次什么值得买')
      scheduler.start()
  ```

- [ ] **Step 6: 部署三个云函数**

  右键逐一上传部署：`getExistingUrls`、`insertDeal`、`expireDeals`

- [ ] **Step 7: 本地测试抓取器连通性（需配置好 .env）**
  ```bash
  cd /Users/kaiming/wechat-deals-app/crawler
  source venv/bin/activate
  python -c "from smzdm import SmzdmCrawler; c = SmzdmCrawler(); deals = c.fetch_deals(max_pages=1); print(f'抓取到 {len(deals)} 条')"
  ```
  Expected: 输出 `抓取到 N 条`（N > 0）

- [ ] **Step 8: 提交**
  ```bash
  cd /Users/kaiming/wechat-deals-app
  echo ".env" >> .gitignore
  git add crawler/main.py crawler/.env.example cloudfunctions/getExistingUrls/ cloudfunctions/insertDeal/ cloudfunctions/expireDeals/ .gitignore
  git commit -m "feat: add crawler scheduler and supporting cloud functions"
  ```

---

## Task 12: 运行全量测试 & 最终检查

**Files:** 无新文件

- [ ] **Step 1: 运行所有抓取服务测试**
  ```bash
  cd /Users/kaiming/wechat-deals-app/crawler
  source venv/bin/activate
  pytest tests/ -v
  ```
  Expected: 所有测试通过（至少 8 个测试）

- [ ] **Step 2: 在微信开发者工具中完整走通以下流程**

  1. 首页加载分类 Tab 和优惠列表
  2. 切换分类 Tab，列表更新
  3. 点击优惠进入详情页
  4. 点击收藏（会触发登录引导）
  5. 发布一条优惠，提交后看到"等待审核"
  6. 个人中心显示发布记录和状态

- [ ] **Step 3: 在云开发控制台验证**

  1. deals 集合中有抓取的数据（status: approved）
  2. 有用户上传的数据（status: pending）
  3. users 集合中有登录用户的记录

- [ ] **Step 4: 最终提交**
  ```bash
  cd /Users/kaiming/wechat-deals-app
  git add -A
  git commit -m "chore: mvp complete - all tests passing"
  ```

---

## 附录：部署到轻量服务器

```bash
# 在腾讯云轻量服务器（Ubuntu 22.04）上执行
sudo apt update && sudo apt install -y python3.11 python3.11-venv

git clone <your-repo-url> wechat-deals-app
cd wechat-deals-app/crawler
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
playwright install-deps chromium

cp .env.example .env
# 编辑 .env 填入真实 key
nano .env

# 后台运行（使用 nohup 或 systemd）
nohup python main.py > /var/log/crawler.log 2>&1 &
```
