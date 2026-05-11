"""小红书 UI 自动化采集模块（基于 chrome_ext_clicker）。

通过 OS 级 UI 自动化（模板匹配 + OCR + OpenCV 视觉检测）在真实 Chrome 浏览器中
自动遍历小红书用户页面笔记、触发导出插件下载 JSON 文件，然后调用 import_xhs_json
导入数据库。

采集方式：
    方式 A（推荐）：OpenCV 卡片检测 + 插件导出
    方式 B：OCR 识别笔记标题 + 插件导出
    方式 C：网格模式盲点击 + 插件导出

本模块作为第三种数据采集渠道（除 smzdm.py / xiaohongshu.py 之外），
适用于 Playwright 被反爬封禁时的备选方案。

用法:
    # 作为独立脚本运行
    python xhs_ui_crawler.py --max-notes 20 --mode cv --export

    # 在调度器中使用
    from xhs_ui_crawler import XhsUiCrawler
    crawler = XhsUiCrawler(max_notes=20, mode='cv', do_export=True)
    crawler.run()
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Set, Tuple

# 确保本模块所在目录可导入 chrome_ext_clicker 子包
_THIS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_THIS_DIR))

from chrome_ext_clicker import Config, HumanizationConfig
from chrome_ext_clicker.browser import BrowserLocator, WindowGeometry
from chrome_ext_clicker.exceptions import ChromeNotFoundError, ChromeWindowNotActiveError
from chrome_ext_clicker.humanize import human_click
from chrome_ext_clicker.image_match import locate_template

logger = logging.getLogger("xhs_ui_crawler")

# 模板图片路径
TEMPLATES_DIR = _THIS_DIR / "templates"
XHS_EXPORT_BTN_TEMPLATE = TEMPLATES_DIR / "xhs_export_btn.png"


# ---------------------------------------------------------------------------
# Win32 辅助工具
# ---------------------------------------------------------------------------

def _force_foreground_win32(hwnd: int) -> None:
    """Win32 强制前置窗口。"""
    try:
        import win32gui
        import win32con
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


def _get_hwnd_at(x: int, y: int) -> int:
    """返回屏幕坐标处的窗口句柄。"""
    try:
        import win32gui
        return win32gui.WindowFromPoint((x, y))
    except Exception:
        return 0


def _click_with_foreground(cx: int, cy: int, cfg: HumanizationConfig) -> None:
    """强制置顶目标窗口后拟人化点击。"""
    hwnd = _get_hwnd_at(cx, cy)
    if hwnd:
        _force_foreground_win32(hwnd)
        time.sleep(0.15)
    human_click(cx, cy, cfg)


# ---------------------------------------------------------------------------
# 窗口激活 & 搜索区域
# ---------------------------------------------------------------------------

def _activate_xhs_window(cfg: Config) -> WindowGeometry:
    """优先激活含「小红书」的 Chrome 窗口。"""
    import pygetwindow as gw

    for win in gw.getAllWindows():
        title = getattr(win, "title", "") or ""
        if "小红书" in title and "Google Chrome" in title:
            try:
                win.activate()
            except Exception:
                pass
            time.sleep(0.3)
            return WindowGeometry(
                left=int(getattr(win, "left", 0) or 0),
                top=int(getattr(win, "top", 0) or 0),
                width=int(getattr(win, "width", 0) or 0),
                height=int(getattr(win, "height", 0) or 0),
            )

    # 回退：普通 BrowserLocator
    return BrowserLocator(config=cfg).ensure_foreground()


def _build_search_region(geom: WindowGeometry) -> Tuple[int, int, int, int]:
    """构建搜索区域，大窗口使用全屏。"""
    import pyautogui
    screen_w, screen_h = pyautogui.size()

    if geom.width > screen_w * 0.6 or geom.height > screen_h * 0.6:
        return (0, 0, screen_w, screen_h)

    left = max(0, geom.left)
    top = max(0, geom.top)
    width = min(geom.width, screen_w - left)
    height = min(geom.height, screen_h - top)
    return (left, top, width, height)


# ---------------------------------------------------------------------------
# 「另存为」对话框处理
# ---------------------------------------------------------------------------

def _find_save_dialog_win32(timeout: float) -> int:
    """等待 Windows 另存为对话框。"""
    import win32gui

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = [0]

        def _cb(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return
            if win32gui.GetClassName(hwnd) != "#32770":
                return
            has_edit = [False]

            def _cc(child, _):
                if win32gui.GetClassName(child) in ("Edit", "ComboBoxEx32", "ComboBox"):
                    has_edit[0] = True
                return True

            win32gui.EnumChildWindows(hwnd, _cc, None)
            if has_edit[0]:
                rect = win32gui.GetWindowRect(hwnd)
                w = rect[2] - rect[0]
                h = rect[3] - rect[1]
                if 400 <= w <= 2400 and 300 <= h <= 1400:
                    found[0] = hwnd

        try:
            win32gui.EnumWindows(_cb, None)
        except Exception:
            pass
        if found[0]:
            return found[0]
        time.sleep(0.3)
    return 0


def _click_save_btn_win32(hwnd: int) -> bool:
    """点击另存为对话框的保存按钮。"""
    import win32gui
    import pyautogui

    save_hwnd = win32gui.GetDlgItem(hwnd, 1)  # IDOK
    if save_hwnd:
        try:
            rect = win32gui.GetWindowRect(save_hwnd)
            bx = (rect[0] + rect[2]) // 2
            by = (rect[1] + rect[3]) // 2
            pyautogui.click(bx, by)
            logger.info("✅ 保存按钮已点击 at (%d,%d)", bx, by)
            return True
        except Exception:
            pass

    # 兜底：发送 Enter
    import pyautogui
    pyautogui.press("enter")
    return True


def _handle_save_dialog(save_dir: Optional[Path] = None, timeout: float = 20.0) -> bool:
    """等待并处理另存为对话框。"""
    hwnd = _find_save_dialog_win32(timeout)
    if not hwnd:
        import pyautogui
        pyautogui.press("enter")
        return True
    return _click_save_btn_win32(hwnd)


# ---------------------------------------------------------------------------
# OpenCV 卡片检测
# ---------------------------------------------------------------------------

@dataclass
class Card:
    """笔记卡片几何信息。"""
    x: int
    y: int
    w: int
    h: int

    @property
    def key(self) -> str:
        return f"{self.x // 50}_{self.y // 50}"


def detect_cards_cv(
    region: Tuple[int, int, int, int],
    min_area_ratio: float = 0.01,
    max_area_ratio: float = 0.15,
) -> List[Card]:
    """OpenCV 边缘检测 + 轮廓分析识别笔记卡片。"""
    import cv2
    import numpy as np
    import pyautogui

    rl, rt, rw, rh = region
    screen = pyautogui.screenshot(region=region)
    img = np.array(screen)
    bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 30, 120)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    dilated = cv2.dilate(edges, kernel, iterations=2)

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    total_area = rw * rh
    min_area = total_area * min_area_ratio
    max_area = total_area * max_area_ratio

    raw: List[Card] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        aspect = w / h if h > 0 else 0
        if aspect < 0.5 or aspect > 1.5:
            continue
        rect_score = area / (w * h) if w * h > 0 else 0
        if rect_score < 0.5:
            continue
        cx = rl + x + w // 2
        cy = rt + y + h // 2
        raw.append(Card(x=cx, y=cy, w=w, h=h))

    # NMS 去重
    cards = _nms(raw)
    # 阅读顺序排序
    cards = _sort_reading_order(cards)
    logger.info("检测到 %d 张笔记卡片", len(cards))
    return cards


def _nms(cards: List[Card], iou_thresh: float = 0.3) -> List[Card]:
    sorted_cards = sorted(cards, key=lambda c: c.w * c.h, reverse=True)
    kept: List[Card] = []
    for c in sorted_cards:
        keep = True
        for k in kept:
            if _iou(c, k) > iou_thresh:
                keep = False
                break
        if keep:
            kept.append(c)
    return kept


def _iou(a: Card, b: Card) -> float:
    al, at = a.x - a.w // 2, a.y - a.h // 2
    ar, ab = al + a.w, at + a.h
    bl, bt = b.x - b.w // 2, b.y - b.h // 2
    br, bb = bl + b.w, bt + b.h
    il, it_ = max(al, bl), max(at, bt)
    ir, ib = min(ar, br), min(ab, bb)
    if ir <= il or ib <= it_:
        return 0.0
    inter = (ir - il) * (ib - it_)
    union = a.w * a.h + b.w * b.h - inter
    return inter / union if union > 0 else 0.0


def _sort_reading_order(cards: List[Card], row_tolerance: int = 40) -> List[Card]:
    if not cards:
        return cards
    by_y = sorted(cards, key=lambda c: c.y)
    rows: List[List[Card]] = []
    for c in by_y:
        placed = False
        for row in rows:
            if abs(row[0].y - c.y) <= row_tolerance:
                row.append(c)
                placed = True
                break
        if not placed:
            rows.append([c])
    result: List[Card] = []
    for row in rows:
        row.sort(key=lambda c: c.x)
        result.extend(row)
    return result


# ---------------------------------------------------------------------------
# 笔记处理
# ---------------------------------------------------------------------------

def _try_export_in_detail(cfg: Config, save_dir: Optional[Path]) -> bool:
    """在笔记详情页触发导出按钮。"""
    import pyautogui

    if not XHS_EXPORT_BTN_TEMPLATE.exists():
        logger.debug("导出按钮模板不存在：%s", XHS_EXPORT_BTN_TEMPLATE)
        return False

    w, h = pyautogui.size()
    region = (0, 0, w, h)
    deadline = time.monotonic() + 6.0

    while time.monotonic() < deadline:
        result = locate_template(XHS_EXPORT_BTN_TEMPLATE, region=region, config=cfg)
        if result is not None:
            cx, cy = result.center
            logger.info("找到导出按钮 (%d, %d)，点击导出", cx, cy)
            _click_with_foreground(cx, cy, cfg.humanization)
            _handle_save_dialog(save_dir=save_dir, timeout=15.0)
            time.sleep(0.5)
            return True
        time.sleep(0.5)

    logger.debug("未找到导出按钮")
    return False


def _process_one_card(
    card: Card,
    cfg: Config,
    dwell: float = 2.5,
    do_export: bool = False,
    save_dir: Optional[Path] = None,
) -> bool:
    """点击一张卡片 → 等待 → [导出] → Esc 返回。"""
    import pyautogui

    logger.info("▶ 点击卡片 @ (%d, %d) size=%dx%d", card.x, card.y, card.w, card.h)

    try:
        _click_with_foreground(card.x, card.y, cfg.humanization)
    except Exception as e:
        logger.warning("点击失败：%s", e)
        return False

    time.sleep(dwell)

    if do_export:
        _try_export_in_detail(cfg, save_dir)

    # 按 Esc 返回
    try:
        hwnd = _get_hwnd_at(card.x, card.y)
        if hwnd:
            _force_foreground_win32(hwnd)
            time.sleep(0.15)
        pyautogui.press("escape")
        time.sleep(0.8)
    except Exception as e:
        logger.warning("Esc 返回失败：%s", e)
        return False

    return True


# ---------------------------------------------------------------------------
# 主爬虫类
# ---------------------------------------------------------------------------

class XhsUiCrawler:
    """小红书 UI 自动化采集器。

    通过 OS 级 UI 自动化在真实 Chrome 中遍历笔记并导出。

    Parameters
    ----------
    max_notes : int
        最多处理多少篇笔记
    mode : str
        检测模式：'cv'（OpenCV 视觉）、'ocr'、'grid'
    do_export : bool
        是否在详情页触发导出
    save_dir : Path or None
        导出文件保存目录
    human_factor : float
        拟人化程度 0.0-1.0
    dwell : float
        每篇笔记停留时间（秒）
    auto_import : bool
        导出完成后是否自动导入数据库
    """

    def __init__(
        self,
        max_notes: int = 20,
        mode: str = "cv",
        do_export: bool = True,
        save_dir: Optional[Path] = None,
        human_factor: float = 0.5,
        dwell: float = 2.5,
        auto_import: bool = True,
    ):
        self.max_notes = max_notes
        self.mode = mode
        self.do_export = do_export
        self.save_dir = save_dir
        self.human_factor = human_factor
        self.dwell = dwell
        self.auto_import = auto_import

        self._cfg = Config(
            humanization=HumanizationConfig(human_factor=human_factor),
        )

    def run(self) -> int:
        """执行采集任务，返回成功处理的笔记数。"""
        import pyautogui

        # 激活 Chrome 窗口
        try:
            geom = _activate_xhs_window(self._cfg)
            logger.info("Chrome 窗口已激活：%s", geom)
        except (ChromeNotFoundError, ChromeWindowNotActiveError) as e:
            logger.error("无法激活 Chrome 窗口：%s", e)
            return 0

        region = _build_search_region(geom)
        processed: Set[str] = set()
        success = 0
        scroll_empty = 0

        while success < self.max_notes:
            # 检测卡片
            if self.mode == "cv":
                cards = detect_cards_cv(region)
            else:
                # grid 模式作为 fallback
                cards = self._grid_cards(region)

            fresh = [c for c in cards if c.key not in processed]

            if not fresh:
                logger.info("当前屏无新卡片，滚动加载更多…")
                pyautogui.scroll(-5)
                time.sleep(1.2)
                scroll_empty += 1
                if scroll_empty >= 4:
                    logger.info("连续滚动 4 次无新笔记，结束")
                    break
                continue
            scroll_empty = 0

            card = fresh[0]
            processed.add(card.key)

            if _process_one_card(
                card, self._cfg,
                dwell=self.dwell,
                do_export=self.do_export,
                save_dir=self.save_dir,
            ):
                success += 1
                logger.info("✅ 已处理 %d/%d 篇", success, self.max_notes)

        logger.info("🎉 共处理 %d 篇笔记", success)

        # 自动导入数据库
        if self.auto_import and self.do_export and success > 0:
            self._import_to_db()

        return success

    def _grid_cards(
        self, region: Tuple[int, int, int, int], cols: int = 4, rows: int = 2
    ) -> List[Card]:
        """网格模式：均分区域生成点击位置。"""
        left, top, width, height = region
        margin = 0.05
        mx = int(width * margin)
        my = int(height * margin)
        uw = (width - 2 * mx) // cols
        uh = (height - 2 * my) // rows

        cards: List[Card] = []
        for r in range(rows):
            for c in range(cols):
                cx = left + mx + uw * c + uw // 2
                cy = top + my + uh * r + uh // 2
                cards.append(Card(x=cx, y=cy, w=uw, h=uh))
        return cards

    def _import_to_db(self) -> None:
        """调用 import_xhs_json 导入数据库。"""
        try:
            from import_xhs_json import main as import_main
            logger.info("开始导入已导出的 JSON 文件到数据库…")
            import_main()
        except Exception as e:
            logger.warning("自动导入数据库失败：%s", e)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="小红书 UI 自动化采集（基于 chrome_ext_clicker）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--max-notes", type=int, default=20,
                   help="最多处理多少篇笔记")
    p.add_argument("--mode", choices=["cv", "grid"], default="cv",
                   help="检测模式：cv（OpenCV 视觉）或 grid（固定网格）")
    p.add_argument("--dwell", type=float, default=2.5,
                   help="每篇笔记停留时间（秒）")
    p.add_argument("--export", action="store_true", default=True,
                   help="在每篇笔记详情页触发导出")
    p.add_argument("--no-export", dest="export", action="store_false",
                   help="不触发导出，仅遍历浏览")
    p.add_argument("--save-dir", type=Path, default=None,
                   help="导出文件保存目录")
    p.add_argument("--no-import", action="store_true",
                   help="导出后不自动导入数据库")
    p.add_argument("--human-factor", type=float, default=0.5,
                   help="拟人化程度 0-1")
    p.add_argument("--debug", action="store_true",
                   help="DEBUG 日志")
    return p


def main() -> int:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s - %(message)s",
    )

    if args.save_dir:
        args.save_dir.mkdir(parents=True, exist_ok=True)

    crawler = XhsUiCrawler(
        max_notes=args.max_notes,
        mode=args.mode,
        do_export=args.export,
        save_dir=args.save_dir,
        human_factor=args.human_factor,
        dwell=args.dwell,
        auto_import=not args.no_import,
    )

    try:
        count = crawler.run()
        return 0 if count > 0 else 1
    except KeyboardInterrupt:
        logger.info("用户中断")
        return 130


if __name__ == "__main__":
    sys.exit(main())
