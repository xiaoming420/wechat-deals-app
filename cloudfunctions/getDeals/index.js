const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  try {
    // event: { category1, category2, keyword, page, pageSize, savedByMe, publishedByMe }
    const { category1, category2, keyword, page = 1, pageSize = 20 } = event
    const skip = (page - 1) * pageSize

    // 构建查询条件
    const query = { status: 'approved' }
    if (category1 && category1 !== '全部') query.category1 = category1
    if (category2) query.category2 = category2
    if (keyword) {
      const escaped = keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      query.title = db.RegExp({ regexp: escaped, options: 'i' })
    }

    if (event.savedByMe) {
      const { OPENID } = cloud.getWXContext()
      const { data: user } = await db.collection('users').doc(OPENID).get()
      query._id = _.in((user && user.saved_deals) || [])
      delete query.status
    } else if (event.publishedByMe) {
      const { OPENID } = cloud.getWXContext()
      query.created_by = OPENID
      delete query.status
    }

    // 普通内容（按时间倒序）
    const { data: normalDeals } = await db.collection('deals')
      .where({ ...query, is_promoted: _.neq(true) })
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
        result.push(promotedDeals[Math.floor(i / 5) % promotedDeals.length])
      }
    })

    return { deals: result, hasMore: normalDeals.length === pageSize }
  } catch (err) {
    return { error: err.message, deals: [], hasMore: false }
  }
}
