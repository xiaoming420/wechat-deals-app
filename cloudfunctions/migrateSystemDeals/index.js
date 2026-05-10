const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

const AUTHOR_NICKNAME = '优惠君'
const AUTHOR_AVATAR = 'cloud://cloud1-6gevfgkbd6d143ea.636c-cloud1-6gevfgkbd6d143ea-1421129188/avatars/ou4JO5a64Fz5EeKnVKjvD12NrqAE.jpeg'

exports.main = async () => {
  try {
    // 1. 在 users 集合中确保存在 _id='system' 的"优惠君"记录
    const { data: existing } = await db.collection('users')
      .where({ _id: 'system' })
      .get()

    if (existing.length === 0) {
      await db.collection('users').add({
        data: {
          _id: 'system',
          nickname: AUTHOR_NICKNAME,
          avatar: AUTHOR_AVATAR,
          badge: '',
          deal_count: 0,
          saved_deals: [],
          subscribed_categories: [],
          points: 0,
          created_at: new Date().toISOString(),
        }
      })
    } else {
      await db.collection('users').doc('system').update({
        data: { nickname: AUTHOR_NICKNAME, avatar: AUTHOR_AVATAR }
      })
    }

    // 2. 批量补全 deals 集合中 created_by='system' 的帖子的 author_nickname/author_avatar
    let total = 0
    while (true) {
      const result = await db.collection('deals')
        .where({ created_by: 'system', author_nickname: _.exists(false) })
        .limit(100)
        .update({
          data: { author_nickname: AUTHOR_NICKNAME, author_avatar: AUTHOR_AVATAR }
        })
      total += result.stats.updated
      if (result.stats.updated === 0) break
    }

    return { success: true, dealsUpdated: total }
  } catch (err) {
    console.error('migrateSystemDeals error', err)
    return { success: false, error: err.message }
  }
}
