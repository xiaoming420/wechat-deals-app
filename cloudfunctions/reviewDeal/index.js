const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

// 管理员 openid 白名单 — 替换为真实 openid
const ADMIN_OPENIDS = ['YOUR_OPENID_HERE']

function calcBadge(points) {
  if (points >= 600) return 'master'
  if (points >= 300) return 'expert'
  if (points >= 100) return 'hunter'
  if (points >= 30)  return 'newcomer'
  return ''
}

exports.main = async (event, context) => {
  const { OPENID } = cloud.getWXContext()
  const { dealId, action } = event

  if (!ADMIN_OPENIDS.includes(OPENID)) {
    throw new Error('无权限')
  }
  if (!dealId || !['approve', 'reject'].includes(action)) {
    throw new Error('参数错误')
  }

  try {
    const { data: deal } = await db.collection('deals').doc(dealId).get()
    if (!deal) throw new Error('优惠不存在')
    if (deal.status !== 'pending') throw new Error('该优惠已处理')

    if (action === 'approve') {
      // Step 1: update status to 'approved' only
      await db.collection('deals').doc(dealId).update({
        data: { status: 'approved' }
      })
      // Step 2: grant points only if not already granted (use original deal.points_granted)
      if (!deal.points_granted) {
        const { data: user } = await db.collection('users').doc(deal.created_by).get()
        const newPoints = (user.points || 0) + 10
        const newBadge = calcBadge(newPoints)
        await db.collection('users').doc(deal.created_by).update({
          data: { points: _.inc(10), badge: newBadge }
        })
        await db.collection('deals').doc(dealId).update({
          data: { points_granted: true }
        })
      }
    } else {
      await db.collection('deals').doc(dealId).update({
        data: { status: 'rejected' }
      })
    }

    return { success: true, action }
  } catch (err) {
    console.error('reviewDeal error', err)
    throw err
  }
}
