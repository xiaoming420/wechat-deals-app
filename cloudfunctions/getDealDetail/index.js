const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  const { id } = event
  try {
    await db.collection('deals').doc(id).update({
      data: { view_count: _.inc(1) }
    })
    const { data } = await db.collection('deals').doc(id).get()
    // 查询发布者信息（已有 author_nickname 的帖子如爬虫数据直接跳过）
    if (!data.author_nickname) {
      if (data.created_by && data.created_by !== 'system') {
        try {
          const { data: user } = await db.collection('users')
            .doc(data.created_by)
            .field({ _id: true, nickname: true, avatar: true })
            .get()
          data.author_nickname = (user && user.nickname) || '匿名用户'
          data.author_avatar = (user && user.avatar) || ''
        } catch {
          data.author_nickname = '匿名用户'
          data.author_avatar = ''
        }
      } else {
        data.author_nickname = '匿名用户'
        data.author_avatar = ''
      }
    }
    return data
  } catch (err) {
    console.error('getDealDetail error', err)
    throw err
  }
}
