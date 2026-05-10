const { call } = require('../../utils/api')

const BADGE_MAP = {
  newcomer: '🌱 新手探店',
  hunter: '🔍 优惠猎手',
  expert: '⭐ 资深达人',
  master: '👑 优惠大师',
}

Page({
  data: {
    user: null,
    deals: [],
    loading: true,
  },

  async onLoad(options) {
    const { id } = options
    if (!id) return wx.navigateBack()

    const res = await call('getUserProfile', { userId: id })
    if (res.error || !res.user) {
      wx.showToast({ title: '用户不存在', icon: 'none' })
      return wx.navigateBack()
    }

    const user = res.user
    if (user.badge && BADGE_MAP[user.badge]) {
      user.badgeLabel = BADGE_MAP[user.badge]
    }

    this.setData({ user, deals: res.deals || [], loading: false })
    wx.setNavigationBarTitle({ title: user.nickname || '用户主页' })
  },

  onDealTap(e) {
    wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` })
  },
})
