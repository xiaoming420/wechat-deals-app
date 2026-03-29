const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext()
  const { dealId } = event
  try {
    const { data: user } = await db.collection('users').doc(OPENID).get()
    const isSaved = (user.saved_deals || []).includes(dealId)
    if (isSaved) {
      await db.collection('users').doc(OPENID).update({ data: { saved_deals: _.pull(dealId) } })
      await db.collection('deals').doc(dealId).update({ data: { save_count: _.inc(-1) } })
    } else {
      await db.collection('users').doc(OPENID).update({ data: { saved_deals: _.push(dealId) } })
      await db.collection('deals').doc(dealId).update({ data: { save_count: _.inc(1) } })
    }
    return { saved: !isSaved }
  } catch (err) {
    console.error('toggleSave error', err)
    throw err
  }
}
