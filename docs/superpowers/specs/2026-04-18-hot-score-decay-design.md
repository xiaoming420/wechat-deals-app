# 热度分时间衰减算法 Design

**Goal:** 为「最热」排序引入时间衰减算法，避免老内容长期霸榜，让新发布的优惠也有机会被看到。

---

## 算法

```
hot_score = view_count / (发布距今小时数 + 2) ^ 1.5
```

- `view_count`：累计浏览量（已有字段）
- `发布距今小时数`：`(now - created_at) / 3600000`
- `+ 2`：平滑系数，避免极新内容的分母趋近于 0
- `^ 1.5`：衰减指数，控制时间对热度的影响力

**效果：** 新发布的优惠即使浏览量为 0，`hot_score` 也比一篇 1000 浏览量但发布于 30 天前的内容高。

---

## 数据模型

`deals` 集合新增字段：
- `hot_score: Number`（默认 0，由定时任务写入）

---

## 新建云函数：updateHotScore

**文件：**
- `cloudfunctions/updateHotScore/index.js`
- `cloudfunctions/updateHotScore/package.json`
- `cloudfunctions/updateHotScore/config.json`

**逻辑：**
1. 查询所有 `status: 'approved'` 的优惠（分批，每批 100 条）
2. 对每条计算 `hot_score`
3. 批量 `update`（云数据库单次 update 最多 20 条，需循环）

**分批策略：** 用 `skip + limit(100)` 分页拉取，直到返回空数组为止。

**Cron：** `0 */6 * * *`（每 6 小时，与 expireDeals 格式一致）

---

## 修改 getDeals 云函数

`sort === 'hottest'` 时，`sortField` 从 `view_count` 改为 `hot_score`：

```js
const sortField = sort === 'hottest' ? 'hot_score' : 'created_at'
```

---

## 修改文件

- `cloudfunctions/updateHotScore/index.js` — 新建，定时重算所有优惠的 hot_score
- `cloudfunctions/updateHotScore/package.json` — 新建
- `cloudfunctions/updateHotScore/config.json` — 新建，配置每 6 小时触发
- `cloudfunctions/getDeals/index.js` — 修改 `sortField`，hottest 改用 `hot_score`

---

## 不在范围内

- 不修改前端（首页 Pill 按钮已有，无需改动）
- 不对 `view_count` 做衰减，`hot_score` 是独立的派生字段
- 不做实时计算（每次查询时计算），始终用预计算的 `hot_score`
- 初始化：`updateHotScore` 部署后在微信开发者工具云函数控制台手动触发一次，给存量数据写入初始值
