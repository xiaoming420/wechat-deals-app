const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  // event: { source_url, fields }
  // fields: 要更新的字段，如 { images: [...] }
  const { source_url, fields } = event
  try {
    const { stats } = await db.collection('deals')
      .where({ source_url })
      .update({ data: fields })
    return { updated: stats.updated }
  } catch (err) {
    console.error('updateDeal error', err)
    throw err
  }
}
