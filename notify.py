"""Show an Outbox count in the current Windows desktop session."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sqlite3
import sys
import time


DASHBOARD = "http://127.0.0.1:8765/"
MIN_INTERVAL = 900


def _windows_session():
    if sys.platform != "win32":
        return None

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.ProcessIdToSessionId.argtypes = (wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    session = wintypes.DWORD()
    if not kernel.ProcessIdToSessionId(kernel.GetCurrentProcessId(), ctypes.byref(session)):
        raise ctypes.WinError(ctypes.get_last_error())
    if not session.value:
        return None

    wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
    wts.WTSQuerySessionInformationW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.DWORD),
    )
    wts.WTSFreeMemory.argtypes = (ctypes.c_void_p,)
    wts.WTSFreeMemory.restype = None
    data = ctypes.c_void_p()
    size = wintypes.DWORD()
    # WTSConnectState = 8, WTSActive = 0.
    if not wts.WTSQuerySessionInformationW(None, session, 8, ctypes.byref(data),
                                           ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if size.value < ctypes.sizeof(ctypes.c_int) or not data.value:
            return None
        if ctypes.cast(data, ctypes.POINTER(ctypes.c_int)).contents.value != 0:
            return None
    finally:
        wts.WTSFreeMemory(data)
    return session.value, wts


def _notify_windows(count):
    current = _windows_session()
    if current is None:
        return False
    session_id, wts = current
    send = wts.WTSSendMessageW
    send.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPCWSTR, wintypes.DWORD,
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.BOOL,
    )
    title = "个人 Agent Hub"
    message = f"Outbox 有 {count} 项待确认。\n请打开本机看板查看。\n{DASHBOARD}"
    response = wintypes.DWORD()
    if not send(None, session_id, title, len(title.encode("utf-16-le")),
                message, len(message.encode("utf-16-le")), 0x40, 25,
                ctypes.byref(response), False):
        raise ctypes.WinError(ctypes.get_last_error())
    return True


def notify_outbox(hub, state_directory):
    """Return the count accepted by Windows, or zero if no notice was sent."""
    pending = sorted(task["id"] for task in hub.tasks() if task["status"] == "approval")
    pending_ids = ",".join(map(str, pending))
    path = Path(state_directory) / "notifications.sqlite3"
    db = sqlite3.connect(path, timeout=3)
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS notification (
                id INTEGER PRIMARY KEY CHECK(id=1), pending TEXT NOT NULL, sent REAL NOT NULL
            )""")
            db.execute("BEGIN IMMEDIATE")
            last = db.execute("SELECT pending, sent FROM notification WHERE id=1").fetchone()
            if not pending:
                if last and last[0]:
                    db.execute("UPDATE notification SET pending='' WHERE id=1")
                return 0
            now = time.time()
            if last and (last[0] == pending_ids or now < last[1] + MIN_INTERVAL):
                return 0
            if not _notify_windows(len(pending)):
                return 0
            db.execute("""INSERT INTO notification VALUES(1,?,?)
                ON CONFLICT(id) DO UPDATE SET pending=excluded.pending, sent=excluded.sent
            """, (pending_ids, now))
            return len(pending)
    finally:
        db.close()
