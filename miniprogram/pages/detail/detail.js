const { call } = require('../../utils/api')
const { ensureLogin } = require('../../utils/auth')

Page({
  data: {
    deal: null,
    isSaved: false,
    comments: [],
    commentInput: '',
    submittingComment: false,
  },

  async onLoad(options) {
    const deal = await call('getDealDetail', { id: options.id })
    const app = getApp()
    const userInfo = app.globalData.userInfo
    const isSaved = userInfo ? (userInfo.saved_deals || []).includes(options.id) : false
    this.setData({ deal, isSaved })
    const comments = await call('getComments', { dealId: options.id })
    this.setData({ comments })
  },

  async onToggleSave() {
    try { await ensureLogin() } catch { return wx.showToast({ title: '请先登录', icon: 'none' }) }
    const res = await call('toggleSave', { dealId: this.data.deal._id })
    this.setData({ isSaved: res.saved })
    wx.showToast({ title: res.saved ? '已收藏' : '已取消收藏', icon: 'success' })
  },

  onShare() {
    return { title: this.data.deal.title, path: `/pages/detail/detail?id=${this.data.deal._id}` }
  },

  onCommentInput(e) { this.setData({ commentInput: e.detail.value }) },

  async onSubmitComment() {
    try { await ensureLogin() } catch { return wx.showToast({ title: '请先登录', icon: 'none' }) }
    if (!this.data.commentInput.trim()) return wx.showToast({ title: '评论不能为空', icon: 'none' })
    if (this.data.submittingComment) return
    this.setData({ submittingComment: true })
    try {
      await call('addComment', { dealId: this.data.deal._id, content: this.data.commentInput })
      const comments = await call('getComments', { dealId: this.data.deal._id })
      this.setData({ comments, commentInput: '' })
      wx.showToast({ title: '评论成功', icon: 'success' })
    } catch {
      wx.showToast({ title: '发送失败，请重试', icon: 'none' })
    } finally {
      this.setData({ submittingComment: false })
    }
  },
})
