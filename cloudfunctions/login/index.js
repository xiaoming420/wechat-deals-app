const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  try {
    const { OPENID } = cloud.getWXContext()

    const { data } = await db.collection('users')
      .where({ _id: OPENID })
      .get()

    const isNewUser = data.length === 0

    if (isNewUser) {
      await db.collection('users').add({
        data: {
          _id: OPENID,
          nickname: '微信用户',
          avatar: '',
          phone: '',
          phone_verified: false,
          saved_deals: [],
          subscribed_categories: [],
          created_at: db.serverDate(),
          deal_count: 0,
        }
      })
    } else if (event.nickname) {
      // 更新昵称和头像
      await db.collection('users').doc(OPENID).update({
        data: {
          nickname: event.nickname,
          avatar: event.avatar || '',
          last_login_at: db.serverDate(),
        }
      })
    } else {
      await db.collection('users').doc(OPENID).update({
        data: { last_login_at: db.serverDate() }
      })
    }

    // 读取最新用户信息返回
    const { data: userData } = await db.collection('users')
      .where({ _id: OPENID })
      .get()
    const user = userData[0] || {}

    return {
      openid: OPENID,
      isNewUser,
      nickname: user.nickname || '微信用户',
      avatar: user.avatar || '',
      subscribed_categories: user.subscribed_categories || [],
    }
  } catch (error) {
    console.error('Login error:', error)
    throw error
  }
}
