const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()
const _ = db.command

// 在微信公众平台申请后填入真实模板 ID
const TMPL_ID = 'c4TmLnyx1mijGIvaLT3AMjcnt6wemKnexyli4hk5O48'

exports.main = async () => {
  // 1. 计算今日 00:00 时间戳
  const now = new Date()
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0)

  // 2. 查询今日新增的已审核优惠
  const { data: todayDeals } = await db.collection('deals')
    .where({
      status: 'approved',
      created_at: _.gte(todayStart.toISOString()),
    })
    .field({ category1: true })
    .limit(500)
    .get()

  if (todayDeals.length === 0) {
    console.log('今日无新增优惠，跳过推送')
    return { sent: 0, skipped: 0 }
  }

  // 3. 按 category1 分组统计新增数量
  const categoryCount = {}
  for (const deal of todayDeals) {
    const cat = deal.category1 || '其他'
    categoryCount[cat] = (categoryCount[cat] || 0) + 1
  }
  const activeCategories = Object.keys(categoryCount)  // 今日有新优惠的分类名列表

  // 4. 查询所有订阅了分类的用户（subscribed_categories 非空数组）
  const { data: users } = await db.collection('users')
    .where({ subscribed_categories: _.exists(true) })
    .field({ _id: true, subscribed_categories: true })
    .limit(1000)
    .get()

  // 5. 逐用户推送
  let sent = 0
  let skipped = 0
  for (const user of users) {
    const subscribed = user.subscribed_categories || []
    if (subscribed.length === 0) { skipped++; continue }

    // 查询用户订阅的分类名称（subscribed_categories 存的是 category _id）
    const { data: cats } = await db.collection('categories')
      .where({ _id: _.in(subscribed) })
      .field({ name: true })
      .get()
    const subscribedNames = cats.map(c => c.name)

    // 取交集：用户订阅的分类 ∩ 今日有新优惠的分类
    const matchedCategories = subscribedNames.filter(name => activeCategories.includes(name))
    if (matchedCategories.length === 0) { skipped++; continue }

    // 构建推送文案
    const totalNew = matchedCategories.reduce((sum, cat) => sum + (categoryCount[cat] || 0), 0)
    const categoryText = matchedCategories.join('、')

    try {
      await cloud.openapi.subscribeMessage.send({
        touser: user._id,
        templateId: TMPL_ID,
        page: '/pages/index/index',
        data: {
          thing1: { value: '今日优惠推荐' },
          thing2: { value: categoryText.slice(0, 20) },
          number3: { value: String(totalNew) },
        },
      })
      sent++
    } catch (e) {
      console.warn(`推送失败 openid=${user._id}:`, e.message)
      skipped++
    }
  }

  console.log(`dailyNotify 完成：推送 ${sent} 人，跳过 ${skipped} 人`)
  return { sent, skipped }
}
