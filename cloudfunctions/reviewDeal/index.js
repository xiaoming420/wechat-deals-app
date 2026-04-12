const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

// 管理员 openid 白名单 — 替换为真实 openid
const ADMIN_OPENIDS = ['YOUR_OPENID_HERE']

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

  // Issue #5: guard against empty OPENID (e.g. called outside WX context)
  if (!OPENID) throw new Error('Invalid WX context: OPENID is empty')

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
      // Issue #2 fix: grant points BEFORE updating deal status so that if
      // user update fails, deal remains 'pending' and can be safely retried.
      if (!deal.points_granted) {
        // Issue #3: guard against missing user document
        const { data: user } = await db.collection('users').doc(deal.created_by).get()
        if (!user) throw new Error('用户不存在')

        // Issue #4: local read + APPROVAL_POINTS is a known limitation —
        // concurrent approvals could cause badge divergence, but this app
        // uses single-admin sequential approvals so it is acceptable.
        const newPoints = (user.points || 0) + APPROVAL_POINTS
        const newBadge = calcBadge(newPoints)
        await db.collection('users').doc(deal.created_by).update({
          data: { points: _.inc(APPROVAL_POINTS), badge: newBadge }
        })
      }

      // Issue #2 fix: update status AND points_granted in ONE write so there
      // is no window where status='approved' but points_granted=false.
      await db.collection('deals').doc(dealId).update({
        data: { status: 'approved', points_granted: true }
      })
    } else {
      await db.collection('deals').doc(dealId).update({
        data: { status: 'rejected' }
      })
    }

    // Issue #7: audit log for admin actions
    console.log(`[reviewDeal] admin=${OPENID} action=${action} dealId=${dealId}`)
    return { success: true, action }
  } catch (err) {
    console.error('reviewDeal error', err)
    throw err
  }
}
