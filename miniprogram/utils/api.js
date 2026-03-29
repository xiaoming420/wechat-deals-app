/**
 * 封装云函数调用，统一错误处理
 * @param {string} name 云函数名称
 * @param {object} data 参数
 * @returns {Promise}
 */
const call = (name, data = {}) => {
  return new Promise((resolve, reject) => {
    wx.cloud.callFunction({
      name,
      data,
      success: res => {
        resolve(res.result)
      },
      fail: err => {
        console.error(`云函数 ${name} 调用失败`, err)
        wx.showToast({ title: '网络错误，请重试', icon: 'none' })
        reject(err)
      }
    })
  })
}

module.exports = { call }
