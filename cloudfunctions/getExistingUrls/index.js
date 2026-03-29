const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  const { source } = event
  try {
    const { data } = await db.collection('deals')
      .where({ source })
      .field({ source_url: true })
      .limit(1000)
      .get()
    return { data }
  } catch (err) {
    console.error('getExistingUrls error', err)
    throw err
  }
}
