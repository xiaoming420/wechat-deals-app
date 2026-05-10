const { call } = require('../../utils/api')
const { ensureLogin } = require('../../utils/auth')

Page({
  data: {
    categories: [],
    subCategories: [],
    form: {
      title: '', description: '', category1: '', category2: '',
      discount_label: '', images: [], expire_at: '',
    },
    uploading: false,
    submitting: false,
  },

  async onLoad() {
    const categories = await call('getCategories')
    this.setData({ categories: categories.filter(c => c.name !== '全部') })
  },

  onInput(e) {
    const key = e.currentTarget.dataset.key
    this.setData({ [`form.${key}`]: e.detail.value })
  },

  onCategory1Change(e) {
    const cat = this.data.categories[e.detail.value]
    this.setData({ 'form.category1': cat.name, 'form.category2': '', subCategories: cat.children || [] })
  },

  onCategory2Change(e) {
    const sub = this.data.subCategories[e.detail.value]
    this.setData({ 'form.category2': sub.name })
  },

  onDateChange(e) { this.setData({ 'form.expire_at': e.detail.value }) },

  async onChooseImage() {
    const res = await wx.chooseMedia({ count: 3, mediaType: ['image'], sizeType: ['compressed'] })
    this.setData({ uploading: true })
    try {
      const urls = await Promise.all(res.tempFiles.map(async (file) => {
        const name = `deals/${Date.now()}_${Math.random().toString(36).slice(2)}.jpg`
        const uploadRes = await wx.cloud.uploadFile({ cloudPath: name, filePath: file.tempFilePath })
        return uploadRes.fileID
      }))
      this.setData({ 'form.images': [...this.data.form.images, ...urls] })
    } catch {
      wx.showToast({ title: '图片上传失败，请重试', icon: 'none' })
    } finally {
      this.setData({ uploading: false })
    }
  },

  onRemoveImage(e) {
    const idx = e.currentTarget.dataset.index
    const images = [...this.data.form.images]
    images.splice(idx, 1)
    this.setData({ 'form.images': images })
  },

  async onSubmit() {
    try { await ensureLogin() } catch { return wx.showToast({ title: '请先登录', icon: 'none' }) }
    if (!this.data.form.title || !this.data.form.category1) return wx.showToast({ title: '请填写标题和分类', icon: 'none' })
    if (this.data.form.images.length === 0) return wx.showToast({ title: '请至少上传一张图片', icon: 'none' })
    const today = new Date().toISOString().slice(0, 10)
    if (this.data.form.expire_at && this.data.form.expire_at < today) return wx.showToast({ title: '有效期不能早于今天', icon: 'none' })
    this.setData({ submitting: true })
    try {
      const res = await call('publishDeal', this.data.form)
      if (res.warning) {
        wx.showModal({
          title: '提示', content: res.warning,
          success: async (modal) => {
            if (modal.confirm) {
              try {
                await call('publishDeal', { ...this.data.form, force: true })
                wx.showToast({ title: '提交成功，等待审核', icon: 'success' })
                wx.navigateBack()
              } catch {
                wx.showToast({ title: '提交失败，请重试', icon: 'none' })
              }
            }
          }
        })
      } else if (res.success) {
        wx.showToast({ title: '提交成功，等待审核', icon: 'success' })
        wx.navigateBack()
      }
    } catch {
      wx.showToast({ title: '提交失败，请重试', icon: 'none' })
    } finally {
      this.setData({ submitting: false })
    }
  },
})
