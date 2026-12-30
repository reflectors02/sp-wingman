"""Local IPv4 interface discovery for Wingman Remote on Windows."""
import ctypes as C
import ipaddress
import os
from dataclasses import dataclass

PRIVATE=tuple(ipaddress.ip_network(net) for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))

@dataclass(frozen=True)
class Adapter:
    ip: str
    network: ipaddress.IPv4Network
    label: str

    def permits(self,peer):
        try:
            addr=ipaddress.IPv4Address(peer)
        except ValueError:
            return False
        return (addr in self.network and any(addr in net for net in PRIVATE)
                and addr not in (self.network.network_address,self.network.broadcast_address))

def checked(ip,mask,label):
    try:
        net=ipaddress.IPv4Network((ip,mask),strict=False)
    except ValueError:
        return None
    if net.prefixlen>=31 or not any(net.subnet_of(r) for r in PRIVATE):
        return None
    result=Adapter(ip,net,label)
    return result if result.permits(ip) else None

# Prefix of Windows IP_ADAPTER_INFO, through GatewayList. The remaining
# fields are never read. Windows allocates the complete records in a buffer.
class _Addr(C.Structure):
    pass
_Addr._fields_=[('next',C.POINTER(_Addr)),('ip',C.c_char*16),('mask',C.c_char*16),('ctx',C.c_uint32)]
class _Info(C.Structure):
    pass
_Info._fields_=[('next',C.POINTER(_Info)),('combo',C.c_uint32),('name',C.c_char*260),
                ('description',C.c_char*132),('length',C.c_uint32),('mac',C.c_ubyte*8),
                ('index',C.c_uint32),('kind',C.c_uint32),('dhcp',C.c_uint32),('current',C.POINTER(_Addr)),
                ('addresses',_Addr),('gateway',_Addr)]

def _adapters(head):
    entries={}
    while head:
        a=head.contents
        head=a.next
        if a.kind==24:
            continue
        label=bytes(a.description).decode('mbcs' if os.name=='nt' else 'ascii','replace').strip()
        label=label or ('Wi-Fi' if a.kind==71 else 'Ethernet')
        gateway=bytes(a.gateway.ip) not in (b'',b'0.0.0.0')
        item=C.pointer(a.addresses)
        while item:
            pair=item.contents
            result=checked(pair.ip.decode('ascii'),pair.mask.decode('ascii'),label)
            if result:
                entries[result.ip]=(not gateway,a.kind not in (6,71),result)
            item=pair.next
    return [row[2] for row in sorted(entries.values(),key=lambda t:t[:2])]

def interfaces():
    if os.name!='nt':
        return []
    func=C.WinDLL('iphlpapi',use_last_error=True).GetAdaptersInfo
    func.argtypes=[C.c_void_p,C.POINTER(C.c_uint32)]
    func.restype=C.c_uint32
    n=C.c_uint32(0)
    buf=None
    for _ in range(4):
        code=func(buf,C.byref(n))
        if code==232:
            return []
        if code==0 and buf is not None:
            return _adapters(C.cast(buf,C.POINTER(_Info)))
        if code!=111 or not 0<n.value<8*1024*1024:
            raise OSError('Cannot read the Windows IPv4 adapter list.')
        buf=C.create_string_buffer(n.value)
    raise OSError('Network changed. Open Connect phone again.')
