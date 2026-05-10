const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  try {
    // event: { category1, category2, keyword, page, pageSize, savedByMe, publishedByMe, status }
    const { category1, category2, keyword, page = 1, pageSize = 20, sort = 'newest' } = event
    const skip = (page - 1) * pageSize

    // 获取当前用户 OPENID
    const { OPENID } = cloud.getWXContext()
    const ADMIN_OPENIDS = ['ou4JO5a64Fz5EeKnVKjvD12NrqAE']

    // 非管理员只能查 approved，管理员可以查 pending
    const requestedStatus = event.status || 'approved'
    const status = (requestedStatus === 'pending' && ADMIN_OPENIDS.includes(OPENID))
      ? 'pending'
      : 'approved'

    // 构建查询条件
    const query = { status }
    if (category1 && category1 !== '全部') query.category1 = category1
    if (category2) query.category2 = category2
    if (keyword) {
      const escaped = keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      query.title = db.RegExp({ regexp: escaped, options: 'i' })
    }

    if (event.savedByMe) {
      const { data: user } = await db.collection('users').doc(OPENID).get()
      const savedIds = (user && user.saved_deals) || []
      // 空收藏直接返回，避免 _.in([]) 行为不可预期
      if (savedIds.length === 0) return { deals: [], hasMore: false }
      query._id = _.in(savedIds)
      delete query.status
    } else if (event.publishedByMe) {
      query.created_by = OPENID
      delete query.status
    }

    // 普通内容（按 sort 参数排序）
    const sortField = sort === 'hottest' ? 'hot_score' : 'created_at'
    const { data: normalDeals } = await db.collection('deals')
      .where({ ...query, is_promoted: _.neq(true) })
      .orderBy(sortField, 'desc')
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
