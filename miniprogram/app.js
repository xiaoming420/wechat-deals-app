import { CLOUD_ENV_ID } from './config.js'

App({
  onLaunch() {
    wx.cloud.init({
      env: CLOUD_ENV_ID,
      traceUser: true,
    })
  },
  onError(msg, instance) {
    // Global error handler
  },
  globalData: {
    userInfo: null,
    openId: null,
    isLoggedIn: false,
  }
})
