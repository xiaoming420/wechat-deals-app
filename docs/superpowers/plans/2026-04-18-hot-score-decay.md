# 热度分时间衰减算法 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新建 `updateHotScore` 定时云函数，每 6 小时用时间衰减算法重算所有优惠的 `hot_score` 字段，并把「最热」排序从 `view_count` 切换到 `hot_score`。

**Architecture:** `updateHotScore` 分批拉取全部 `approved` 状态优惠（每批 100 条），对每条计算 `hot_score = view_count / (发布距今小时数 + 2) ^ 1.5`，批量写回（每次 update 最多 20 条）；`getDeals` 只需把 hottest 时的 `sortField` 从 `view_count` 改为 `hot_score`。

**Tech Stack:** 微信小程序云函数，wx-server-sdk，微信云数据库。无测试框架，开发者工具手动验证。

---

## File Structure

**新建文件：**
- `cloudfunctions/updateHotScore/index.js` — 定时重算所有优惠的 hot_score
- `cloudfunctions/updateHotScore/package.json` — 依赖声明
- `cloudfunctions/updateHotScore/config.json` — 每 6 小时触发的 cron 配置

**修改文件：**
- `cloudfunctions/getDeals/index.js` — hottest sortField 从 view_count 改为 hot_score

---

### Task 1: 新建 updateHotScore 云函数

**Files:**
- Create: `cloudfunctions/updateHotScore/package.json`
- Create: `cloudfunctions/updateHotScore/config.json`
- Create: `cloudfunctions/updateHotScore/index.js`

**背景：** 参考 `cloudfunctions/expireDeals/` 的文件结构。云数据库 `db.collection().where().update()` 单次最多更新 20 条，需要分批处理。分批拉取用 `skip + limit(100)`，分批写入用每次取 20 条切片循环。

- [ ] **Step 1: 创建 package.json**

```json
{
  "name": "updateHotScore",
  "version": "1.0.0",
  "description": "",
  "main": "index.js",
  "dependencies": {
    "wx-server-sdk": "~2.6.3"
  }
}
```

保存到 `cloudfunctions/updateHotScore/package.json`

- [ ] **Step 2: 创建 config.json（每 6 小时触发）**

```json
{
  "triggers": [
    {
      "name": "updateHotScoreEvery6Hours",
      "type": "timer",
      "config": "0 */6 * * *"
    }
  ]
}
```

保存到 `cloudfunctions/updateHotScore/config.json`

- [ ] **Step 3: 创建 index.js**

```js
const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

const BATCH_FETCH = 100   // 每次拉取条数
const BATCH_UPDATE = 20   // 每次写入条数（云数据库上限）

function calcHotScore(viewCount, createdAt) {
  const now = Date.now()
  const ageHours = (now - new Date(createdAt).getTime()) / 3600000
  return (viewCount || 0) / Math.pow(ageHours + 2, 1.5)
}

exports.main = async () => {
  try {
    let skip = 0
    let totalUpdated = 0

    while (true) {
      const { data: deals } = await db.collection('deals')
        .where({ status: 'approved' })
        .orderBy('created_at', 'asc')
        .skip(skip)
        .limit(BATCH_FETCH)
        .get()

      if (!deals || deals.length === 0) break

      // 分批写入，每批 BATCH_UPDATE 条
      for (let i = 0; i < deals.length; i += BATCH_UPDATE) {
        const batch = deals.slice(i, i + BATCH_UPDATE)
        await Promise.all(batch.map(deal =>
          db.collection('deals').doc(deal._id).update({
            data: { hot_score: calcHotScore(deal.view_count, deal.created_at) }
          })
        ))
        totalUpdated += batch.length
      }

      if (deals.length < BATCH_FETCH) break
      skip += BATCH_FETCH
    }

    console.log(`updateHotScore: updated ${totalUpdated} deals`)
    return { updated: totalUpdated }
  } catch (err) {
    console.error('updateHotScore error', err)
    throw err
  }
}
```

- [ ] **Step 4: commit**

```bash
git add cloudfunctions/updateHotScore/
git commit -m "feat: 新建 updateHotScore 云函数，每 6 小时用时间衰减算法更新热度分"
```

---

### Task 2: getDeals 切换 hottest 排序字段

**Files:**
- Modify: `cloudfunctions/getDeals/index.js`

**背景：** 当前 `sort === 'hottest'` 使用 `view_count` 排序（原始浏览量，无衰减）。改为使用预计算的 `hot_score`。

- [ ] **Step 1: 修改 sortField**

找到：
```js
    const sortField = sort === 'hottest' ? 'view_count' : 'created_at'
```
替换为：
```js
    const sortField = sort === 'hottest' ? 'hot_score' : 'created_at'
```

- [ ] **Step 2: commit**

```bash
git add cloudfunctions/getDeals/index.js
git commit -m "feat: getDeals hottest 排序从 view_count 切换到 hot_score"
```

---

### Task 3: 部署与初始化

**背景：** 云函数无法通过命令行部署，需在微信开发者工具手动操作。`updateHotScore` 部署后需手动触发一次，给存量数据写入初始 `hot_score`，否则「最热」排序会因字段缺失而效果异常（所有 `hot_score` 为 null，排序无意义）。

- [ ] **Step 1: 在微信开发者工具部署两个云函数**

依次右键以下目录 → **上传并部署：云端安装依赖**：
1. `cloudfunctions/updateHotScore`
2. `cloudfunctions/getDeals`

- [ ] **Step 2: 手动触发 updateHotScore 初始化存量数据**

在微信开发者工具 → **云开发** → **云函数** → 点击 `updateHotScore` → **测试** → 传入空参数 `{}` → 执行

预期返回：`{ updated: N }`，N 为当前 approved 优惠总数。

- [ ] **Step 3: 验证「最热」排序效果**

在开发者工具中打开首页，点击「最热」Pill，列表应按热度分（新内容靠前，老内容即使浏览量高也会下沉）重新排列。
