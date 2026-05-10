const { call } = require('../../utils/api')
const { ensureLogin, logout } = require('../../utils/auth')

const ADMIN_OPENIDS = ['ou4JO5a64Fz5EeKnVKjvD12NrqAE']

Page({
  data: {
    userInfo: null,
    myDeals: [],
    savedDeals: [],
    activeTab: 'saved',
    // 内联编辑
    editNickname: null,      // null = 未修改
    editAvatar: '',          // 新选头像临时路径
    editAvatarPath: '',      // 上传用
    hasProfileChange: false,
    savingProfile: false,
    // 首次登录设置资料弹窗
    showSetupModal: false,
    setupAvatar: '',
    setupAvatarPath: '',
    setupNickname: '',
    savingSetup: false,
    // 积分商城
    BADGE_MAP: {
      newcomer: '🌱 新手探店',
      hunter: '🔍 优惠猎手',
      expert: '⭐ 资深达人',
      master: '👑 优惠大师',
    },
    BADGE_TIERS: [
      { key: 'newcomer', label: '🌱 新手探店', cost: 30 },
      { key: 'hunter',   label: '🔍 优惠猎手', cost: 100 },
      { key: 'expert',   label: '⭐ 资深达人', cost: 300 },
      { key: 'master',   label: '👑 优惠大师', cost: 600 },
    ],
    GIFTS: [
      { name: '京东E卡50元',  cost: 200 },
      { name: '京东E卡100元', cost: 380 },
    ],
    redeemingKey: '',   // 防止重复点击
    isAdmin: false,
  },

  async onLoad() {
    const app = getApp()
    if (app.globalData.userInfo) {
      this.setData({ userInfo: app.globalData.userInfo })
      const isAdmin = ADMIN_OPENIDS.includes(app.globalData.userInfo.openid)
      this.setData({ isAdmin })
      await this.loadMyData()
    }
  },

  onShow() {
    const app = getApp()
    if (app.globalData.userInfo) {
      this.setData({
        userInfo: app.globalData.userInfo,
        editNickname: null,
        editAvatar: '',
        hasProfileChange: false,
        isAdmin: ADMIN_OPENIDS.includes(app.globalData.userInfo.openid),
      })
      this.loadMyData()
    }
  },

  onChooseAvatar(e) {
    this.setData({
      editAvatar: e.detail.avatarUrl,
      editAvatarPath: e.detail.avatarUrl,
      hasProfileChange: true,
    })
  },

  onNicknameInput(e) {
    const val = e.detail.value
    const current = (this.data.userInfo && this.data.userInfo.nickname) || ''
    this.setData({ editNickname: val, hasProfileChange: val !== current || !!this.data.editAvatar })
  },

  async onSaveProfile() {
    const { editNickname, editAvatarPath, savingProfile, userInfo } = this.data
    if (savingProfile) return
    const nickname = editNickname !== null ? editNickname.trim() : (userInfo.nickname || '')
    if (!nickname) { wx.showToast({ title: '昵称不能为空', icon: 'none' }); return }

    this.setData({ savingProfile: true })
    try {
      let avatarFileID = userInfo.avatar || ''
      if (editAvatarPath) {
        const app = getApp()
        const openid = app.globalData.userInfo.openid
        const ext = editAvatarPath.includes('.') ? editAvatarPath.split('.').pop().split('?')[0] : 'jpg'
        const res = await wx.cloud.uploadFile({ cloudPath: `avatars/${openid}.${ext}`, filePath: editAvatarPath })
        avatarFileID = res.fileID
      }
      const result = await new Promise((resolve, reject) => {
        wx.cloud.callFunction({
          name: 'login',
          data: { nickname, avatar: avatarFileID },
          success: r => resolve(r.result),
          fail: reject,
        })
      })
      const app = getApp()
      app.globalData.userInfo = { ...app.globalData.userInfo, nickname: result.nickname, avatar: result.avatar }
      this.setData({ userInfo: app.globalData.userInfo, editNickname: null, editAvatar: '', editAvatarPath: '', hasProfileChange: false })
      wx.showToast({ title: '保存成功', icon: 'success' })
    } catch (err) {
      console.error('save profile error:', err)
      wx.showToast({ title: '保存失败，请重试', icon: 'none' })
    } finally {
      this.setData({ savingProfile: false })
    }
  },

  async onLogin() {
    try {
      await ensureLogin()
      const app = getApp()
      const u = app.globalData.userInfo
      this.setData({ userInfo: u, isAdmin: ADMIN_OPENIDS.includes(u.openid) })
      await this.loadMyData()
      // 新用户或还没设置过资料，弹出设置面板
      if (!u.avatar || u.nickname === '微信用户') {
        this.setData({ showSetupModal: true, setupAvatar: '', setupAvatarPath: '', setupNickname: '' })
      }
    } catch {
      wx.showToast({ title: '登录失败，请重试', icon: 'none' })
    }
  },

  onSetupChooseAvatar(e) {
    this.setData({ setupAvatar: e.detail.avatarUrl, setupAvatarPath: e.detail.avatarUrl })
  },

  onSetupNicknameInput(e) {
    this.setData({ setupNickname: e.detail.value })
  },

  async onSetupSave() {
    const { setupNickname, setupAvatarPath, savingSetup } = this.data
    if (savingSetup) return
    const nickname = setupNickname.trim()
    if (!nickname) { wx.showToast({ title: '请输入昵称', icon: 'none' }); return }

    this.setData({ savingSetup: true })
    try {
      const app = getApp()
      const openid = app.globalData.userInfo.openid
      let avatarFileID = ''
      if (setupAvatarPath) {
        const ext = setupAvatarPath.includes('.') ? setupAvatarPath.split('.').pop().split('?')[0] : 'jpg'
        const res = await wx.cloud.uploadFile({ cloudPath: `avatars/${openid}.${ext}`, filePath: setupAvatarPath })
        avatarFileID = res.fileID
      }
      const result = await new Promise((resolve, reject) => {
        wx.cloud.callFunction({
          name: 'login',
          data: { nickname, avatar: avatarFileID },
          success: r => resolve(r.result),
          fail: reject,
        })
      })
      app.globalData.userInfo = { ...app.globalData.userInfo, nickname: result.nickname, avatar: result.avatar }
      this.setData({
        userInfo: app.globalData.userInfo,
        showSetupModal: false,
        setupAvatar: '', setupAvatarPath: '', setupNickname: '',
      })
      wx.showToast({ title: '设置成功', icon: 'success' })
    } catch (err) {
      console.error('setup save error:', err)
      wx.showToast({ title: '保存失败，请重试', icon: 'none' })
    } finally {
      this.setData({ savingSetup: false })
    }
  },

  onSetupSkip() {
    this.setData({ showSetupModal: false })
  },

  async loadMyData() {
    const [savedRes, myRes, loginRes] = await Promise.all([
      call('getDeals', { savedByMe: true, page: 1, pageSize: 50 }),
      call('getDeals', { publishedByMe: true, page: 1, pageSize: 50 }),
      call('login'),
    ])
    const app = getApp()
    if (loginRes && loginRes.openid) {
      app.globalData.userInfo = {
        ...app.globalData.userInfo,
        points: loginRes.points || 0,
        badge: loginRes.badge || '',
      }
    }
    const user = app.globalData.userInfo || {}
    this.setData({
      savedDeals: savedRes.deals || [],
      myDeals: myRes.deals || [],
      userInfo: { ...this.data.userInfo, points: user.points || 0, badge: user.badge || '' },
    })
  },

  onTabSwitch(e) {
    const tab = e.currentTarget.dataset.tab
    this.setData({ activeTab: tab })
  },

  async onRedeemBadge(e) {
    const { key, cost } = e.currentTarget.dataset
    const points = (this.data.userInfo && this.data.userInfo.points) || 0
    if (points < cost) {
      wx.showToast({ title: `积分不足，还差 ${cost - points} 分`, icon: 'none' })
      return
    }
    if (this.data.redeemingKey) return
    this.setData({ redeemingKey: key })
    try {
      const result = await call('redeemPoints', { type: 'badge', target: key })
      const app = getApp()
      if (app.globalData.userInfo) {
        app.globalData.userInfo.points = result.remaining_points
        this.setData({ userInfo: { ...this.data.userInfo, points: result.remaining_points } })
      }
      wx.showToast({ title: '申请已提交！', icon: 'success' })
    } catch {
      wx.showToast({ title: '兑换失败，请重试', icon: 'none' })
    } finally {
      this.setData({ redeemingKey: '' })
    }
  },

  async onRedeemGift(e) {
    const { name, cost } = e.currentTarget.dataset
    const points = (this.data.userInfo && this.data.userInfo.points) || 0
    if (points < cost) {
      wx.showToast({ title: `积分不足，还差 ${cost - points} 分`, icon: 'none' })
      return
    }
    wx.showModal({
      title: '确认兑换',
      content: `消耗 ${cost} 积分兑换「${name}」，工作人员将在3个工作日内联系你`,
      success: async (res) => {
        if (!res.confirm) return
        if (this.data.redeemingKey) return
        this.setData({ redeemingKey: name })
        try {
          const result = await call('redeemPoints', { type: 'gift', target: name })
          const app = getApp()
          if (app.globalData.userInfo) {
            app.globalData.userInfo.points = result.remaining_points
            this.setData({ userInfo: { ...this.data.userInfo, points: result.remaining_points } })
          }
          wx.showToast({ title: '申请已提交！', icon: 'success' })
        } catch {
          wx.showToast({ title: '兑换失败，请重试', icon: 'none' })
        } finally {
          this.setData({ redeemingKey: '' })
        }
      }
    })
  },

  onDealTap(e) {
    wx.navigateTo({ url: `/pages/detail/detail?id=${e.currentTarget.dataset.id}` })
  },

  onGoAdmin() {
    wx.navigateTo({ url: '/pages/admin/admin' })
  },

  onEditProfile() {
    wx.navigateTo({ url: '/pages/setup-profile/setup-profile' })
  },

  onLogout() {
    logout()
    this.setData({ userInfo: null, myDeals: [], savedDeals: [], editNickname: null, editAvatar: '', hasProfileChange: false, showSetupModal: false, isAdmin: false, activeTab: 'saved', redeemingKey: '' })
  },
})
