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

    const { data } = await db.collection('users')
      .where({ _id: OPENID })
      .get()

    const isNewUser = data.length === 0

    let userRecord

    if (isNewUser) {
      userRecord = {
        _id: OPENID,
        nickname: '微信用户',
        avatar: '',
        phone: '',
        phone_verified: false,
        saved_deals: [],
        subscribed_categories: [],
        created_at: db.serverDate(),
        last_login_at: db.serverDate(),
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
      // 用 doc 直查最新数据
      const { data: updated } = await db.collection('users').doc(OPENID).get()
      userRecord = updated
    } else {
      await db.collection('users').doc(OPENID).update({
        data: { last_login_at: db.serverDate() }
      })
      userRecord = data[0]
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
