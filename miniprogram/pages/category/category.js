const { call } = require('../../utils/api')

const TMPL_ID = 'c4TmLnyx1mijGIvaLT3AMjcnt6wemKnexyli4hk5O48'

function _toMap(arr) {
  const map = {}
  for (const id of arr) map[id] = true
  return map
}

function _subscribedCats(categories, ids) {
  return categories.filter(c => ids.includes(c._id))
}

Page({
  data: {
    categories: [],
    activeLevel1: null,
    keyword: '',
    deals: [],
    loading: false,
    page: 1,
    hasMore: true,
    subscribedIds: [],
    subscribedMap: {},
    subscribedCategories: [],  // 已订阅分类对象数组，用于胶囊栏
  },

  async onLoad() {
    let categories = []
    try {
      const res = await call('getCategories')
      categories = res.filter(c => c.name !== '全部')
      this.setData({ categories })
    } catch (err) {
      console.error('getCategories failed', err)
    }
    const app = getApp()
    const user = app.globalData.userInfo
    if (user) {
      const ids = user.subscribed_categories || []
      this.setData({
        subscribedIds: ids,
        subscribedMap: _toMap(ids),
        subscribedCategories: _subscribedCats(categories, ids),
      })
    }
  },

  onShow() {
    const app = getApp()
    const user = app.globalData.userInfo
    if (user) {
      const ids = user.subscribed_categories || []
      this.setData({
        subscribedIds: ids,
        subscribedMap: _toMap(ids),
        subscribedCategories: _subscribedCats(this.data.categories, ids),
      })
    }
  },

  onLevel1Tap(e) {
    const cat = e.currentTarget.dataset.cat
    this.setData({ activeLevel1: cat, page: 1, deals: [] })
    this.searchDeals(true)
  },

  onLevel2Tap(e) {
    const sub = e.currentTarget.dataset.sub
    wx.navigateTo({ url: `/pages/index/index?category1=${this.data.activeLevel1.name}&category2=${sub.name}` })
  },

  onSearchInput(e) { this.setData({ keyword: e.detail.value }) },

  async onSearchConfirm() {
    this.setData({ page: 1, deals: [], activeLevel1: null })
    await this.searchDeals(true)
  },

  async searchDeals(reset = false) {
    if (this.data.loading) return
    this.setData({ loading: true })
    const page = reset ? 1 : this.data.page
    try {
      const res = await call('getDeals', {
        category1: this.data.activeLevel1 ? this.data.activeLevel1.name : '',
        keyword: this.data.keyword,
        page, pageSize: 20,
      })
      this.setData({
        deals: reset ? res.deals : [...this.data.deals, ...res.deals],
        page: page + 1,
        hasMore: res.hasMore,
      })
    } catch (err) {
      console.error('searchDeals failed', err)
    } finally {
      this.setData({ loading: false })
    }
  },

  async onCategorySubscribeTap(e) {
    const cat = e.currentTarget.dataset.cat
    const id = cat._id
    const app = getApp()
    if (!app.globalData.userInfo) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      return
    }
    // 必须在 await 之前调用，否则脱离用户点击上下文，弹窗不会出现
    wx.requestSubscribeMessage({ tmplIds: [TMPL_ID], fail: () => {} })
    try {
      const res = await call('subscribeCategory', { categoryId: id, action: 'subscribe' })
      const newIds = res.subscribed_categories || []
      app.globalData.userInfo.subscribed_categories = newIds
      this.setData({
        subscribedIds: newIds,
        subscribedMap: _toMap(newIds),
        subscribedCategories: _subscribedCats(this.data.categories, newIds),
      })
      wx.showToast({ title: '订阅成功', icon: 'success' })
    } catch {
      wx.showToast({ title: '操作失败，请重试', icon: 'none' })
    }
  },

  async onCategoryLongPress(e) {
    const cat = e.currentTarget.dataset.cat
    const id = cat._id
    const app = getApp()
    if (!app.globalData.userInfo) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      return
    }
    const isSubscribed = this.data.subscribedIds.includes(id)
    const action = isSubscribed ? 'unsubscribe' : 'subscribe'
    if (action === 'subscribe') {
      wx.requestSubscribeMessage({ tmplIds: [TMPL_ID], fail: () => {} })
    }
    try {
      const res = await call('subscribeCategory', { categoryId: id, action })
      const newIds = res.subscribed_categories || []
      app.globalData.userInfo.subscribed_categories = newIds
      this.setData({
        subscribedIds: newIds,
        subscribedMap: _toMap(newIds),
        subscribedCategories: _subscribedCats(this.data.categories, newIds),
      })
      wx.showToast({ title: isSubscribed ? '已取消订阅' : '订阅成功', icon: 'success' })
    } catch {
      wx.showToast({ title: '操作失败，请重试', icon: 'none' })
    }
  },

  async onCapsuleRemove(e) {
    const { id } = e.currentTarget.dataset
    const app = getApp()
    if (!app.globalData.userInfo) return
    try {
      const res = await call('subscribeCategory', { categoryId: id, action: 'unsubscribe' })
      const newIds = res.subscribed_categories || []
      app.globalData.userInfo.subscribed_categories = newIds
      this.setData({
        subscribedIds: newIds,
        subscribedMap: _toMap(newIds),
        subscribedCategories: _subscribedCats(this.data.categories, newIds),
      })
      wx.showToast({ title: '已取消订阅', icon: 'success' })
    } catch {
      wx.showToast({ title: '操作失败，请重试', icon: 'none' })
    }
  },

  onDealTap(e) { wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` }) },
  onReachBottom() { this.searchDeals(false) },
})
