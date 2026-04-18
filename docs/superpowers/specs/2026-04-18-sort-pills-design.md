# 首页排序 Pill 功能 Design

**Goal:** 首页瀑布流上方加「最新」「最热」两个胶囊按钮，支持按发布时间或浏览量排序。

---

## UI 设计

### 位置
Tab 栏（`.tab-bar`）与瀑布流（`.waterfall`）之间，单独一行横向排列两个 Pill 按钮。

### 样式
- 两个胶囊按钮左对齐，间距 12rpx，整行 padding 16rpx 24rpx
- 选中：主色 `var(--primary)` 填充背景，白色文字，bold
- 未选中：白色背景，`var(--text-sub)` 灰色文字，`var(--border)` 描边

### 交互
- 默认选中「最新」
- 点击切换排序，立即重置瀑布流并重新加载（与切换分类 Tab 同等逻辑）
- 切换分类 Tab 时，排序选中状态**保持不变**（用户选了最热，换分类后仍是最热）

---

## 数据流

### 前端新增
- `index.js` data 新增 `sortBy: 'newest'`（可选值：`'newest'` | `'hottest'`）
- `loadDeals` 调用时传 `sort: this.data.sortBy`
- 新增 `onSortChange(e)` 方法：`setData({ sortBy })` 后调用 `loadDeals(true)`

### 后端新增
`getDeals` 云函数支持 `sort` 参数：
- `sort: 'newest'`（默认）：普通内容按 `created_at desc`（现有行为不变）
- `sort: 'hottest'`：普通内容按 `view_count desc`，`view_count` 不存在时视为 0

推广内容排序不受 `sort` 参数影响，始终按 `promoted_rank desc`。

---

## 修改文件

- `cloudfunctions/getDeals/index.js` — 读取 `event.sort`，切换 `orderBy` 字段
- `miniprogram/pages/index/index.js` — 新增 `sortBy` data、`onSortChange` 方法、`loadDeals` 传 `sort`
- `miniprogram/pages/index/index.wxml` — Tab 栏下方加 Pill 按钮行
- `miniprogram/pages/index/index.wxss` — Pill 行和按钮样式

---

## 不在范围内

- 分类页不加排序
- 不加「快到期」等其他排序方式
- 排序不持久化（刷新后恢复默认「最新」）
