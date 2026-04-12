const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

const BADGE_COSTS = { newcomer: 30, hunter: 100, expert: 300, master: 600 }
const GIFT_COSTS = { '京东E卡50元': 200, '京东E卡100元': 380 }

exports.main = async (event, context) => {
  const { OPENID } = cloud.getWXContext()
  if (!OPENID) throw new Error('Invalid WX context: OPENID is empty')

  const { type, target } = event
  console.log(`[redeemPoints] user=${OPENID} type=${type} target=${target}`)

  if (!type || !target) throw new Error('参数错误')
  if (!['badge', 'gift'].includes(type)) throw new Error('type 参数错误')

  // Fetch user record
  let user
  try {
    const res = await db.collection('users').doc(OPENID).get()
    user = res.data
  } catch (err) {
    console.error('[redeemPoints] Failed to fetch user record', err)
    throw new Error(`用户记录不存在或读取失败: ${err.message}`)
  }

  const currentPoints = user.points || 0

  if (type === 'badge') {
    // Issue 4: check key existence so cost=0 badges (if ever added) are handled correctly
    if (!(target in BADGE_COSTS)) throw new Error('无效的徽章')
    const cost = BADGE_COSTS[target]
    if (currentPoints < cost) throw new Error(`积分不足，需要 ${cost} 分`)

    // Issue 3: guard against duplicate pending badge requests
    const { data: existing } = await db.collection('redemption_requests')
      .where({ user_id: OPENID, type: 'badge', target, status: 'pending' })
      .count()
    if (existing.total > 0) throw new Error('已有待处理的徽章兑换申请')

    try {
      await db.collection('redemption_requests').add({
        data: {
          user_id: OPENID,
          type: 'badge',
          target,
          points_cost: cost,
          status: 'pending',
          // Issue 2: db.serverDate() not supported inside transactions; using new Date() for consistency
          created_at: new Date(),
        }
      })
    } catch (err) {
      console.error('[redeemPoints] Failed to add badge redemption_request', err)
      throw err
    }

    return { success: true, remaining_points: currentPoints }
  }

  if (type === 'gift') {
    // Issue 4: check key existence so cost=0 gifts (if ever added) are handled correctly
    if (!(target in GIFT_COSTS)) throw new Error('无效的商品')
    const cost = GIFT_COSTS[target]

    // Issue 1: balance check moved INSIDE the transaction so two concurrent calls
    // cannot both pass the check and both deduct points (race condition fix)
    let actualRemainingPoints
    try {
      await db.runTransaction(async transaction => {
        const { data: userInTxn } = await transaction.collection('users').doc(OPENID).get()
        const pointsInTxn = userInTxn.points || 0
        if (pointsInTxn < cost) {
          throw new Error(`积分不足，需要 ${cost} 分`)
        }
        await transaction.collection('users').doc(OPENID).update({
          data: { points: _.inc(-cost) }
        })
        await transaction.collection('redemption_requests').add({
          data: {
            user_id: OPENID,
            type: 'gift',
            target,
            points_cost: cost,
            status: 'pending',
            // Issue 2: db.serverDate() not supported inside transactions; using new Date() for consistency
            created_at: new Date(),
          }
        })
        actualRemainingPoints = pointsInTxn - cost
      })
    } catch (err) {
      console.error('[redeemPoints] Transaction failed for gift redemption', err)
      throw err
    }

    return { success: true, remaining_points: actualRemainingPoints }
  }
}
