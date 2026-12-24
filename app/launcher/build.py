"""Rebuild the x64 GUI starter using Linux GCC and GNU binutils (ld i386pep)."""
from pathlib import Path
import struct
from struct import pack,unpack_from
import subprocess
import tempfile

here=Path(__file__).resolve().parent
manifest=b'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
 <assemblyIdentity type="win32" name="GlassShot.Launcher" version="2.0.0.0" processorArchitecture="amd64"/>
 <description>GlassShot</description>
 <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
 <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
 </requestedPrivileges></security></trustInfo>
</assembly>'''

def pad(data):
    return data+b'\0'*(-len(data)%4)

def wide(s):
    return (s+'\0').encode('utf-16-le')

def version(name,val=b'',nodes=(),txt=True):
    data=pad(b'\0'*6+wide(name))+val
    for child in nodes:
        data=pad(data)+child
    return pack('<3H',len(data),len(val)//(2 if txt else 1),int(txt))+data[6:]

def resources(address):
    info=dict(FileDescription='流光长截图 · GlassShot',FileVersion='2.0.0.0',
              InternalName='GlassShot',OriginalFilename='GlassShot.exe',
              ProductName='GlassShot',ProductVersion='2.0')
    vals=[version(k,wide(v)) for k,v in info.items()]
    strings=version('StringFileInfo',nodes=[version('080404B0',nodes=vals)])
    trans=version('VarFileInfo',nodes=[version('Translation',pack('<HH',2052,1200),txt=False)])
    fixed=pack('<13I',0xfeef04bd,0x10000,2<<16,0,2<<16,0,63,0,0x40004,1,0,0,0)
    ver=version('VS_VERSION_INFO',fixed,[strings,trans],False)
    raw=(here.parent/'GlassShot.ico').read_bytes()
    count=unpack_from('<H',raw,4)[0]
    group=raw[:6]
    imgs={}
    for i in range(count):
        entry=raw[6+i*16:22+i*16]
        size,off=unpack_from('<II',entry,8)
        group+=entry[:12]+pack('<H',i+1)
        imgs[i+1]={2052:raw[off:off+size]}
    data=bytearray()
    leaves=[]
    def folder(nodes):
        off=len(data)
        data.extend(pack('<II4H',0,0,0,0,0,len(nodes))+bytes(8*len(nodes)))
        for num,(key,val) in enumerate(sorted(nodes.items())):
            if isinstance(val,dict):
                ptr=folder(val)|0x80000000
            else:
                ptr=len(data)
                leaves.append((ptr,val))
                data.extend(bytes(16))
            struct.pack_into('<II',data,off+16+num*8,key,ptr)
        return off
    folder({3:imgs,14:{1:{2052:group}},16:{1:{2052:ver}},24:{1:{0:manifest}}})
    for ptr,val in leaves:
        struct.pack_into('<4I',data,ptr,address+len(data),len(val),0,0)
        data.extend(pad(val))
    return data

def build(tmp):
    def run(*args):
        subprocess.run(args,cwd=tmp,check=True)
    libraries={'kernel32':'GetEnvironmentVariableW GetModuleFileNameW GetFileAttributesW ExitProcess',
               'shell32':'ShellExecuteW','user32':'MessageBoxW'}
    for dll,symbols in libraries.items():
        names=symbols.split()
        (tmp/'export.def').write_text('LIBRARY '+dll+'.dll\nEXPORTS\n'+'\n'.join(names)+'\n')
        (tmp/'export.s').write_text(''.join(f'.globl {s}\n{s}: ret\n' for s in names))
        run('gcc','-c','export.s','-o','export.o')
        run('objcopy','-O','pe-x86-64','export.o','export.obj')
        run('ld','-mi386pep','--dll','-e','0','-o','exports.tmp','export.obj','export.def','--out-implib',dll+'.a')
    run('gcc','-Os','-mabi=ms','-fshort-wchar','-fno-asynchronous-unwind-tables','-fno-ident',
        '-fno-stack-protector','-ffreestanding','-fPIE','-mno-red-zone','-c',here/'launch.c','-o','start.o')
    # Exercise the startup logic with the MS x64 calling convention and stub OS APIs.
    run('gcc','-fshort-wchar',here/'check_launch.c','start.o','-o','check-launch')
    for scenario in range(6):
        run(tmp/'check-launch',str(scenario))
    for base in (0,None):
        if base is None:
            base=addr
        (tmp/'icons.bin').write_bytes(resources(base))
        run('objcopy','-I','binary','-O','pe-x86-64','-B','i386:x86-64','--rename-section',
            '.data=.rsrc,alloc,load,readonly,data,contents','icons.bin','icons.obj')
        run('ld','-mi386pep','-s','--no-insert-timestamp','--subsystem','windows:6.0',
            '--dynamicbase','--nxcompat','--entry','start','-o','GlassShot.exe','start.o',
            *(dll+'.a' for dll in libraries),'icons.obj')
        b=(tmp/'GlassShot.exe').read_bytes()
        pe=unpack_from('<I',b,60)[0]
        addr,size=unpack_from('<II',b,pe+24+112+16)
        assert addr and size
    assert addr==base and resources(addr) in b
    (here.parent.parent/'GlassShot.exe').write_bytes(b)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        build(Path(folder))
