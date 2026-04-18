# 首页瀑布流 + 发布页图片必填 Design

**Goal:** 首页改为自适应高度双列瀑布流，卡片精简展示（图片 + 标题 + 优惠标签）；发布页图片改为必填项（至少 1 张）。

---

## Part 1: 首页瀑布流

### 布局结构

WXML 改为两列并排的 flex 容器，左列和右列各自垂直排列卡片：

```
<view class="waterfall">
  <view class="waterfall-col">  <!-- 左列 -->
    <view wx:for="{{leftColumn}}">...</view>
  </view>
  <view class="waterfall-col">  <!-- 右列 -->
    <view wx:for="{{rightColumn}}">...</view>
  </view>
</view>
```

### 卡片内容（精简版）

每张卡片包含：
- 图片（`mode="widthFix"`，圆角 12rpx，自动按原始比例撑高）
- 标题（最多 2 行，超出省略号）
- 优惠标签（有则显示橙色 pill，无则不占位）
- 推广角标（`is_promoted` 为 true 时，右上角绝对定位 badge）

卡片无需显示分类和到期日（精简版）。

### 分列逻辑

JS 维护 `leftColumn`、`rightColumn`、`leftHeight`、`rightHeight` 四个字段。

每张新卡片分配时：
1. 用 `wx.getImageInfo` 异步获取图片原始宽高
2. 计算卡片预估高度 = `图片原始高度 / 原始宽度 × 卡片宽度（屏幕宽度/2 - 24rpx）+ 文字区域固定高度（80rpx）`
3. 与 `leftHeight` / `rightHeight` 比较，插入较矮的列，并累加高度

卡片宽度 = `(windowWidth - 24) / 2`（rpx，两侧各 8px 边距，中间 8px 间距）。

### 无限滚动

- `onReachBottom` 追加下一页，新卡片继续按高度比较追加到左右列
- 切换分类 Tab 时重置：`leftColumn: [], rightColumn: [], leftHeight: 0, rightHeight: 0`
- 下拉刷新同样完整重置

### 修改文件

- `miniprogram/pages/index/index.wxml`
- `miniprogram/pages/index/index.wxss`
- `miniprogram/pages/index/index.js`

---

## Part 2: 发布页图片必填

### 改动点

1. **标签文字**：`上传图片（最多3张）` → `上传图片 *（最多3张）`，加红色星号与标题字段保持一致
2. **提交校验**：`onSubmit` 在现有校验后加一行：
   ```js
   if (this.data.form.images.length === 0) return wx.showToast({ title: '请至少上传一张图片', icon: 'none' })
   ```

### 修改文件

- `miniprogram/pages/publish/publish.wxml`（标签文字）
- `miniprogram/pages/publish/publish.js`（提交校验）

---

## 不在范围内

- 搜索页/详情页不做瀑布流改动
- 卡片不展示分类、到期日、浏览量等字段
- 不做骨架屏或图片懒加载优化
