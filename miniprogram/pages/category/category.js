const { call } = require('../../utils/api')

Page({
  data: {
    categories: [],
    activeLevel1: null,
    keyword: '',
    deals: [],
    loading: false,
    page: 1,
    hasMore: true,
  },

  async onLoad() {
    try {
      const categories = await call('getCategories')
      this.setData({ categories: categories.filter(c => c.name !== '全部') })
    } catch (err) {
      console.error('getCategories failed', err)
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

  onDealTap(e) { wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` }) },
  onReachBottom() { this.searchDeals(false) },
})
