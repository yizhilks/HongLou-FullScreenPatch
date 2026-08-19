# -*- coding: utf-8 -*-
"""
《红楼梦：林黛玉与北静王》全屏启动器
====================================

作用：以"4:3 原比例 + 两侧黑边"的全屏方式启动游戏，不改动游戏本体文件。

原理：
  1. 按当前屏幕实时算出 4:3 目标尺寸，临时把 Save\\Config.TDF 的视频字段
     改为该尺寸的窗口模式（保留备份），让 HGL 引擎按此分辨率窗口渲染；
  2. 创建一块铺满整个屏幕的纯黑背景窗口（两侧黑边）；
  3. 启动游戏后，去掉游戏窗口标题栏/边框，定位到屏幕中央（4:3 占满屏高）；
  4. 游戏退出后，把视频字段手术式还原为 800x600 窗口模式，销毁黑背景。

仅使用 Python 标准库 + ctypes（Win32 API），无任何第三方依赖。

用法：
  python fullscreen_launcher.py [--no-config] [--no-backdrop]
    --no-config   不修改 Save\\Config.TDF（纯窗口拉伸，配置保持原样）
    --no-backdrop 不创建两侧黑背景（两侧显示桌面）
"""

import ctypes
import os
import struct
import subprocess
import sys
import time
from ctypes import wintypes

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
GAME_DIR = os.path.dirname(os.path.abspath(__file__))
GAME_EXE = os.path.join(GAME_DIR, 'HongLou.exe')
CONFIG_PATH = os.path.join(GAME_DIR, 'Save', 'Config.TDF')
BACKUP_DIR = os.path.join(GAME_DIR, 'fullscreen_backup')
BACKUP_PATH = os.path.join(BACKUP_DIR, 'Config.TDF')

WINDOW_CLASS = 'CMGDKv18 Window Class'       # 游戏主窗口类名
BACKDROP_CLASS = 'FullscreenBackdrop_HL'     # 黑背景窗口类名（自建）

ORIG_W, ORIG_H = 800, 600                    # 原视频配置分辨率（退出时还原）

# Win32 常量
GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_BORDER = 0x00800000
WS_DLGFRAME = 0x00400000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_WINDOWEDGE = 0x00000100
WS_EX_CLIENTEDGE = 0x00000200
WS_EX_DLGMODALFRAME = 0x00000001
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SWP_NOZORDER = 0x0004
HWND_TOP = 0
HWND_BOTTOM = 1
SM_CXSCREEN, SM_CYSCREEN = 0, 1

# Config.TDF 视频字段定位：{键名: (类型标记, 值宽度字节数)}
# 实测格式：键的 UTF-16 串 + 类型标记 u32 + 值 u32（其后有 4 字节 0x00 填充）
CFG_TARGETS = {
    'Screen Width':  (b'\x04\x00\x00\x00', 4),
    'Screen Height': (b'\x04\x00\x00\x00', 4),
    'FullScreen':    (b'\x01\x00\x00\x00', 4),
}

# ---------------------------------------------------------------------------
# Win32 API 绑定（显式声明签名，避免 32/64 位指针问题）
# ---------------------------------------------------------------------------
user32 = ctypes.WinDLL('user32', use_last_error=True)
gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

user32.GetSystemMetrics.argtypes = [wintypes.INT]
user32.GetSystemMetrics.restype = wintypes.INT

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long

user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long

user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL

user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

user32.SetFocus.argtypes = [wintypes.HWND]
user32.SetFocus.restype = wintypes.HWND

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

# SetProcessDpiAwarenessContext 仅 Win10 1703+ 存在；用 hasattr 保护，
# 否则在旧系统上模块导入会因找不到该函数而崩溃。
if hasattr(user32, 'SetProcessDpiAwarenessContext'):
    user32.SetProcessDpiAwarenessContext.argtypes = [wintypes.HANDLE]
    user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL

user32.SetProcessDPIAware.restype = wintypes.BOOL

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

# 黑背景窗口类 / 窗口（wintypes 未提供 WNDCLASS / WNDPROC，自行定义）
# 注意：WNDPROC 返回类型必须是 LRESULT（指针宽度，64 位下为 8 字节），
# 否则 ABI 不匹配会导致 64 位系统上回调返回值被截断。
WNDPROC = ctypes.WINFUNCTYPE(wintypes.LPARAM, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)

class WNDCLASS(ctypes.Structure):
    _fields_ = [
        ('style', wintypes.UINT),
        ('lpfnWndProc', WNDPROC),
        ('cbClsExtra', ctypes.c_int),
        ('cbWndExtra', ctypes.c_int),
        ('hInstance', wintypes.HINSTANCE),
        ('hIcon', wintypes.HICON),
        ('hCursor', wintypes.HANDLE),
        ('hbrBackground', wintypes.HBRUSH),
        ('lpszMenuName', wintypes.LPCWSTR),
        ('lpszClassName', wintypes.LPCWSTR),
    ]

user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
user32.RegisterClassW.restype = wintypes.ATOM

user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND

user32.DefWindowProcW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = wintypes.LPARAM

gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
gdi32.CreateSolidBrush.restype = wintypes.HBRUSH

gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL


def log(msg):
    print('[%s] %s' % (time.strftime('%H:%M:%S'), msg), flush=True)


def u16(s):
    """字符串 -> UTF-16LE 字节"""
    return s.encode('utf-16-le')


def set_dpi_awareness():
    """尽可能开启 DPI 感知，保证坐标使用物理像素（当前 100% 缩放，属防御性代码）。"""
    try:
        # SetProcessDpiAwarenessContext(PER_MONITOR_AWARE)  —— Win10 1703+
        if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            user32.SetProcessDPIAware()
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Config.TDF 定位 / 修改 / 还原
# ---------------------------------------------------------------------------
def locate_config_values(data):
    """在 Config.TDF 字节流中定位视频字段的值偏移，返回 {键名: 值偏移}。

    返回 None 表示定位失败（键缺失或格式异常），调用方应安全跳过，绝不破坏文件。
    """
    offsets = {}
    for key, (marker, _size) in CFG_TARGETS.items():
        pat = u16(key) + marker
        idx = data.find(pat)
        if idx == -1:
            log('[配置] 未找到字段 %r，跳过修改' % key)
            return None
        val_off = idx + len(pat)
        if val_off + 4 > len(data):
            log('[配置] 字段 %r 越界，跳过修改' % key)
            return None
        offsets[key] = val_off
    return offsets


def set_video_values(path, values):
    """把 path 指定 TDF 中的视频字段值写为 values{键名: int}。

    就地改写，字节长度不变，不改动任何其它字段。返回是否成功。
    """
    try:
        data = open(path, 'rb').read()
    except OSError as e:
        log('[配置] 读取失败: %s' % e)
        return False
    offsets = locate_config_values(data)
    if offsets is None:
        return False
    for key, val in values.items():
        off = offsets[key]
        data = data[:off] + struct.pack('<I', val) + data[off + 4:]
    # 回读校验：确认写入生效且文件结构未破坏（字段仍可定位）
    offsets2 = locate_config_values(data)
    if offsets2 is None:
        log('[配置] 回读校验失败，放弃本次修改')
        return False
    try:
        with open(path, 'wb') as f:
            f.write(data)
    except OSError as e:
        log('[配置] 写入失败: %s' % e)
        return False
    # 最终确认磁盘内容
    final = open(path, 'rb').read()
    for key, val in values.items():
        off = offsets2[key]
        got = struct.unpack_from('<I', final, off)[0]
        if got != val:
            log('[配置] 校验不一致 %s=%d(期望%d)' % (key, got, val))
            return False
    log('[配置] 视频字段已改写: %s' % values)
    return True


def patch_config(target_w, target_h):
    """启动前把视频配置改为 target_w x target_h 的窗口模式，并备份原文件。

    target_w/target_h 由 main 按当前屏幕算出的 4:3 目标尺寸传入，
    使游戏直接以目标尺寸启动，避免小屏幕先出现超大窗口。

    返回 True 表示已修改（退出后需还原）；False 表示未修改。
    """
    if not os.path.exists(CONFIG_PATH):
        log('[配置] 未找到 %s（首次使用请先正常启动一次游戏）' % CONFIG_PATH)
        return False
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        if not os.path.exists(BACKUP_PATH):
            # 仅首次备份；若已存在（上次运行残留）则保留最原始的
            with open(CONFIG_PATH, 'rb') as src, open(BACKUP_PATH, 'wb') as dst:
                dst.write(src.read())
    except OSError as e:
        log('[配置] 备份失败: %s' % e)
        return False
    ok = set_video_values(CONFIG_PATH, {
        'Screen Width': target_w,
        'Screen Height': target_h,
        'FullScreen': 0,
    })
    if not ok:
        log('[配置] 修改失败，将采用纯窗口拉伸方式（不影响游戏）')
    return ok


def restore_config():
    """游戏退出后，把视频字段还原为 800x600 窗口模式（保留游戏本次写入的其它选项）。"""
    if not os.path.exists(CONFIG_PATH):
        log('[配置] 还原跳过：配置文件不存在')
        return
    if set_video_values(CONFIG_PATH, {
        'Screen Width': ORIG_W,
        'Screen Height': ORIG_H,
        'FullScreen': 0,
    }):
        log('[配置] 已还原为 %dx%d 窗口模式' % (ORIG_W, ORIG_H))
    else:
        log('[配置] 还原失败（请检查 %s 备份）' % BACKUP_PATH)


# ---------------------------------------------------------------------------
# 黑背景窗口
# ---------------------------------------------------------------------------
_backdrop_hwnd = None
_backdrop_brush = None
# 持有 WNDPROC 回调对象的全局引用：若仅存于局部变量，create_backdrop 返回后
# ctypes 会回收回调，Windows 派发消息（如 WM_NCDESTROY）时将调用悬空指针而崩溃。
_backdrop_proc = None


def _backdrop_wndproc(hwnd, msg, wparam, lparam):
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def create_backdrop(screen_w, screen_h):
    """创建并显示铺满全屏的纯黑窗口（置于底层），用于两侧黑边。

    返回 HWND，失败返回 None。
    """
    global _backdrop_hwnd, _backdrop_brush, _backdrop_proc
    hinst = kernel32.GetModuleHandleW(None)
    _backdrop_brush = gdi32.CreateSolidBrush(0x000000)  # 纯黑
    _backdrop_proc = WNDPROC(_backdrop_wndproc)
    wc = WNDCLASS()
    wc.style = 0
    wc.lpfnWndProc = _backdrop_proc
    wc.hInstance = hinst
    wc.hbrBackground = _backdrop_brush
    wc.lpszClassName = BACKDROP_CLASS
    if not user32.RegisterClassW(ctypes.byref(wc)):
        # 已注册过则继续
        pass
    hwnd = user32.CreateWindowExW(
        WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        BACKDROP_CLASS, None,
        WS_POPUP | WS_VISIBLE,
        0, 0, screen_w, screen_h,
        None, None, hinst, None)
    if not hwnd:
        log('[背景] 黑背景窗口创建失败')
        return None
    user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, screen_w, screen_h,
                        SWP_NOZORDER | SWP_SHOWWINDOW)
    _backdrop_hwnd = hwnd
    log('[背景] 黑背景窗口已创建 (%dx%d)' % (screen_w, screen_h))
    return hwnd


def destroy_backdrop():
    global _backdrop_hwnd, _backdrop_brush, _backdrop_proc
    if _backdrop_hwnd:
        user32.DestroyWindow(_backdrop_hwnd)
        _backdrop_hwnd = None
    if _backdrop_brush:
        gdi32.DeleteObject(_backdrop_brush)
        _backdrop_brush = None
    _backdrop_proc = None
    log('[背景] 黑背景窗口已销毁')


# ---------------------------------------------------------------------------
# 游戏窗口处理
# ---------------------------------------------------------------------------
def find_game_window():
    return user32.FindWindowW(WINDOW_CLASS, None)


def wait_for_window(timeout=90):
    """轮询等待游戏主窗口出现，返回 HWND；超时返回 None。"""
    start = time.time()
    while time.time() - start < timeout:
        hwnd = find_game_window()
        if hwnd:
            return hwnd
        time.sleep(0.5)
    return None


def make_borderless(hwnd):
    """去掉游戏窗口标题栏/边框样式。"""
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    style &= ~(WS_CAPTION | WS_THICKFRAME | WS_BORDER | WS_DLGFRAME
               | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
    user32.SetWindowLongW(hwnd, GWL_STYLE, style)
    exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    exstyle &= ~(WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_DLGMODALFRAME)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, exstyle)


def reposition_window(hwnd, x, y, w, h):
    """把游戏窗口定位到指定矩形（去边框后重算，并强制刷新窗口框架）。"""
    user32.SetWindowPos(hwnd, HWND_TOP, x, y, w, h,
                        SWP_FRAMECHANGED | SWP_SHOWWINDOW)


def window_rect(hwnd):
    r = wintypes.RECT()
    if user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return (r.left, r.top, r.right - r.left, r.bottom - r.top)
    return None


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def compute_target_rect(screen_w, screen_h):
    """根据屏幕尺寸计算 4:3 游戏窗口的目标矩形，返回 (x, y, w, h)。

    规则：4:3 占满屏高并居中（左右黑边）；若屏幕比 4:3 更窄（如 5:4），
    则改为占满屏宽、上下黑边。自动适配任意分辨率/宽高比。
    """
    game_w = round(screen_h * 4 / 3)
    if game_w > screen_w:
        game_w = screen_w
        game_h = round(screen_w * 3 / 4)
    else:
        game_h = screen_h
    x = (screen_w - game_w) // 2
    y = (screen_h - game_h) // 2
    return x, y, game_w, game_h


def main():
    args = set(sys.argv[1:])
    use_config = '--no-config' not in args
    use_backdrop = '--no-backdrop' not in args
    if '--help' in args or '-h' in args:
        print(__doc__)
        return 0

    set_dpi_awareness()

    # 1) 计算目标矩形（4:3 占满屏高，自动适配任意屏幕）
    screen_w = user32.GetSystemMetrics(SM_CXSCREEN)
    screen_h = user32.GetSystemMetrics(SM_CYSCREEN)
    x, y, game_w, game_h = compute_target_rect(screen_w, screen_h)
    log('屏幕 %dx%d，游戏窗口目标 (%d,%d) %dx%d'
        % (screen_w, screen_h, x, y, game_w, game_h))

    # 2~8) 主流程：无论正常结束还是异常，finally 保证清理（还原配置、销毁黑背景）
    patched = False
    rc = 1
    try:
        if use_backdrop:
            create_backdrop(screen_w, screen_h)
        if use_config:
            patched = patch_config(game_w, game_h)

        # 启动游戏（或接管已运行实例）
        game_proc = None
        existing = find_game_window()
        if existing:
            log('[游戏] 检测到游戏已在运行，直接接管现有窗口')
        else:
            if not os.path.exists(GAME_EXE):
                log('[游戏] 未找到 HongLou.exe。请把本补丁的文件复制到'
                    ' 游戏安装目录（与 HongLou.exe 同一目录）后重新运行。')
                return 1
            log('[游戏] 启动 %s' % GAME_EXE)
            try:
                game_proc = subprocess.Popen([GAME_EXE], cwd=GAME_DIR)
            except OSError as e:
                log('[游戏] 启动失败: %s' % e)
                return 1

        # 等待窗口出现
        hwnd = existing or wait_for_window(90)
        if not hwnd:
            log('[游戏] 等待游戏窗口超时')
            if game_proc is not None and game_proc.poll() is not None:
                log('[游戏] 游戏进程已退出（可能是重复启动被拒绝），请确认游戏未在运行')
            return 1

        # 无边框 + 定位到目标矩形
        make_borderless(hwnd)
        reposition_window(hwnd, x, y, game_w, game_h)
        rect = window_rect(hwnd)
        log('[窗口] 游戏窗口已处理: 位置尺寸=%s' % (rect,))
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)

        # 监视直到游戏退出
        log('[游戏] 全屏模式已生效，游戏运行中……（关闭游戏后自动还原）')
        last_seen = time.time()
        try:
            while True:
                if game_proc is not None and game_proc.poll() is not None:
                    log('[游戏] 游戏进程已退出')
                    break
                if find_game_window():
                    last_seen = time.time()
                else:
                    if game_proc is None:
                        # 接管的是外部已运行的实例：窗口消失即视为关闭
                        log('[游戏] 游戏窗口已关闭')
                        break
                    # 自己启动的实例：窗口消失但进程仍在（如加载中关闭）
                    # —— 等待一段时间后仍无窗口则按已关闭处理，避免挂死
                    if time.time() - last_seen > 20:
                        log('[游戏] 游戏窗口已消失（进程未退出），按已关闭处理')
                        break
                time.sleep(2)
        except KeyboardInterrupt:
            log('[游戏] 收到中断，正在清理……')
        # 进程收尾：窗口消失但自己启动的进程仍未退出（如 Alt+F4）
        # —— 给 15 秒收尾，仍不退出则结束，避免残留进程占用单实例锁
        if game_proc is not None and game_proc.poll() is None:
            log('[游戏] 等待游戏进程收尾……')
            try:
                game_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                log('[游戏] 游戏进程未自动退出，正在结束它（避免占用单实例锁）')
                game_proc.terminate()
                try:
                    game_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    game_proc.kill()
        rc = 0
    finally:
        if patched:
            restore_config()
        destroy_backdrop()
        log('[完成] 已还原（退出码 %d）' % rc)
    return rc


if __name__ == '__main__':
    sys.exit(main())
