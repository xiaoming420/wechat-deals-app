# 用户昵称与头像设置 — 设计文档

**日期：** 2026-04-11
**项目：** wechat-deals-app

---

## 背景

微信自 2022 年起废弃了 `wx.getUserProfile` 和 `open-type="getUserInfo"` 等旧授权 API，不再允许直接获取用户昵称和头像。新规范要求通过以下两个组件让用户主动填写：

- `<button open-type="chooseAvatar">` — 用户主动选择头像
- `<input type="nickname">` — 微信自动填入用户昵称（可编辑）

---

## 目标

首次登录的用户，在登录完成后自动跳转到一个独立的「设置昵称/头像」页面，填写完成后返回原页面，后续登录不再触发。

---

## 架构

### 新增页面

`miniprogram/pages/setup-profile/`
- `setup-profile.js`
- `setup-profile.wxml`
- `setup-profile.wxss`
- `setup-profile.json`

### 改动文件

| 文件 | 改动内容 |
|------|---------|
| `miniprogram/app.json` | 新增 `pages/setup-profile/setup-profile` 路由 |
| `cloudfunctions/login/index.js` | 返回值新增 `isNewUser` 字段 |
| `miniprogram/utils/auth.js` | `ensureLogin` 登录成功后，若 `isNewUser` 为 `true`，跳转设置页 |

---

## 流程

```
用户点「微信一键登录」
  → ensureLogin()
  → 调用 login 云函数
  → 返回 { openid, isNewUser }
  → isNewUser === true
    → wx.navigateTo({ url: '/pages/setup-profile/setup-profile' })
  → isNewUser === false
    → 正常继续
```

---

## setup-profile 页面设计

### UI 结构

```
┌─────────────────────────────┐
│        设置你的资料          │
│                             │
│   [ 头像（可点击更换） ]      │
│                             │
│   [ 昵称输入框 ]             │
│                             │
│       [ 完成 ]               │
└─────────────────────────────┘
```

### 头像处理

1. `<button open-type="chooseAvatar" bindchooseavatar="onChooseAvatar">`
2. 回调中获取临时文件路径 `e.detail.avatarUrl`
3. 调用 `wx.cloud.uploadFile` 上传到云存储，路径为 `avatars/{openid}.jpg`
4. 获取 `fileID` 保存到数据库

### 昵称处理

- `<input type="nickname" bindinput="onNicknameInput">`
- 微信会自动填入用户昵称，用户可修改
- 提交前校验非空

### 完成按钮

- 昵称为空时禁用
- 点击后调用 `login` 云函数，传入 `{ nickname, avatar }` 更新用户信息
- 成功后更新 `globalData.userInfo`
- 调用 `wx.navigateBack()` 返回上一页

---

## 云函数改动（login）

### 返回值新增字段

```js
return {
  openid: OPENID,
  isNewUser: data.length === 0,   // 新增
  userInfo: { ... }
}
```

### 支持更新昵称/头像

当 `event.nickname` 或 `event.avatar` 有值时，更新 `users` 集合对应字段：

```js
if (event.nickname) {
  await db.collection('users').doc(OPENID).update({
    data: {
      nickname: event.nickname,
      avatar: event.avatar || '',
    }
  })
}
```

---

## 边界情况

| 情况 | 处理方式 |
|------|---------|
| 用户跳过不填（点返回） | 保留默认"微信用户"，不强制 |
| 头像上传失败 | 提示"头像上传失败，可跳过"，允许仅填昵称完成 |
| 昵称为空点完成 | 按钮禁用，不可提交 |
| 非首次登录 | `isNewUser === false`，不跳转，直接继续 |

---

## 测试要点

- [ ] 首次登录后自动跳转设置页
- [ ] 头像选择后正确显示预览
- [ ] 昵称输入框微信自动填入
- [ ] 完成后个人中心显示头像和昵称
- [ ] 再次登录不重复跳转设置页
