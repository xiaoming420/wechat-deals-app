App({
  onLaunch() {
    wx.cloud.init({
      env: 'your-env-id',   // 替换为你的云环境 ID（云开发控制台可查）
      traceUser: true,
    })
  },
  globalData: {
    userInfo: null,
  }
})
