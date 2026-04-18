const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

const BATCH_FETCH = 100   // 每次拉取条数
const BATCH_UPDATE = 20   // 每次写入条数（云数据库上限）

function calcHotScore(viewCount, createdAt) {
  if (!createdAt) return 0
  const ts = new Date(createdAt).getTime()
  if (isNaN(ts)) return 0
  const now = Date.now()
  const ageHours = (now - ts) / 3600000
  return Math.max(0, viewCount ?? 0) / Math.pow(ageHours + 2, 1.5)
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
