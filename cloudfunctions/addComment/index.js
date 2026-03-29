const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext()
  const { dealId, content } = event
  if (!content || content.trim().length === 0) return { error: '评论内容不能为空' }
  try {
    await db.collection('comments').add({
      data: {
        deal_id: dealId,
        created_by: OPENID,
        content: content.trim(),
        created_at: db.serverDate(),
      }
    })
    return { success: true }
  } catch (err) {
    console.error('addComment error', err)
    throw err
  }
}
