# 用户昵称与头像设置 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 首次登录后自动跳转设置页，让用户通过微信新规范 API 填写昵称和头像，保存到云数据库并同步到全局状态。

**Architecture:** 新增 `setup-profile` 页面，改造 `login` 云函数返回 `isNewUser` 字段，改造 `auth.js` 的 `ensureLogin` 在首次登录后自动跳转，`setup-profile` 页面调用 `login` 云函数更新用户信息。

**Tech Stack:** 微信小程序原生框架、wx-server-sdk、云存储（上传头像）

---

## 文件结构

| 操作 | 文件 | 说明 |
|------|------|------|
| 修改 | `cloudfunctions/login/index.js` | 返回 `isNewUser`，支持更新昵称/头像 |
| 修改 | `miniprogram/utils/auth.js` | `ensureLogin` 首次登录后跳转设置页 |
| 修改 | `miniprogram/app.json` | 新增 setup-profile 路由 |
| 创建 | `miniprogram/pages/setup-profile/setup-profile.js` | 页面逻辑 |
| 创建 | `miniprogram/pages/setup-profile/setup-profile.wxml` | 页面结构 |
| 创建 | `miniprogram/pages/setup-profile/setup-profile.wxss` | 页面样式 |
| 创建 | `miniprogram/pages/setup-profile/setup-profile.json` | 页面配置 |

---

## Task 1: 改造 login 云函数

**Files:**
- Modify: `cloudfunctions/login/index.js`

- [ ] **Step 1: 更新 login/index.js**

将文件完整替换为：

```js
const cloud = require('wx-server-sdk')
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV })
const db = cloud.database()

exports.main = async (event) => {
  try {
    const { OPENID } = cloud.getWXContext()

    const { data } = await db.collection('users')
      .where({ _id: OPENID })
      .get()

    const isNewUser = data.length === 0

    if (isNewUser) {
      await db.collection('users').add({
        data: {
          _id: OPENID,
          nickname: '微信用户',
          avatar: '',
          phone: '',
          phone_verified: false,
          saved_deals: [],
          subscribed_categories: [],
          created_at: db.serverDate(),
          deal_count: 0,
        }
      })
    } else if (event.nickname) {
      // 更新昵称和头像
      await db.collection('users').doc(OPENID).update({
        data: {
          nickname: event.nickname,
          avatar: event.avatar || '',
          last_login_at: db.serverDate(),
        }
      })
    } else {
      await db.collection('users').doc(OPENID).update({
        data: { last_login_at: db.serverDate() }
      })
    }

    // 读取最新用户信息返回
    const { data: userData } = await db.collection('users')
      .where({ _id: OPENID })
      .get()
    const user = userData[0] || {}

    return {
      openid: OPENID,
      isNewUser,
      nickname: user.nickname || '微信用户',
      avatar: user.avatar || '',
      subscribed_categories: user.subscribed_categories || [],
    }
  } catch (error) {
    console.error('Login error:', error)
    throw error
  }
}
```

- [ ] **Step 2: 在微信开发者工具中重新部署 login 云函数**

右键 `cloudfunctions/login` → 上传并部署（云端安装依赖），等待部署成功提示。

- [ ] **Step 3: 提交**

```bash
cd /Users/kaiming/Code/wechat-deals-app
git add cloudfunctions/login/index.js
git commit -m "feat: login 云函数支持 isNewUser 返回和昵称头像更新"
```

---

## Task 2: 新增 setup-profile 路由到 app.json

**Files:**
- Modify: `miniprogram/app.json`

- [ ] **Step 1: 在 pages 数组末尾追加路由**

将 `miniprogram/app.json` 的 `pages` 数组改为：

```json
"pages": [
  "pages/index/index",
  "pages/category/category",
  "pages/publish/publish",
  "pages/profile/profile",
  "pages/detail/detail",
  "pages/setup-profile/setup-profile"
]
```

- [ ] **Step 2: 提交**

```bash
git add miniprogram/app.json
git commit -m "feat: 新增 setup-profile 路由"
```

---

## Task 3: 创建 setup-profile 页面文件

**Files:**
- Create: `miniprogram/pages/setup-profile/setup-profile.json`
- Create: `miniprogram/pages/setup-profile/setup-profile.wxml`
- Create: `miniprogram/pages/setup-profile/setup-profile.wxss`
- Create: `miniprogram/pages/setup-profile/setup-profile.js`

- [ ] **Step 1: 创建 setup-profile.json**

```json
{
  "navigationBarTitleText": "设置资料",
  "navigationBarBackgroundColor": "#ff6b35",
  "navigationBarTextStyle": "white"
}
```

- [ ] **Step 2: 创建 setup-profile.wxml**

```xml
<view class="container">
  <view class="subtitle">让大家认识你</view>

  <!-- 头像选择 -->
  <view class="avatar-section">
    <button class="avatar-btn" open-type="chooseAvatar" bindchooseavatar="onChooseAvatar">
      <image
        wx:if="{{avatarUrl}}"
        class="avatar-preview"
        src="{{avatarUrl}}"
        mode="aspectFill"
      />
      <view wx:else class="avatar-placeholder">
        <text class="avatar-icon">👤</text>
        <text class="avatar-hint">点击设置头像</text>
      </view>
    </button>
  </view>

  <!-- 昵称输入 -->
  <view class="nickname-section">
    <view class="label">昵称</view>
    <input
      class="nickname-input"
      type="nickname"
      placeholder="请输入昵称"
      value="{{nickname}}"
      bindinput="onNicknameInput"
    />
  </view>

  <!-- 完成按钮 -->
  <button
    class="btn-done {{nickname ? '' : 'disabled'}}"
    disabled="{{!nickname || saving}}"
    bindtap="onDone"
  >{{saving ? '保存中...' : '完成'}}</button>

  <!-- 跳过 -->
  <view class="btn-skip" bindtap="onSkip">跳过，稍后设置</view>
</view>
```

- [ ] **Step 3: 创建 setup-profile.wxss**

```css
.container {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 60rpx 48rpx;
  min-height: 100vh;
  background: var(--bg);
}

.subtitle {
  font-size: 28rpx;
  color: var(--text-sub);
  margin-bottom: 60rpx;
}

.avatar-section {
  margin-bottom: 60rpx;
}

.avatar-btn {
  width: 180rpx;
  height: 180rpx;
  border-radius: 50%;
  padding: 0;
  background: var(--white);
  border: none;
  box-shadow: var(--shadow);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.avatar-btn::after {
  border: none;
}

.avatar-preview {
  width: 180rpx;
  height: 180rpx;
  border-radius: 50%;
}

.avatar-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8rpx;
}

.avatar-icon {
  font-size: 72rpx;
}

.avatar-hint {
  font-size: 20rpx;
  color: var(--text-sub);
}

.nickname-section {
  width: 100%;
  background: var(--white);
  border-radius: var(--radius);
  padding: 24rpx 32rpx;
  margin-bottom: 48rpx;
  box-shadow: var(--shadow);
}

.label {
  font-size: 24rpx;
  color: var(--text-sub);
  margin-bottom: 12rpx;
}

.nickname-input {
  font-size: 32rpx;
  color: var(--text-main);
  width: 100%;
}

.btn-done {
  width: 100%;
  background: var(--primary);
  color: var(--white);
  border-radius: 48rpx;
  font-size: 32rpx;
  padding: 24rpx 0;
  margin-bottom: 32rpx;
}

.btn-done.disabled {
  background: #cccccc;
}

.btn-skip {
  font-size: 26rpx;
  color: var(--text-sub);
  padding: 16rpx;
}
```

- [ ] **Step 4: 创建 setup-profile.js**

```js
const { call } = require('../../utils/api')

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
```

- [ ] **Step 5: 提交**

```bash
git add miniprogram/pages/setup-profile/
git commit -m "feat: 新增 setup-profile 页面（头像 + 昵称设置）"
```

---

## Task 4: 改造 auth.js 的 ensureLogin

**Files:**
- Modify: `miniprogram/utils/auth.js`

- [ ] **Step 1: 更新 auth.js**

将文件完整替换为：

```js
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
```

- [ ] **Step 2: 提交**

```bash
git add miniprogram/utils/auth.js
git commit -m "feat: ensureLogin 首次登录后跳转 setup-profile"
```

---

## Task 5: 更新 profile 页面同步展示昵称头像

**Files:**
- Modify: `miniprogram/pages/profile/profile.js`

- [ ] **Step 1: 更新 profile.js 的 onLogin 方法，登录后从 globalData 读取完整用户信息**

找到 `onLogin` 方法，替换为：

```js
async onLogin() {
  try {
    await ensureLogin()
    const app = getApp()
    this.setData({ userInfo: app.globalData.userInfo })
    await this.loadMyData()
  } catch {
    wx.showToast({ title: '登录失败，请重试', icon: 'none' })
  }
},
```

找到 `onLoad` 方法，替换为：

```js
async onLoad() {
  const app = getApp()
  if (app.globalData.userInfo) {
    this.setData({ userInfo: app.globalData.userInfo })
    await this.loadMyData()
  }
},
```

新增 `onShow` 方法（在 `onLoad` 之后），用于从 setup-profile 返回后刷新：

```js
onShow() {
  const app = getApp()
  if (app.globalData.userInfo) {
    this.setData({ userInfo: app.globalData.userInfo })
  }
},
```

- [ ] **Step 2: 提交**

```bash
git add miniprogram/pages/profile/profile.js
git commit -m "feat: profile 页面 onShow 刷新用户昵称头像"
```

---

## Task 6: 端到端验证

- [ ] **Step 1: 在微信开发者工具中编译运行**

点击工具栏「编译」按钮。

- [ ] **Step 2: 验证首次登录流程**

1. 进入「我的」页面
2. 点击「微信一键登录」
3. 确认自动跳转到「设置资料」页面
4. 选择头像、输入昵称，点「完成」
5. 返回「我的」页面，确认头像和昵称正确显示

- [ ] **Step 3: 验证再次登录不重复跳转**

1. 点退出登录
2. 再次点「微信一键登录」
3. 确认不跳转设置页，直接登录成功

- [ ] **Step 4: 验证跳过流程**

清除数据库 `users` 集合中的测试用户记录，重新登录，点「跳过」，确认正常返回且昵称显示为"微信用户"。
