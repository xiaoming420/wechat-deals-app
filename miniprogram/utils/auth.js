/**
 * 检查是否已登录，未登录则引导授权
 * 注：当需要用户交互时，必须从用户点击手势上下文中调用此函数
 * @returns {Promise<string>} openid
 */
const ensureLogin = () => {
  return new Promise((resolve, reject) => {
    const app = getApp()
    if (app.globalData.userInfo && app.globalData.userInfo.openid) {
      resolve(app.globalData.userInfo.openid)
      return
    }
    // 使用 wx.login 获取授权码，然后调用登录云函数
    wx.login({
      success: () => {
        wx.cloud.callFunction({
          name: 'login',
          data: {},
          success: (result) => {
            if (!result.result || !result.result.openid) {
              reject(new Error('登录失败，请重试'))
              return
            }
            app.globalData.userInfo = { openid: result.result.openid }
            app.globalData.isLoggedIn = true
            resolve(result.result.openid)
          },
          fail: (err) => {
            console.error('login cloud function failed', err)
            reject(err)
          }
        })
      },
      fail: reject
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
