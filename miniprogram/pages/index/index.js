const { call } = require('../../utils/api')

const CARD_TEXT_HEIGHT = 80  // 标题+标签区固定高度（px）
const GUTTER = 8             // 列间距（px）
const SIDE_PADDING = 8       // 两侧各 8px

Page({
  data: {
    categories: [],
    activeCategory: '全部',
    deals: [],               // 保留用于判断 hasMore 提示
    leftColumn: [],
    rightColumn: [],
    page: 1,
    hasMore: true,
    loading: false,
    sortBy: 'newest',
  },

  _cardWidth: 0,             // 计算后缓存，非响应式

  async onLoad(options) {
    const { windowWidth } = wx.getSystemInfoSync()
    this._cardWidth = (windowWidth - SIDE_PADDING * 2 - GUTTER) / 2
    this._leftHeight = 0
    this._rightHeight = 0
    // 并行加载分类和内容，不再串行等待
    const [_] = await Promise.all([
      this.loadCategories(),
      this.loadDeals(true),
    ])
    // 支持从分类页携带参数跳转（category1 / category2）
    if (options.category1) {
      this.setData({ activeCategory: decodeURIComponent(options.category1) })
      this.loadDeals(true)
    }
  },

  async loadCategories() {
    const res = await call('getCategories')
    const cats = Array.isArray(res) ? res : (res.categories || [])
    const tabs = [{ name: '全部', icon: '🏷️' }, ...cats]
    this.setData({ categories: tabs })
  },

  async loadDeals(reset = false) {
    if (this.data.loading) return
    if (!reset && !this.data.hasMore) return
    this.setData({ loading: true })
    try {
      const page = reset ? 1 : this.data.page
      const res = await call('getDeals', {
        category1: this.data.activeCategory === '全部' ? '' : this.data.activeCategory,
        page,
        pageSize: 10,
        sort: this.data.sortBy,
      })
      const newDeals = res.deals || []
      if (reset) {
        this._leftHeight = 0
        this._rightHeight = 0
        this.setData({ leftColumn: [], rightColumn: [], deals: [] })
      }
      this._distributeDeals(newDeals)
      this.setData({
        deals: reset ? newDeals : [...this.data.deals, ...newDeals],
        page: page + 1,
        hasMore: res.hasMore ?? false,
        loading: false,
      })
      if (this._pendingReset) {
        this._pendingReset = false
        this.loadDeals(true)
      }
    } catch (err) {
      console.error('loadDeals failed', err)
      this.setData({ loading: false })
      if (this._pendingReset) {
        this._pendingReset = false
        this.loadDeals(true)
      }
    }
  },

  _distributeDeals(newDeals) {
    const cardWidth = this._cardWidth
    // 用固定默认比例（4:3）估算图片高度，不等待 getImageInfo 网络请求
    const DEFAULT_IMG_RATIO = 4 / 3

    const left = [...this.data.leftColumn]
    const right = [...this.data.rightColumn]
    newDeals.forEach((deal) => {
      const imgHeight = (deal.images && deal.images.length)
        ? cardWidth / DEFAULT_IMG_RATIO
        : 0
      const cardHeight = imgHeight + CARD_TEXT_HEIGHT
      if (this._leftHeight <= this._rightHeight) {
        left.push({ ...deal, cardHeight })
        this._leftHeight += cardHeight
      } else {
        right.push({ ...deal, cardHeight })
        this._rightHeight += cardHeight
      }
    })
    this.setData({ leftColumn: left, rightColumn: right })
  },

  onSortChange(e) {
    const sortBy = e.currentTarget.dataset.sort
    if (sortBy === this.data.sortBy) return
    this.setData({ sortBy, page: 1 })
    if (this.data.loading) {
      this._pendingReset = true
    } else {
      this.loadDeals(true)
    }
  },

  onTabChange(e) {
    const name = e.currentTarget.dataset.name
    this.setData({ activeCategory: name, page: 1 })
    if (this.data.loading) {
      this._pendingReset = true
    } else {
      this.loadDeals(true)
    }
  },

  onDealTap(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/detail/detail?id=${id}` })
  },

  onAuthorTap(e) {
    const id = e.currentTarget.dataset.id
    if (!id) return
    wx.navigateTo({ url: `/pages/user/user?id=${id}` })
  },

  onReachBottom() {
    this.loadDeals(false)
  },

  onPullDownRefresh() {
    this.loadDeals(true).finally(() => wx.stopPullDownRefresh())
  },
})
