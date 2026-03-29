const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async () => {
  const { data } = await db.collection('categories')
    .orderBy('sort_order', 'asc')
    .get()
  // 组装两级分类树
  const level1 = data.filter(c => c.level === 1)
  const level2 = data.filter(c => c.level === 2)
  return level1.map(cat => ({
    ...cat,
    children: level2.filter(c => c.parent_id === cat._id)
  }))
}
