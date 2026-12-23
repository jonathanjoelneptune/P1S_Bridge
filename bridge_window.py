"""On-demand Windows Graphics Capture of verified Bambu Studio window handles."""
from __future__ import annotations
import ctypes, io, subprocess, sys
from pathlib import Path

APPROVED_EXES = {"bambustudio.exe", "bambu-studio.exe", "bambu studio.exe"}

def enumerate_windows():
    if sys.platform != "win32":
        raise RuntimeError("Window capture requires Windows.")
    from ctypes import wintypes as w
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    u.GetWindowThreadProcessId.restype = w.DWORD
    u.GetWindowTextLengthW.argtypes = [w.HWND]
    u.GetWindowTextLengthW.restype = ctypes.c_int
    u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.IsWindowVisible.argtypes = [w.HWND]
    u.IsWindowVisible.restype = w.BOOL
    u.IsIconic.argtypes = [w.HWND]
    u.IsIconic.restype = w.BOOL
    u.GetWindow.argtypes = [w.HWND, w.UINT]
    u.GetWindow.restype = w.HWND
    u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    u.GetWindowRect.restype = w.BOOL
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    k.QueryFullProcessImageNameW.restype = w.BOOL
    k.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)]*4
    k.GetProcessTimes.restype = w.BOOL
    k.CloseHandle.argtypes = [w.HANDLE]
    result = []
    callback_type = ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(hwnd, _):
        try:
            if not u.IsWindowVisible(hwnd) or u.GetWindow(hwnd,4): # GW_OWNER: exclude owned dialogs
                return True
            pid=w.DWORD()
            u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            proc=k.OpenProcess(0x1000,False,pid.value)
            if not proc:return True
            try:
                exe=ctypes.create_unicode_buffer(32768);size=w.DWORD(len(exe))
                if not k.QueryFullProcessImageNameW(proc,0,exe,ctypes.byref(size)):return True
                if Path(exe.value).name.lower() not in APPROVED_EXES:return True
                times=[w.FILETIME() for _ in range(4)]
                if not k.GetProcessTimes(proc,*[ctypes.byref(t) for t in times]):return True
                born=(times[0].dwHighDateTime<<32)|times[0].dwLowDateTime
            finally:k.CloseHandle(proc)
            length=min(u.GetWindowTextLengthW(hwnd),512)
            if length<=0:return True
            title=ctypes.create_unicode_buffer(length+1)
            u.GetWindowTextW(hwnd,title,len(title))
            if not title.value:return True
            r=w.RECT()
            if not u.GetWindowRect(hwnd,ctypes.byref(r)):return True
            minimized=bool(u.IsIconic(hwnd))
            if not minimized and (r.right-r.left<100 or r.bottom-r.top<100):return True
            result.append({"window_id":f"{int(hwnd):x}:{pid.value}:{born:x}",
                           "title":title.value,"minimized":minimized,"_hwnd":int(hwnd)})
        except (OSError,ValueError,OverflowError):
            pass
        return True
    cb=callback_type(visit)
    u.EnumWindows.argtypes=[callback_type,w.LPARAM];u.EnumWindows.restype=w.BOOL
    if not u.EnumWindows(cb,0):raise RuntimeError("Unable to enumerate Studio windows.")
    return result

def choose_window(windows, selected=None):
    if selected:
        match=next((w for w in windows if w["window_id"]==selected),None)
        if not match:raise RuntimeError("Selected Studio window closed or changed identity; list and select again.")
    elif len(windows)==1:
        match=windows[0]
    elif not windows:
        raise RuntimeError("No Bambu Studio window found. Open Studio first.")
    else:
        raise RuntimeError("Multiple Studio windows found. Use list_studio_windows and select_studio_window.")
    if match["minimized"]:
        raise RuntimeError("Restore the selected Studio window; it can remain behind other apps.")
    return match

def public_windows(windows):
    return [{k:v for k,v in w.items() if not k.startswith("_")} for w in windows]

def capture_window(selected):
    # Revalidate the HWND and owning process in this process and the worker.
    target=choose_window(enumerate_windows(),selected)
    try:
        completed=subprocess.run([sys.executable,str(Path(__file__).resolve()),"--capture",target["window_id"]],
                                 stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=False,
                                 creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired:
        raise RuntimeError("Studio did not deliver a frame within 15 seconds. Restore the window and retry.") from None
    choose_window(enumerate_windows(),target["window_id"])
    if completed.returncode or not completed.stdout.startswith(b"\xff\xd8") or len(completed.stdout)>4*1024*1024:
        msg=completed.stderr.decode("utf-8",errors="replace").strip().splitlines()
        raise RuntimeError("Window capture failed: "+(msg[-1][:200] if msg else "No valid frame received."))
    return completed.stdout

def _worker(target_id):
    from windows_capture import WindowsCapture
    from PIL import Image
    window=choose_window(enumerate_windows(),target_id)
    # Exact HWND, never a title substring or a monitor capture.
    cap=WindowsCapture(window_hwnd=window["_hwnd"],cursor_capture=False)
    frames=[]
    @cap.event
    def on_frame_arrived(frame, capture_control):
        try:
            if not frames:
                rgb=frame.frame_buffer[:,:,:3][:,:,::-1].copy()
                im=Image.fromarray(rgb,"RGB")
                if im.width<100 or im.height<100 or all(a==b for a,b in im.getextrema()):
                    raise RuntimeError("Capture returned a blank frame.")
                im.thumbnail((1920,1440))
                data=io.BytesIO();im.save(data,"JPEG",quality=88)
                frames.append(data.getvalue())
        finally:
            capture_control.stop()
    @cap.event
    def on_closed():
        pass
    cap.start()
    choose_window(enumerate_windows(),target_id)
    if not frames:raise RuntimeError("No frame was delivered.")
    sys.stdout.buffer.write(frames[0]);sys.stdout.buffer.flush()

if __name__=="__main__":
    try:
        if len(sys.argv)!=3 or sys.argv[1]!="--capture":raise RuntimeError("Invalid worker invocation.")
        _worker(sys.argv[2])
    except Exception as e:
        # No arbitrary paths, window pixels or secrets in diagnostics.
        print("Capture worker: "+type(e).__name__,file=sys.stderr)
        sys.exit(1)
