/**
 * 检查是否已登录，未登录则引导授权
 * @returns {Promise<string>} openid
 */
const ensureLogin = () => {
  return new Promise((resolve, reject) => {
    const app = getApp()
    if (app.globalData.userInfo) {
      resolve(app.globalData.userInfo.openid)
      return
    }
    wx.getUserProfile({
      desc: '用于完善用户信息',
      success: (res) => {
        wx.cloud.callFunction({
          name: 'login',
          data: {
            nickname: res.userInfo.nickName,
            avatar: res.userInfo.avatarUrl,
          },
          success: (result) => {
            app.globalData.userInfo = { openid: result.result.openid, ...res.userInfo }
            resolve(result.result.openid)
          },
          fail: reject
        })
      },
      fail: reject
    })
  })
}

module.exports = { ensureLogin }
