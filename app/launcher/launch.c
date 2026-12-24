/* GlassShot Win64 launcher. No shell command strings, no elevated privileges.
   Launch the installed per-user GUI runtime or show first-run setup. */
#include <stddef.h>
#include <stdint.h>

typedef unsigned int DWORD;
typedef const wchar_t *W;
extern DWORD GetModuleFileNameW(void*,wchar_t*,DWORD);
extern DWORD GetEnvironmentVariableW(W,wchar_t*,DWORD);
extern DWORD GetFileAttributesW(W);
extern intptr_t ShellExecuteW(void*, W, W, W, W, int);
extern int MessageBoxW(void*, W, W, unsigned);
extern void ExitProcess(unsigned) __attribute__((noreturn));

#define CAP 32768
static wchar_t dir[CAP], file[CAP], runtime[CAP], stamp[CAP];
static void failure(W text){
    MessageBoxW(NULL, text, L"GlassShot", 0x10);
    ExitProcess(1);
}
static void join(wchar_t *dst,W a,W b){
    unsigned i=0;
    while(*a && i<CAP-1) dst[i++]=*a++;
    /* a may be dst. Check its terminator before appending over it. */
    if (*a) failure(L"路径太长，请将文件夹放到较短的路径下。");
    while(*b && i<CAP-1) dst[i++]=*b++;
    if (*b) failure(L"路径太长，请将文件夹放到较短的路径下。");
    dst[i]=0;
}
static int exists(W path){
    DWORD attr=GetFileAttributesW(path);
    return attr!=0xffffffffu && !(attr&0x10);
}
void start(void){
    DWORD n=GetModuleFileNameW(NULL,file,CAP);
    if(!n || n>=CAP) failure(L"无法定位应用目录。");
    while(n && file[n-1]!=L'\\') --n;
    file[n]=0;
    join(dir,file,L"app");
    join(file,dir,L"\\launch.pyw");
    if(!exists(file)) failure(L"请先解压完整压缩包，保留 EXE 旁边的 app 文件夹。");
    n=GetEnvironmentVariableW(L"LOCALAPPDATA",runtime,CAP);
    if(n && n<CAP){
        join(stamp,runtime,L"\\GlassShot\\runtime-2.0\\ready-2.0.txt");
        join(runtime,runtime,L"\\GlassShot\\runtime-2.0\\Scripts\\pythonw.exe");
        if(exists(stamp) && exists(runtime)){
            join(stamp,L"\"",file);
            join(stamp,stamp,L"\"");
            if(ShellExecuteW(NULL,L"open",runtime,stamp,dir,1)>32) ExitProcess(0);
        }
    }
    join(file,dir,L"\\Start.cmd");
    if(!exists(file) || ShellExecuteW(NULL,L"open",file,NULL,dir,1)<=32)
        failure(L"无法打开首次启动程序，请在 app 文件夹中双击 Start.cmd。");
    ExitProcess(0);
}
