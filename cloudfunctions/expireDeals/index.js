const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async () => {
  try {
    const today = new Date().toISOString().slice(0, 10)
    const { stats } = await db.collection('deals')
      .where({
        status: 'approved',
        expire_at: _.and(_.neq(''), _.lt(today))
      })
      .update({ data: { status: 'expired' } })
    return { updated: stats.updated }
  } catch (err) {
    console.error('expireDeals error', err)
    throw err
  }
}
