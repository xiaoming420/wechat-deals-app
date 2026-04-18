# 首页瀑布流 + 发布页图片必填 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 首页改为自适应高度双列瀑布流（图片 + 标题 + 优惠标签），发布页图片改为必填项。

**Architecture:** 首页 JS 维护 `leftColumn`/`rightColumn` 双列数据，用 `wx.getImageInfo` 获取图片比例计算分列高度，WXML 改为双列 flex 布局；发布页仅加一行校验和标签文字改动。

**Tech Stack:** 微信小程序（WXML/WXSS/JS），无外部依赖，无测试框架（开发者工具手动验证）

---

## File Structure

**修改文件：**
- `miniprogram/pages/index/index.wxml` — 改为双列瀑布流布局，卡片精简为图片+标题+标签
- `miniprogram/pages/index/index.wxss` — 瀑布流容器和卡片新样式，删除旧横向列表样式
- `miniprogram/pages/index/index.js` — 新增 `leftColumn`/`rightColumn`/`leftHeight`/`rightHeight`，分列逻辑，`_distributeDeals` 方法
- `miniprogram/pages/publish/publish.wxml` — 图片标签加红色星号
- `miniprogram/pages/publish/publish.js` — `onSubmit` 加图片数量校验

---

### Task 1: 发布页图片必填

**Files:**
- Modify: `miniprogram/pages/publish/publish.wxml`
- Modify: `miniprogram/pages/publish/publish.js`

- [ ] **Step 1: 修改 publish.wxml 标签文字**

找到：
```xml
<view class="label">上传图片（最多3张）</view>
```
改为：
```xml
<view class="label">上传图片 <text class="required">*</text>（最多3张）</view>
```

- [ ] **Step 2: 修改 publish.js onSubmit 加校验**

找到 `onSubmit` 方法中现有校验行：
```js
if (!this.data.form.title || !this.data.form.category1) return wx.showToast({ title: '请填写标题和分类', icon: 'none' })
```
在其后加一行：
```js
if (this.data.form.images.length === 0) return wx.showToast({ title: '请至少上传一张图片', icon: 'none' })
```

- [ ] **Step 3: 验证**

在开发者工具中，不上传图片直接点「提交优惠」，应弹出"请至少上传一张图片"提示。

- [ ] **Step 4: commit**

```bash
git add miniprogram/pages/publish/publish.wxml miniprogram/pages/publish/publish.js
git commit -m "feat: 发布页图片改为必填项"
```

---

### Task 2: 首页 JS 改造（双列数据结构 + 分列逻辑）

**Files:**
- Modify: `miniprogram/pages/index/index.js`

**背景：** 当前 `deals` 是一个扁平数组，直接渲染为横向列表。改为维护 `leftColumn` 和 `rightColumn` 两个数组，每个元素是 deal 对象加 `cardHeight` 字段。`_distributeDeals(deals)` 方法负责分列，`loadDeals` 在拿到数据后调用它。

卡片宽度计算：`(wx.getSystemInfoSync().windowWidth - 24) / 2`（px），其中 24px = 两侧各 8px + 中间 8px。

卡片预估高度 = 图片区高度 + 文字区固定高度（80px）。图片区高度 = `卡片宽度 × 原始图片高度 / 原始图片宽度`，通过 `wx.getImageInfo` 异步获取。

- [ ] **Step 1: 替换 index.js 为完整新版本**

```js
const { call } = require('../../utils/api')

const CARD_TEXT_HEIGHT = 80  // 标题+标签区固定高度（px）
const GUTTER = 8             // 列间距（px）
const SIDE_PADDING = 8       // 两侧各 8px

Page({
  data: {
    categories: [],
    activeCategory: '全部',
    deals: [],               // 保留用于判断 hasMore 提示
    leftColumn: [],
    rightColumn: [],
    page: 1,
    hasMore: true,
    loading: false,
  },

  _cardWidth: 0,             // 计算后缓存，非响应式

  async onLoad() {
    const { windowWidth } = wx.getSystemInfoSync()
    this._cardWidth = (windowWidth - SIDE_PADDING * 2 - GUTTER) / 2
    this._leftHeight = 0
    this._rightHeight = 0
    await this.loadCategories()
    await this.loadDeals(true)
  },

  async loadCategories() {
    const res = await call('getCategories')
    const cats = Array.isArray(res) ? res : (res.categories || [])
    const tabs = [{ name: '全部', icon: '🏷️' }, ...cats]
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
    const newDeals = res.deals || []
    if (reset) {
      this._leftHeight = 0
      this._rightHeight = 0
      this.setData({ leftColumn: [], rightColumn: [], deals: [] })
    }
    await this._distributeDeals(newDeals)
    this.setData({
      deals: reset ? newDeals : [...this.data.deals, ...newDeals],
      page: page + 1,
      hasMore: res.hasMore,
      loading: false,
    })
  },

  async _distributeDeals(newDeals) {
    const cardWidth = this._cardWidth
    const left = [...this.data.leftColumn]
    const right = [...this.data.rightColumn]

    for (const deal of newDeals) {
      let imgHeight = cardWidth  // 默认正方形
      if (deal.images && deal.images.length > 0) {
        try {
          const info = await new Promise((resolve, reject) => {
            wx.getImageInfo({ src: deal.images[0], success: resolve, fail: reject })
          })
          imgHeight = cardWidth * info.height / info.width
        } catch {
          imgHeight = cardWidth
        }
      }
      const cardHeight = imgHeight + CARD_TEXT_HEIGHT

      if (this._leftHeight <= this._rightHeight) {
        left.push({ ...deal, cardHeight })
        this._leftHeight += cardHeight
      } else {
        right.push({ ...deal, cardHeight })
        this._rightHeight += cardHeight
      }
    }

    this.setData({ leftColumn: left, rightColumn: right })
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

- [ ] **Step 2: commit**

```bash
git add miniprogram/pages/index/index.js
git commit -m "feat: 首页 JS 改为双列瀑布流数据结构"
```

---

### Task 3: 首页 WXML 改为瀑布流布局

**Files:**
- Modify: `miniprogram/pages/index/index.wxml`

**背景：** 把原来的 `.deal-list` 单列改为 `.waterfall` 双列容器，左右各一个 `.waterfall-col`，分别渲染 `leftColumn` 和 `rightColumn`。卡片精简为：图片 + 标题（最多2行）+ 优惠标签（可选）+ 推广角标（可选）。

- [ ] **Step 1: 替换 index.wxml 为完整新版本**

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

  <!-- 瀑布流双列 -->
  <view class="waterfall">
    <!-- 左列 -->
    <view class="waterfall-col">
      <view
        wx:for="{{leftColumn}}"
        wx:key="_id"
        class="wf-card"
        data-id="{{item._id}}"
        bindtap="onDealTap"
      >
        <view class="wf-img-wrap">
          <image src="{{item.images[0]}}" mode="widthFix" class="wf-img"/>
          <view class="wf-promoted" wx:if="{{item.is_promoted}}">推广</view>
        </view>
        <view class="wf-info">
          <view class="wf-title">{{item.title}}</view>
          <view class="wf-label" wx:if="{{item.discount_label}}">{{item.discount_label}}</view>
        </view>
      </view>
    </view>
    <!-- 右列 -->
    <view class="waterfall-col">
      <view
        wx:for="{{rightColumn}}"
        wx:key="_id"
        class="wf-card"
        data-id="{{item._id}}"
        bindtap="onDealTap"
      >
        <view class="wf-img-wrap">
          <image src="{{item.images[0]}}" mode="widthFix" class="wf-img"/>
          <view class="wf-promoted" wx:if="{{item.is_promoted}}">推广</view>
        </view>
        <view class="wf-info">
          <view class="wf-title">{{item.title}}</view>
          <view class="wf-label" wx:if="{{item.discount_label}}">{{item.discount_label}}</view>
        </view>
      </view>
    </view>
  </view>

  <view class="loading-tip" wx:if="{{loading}}">加载中...</view>
  <view class="no-more-tip" wx:if="{{!hasMore && deals.length > 0}}">没有更多了</view>
</view>
```

- [ ] **Step 2: commit**

```bash
git add miniprogram/pages/index/index.wxml
git commit -m "feat: 首页 WXML 改为瀑布流双列布局"
```

---

### Task 4: 首页 WXSS 瀑布流样式

**Files:**
- Modify: `miniprogram/pages/index/index.wxss`

**背景：** 删除旧的横向列表卡片样式（`.deal-card`、`.deal-image`、`.deal-info` 等），新增瀑布流容器和卡片样式。Tab 栏样式保留不变。

- [ ] **Step 1: 替换 index.wxss 为完整新版本**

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

/* 瀑布流容器 */
.waterfall {
  display: flex;
  gap: 8px;
  padding: 8px;
  align-items: flex-start;
}
.waterfall-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* 卡片 */
.wf-card {
  background: var(--white);
  border-radius: var(--radius);
  overflow: hidden;
  box-shadow: var(--shadow);
  position: relative;
}
.wf-img-wrap { position: relative; width: 100%; }
.wf-img { width: 100%; display: block; }
.wf-promoted {
  position: absolute; top: 10rpx; right: 10rpx;
  font-size: 20rpx; color: var(--primary);
  background: rgba(255,255,255,0.9);
  border: 1rpx solid var(--primary);
  padding: 2rpx 10rpx; border-radius: 6rpx;
}
.wf-info { padding: 12rpx 16rpx 16rpx; }
.wf-title {
  font-size: 26rpx;
  font-weight: bold;
  color: var(--text-main);
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.wf-label {
  display: inline-block;
  margin-top: 8rpx;
  background: #fff0e8;
  color: var(--primary);
  font-size: 22rpx;
  font-weight: bold;
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
}

/* 底部提示 */
.loading-tip, .no-more-tip {
  text-align: center;
  color: var(--text-sub);
  font-size: 24rpx;
  padding: 24rpx 0;
}
```

- [ ] **Step 2: 验证**

在开发者工具中：
- 首页加载后显示双列卡片，图片按原始比例撑高，左右列高度错落
- 点击 Tab 分类切换，列表重置重新加载
- 滚动到底部触发加载更多，新卡片追加到较矮的列
- 下拉刷新重置列表

- [ ] **Step 3: commit**

```bash
git add miniprogram/pages/index/index.wxss
git commit -m "feat: 首页 WXSS 瀑布流卡片样式"
```
