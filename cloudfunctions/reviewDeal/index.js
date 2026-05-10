const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

// 管理员 openid 白名单 — 替换为真实 openid
const ADMIN_OPENIDS = ['ou4JO5a64Fz5EeKnVKjvD12NrqAE']

// 每次审批通过奖励积分数
const APPROVAL_POINTS = 10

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

  // Guard against empty OPENID (matches login/index.js convention)
  if (!OPENID) throw new Error('Invalid WX context: OPENID is empty')

  if (!ADMIN_OPENIDS.includes(OPENID)) {
    throw new Error('无权限')
  }
  if (!dealId || !['approve', 'reject', 'delete'].includes(action)) {
    throw new Error('参数错误')
  }

  try {
    // wx-server-sdk throws -502005 when doc doesn't exist; catch and surface a
    // meaningful message instead of letting the raw SDK error propagate.
    let deal
    try {
      const res = await db.collection('deals').doc(dealId).get()
      deal = res.data
    } catch (e) {
      throw new Error('优惠不存在')
    }
    if (action === 'delete') {
      await db.collection('deals').doc(dealId).update({
        data: { status: 'deleted' }
      })
    } else if (action === 'approve') {
      if (deal.status !== 'pending') throw new Error('该优惠已处理')
      if (!deal.points_granted) {
        let user
        try {
          const res = await db.collection('users').doc(deal.created_by).get()
          user = res.data
        } catch (e) {
          throw new Error('用户不存在')
        }

        // Use a transaction so user-points update and deal status+points_granted
        // flag are committed atomically — prevents double-grant on retry.
        const newPoints = (user.points || 0) + APPROVAL_POINTS
        const newBadge = calcBadge(newPoints)

        await db.runTransaction(async transaction => {
          await transaction.collection('users').doc(deal.created_by).update({
            data: { points: _.inc(APPROVAL_POINTS), badge: newBadge }
          })
          await transaction.collection('deals').doc(dealId).update({
            data: { status: 'approved', points_granted: true }
          })
        })
      } else {
        // Points already granted (e.g. retrying after previous partial success)
        await db.collection('deals').doc(dealId).update({
          data: { status: 'approved' }
        })
      }
    } else {
      await db.collection('deals').doc(dealId).update({
        data: { status: 'rejected' }
      })
    }

    // Audit log for admin actions
    console.log(`[reviewDeal] admin=${OPENID} action=${action} dealId=${dealId}`)
    return { success: true, action }
  } catch (err) {
    console.error('reviewDeal error', err)
    throw err
  }
}
