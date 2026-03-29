const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event, context) => {
  try {
    const { OPENID } = cloud.getWXContext()

    // 查找或创建用户
    const { data } = await db.collection('users')
      .where({ _id: OPENID })
      .get()

    if (data.length === 0) {
      // 新用户，创建记录
      await db.collection('users').add({
        data: {
          _id: OPENID,
          nickname: event.nickname || '微信用户',
          avatar: event.avatar || '',
          phone: '',
          phone_verified: false,
          saved_deals: [],
          subscribed_categories: [],
          created_at: db.serverDate(),
          deal_count: 0,
        }
      })
    }

    return {
      code: 0,
      message: 'success',
      data: {
        openid: OPENID
      }
    }
  } catch (error) {
    console.error('Login error:', error)
    return {
      code: -1,
      message: error.message || 'login failed',
      data: null
    }
  }
}
