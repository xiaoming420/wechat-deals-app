Page({
  data: {
    avatarUrl: '',
    avatarTempPath: '',
    nickname: '',
    saving: false,
  },

  // 用户选择头像
  onChooseAvatar(e) {
    this.setData({
      avatarUrl: e.detail.avatarUrl,
      avatarTempPath: e.detail.avatarUrl,
    })
  },

  // 用户输入昵称
  onNicknameInput(e) {
    this.setData({ nickname: e.detail.value })
  },

  // 点击完成
  async onDone() {
    const { nickname, avatarTempPath, saving } = this.data
    if (!nickname || saving) return

    this.setData({ saving: true })

    try {
      let avatarFileID = ''

      // 上传头像到云存储
      if (avatarTempPath) {
        const app = getApp()
        const openid = app.globalData.userInfo && app.globalData.userInfo.openid
        const ext = avatarTempPath.includes('.') ? avatarTempPath.split('.').pop().split('?')[0] : 'jpg'
        const cloudPath = `avatars/${openid}.${ext}`

        const uploadResult = await wx.cloud.uploadFile({
          cloudPath,
          filePath: avatarTempPath,
        })
        avatarFileID = uploadResult.fileID
      }

      // 调用 login 云函数更新昵称和头像
      const result = await new Promise((resolve, reject) => {
        wx.cloud.callFunction({
          name: 'login',
          data: { nickname, avatar: avatarFileID },
          success: (res) => resolve(res.result),
          fail: reject,
        })
      })

      // 更新全局用户信息
      const app = getApp()
      app.globalData.userInfo = {
        ...app.globalData.userInfo,
        nickname: result.nickname,
        avatar: result.avatar,
      }

      wx.showToast({ title: '保存成功', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 800)
    } catch (err) {
      console.error('setup-profile error:', err)
      wx.showToast({ title: '保存失败，请重试', icon: 'none' })
    } finally {
      this.setData({ saving: false })
    }
  },

  // 跳过
  onSkip() {
    wx.navigateBack()
  },
})
