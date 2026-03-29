const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext()
  const { title, description, category1, category2, discount_label, images, expire_at, force } = event
  if (!title || !category1) return { error: '标题和分类不能为空' }
  try {
    if (!force) {
      const titlePrefix = title.slice(0, 10)
      const { data: similar } = await db.collection('deals')
        .where({ category1, status: db.command.in(['pending', 'approved']) })
        .limit(20).get()
      const maybeDup = similar.find(d => d.title.startsWith(titlePrefix))
      if (maybeDup) return { warning: '该优惠可能已存在，确认继续发布？', duplicate_id: maybeDup._id }
    }
    const res = await db.collection('deals').add({
      data: {
        title, description: description || '', category1,
        category2: category2 || '', discount_label: discount_label || '',
        images: images || [], expire_at: expire_at || '',
        source: 'user', source_url: '',
        status: 'pending', created_by: OPENID,
        created_at: db.serverDate(),
        view_count: 0, save_count: 0, is_promoted: false, promoted_rank: 0,
      }
    })
    await db.collection('users').doc(OPENID).update({ data: { deal_count: db.command.inc(1) } })
    return { success: true, id: res._id }
  } catch (err) {
    console.error('publishDeal error', err)
    throw err
  }
}
