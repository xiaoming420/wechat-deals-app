const { call } = require('../../utils/api')
const { ensureLogin } = require('../../utils/auth')

const ADMIN_OPENIDS = ['ou4JO5a64Fz5EeKnVKjvD12NrqAE']

/** 将 Date 对象 / ISO 字符串格式化为 MM-DD HH:mm */
function formatTime(raw) {
  if (!raw) return ''
  const d = raw instanceof Date ? raw : new Date(raw)
  if (isNaN(d.getTime())) return ''
  const pad = n => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

Page({
  data: {
    deal: null,
    isSaved: false,
    isAdmin: false,
    comments: [],
    commentInput: '',
    submittingComment: false,
  },

  async onLoad(options) {
    const deal = await call('getDealDetail', { id: options.id })
    if (deal) deal.created_at_fmt = formatTime(deal.created_at)
    const app = getApp()
    const userInfo = app.globalData.userInfo
    const isSaved = userInfo ? (userInfo.saved_deals || []).includes(options.id) : false
    const isAdmin = userInfo ? ADMIN_OPENIDS.includes(userInfo.openid) : false
    this.setData({ deal, isSaved, isAdmin })
    const rawComments = await call('getComments', { dealId: options.id })
    const comments = (rawComments || []).map(c => ({ ...c, created_at: formatTime(c.created_at) }))
    this.setData({ comments })
  },

  async onToggleSave() {
    try { await ensureLogin() } catch { return wx.showToast({ title: '请先登录', icon: 'none' }) }
    const res = await call('toggleSave', { dealId: this.data.deal._id })
    this.setData({ isSaved: res.saved })
    wx.showToast({ title: res.saved ? '已收藏' : '已取消收藏', icon: 'success' })
  },

  onShareAppMessage() {
    return { title: this.data.deal?.title, path: `/pages/detail/detail?id=${this.data.deal?._id}` }
  },

  onAuthorTap() {
    const id = this.data.deal?.created_by
    if (!id) return
    wx.navigateTo({ url: `/pages/user/user?id=${id}` })
  },

  async onDelete() {
    const { deal } = this.data
    const confirmed = await new Promise(resolve => {
      wx.showModal({
        title: '确认删除',
        content: '确定删除这条优惠？此操作不可撤销',
        confirmColor: '#e53935',
        success: res => resolve(res.confirm),
      })
    })
    if (!confirmed) return
    try {
      await call('reviewDeal', { dealId: deal._id, action: 'delete' })
      wx.showToast({ title: '已删除', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 1500)
    } catch (err) {
      wx.showToast({ title: err.message || '删除失败，请重试', icon: 'none' })
    }
  },

  onCommentInput(e) { this.setData({ commentInput: e.detail.value }) },

  async onSubmitComment() {
    try { await ensureLogin() } catch { return wx.showToast({ title: '请先登录', icon: 'none' }) }
    if (!this.data.commentInput.trim()) return wx.showToast({ title: '评论不能为空', icon: 'none' })
    if (this.data.submittingComment) return
    this.setData({ submittingComment: true })
    try {
      await call('addComment', { dealId: this.data.deal._id, content: this.data.commentInput })
      const rawComments = await call('getComments', { dealId: this.data.deal._id })
      const comments = (rawComments || []).map(c => ({ ...c, created_at: formatTime(c.created_at) }))
      this.setData({ comments, commentInput: '' })
      wx.showToast({ title: '评论成功', icon: 'success' })
    } catch {
      wx.showToast({ title: '发送失败，请重试', icon: 'none' })
    } finally {
      this.setData({ submittingComment: false })
    }
  },
})
