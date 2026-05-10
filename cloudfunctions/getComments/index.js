const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  const { dealId } = event
  try {
    const { data } = await db.collection('comments')
      .where({ deal_id: dealId })
      .orderBy('created_at', 'desc')
      .limit(50)
      .get()

    // 批量查询评论者用户信息，合并到评论对象
    const openids = [...new Set(data.map(c => c.created_by).filter(Boolean))]
    if (openids.length > 0) {
      const { data: users } = await db.collection('users')
        .where({ _id: db.command.in(openids) })
        .field({ _id: true, nickname: true, avatar: true })
        .get()
      const userMap = {}
      users.forEach(u => { userMap[u._id] = u })
      data.forEach(c => {
        const u = userMap[c.created_by]
        c.author_nickname = (u && u.nickname) || '匿名用户'
        c.author_avatar = (u && u.avatar) || ''
      })
    } else {
      data.forEach(c => {
        c.author_nickname = '匿名用户'
        c.author_avatar = ''
      })
    }

    return data
  } catch (err) {
    console.error('getComments error', err)
    throw err
  }
}
