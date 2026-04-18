const { call } = require('../../utils/api')

// 管理员 openid 白名单 — 与 reviewDeal 云函数保持一致
const ADMIN_OPENIDS = ['ou4JO5a64Fz5EeKnVKjvD12NrqAE']

Page({
  data: {
    isAdmin: false,
    pendingDeals: [],
    loading: false,
    expandedId: '',
    processingId: '',
  },

  async onLoad() {
    const app = getApp()
    const openid = app.globalData.userInfo && app.globalData.userInfo.openid
    const isAdmin = ADMIN_OPENIDS.includes(openid)
    this.setData({ isAdmin })
    if (isAdmin) {
      await this.loadPendingDeals()
    }
  },

  async loadPendingDeals() {
    this.setData({ loading: true })
    try {
      const res = await call('getDeals', { status: 'pending', page: 1, pageSize: 50 })
      this.setData({ pendingDeals: res.deals || [] })
    } finally {
      this.setData({ loading: false })
    }
  },

  onPreviewImage(e) {
    const { src, urls } = e.currentTarget.dataset
    wx.previewImage({ current: src, urls })
  },

  onToggleDetail(e) {
    const id = e.currentTarget.dataset.id
    this.setData({ expandedId: this.data.expandedId === id ? '' : id })
  },

  async onApprove(e) {
    const id = e.currentTarget.dataset.id
    if (this.data.processingId) return
    this.setData({ processingId: id })
    try {
      await call('reviewDeal', { dealId: id, action: 'approve' })
      this.setData({
        pendingDeals: this.data.pendingDeals.filter(d => d._id !== id),
        expandedId: '',
      })
      wx.showToast({ title: '已通过', icon: 'success' })
    } catch {
      wx.showToast({ title: '操作失败', icon: 'none' })
    } finally {
      this.setData({ processingId: '' })
    }
  },

  async onReject(e) {
    const id = e.currentTarget.dataset.id
    if (this.data.processingId) return
    this.setData({ processingId: id })
    try {
      await call('reviewDeal', { dealId: id, action: 'reject' })
      this.setData({
        pendingDeals: this.data.pendingDeals.filter(d => d._id !== id),
        expandedId: '',
      })
      wx.showToast({ title: '已拒绝', icon: 'none' })
    } catch {
      wx.showToast({ title: '操作失败', icon: 'none' })
    } finally {
      this.setData({ processingId: '' })
    }
  },
})
