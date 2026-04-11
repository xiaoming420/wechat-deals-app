/**
 * 检查是否已登录，未登录则引导授权
 * 首次登录后若 isNewUser 为 true，自动跳转 setup-profile 页面
 * @returns {Promise<string>} openid
 */
const ensureLogin = () => {
  return new Promise((resolve, reject) => {
    const app = getApp()
    if (app.globalData.userInfo && app.globalData.userInfo.openid) {
      resolve(app.globalData.userInfo.openid)
      return
    }
    wx.login({
      success: () => {
        wx.cloud.callFunction({
          name: 'login',
          data: {},
          success: (res) => {
            const result = res.result
            if (!result || !result.openid) {
              reject(new Error('登录失败，请重试'))
              return
            }
            app.globalData.userInfo = {
              openid: result.openid,
              nickname: result.nickname || '微信用户',
              avatar: result.avatar || '',
              subscribed_categories: result.subscribed_categories || [],
            }
            app.globalData.isLoggedIn = true

            // 首次登录，跳转设置页
            if (result.isNewUser) {
              wx.navigateTo({ url: '/pages/setup-profile/setup-profile' })
            }

            resolve(result.openid)
          },
          fail: (err) => {
            console.error('login cloud function failed', err)
            reject(err)
          },
        })
      },
      fail: reject,
    })
  })
}

/**
 * 登出用户
 */
const logout = () => {
  const app = getApp()
  app.globalData.userInfo = null
  app.globalData.isLoggedIn = false
}

module.exports = { ensureLogin, logout }
