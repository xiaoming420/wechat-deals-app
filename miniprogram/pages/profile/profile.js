const { call } = require('../../utils/api')
const { ensureLogin } = require('../../utils/auth')

Page({
  data: {
    userInfo: null,
    myDeals: [],
    savedDeals: [],
    activeTab: 'saved',
  },

  async onLoad() {
    const app = getApp()
    if (app.globalData.userInfo) {
      this.setData({ userInfo: app.globalData.userInfo })
      await this.loadMyData()
    }
  },

  async onLogin() {
    try {
      await ensureLogin()
      const app = getApp()
      this.setData({ userInfo: app.globalData.userInfo })
      await this.loadMyData()
    } catch {
      wx.showToast({ title: '登录失败，请重试', icon: 'none' })
    }
  },

  async loadMyData() {
    const [savedRes, myRes] = await Promise.all([
      call('getDeals', { savedByMe: true, page: 1, pageSize: 50 }),
      call('getDeals', { publishedByMe: true, page: 1, pageSize: 50 }),
    ])
    this.setData({ savedDeals: savedRes.deals || [], myDeals: myRes.deals || [] })
  },

  onTabSwitch(e) { this.setData({ activeTab: e.currentTarget.dataset.tab }) },
  onDealTap(e) { wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` }) },
})
