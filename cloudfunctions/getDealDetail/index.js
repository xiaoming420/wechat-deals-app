const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

exports.main = async (event) => {
  const { id } = event
  try {
    await db.collection('deals').doc(id).update({
      data: { view_count: _.inc(1) }
    })
    const { data } = await db.collection('deals').doc(id).get()
    return data
  } catch (err) {
    console.error('getDealDetail error', err)
    throw err
  }
}
