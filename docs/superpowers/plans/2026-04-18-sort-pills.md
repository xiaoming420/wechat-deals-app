# 首页排序 Pill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 首页瀑布流上方加「最新」「最热」两个胶囊排序按钮，后端 getDeals 支持 `sort` 参数。

**Architecture:** 后端 getDeals 云函数读取 `event.sort` 切换 `orderBy` 字段；前端 index.js 新增 `sortBy` data 和 `onSortChange` 方法，`loadDeals` 传 `sort` 给云函数；WXML 在 Tab 栏下方加 Pill 行，WXSS 加对应样式。

**Tech Stack:** 微信小程序（WXML/WXSS/JS），wx-server-sdk，微信云数据库。无测试框架，开发者工具手动验证。

---

## File Structure

**修改文件：**
- `cloudfunctions/getDeals/index.js` — 新增 `sort` 参数，切换普通内容 `orderBy` 字段
- `miniprogram/pages/index/index.js` — 新增 `sortBy: 'newest'` data，`onSortChange` 方法，`loadDeals` 传 `sort`
- `miniprogram/pages/index/index.wxml` — Tab 栏与瀑布流之间加 Pill 按钮行
- `miniprogram/pages/index/index.wxss` — Pill 行和按钮样式

---

### Task 1: getDeals 云函数支持 sort 参数

**Files:**
- Modify: `cloudfunctions/getDeals/index.js`

**背景：** 当前普通内容固定 `.orderBy('created_at', 'desc')`。需读取 `event.sort`，当值为 `'hottest'` 时改为 `.orderBy('view_count', 'desc')`，否则保持默认 `created_at desc`。推广内容排序不受影响。

- [ ] **Step 1: 修改 getDeals/index.js**

找到文件中 `const { category1, category2, keyword, page = 1, pageSize = 20 } = event` 这行，改为：

```js
const { category1, category2, keyword, page = 1, pageSize = 20, sort = 'newest' } = event
```

找到普通内容查询块：
```js
    // 普通内容（按时间倒序）
    const { data: normalDeals } = await db.collection('deals')
      .where({ ...query, is_promoted: _.neq(true) })
      .orderBy('created_at', 'desc')
      .skip(skip)
      .limit(pageSize)
      .get()
```

替换为：
```js
    // 普通内容（按 sort 参数排序）
    const sortField = sort === 'hottest' ? 'view_count' : 'created_at'
    const { data: normalDeals } = await db.collection('deals')
      .where({ ...query, is_promoted: _.neq(true) })
      .orderBy(sortField, 'desc')
      .skip(skip)
      .limit(pageSize)
      .get()
```

- [ ] **Step 2: commit**

```bash
git add cloudfunctions/getDeals/index.js
git commit -m "feat: getDeals 支持 sort 参数（newest/hottest）"
```

---

### Task 2: index.js 新增 sortBy 和 onSortChange

**Files:**
- Modify: `miniprogram/pages/index/index.js`

**背景：** 当前 `loadDeals` 调用 `getDeals` 时没有传 `sort` 参数。需要：
1. data 中加 `sortBy: 'newest'`
2. `loadDeals` 的 `call('getDeals', {...})` 加 `sort: this.data.sortBy`
3. 新增 `onSortChange(e)` 方法

- [ ] **Step 1: 在 data 中加 sortBy**

找到：
```js
    loading: false,
  },
```
改为：
```js
    loading: false,
    sortBy: 'newest',
  },
```

- [ ] **Step 2: loadDeals 传 sort 参数**

找到：
```js
      const res = await call('getDeals', {
        category1: this.data.activeCategory === '全部' ? '' : this.data.activeCategory,
        page,
        pageSize: 20,
      })
```
改为：
```js
      const res = await call('getDeals', {
        category1: this.data.activeCategory === '全部' ? '' : this.data.activeCategory,
        page,
        pageSize: 20,
        sort: this.data.sortBy,
      })
```

- [ ] **Step 3: 新增 onSortChange 方法**

在 `onTabChange` 方法之前加入：

```js
  onSortChange(e) {
    const sortBy = e.currentTarget.dataset.sort
    if (sortBy === this.data.sortBy) return
    this.setData({ sortBy, page: 1 })
    if (this.data.loading) {
      this._pendingReset = true
    } else {
      this.loadDeals(true)
    }
  },
```

- [ ] **Step 4: commit**

```bash
git add miniprogram/pages/index/index.js
git commit -m "feat: index.js 新增 sortBy 和 onSortChange"
```

---

### Task 3: index.wxml 加 Pill 按钮行

**Files:**
- Modify: `miniprogram/pages/index/index.wxml`

**背景：** Pill 行插在 `<!-- 瀑布流双列 -->` 注释之前，即 Tab 栏 `</scroll-view>` 之后。

- [ ] **Step 1: 在 scroll-view 之后、waterfall 之前插入 Pill 行**

找到：
```xml
  <!-- 瀑布流双列 -->
  <view class="waterfall">
```
在其**前面**插入：
```xml
  <!-- 排序 Pill -->
  <view class="sort-bar">
    <view
      class="sort-pill {{sortBy === 'newest' ? 'active' : ''}}"
      data-sort="newest"
      bindtap="onSortChange"
    >最新</view>
    <view
      class="sort-pill {{sortBy === 'hottest' ? 'active' : ''}}"
      data-sort="hottest"
      bindtap="onSortChange"
    >最热</view>
  </view>

```

- [ ] **Step 2: commit**

```bash
git add miniprogram/pages/index/index.wxml
git commit -m "feat: index.wxml 加排序 Pill 按钮行"
```

---

### Task 4: index.wxss 加 Pill 样式

**Files:**
- Modify: `miniprogram/pages/index/index.wxss`

**背景：** 在 `/* 瀑布流容器 */` 区块之前加入 sort-bar 样式。

- [ ] **Step 1: 在 `/* 瀑布流容器 */` 之前加入以下样式**

```css
/* 排序 Pill */
.sort-bar {
  display: flex;
  gap: 12rpx;
  padding: 16rpx 24rpx 8rpx;
  background: var(--bg);
}
.sort-pill {
  font-size: 26rpx;
  padding: 10rpx 28rpx;
  border-radius: 32rpx;
  color: var(--text-sub);
  background: var(--white);
  border: 1rpx solid var(--border);
}
.sort-pill.active {
  background: var(--primary);
  color: var(--white);
  font-weight: bold;
  border-color: var(--primary);
}
```

- [ ] **Step 2: 验证**

在开发者工具中编译，确认：
- Tab 栏下方出现「最新」「最热」两个 Pill，「最新」默认高亮（橙色）
- 点击「最热」，按钮高亮切换，列表重新加载
- 切换分类 Tab，排序选中状态保持不变
- 下拉刷新后列表以当前排序重新加载

- [ ] **Step 3: commit**

```bash
git add miniprogram/pages/index/index.wxss
git commit -m "feat: index.wxss 加排序 Pill 样式"
```
