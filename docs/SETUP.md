# 部署与配置手册

MVP 代码已完整实现，以下步骤需要手动完成。

---

## 第一步：填写配置文件

### 1.1 小程序云环境 ID

打开 `miniprogram/config.js`，将 `your-env-id` 替换为你的真实云环境 ID：

```js
module.exports = {
  CLOUD_ENV_ID: 'your-env-id'  // ← 改这里，例如 'deals-app-xxxx'
}
```

> 云环境 ID 在微信开发者工具 → 云开发控制台 → 环境 → 环境 ID 处查看。

---

### 1.2 爬虫服务环境变量

复制 `crawler/.env.example` 为 `crawler/.env`，填写真实值：

```bash
cp crawler/.env.example crawler/.env
```

然后编辑 `crawler/.env`：

```
CLOUD_ENV=your-env-id           # 云环境 ID（同上）
CLOUD_SECRET_ID=AKIDxxxxxxxxxx  # 腾讯云 API 密钥 ID
CLOUD_SECRET_KEY=xxxxxxxxxxxxxxx # 腾讯云 API 密钥 Key
```

> 腾讯云 API 密钥在 [CAM 控制台](https://console.cloud.tencent.com/cam/capi) 创建。

---

## 第二步：在微信开发者工具中部署云函数

打开微信开发者工具，依次右键以下每个云函数目录 → **上传并部署（云端安装依赖）**：

| 云函数 | 说明 |
|--------|------|
| `cloudfunctions/login` | 用户登录 / 注册 |
| `cloudfunctions/getCategories` | 获取分类树 |
| `cloudfunctions/getDeals` | 获取优惠列表 |
| `cloudfunctions/getDealDetail` | 获取优惠详情 |
| `cloudfunctions/toggleSave` | 收藏 / 取消收藏 |
| `cloudfunctions/addComment` | 发布评论 |
| `cloudfunctions/getComments` | 获取评论列表 |
| `cloudfunctions/publishDeal` | 用户提交优惠 |
| `cloudfunctions/getExistingUrls` | 爬虫去重查询 |
| `cloudfunctions/insertDeal` | 爬虫写入优惠 |
| `cloudfunctions/expireDeals` | 定时下架过期优惠 |
| `cloudfunctions/subscribeCategory` | 切换订阅/取消订阅分类 |
| `cloudfunctions/dailyNotify` | 每日 18:00 推送订阅通知 |

> 共 **13 个**云函数，全部部署完成后小程序才能正常运行。

---

## 第三步：设置定时触发器

在云开发控制台为 `expireDeals` 和 `dailyNotify` 云函数配置定时触发器：

### expireDeals 触发器

1. 进入 **云开发控制台 → 云函数 → expireDeals → 触发器**
2. 点击「新建触发器」
3. 填写：
   - 触发方式：**定时触发**
   - Cron 表达式：`0 2 * * *`（每天凌晨 2 点执行）
   - 备注：每日自动下架过期优惠

### dailyNotify 触发器

1. 进入 **云开发控制台 → 云函数 → dailyNotify → 触发器**
2. 点击「新建触发器」
3. 填写：
   - 触发方式：**定时触发**
   - Cron 表达式：`0 18 * * *`（每天 18:00）
   - 备注：每日优惠订阅推送

### 订阅消息模板 ID

1. 进入 **微信公众平台 → 功能 → 订阅消息**，申请「商品优惠通知」类模板
2. 审核通过后，将模板 ID 填入：
   - `cloudfunctions/dailyNotify/index.js` 中的 `TMPL_ID` 常量
   - `miniprogram/pages/profile/profile.js` 中的 `TMPL_ID` 常量
3. 重新部署 `dailyNotify` 云函数

---

## 第四步：初始化分类数据

云数据库 `categories` 集合需要手动导入初始数据。

在云开发控制台 → 数据库 → categories → 导入，上传以下 JSON（每行一条记录）：

```json
{"name":"银行卡","level":1,"parent_id":null,"icon":"🏦","sort_order":1}
{"name":"加油","level":1,"parent_id":null,"icon":"⛽","sort_order":2}
{"name":"优惠商品","level":1,"parent_id":null,"icon":"🛒","sort_order":3}
{"name":"餐饮","level":1,"parent_id":null,"icon":"🍔","sort_order":4}
{"name":"出行","level":1,"parent_id":null,"icon":"🚗","sort_order":5}
{"name":"其他","level":1,"parent_id":null,"icon":"🎁","sort_order":6}
```

> 二级分类（如"招商银行"、"中石化"）可后续在控制台补充，`parent_id` 填对应一级分类的 `_id`。

---

## 第五步：部署爬虫服务（轻量服务器）

### 5.1 服务器环境要求

- Python 3.9+
- 腾讯云轻量应用服务器（约 99-200 元/年）

### 5.2 安装依赖

```bash
cd crawler
pip install -r requirements.txt
playwright install chromium
```

### 5.3 启动爬虫

```bash
python main.py
```

> 爬虫默认每小时抓取一次什么值得买，首次运行会立即执行一次。

### 5.4 后台持久运行（可选）

```bash
nohup python main.py > crawler.log 2>&1 &
```

---

## 验证清单

部署完成后，在微信开发者工具中走通以下流程：

- [ ] 首页加载分类 Tab 和优惠列表
- [ ] 切换分类 Tab，列表更新
- [ ] 点击优惠进入详情页，浏览量 +1
- [ ] 点击收藏（触发登录引导 → 登录成功 → 收藏成功）
- [ ] 发布一条优惠，提交后看到「等待审核」状态
- [ ] 个人中心显示发布记录和审核状态
- [ ] 分类搜索页可搜索关键词

---

## 常见问题

**Q: 云函数调用失败，提示 `cloud env not found`**
A: 检查 `miniprogram/config.js` 中的 `CLOUD_ENV_ID` 是否正确。

**Q: 爬虫运行报错 `No module named 'requests'`**
A: 执行 `pip install -r requirements.txt` 安装全部依赖。

**Q: 爬虫报错 `Executable doesn't exist`**
A: 执行 `playwright install chromium` 安装浏览器。

**Q: 用户上传优惠后看不到内容**
A: 正常，用户上传内容需管理员审核。在云开发控制台 → 数据库 → deals 中找到 `status: pending` 的记录，手动改为 `approved`。
