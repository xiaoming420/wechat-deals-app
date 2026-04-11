const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event, context) => {
  try {
    const { OPENID } = cloud.getWXContext()

    // 守卫：OPENID 必须存在
    if (!OPENID) throw new Error('Invalid WX context: OPENID is empty')

    // 输入校验
    if (event.nickname && event.nickname.length > 20) {
      throw new Error('nickname too long')
    }
    if (event.avatar && event.avatar.length > 500) {
      throw new Error('avatar url too long')
    }

    // 用 doc 直查，捕获 not found (-501003) 判断新用户
    let existingUser = null
    try {
      const { data } = await db.collection('users').doc(OPENID).get()
      existingUser = data
    } catch (e) {
      if (e.errCode !== -501003) throw e
    }

    const isNewUser = !existingUser
    let userRecord

    if (isNewUser) {
      const now = new Date().toISOString()
      userRecord = {
        _id: OPENID,
        nickname: '微信用户',
        avatar: '',
        phone: '',
        phone_verified: false,
        saved_deals: [],
        subscribed_categories: [],
        created_at: now,
        last_login_at: now,
        deal_count: 0,
      }
      await db.collection('users').add({ data: userRecord })
    } else if (event.nickname) {
      // 更新昵称和头像
      await db.collection('users').doc(OPENID).update({
        data: {
          nickname: event.nickname,
          avatar: event.avatar || '',
          last_login_at: db.serverDate(),
        }
      })
      // 读取最新数据
      const { data: updated } = await db.collection('users').doc(OPENID).get()
      userRecord = updated
    } else {
      await db.collection('users').doc(OPENID).update({
        data: { last_login_at: db.serverDate() }
      })
      // 读取最新数据（保持一致性）
      const { data: refreshed } = await db.collection('users').doc(OPENID).get()
      userRecord = refreshed
    }

    return {
      openid: OPENID,
      isNewUser,
      nickname: userRecord.nickname || '微信用户',
      avatar: userRecord.avatar || '',
      subscribed_categories: userRecord.subscribed_categories || [],
    }
  } catch (error) {
    console.error('Login error:', error)
    throw error
  }
}
