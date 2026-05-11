"""
[macOS 版] 用 AppleScript 控制真实 Chrome，触发小红书导出插件导出 JSON，再导入数据库。

注意：此脚本仅适用于 macOS。Windows 用户请使用 xhs_ui_crawler.py，
它基于 chrome_ext_clicker 实现跨平台 UI 自动化。

用法:
  ./venv/bin/python auto_export_xhs.py [url1] [url2] ...
  或将 URL 每行一个写入 xhs_urls.txt
"""
import os, sys, time, glob, subprocess, logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

EXTENSION_ID  = 'gmcjgkplniddkknggkponnpgklagbkaj'
DOWNLOAD_DIR  = os.path.expanduser('~/Downloads/xhs')
IMPORT_SCRIPT = os.path.join(os.path.dirname(__file__), 'import_xhs_json.py')
PYTHON        = os.path.join(os.path.dirname(__file__), 'venv/bin/python')


def run_applescript(script: str) -> str:
    result = subprocess.run(['osascript', '-e', script],
                            capture_output=True, text=True)
    return result.stdout.strip()


def open_url_in_chrome(url: str):
    """在 Chrome 中打开 URL（新标签页）"""
    run_applescript(f'''
        tell application "Google Chrome"
            activate
            tell window 1
                set newTab to make new tab with properties {{URL:"{url}"}}
                set active tab index to (count of tabs)
            end tell
        end tell
    ''')


def close_active_tab():
    run_applescript('''
        tell application "Google Chrome"
            tell window 1
                close active tab
            end tell
        end tell
    ''')


def click_export_via_js() -> str:
    """在 Chrome 当前活跃标签页执行 JS，通过插件 popup 触发导出"""
    # 打开插件 popup 页面（新标签）
    popup_url = f'chrome-extension://{EXTENSION_ID}/popup.html'
    run_applescript(f'''
        tell application "Google Chrome"
            tell window 1
                set newTab to make new tab with properties {{URL:"{popup_url}"}}
                set active tab index to (count of tabs)
            end tell
        end tell
    ''')
    time.sleep(2)

    # 在 popup 里点击导出按钮
    result = run_applescript('''
        tell application "Google Chrome"
            tell active tab of window 1
                execute javascript "
                    (() => {
                        const btns = Array.from(document.querySelectorAll('button, [role=button]'));
                        const btn = btns.find(b => b.textContent.includes('导出当前笔记'));
                        if (btn) { btn.click(); return 'clicked'; }
                        return 'not_found:' + btns.map(b=>b.textContent.trim()).slice(0,5).join('|');
                    })()
                "
            end tell
        end tell
    ''')
    return result


def get_existing_json_files():
    return set(glob.glob(os.path.join(DOWNLOAD_DIR, '*.json')))


def wait_for_new_json(before: set, timeout: int = 40):
    deadline = time.time() + timeout
    while time.time() < deadline:
        after = set(glob.glob(os.path.join(DOWNLOAD_DIR, '*.json')))
        new = after - before
        if new:
            return list(new)[0]
        time.sleep(0.5)
    return None


def export_urls(urls: list):
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)

    # 确保 Chrome 已启动
    run_applescript('tell application "Google Chrome" to activate')
    time.sleep(2)

    logger.info(f'共 {len(urls)} 个帖子待导出')

    for i, url in enumerate(urls):
        logger.info(f'\n[{i+1}/{len(urls)}] {url[:70]}')
        before = get_existing_json_files()

        # 1. 打开帖子页面
        open_url_in_chrome(url)
        time.sleep(4)  # 等待页面加载

        # 2. 打开 popup 并点击导出
        result = click_export_via_js()
        logger.info(f'  导出按钮响应: {result}')

        if 'clicked' in result:
            logger.info('  等待 JSON 下载...')
            new_file = wait_for_new_json(before, timeout=40)
            if new_file:
                logger.info(f'  ✅ 已下载: {os.path.basename(new_file)}')
            else:
                logger.warning('  ⚠️ 超时未检测到新文件')
        else:
            logger.warning(f'  ❌ 未找到导出按钮')

        # 3. 关闭 popup 和笔记页（关闭最后两个标签）
        close_active_tab()  # 关 popup
        time.sleep(0.5)
        close_active_tab()  # 关笔记页
        time.sleep(2)

    # 批量导入数据库
    logger.info('\n开始导入数据库...')
    subprocess.run([PYTHON, IMPORT_SCRIPT], check=True)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        urls = sys.argv[1:]
    else:
        urls_file = os.path.join(os.path.dirname(__file__), 'xhs_urls.txt')
        if not os.path.exists(urls_file):
            logger.error(f'请提供 URL 参数，或在 {urls_file} 中每行写一个帖子链接')
            sys.exit(1)
        with open(urls_file) as f:
            urls = [line.strip() for line in f if line.strip() and not line.startswith('#')]
    export_urls(urls)
