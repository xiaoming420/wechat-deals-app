const { call } = require('../../utils/api')

Page({
  data: {
    categories: [],          // 一级分类列表
    activeCategory: '全部',  // 当前选中分类
    deals: [],               // 优惠列表
    page: 1,
    hasMore: true,
    loading: false,
  },

  async onLoad() {
    await this.loadCategories()
    await this.loadDeals(true)
  },

  async loadCategories() {
    const categories = await call('getCategories')
    // 在头部插入"全部"
    const tabs = [{ name: '全部', icon: '🏷️' }, ...categories]
    this.setData({ categories: tabs })
  },

  async loadDeals(reset = false) {
    if (this.data.loading) return
    if (!reset && !this.data.hasMore) return
    this.setData({ loading: true })
    const page = reset ? 1 : this.data.page
    const res = await call('getDeals', {
      category1: this.data.activeCategory === '全部' ? '' : this.data.activeCategory,
      page,
      pageSize: 20,
    })
    this.setData({
      deals: reset ? res.deals : [...this.data.deals, ...res.deals],
      page: page + 1,
      hasMore: res.hasMore,
      loading: false,
    })
  },

  onTabChange(e) {
    const name = e.currentTarget.dataset.name
    this.setData({ activeCategory: name, page: 1 })
    this.loadDeals(true)
  },

  onDealTap(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/detail/detail?id=${id}` })
  },

  onReachBottom() {
    this.loadDeals(false)
  },

  onPullDownRefresh() {
    this.loadDeals(true).then(() => wx.stopPullDownRefresh())
  },
})
