# 小红书 UI 自动化采集（chrome_ext_clicker）

> 最后更新：2026-05-11

## 概述

`xhs_ui_crawler.py` 是第三种数据采集渠道，基于 `chrome_ext_clicker` 库实现。它通过 OS 级 UI 自动化（非 WebDriver）在真实 Chrome 浏览器中操作，适用于以下场景：

- **Playwright 被反爬封禁**时的备选方案
- 需要**操控 Chrome 扩展**（如小红书笔记导出插件）时
- 需要绕过**所有自动化检测**（贝塞尔曲线鼠标、随机延迟）时

## 技术架构

```
xhs_ui_crawler.py (调度入口)
    │
    ├── chrome_ext_clicker/         (核心 UI 自动化库)
    │   ├── image_match.py          OpenCV 多尺度模板匹配
    │   ├── humanize.py             拟人化鼠标/键盘操作
    │   ├── browser.py              Chrome 窗口发现/激活
    │   └── ...                     其他模块
    │
    ├── detect_cards_cv()           OpenCV 笔记卡片检测
    ├── _try_export_in_detail()     触发导出插件
    ├── _handle_save_dialog()       处理 Windows 另存为对话框
    │
    └── import_xhs_json.py          JSON → 云数据库
```

## 工作流程

1. **激活 Chrome 窗口** — 自动定位含"小红书"标题的 Chrome 窗口
2. **检测笔记卡片** — OpenCV 边缘检测 + 轮廓分析（或网格模式）
3. **逐个处理** — 点击卡片 → 等待详情页 → 触发导出 → 按 Esc 返回
4. **处理另存为对话框** — Win32 API 自动点击保存按钮
5. **滚动加载更多** — 自动向下滚动发现新笔记
6. **导入数据库** — 调用 `import_xhs_json.py` 将 JSON 写入云数据库

## 反检测机制

| 机制 | 说明 |
|------|------|
| 贝塞尔曲线鼠标移动 | 非直线轨迹，`pytweening.easeInOutQuad` |
| 随机位置抖动 | 点击位置 ±3px 偏移 |
| 高斯分布延迟 | 动作前后随机等待 50-350ms |
| 强制前置窗口 | 防止焦点丢失导致点击无效 |
| `human_factor` 统一控制 | 0.0（机器）→ 1.0（极度拟人） |

## 使用方法

### 命令行

```bash
cd crawler

# 默认：OpenCV 模式，采集 20 篇，自动导出+导入
python xhs_ui_crawler.py

# 指定参数
python xhs_ui_crawler.py --max-notes 10 --mode cv --dwell 3.0

# 网格模式（无需 OpenCV）
python xhs_ui_crawler.py --mode grid --max-notes 5

# 不触发导出，仅遍历浏览
python xhs_ui_crawler.py --no-export

# 调试模式
python xhs_ui_crawler.py --debug --max-notes 3
```

### 在调度器中使用

在 `config.yaml` 中启用：

```yaml
xiaohongshu_ui:
  enabled: true
  max_notes: 20
  mode: cv
  interval_hours: 4
```

然后运行 `python main.py`，UI 自动化任务会按指定间隔自动执行。

### 作为 Python 模块

```python
from xhs_ui_crawler import XhsUiCrawler

crawler = XhsUiCrawler(
    max_notes=20,
    mode='cv',
    do_export=True,
    human_factor=0.5,
)
count = crawler.run()
print(f"处理了 {count} 篇笔记")
```

## 前置条件

### 系统要求

- **Windows** 桌面环境（需要可见屏幕）
- Python ≥ 3.9
- Google Chrome 已安装并运行

### 安装依赖

```bash
pip install -r requirements.txt
```

关键依赖：
- `pyautogui` — 屏幕截图、鼠标/键盘
- `opencv-python` — 图像模板匹配、轮廓检测
- `pygetwindow` — 窗口发现/激活
- `pywin32` — Win32 API（对话框处理）
- `pytweening` — 贝塞尔曲线鼠标移动

### 可选：Tesseract OCR

如需 OCR 模式识别笔记标题：
1. 下载安装 [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki)
2. 安装 `chi_sim` 中文语言包
3. 将 `tesseract.exe` 加入 `PATH`

### Chrome 扩展

需要安装小红书笔记导出扩展（用于生成 JSON 文件）：
- 扩展 ID：`gmcjgkplniddkknggkponnpgklagbkaj`
- 功能：在笔记详情页提供"导出当前笔记"按钮

### 模板图片

`templates/xhs_export_btn.png` 是导出按钮的截图模板。如果 UI 样式发生变化，需重新截图替换。

## 与现有爬虫的对比

| 维度 | smzdm.py | xiaohongshu.py | xhs_ui_crawler.py |
|------|----------|----------------|-------------------|
| 技术 | Playwright API | Playwright + Stealth | OS 级 UI 自动化 |
| 反检测 | UA 伪装 | stealth + 随机延迟 | 贝塞尔曲线 + 全方位拟人 |
| 依赖 | 无头浏览器 | 无头浏览器 + cookies | 真实 Chrome + 可见桌面 |
| 适用场景 | API 接口可用 | 账号页面可访问 | 被封禁 / 需操控扩展 |
| 自动化能力 | 高（无人值守） | 中（需维护 cookies） | 低（需桌面环境） |
| 数据质量 | 结构化 API | HTML 解析 | 扩展导出 JSON（最完整） |

## 故障排查

### "无法激活 Chrome 窗口"
- 确认 Chrome 已启动且有可见窗口
- 确认有标签页打开了小红书用户页面
- Windows：关闭 Focus Assist / 游戏模式

### "检测到 0 张卡片"
- 确认小红书用户页面已完整加载
- 尝试降低 `min_area_ratio`：`--min-area 0.005`
- 使用 `--debug` 查看截图

### "未找到导出按钮"
- 确认导出扩展已安装并启用
- 重新截取 `templates/xhs_export_btn.png`（确保与当前 UI 一致）
- 降低匹配阈值：修改 Config 中 `image_match_confidence_fallback`

### "另存为对话框未出现"
- 检查 Chrome 下载设置是否为"总是询问保存位置"
- 确认没有其他对话框遮挡
