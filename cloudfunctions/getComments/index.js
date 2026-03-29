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
    return data
  } catch (err) {
    console.error('getComments error', err)
    throw err
  }
}
