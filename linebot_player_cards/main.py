import ctypes
import win32gui
import win32con
import win32api
import win32process
import ntplib
import pyperclip
import time
from datetime import datetime

# --- 1. 時間同步模組 ---
def get_ntp_offset():
    print("正在同步標準時間...")
    client = ntplib.NTPClient()
    try:
        # 使用台灣 NTP 伺服器
        response = client.request('tw.pool.ntp.org', version=3)
        return response.offset
    except:
        print("NTP 同步失敗，使用本地時間。")
        return 0

# --- 2. 視窗抓取模組 ---
def find_line_window(target_name):
    found_hwnds = []
    def callback(hwnd, lparam):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if target_name in title:
                found_hwnds.append(hwnd)
    win32gui.EnumWindows(callback, None)
    return found_hwnds[0] if found_hwnds else None

# --- 3. 送出按鍵模組 ---
def debug_window_info(hwnd):
    """印出視窗資訊供診斷"""
    cls = win32gui.GetClassName(hwnd)
    rect = win32gui.GetWindowRect(hwnd)
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    print(f"  Class={cls}  PID={pid}  Rect={rect}")
    print("  --- 子視窗 ---")
    def callback(child_hwnd, _):
        try:
            print(f"    HWND={child_hwnd}  Class={win32gui.GetClassName(child_hwnd)}")
        except Exception:
            pass
    win32gui.EnumChildWindows(hwnd, callback, None)
    print("  --- 同程序其他頂層視窗 ---")
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    def top_callback(top_hwnd, _):
        try:
            w_pid = win32process.GetWindowThreadProcessId(top_hwnd)[1]
            if w_pid == pid and top_hwnd != hwnd:
                print(f"    HWND={top_hwnd}  Class={win32gui.GetClassName(top_hwnd)}")
        except Exception:
            pass
    win32gui.EnumWindows(top_callback, None)
    print("  ---------------")

def send_message(hwnd, message):
    """
    LINE 使用 Qt6 框架。流程：
    1. 還原最小化視窗（Qt 最小化時位置在 -32000）
    2. AttachThreadInput 強制置頂
    3. 點擊輸入框確保 Qt 焦點
    4. Ctrl+A 清除 + Ctrl+V 貼上訊息
    5. Enter 送出
    """
    # 1. 還原視窗
    rect = win32gui.GetWindowRect(hwnd)
    if rect[0] < -1000 or win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.3)

    # 2. 強制置頂
    fg_hwnd = win32gui.GetForegroundWindow()
    fg_tid = win32process.GetWindowThreadProcessId(fg_hwnd)[0]
    target_tid = win32process.GetWindowThreadProcessId(hwnd)[0]
    ctypes.windll.user32.AttachThreadInput(fg_tid, target_tid, True)
    ctypes.windll.user32.BringWindowToTop(hwnd)
    win32gui.SetForegroundWindow(hwnd)
    ctypes.windll.user32.AttachThreadInput(fg_tid, target_tid, False)
    time.sleep(0.1)

    # 3. 點擊輸入框（Qt 視窗底部約 60px 處）
    rect = win32gui.GetWindowRect(hwnd)
    click_x = (rect[0] + rect[2]) // 2
    click_y = rect[3] - 60
    win32api.SetCursorPos((click_x, click_y))
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.01)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.05)

    # 4. Ctrl+A 清除現有內容，Ctrl+V 貼上訊息
    pyperclip.copy(message)
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(0x41, 0, 0, 0)                         # A
    win32api.keybd_event(0x41, 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.05)
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(0x56, 0, 0, 0)                         # V
    win32api.keybd_event(0x56, 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.1)

    # 5. 送出 Enter
    win32api.keybd_event(win32con.VK_RETURN, 0, 0, 0)
    time.sleep(0.01)
    win32api.keybd_event(win32con.VK_RETURN, 0, win32con.KEYEVENTF_KEYUP, 0)

# --- 4. 主程式：精準倒數 ---
def start_sniper(target_group, message, trigger_time_str):
    # 初始化
    offset = get_ntp_offset()
    hwnd = find_line_window(target_group)

    if not hwnd:
        print(f"找不到視窗 [{target_group}]，請確認 LINE 獨立視窗已開啟。")
        return

    print(f"✅ 成功鎖定視窗 (HWND: {hwnd})")
    debug_window_info(hwnd)
    print(f"📝 將於 {trigger_time_str} 自動發送：「{message}」")

    # 計算目標時間戳
    today = datetime.now().strftime("%Y-%m-%d")
    target_dt = datetime.strptime(f"{today} {trigger_time_str}", "%Y-%m-%d %H:%M:%S")
    target_timestamp = target_dt.timestamp()

    # 檢查時間是否已過
    initial_remaining = target_timestamp - (time.time() + offset)
    if initial_remaining < 0:
        print(f"❌ 設定時間 [{trigger_time_str}] 已過（{abs(initial_remaining):.1f} 秒前），請重新設定。")
        return

    print(f"⏳ 等待中，距離觸發還有 {initial_remaining:.1f} 秒...")

    # 開始倒數
    while True:
        # 當前標準時間 = 本地時間 + 誤差
        current_time = time.time() + offset
        remaining = target_timestamp - current_time
        
        if remaining <= 0.05: # 提前 50 毫秒進入發送程序以抵銷系統反應時間
            send_message(hwnd, message)
            print(f"🔥 訊息已發送！觸發時間: {datetime.fromtimestamp(current_time)}")
            break
        
        # 剩餘時間較長時，稍微休眠節省 CPU
        if remaining > 0.5:
            time.sleep(0.1)
        elif remaining > 0.1:
            time.sleep(0.01)
        else:
            # 最後 0.1 秒進入死循環以達最高精度
            pass

# --- 執行設定 ---
if __name__ == "__main__":
    GROUP_KEYWORD = ""       # LINE 群組名稱關鍵字
    MESSAGE      = ""        # 要自動發送的訊息
    ACTION_TIME  = "07:57:00"    # 發送時間

    start_sniper(GROUP_KEYWORD, MESSAGE, ACTION_TIME)