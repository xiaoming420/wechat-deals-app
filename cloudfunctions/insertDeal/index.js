const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  const { deal } = event
  try {
    const res = await db.collection('deals').add({ data: deal })
    return { id: res._id }
  } catch (err) {
    console.error('insertDeal error', err)
    throw err
  }
}
