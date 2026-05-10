const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  const { userId } = event
  if (!userId) return { error: '缺少 userId' }

  try {
    // 查询用户信息（包含 system 用户"优惠君"）
    const { data: users } = await db.collection('users')
      .where({ _id: userId })
      .field({ _id: true, nickname: true, avatar: true, badge: true, deal_count: true })
      .get()
    const user = users[0] || null

    if (!user) {
      return { error: '用户不存在' }
    }

    if (user.badge && BADGE_MAP[user.badge]) {
      user.badgeLabel = BADGE_MAP[user.badge]
    }

    // 查询该用户发布的已审核帖子
    const { data: deals } = await db.collection('deals')
      .where({ created_by: userId, status: 'approved' })
      .orderBy('created_at', 'desc')
      .limit(50)
      .get()

    return { user, deals }
  } catch (err) {
    console.error('getUserProfile error', err)
    return { error: err.message }
  }
}
