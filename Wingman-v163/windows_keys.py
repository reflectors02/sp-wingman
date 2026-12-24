"""Windows keyboard adapter for an explicitly armed, foreground SP2 test."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import PureWindowsPath
import os

# Physical key locations for the supported game profile.
SCANS={'KeyW':0x11,'KeyS':0x1f,'KeyA':0x1e,'KeyD':0x20,'Control':0x1d,'Shift':0x2a}
VK={'KeyW':87,'KeyS':83,'KeyA':65,'KeyD':68,'Control':17,'Shift':16}
F8,F9=0x77,0x78

class Keyboard(c.Structure):
    _fields_=[('vk',w.WORD),('scan',w.WORD),('flags',w.DWORD),('time',w.DWORD),('extra',c.c_size_t)]
class Mouse(c.Structure):
    _fields_=[('x',w.LONG),('y',w.LONG),('data',w.DWORD),('flags',w.DWORD),('time',w.DWORD),('extra',c.c_size_t)]
class Payload(c.Union):
    _fields_=[('ki',Keyboard),('mi',Mouse)]
class Input(c.Structure):
    _fields_=[('kind',w.DWORD),('payload',Payload)]

def api(lib,name,ret,*args):
    func=getattr(lib,name)
    func.argtypes=list(args)
    func.restype=ret
    return func

class Windows:
    def __init__(self):
        if os.name!='nt' or c.sizeof(Input)!=40: raise RuntimeError('Use Windows x64 and 64-bit Python.')
        user=c.WinDLL('user32',use_last_error=True)
        kernel=c.WinDLL('kernel32',use_last_error=True)
        self.win=api(user,'GetForegroundWindow',w.HWND)
        self.process=api(user,'GetWindowThreadProcessId',w.DWORD,w.HWND,c.POINTER(w.DWORD))
        self.open=api(kernel,'OpenProcess',w.HANDLE,w.DWORD,w.BOOL,w.DWORD)
        self.query=api(kernel,'QueryFullProcessImageNameW',w.BOOL,w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD))
        self.close=api(kernel,'CloseHandle',w.BOOL,w.HANDLE)
        self.send=api(user,'SendInput',w.UINT,w.UINT,c.POINTER(Input),c.c_int)
        self.state=api(user,'GetAsyncKeyState',c.c_short,c.c_int)
        self.target=None
        self.held=None

    def foreground(self):
        hwnd=self.win()
        pid=w.DWORD()
        if not hwnd or not self.process(hwnd,c.byref(pid)): return None
        return hwnd,pid.value

    def select_game(self):
        target=self.foreground()
        if not target: return False
        proc=self.open(0x1000,False,target[1])
        if not proc: return False
        try:
            size=w.DWORD(32768)
            name=c.create_unicode_buffer(size.value)
            if not self.query(proc,0,name,c.byref(size)): return False
            if PureWindowsPath(name.value).name.casefold()!='simpleplanes 2.exe': return False
            self.target=target
            return self.focused()
        finally: self.close(proc)

    def focused(self):
        return self.target is not None and self.foreground()==self.target

    def down(self,key):
        return bool(self.state(key)&0x8000)

    def menu(self):
        return any(self.down(k) for k in (27,13))

    def override(self):
        return (self.menu() or any(self.down(k) for k in (F9,81,69,18,91,92,9))
                or any(self.down(v) for code,v in VK.items() if self.held!=code))

    def event(self,key,up):
        item=Input(1,Payload(ki=Keyboard(0,SCANS[key],8|(2 if up else 0),0,0)))
        if self.send(1,c.byref(item),c.sizeof(item))!=1:
            raise RuntimeError('Windows rejected keyboard input. Stop the test and check key state.')

    def press(self,key):
        if self.held or self.override() or not self.focused(): return False
        self.held=key
        self.event(key,False)
        return True

    def release(self):
        if self.held:
            key=self.held
            try:
                self.event(key,True)
            except RuntimeError:
                self.event(key,True)
            self.held=None
