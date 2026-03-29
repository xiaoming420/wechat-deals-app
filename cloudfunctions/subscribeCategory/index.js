const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext()
  const { categoryId, action } = event   // action: 'subscribe' | 'unsubscribe'

  if (!categoryId || !action) {
    throw new Error('缺少参数 categoryId 或 action')
  }

  try {
    if (action === 'subscribe') {
      await db.collection('users').doc(OPENID).update({
        data: { subscribed_categories: _.addToSet(categoryId) }
      })
    } else {
      await db.collection('users').doc(OPENID).update({
        data: { subscribed_categories: _.pull(categoryId) }
      })
    }
    const { data: user } = await db.collection('users').doc(OPENID).get()
    return { subscribed_categories: user.subscribed_categories || [] }
  } catch (err) {
    console.error('subscribeCategory error', err)
    throw err
  }
}
