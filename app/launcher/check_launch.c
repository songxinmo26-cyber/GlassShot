#include <assert.h>
#include <stdlib.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#define MS __attribute__((ms_abi))
typedef const wchar_t* W;
#define DIR L"C:\\项目 目录\\Demo\\"
#define HERE DIR L"app"
#define LOCAL L"C:\\Users\\测试 用户\\AppData\\Local"
#define VENV LOCAL L"\\GlassShot\\runtime-2.0"
static int mode,requests,alerts;
extern void MS start(void);
static int eq(W a,W b){while(*a && *a==*b){a++;b++;} return *a==*b;}
static unsigned put(wchar_t* out,W s){unsigned n=0;for(;s[n];n++) out[n]=s[n];out[n]=0; return n;}
unsigned MS GetModuleFileNameW(void* h,wchar_t* out,unsigned n){
  assert(!h && n>=260); return put(out,DIR L"GlassShot.exe");
}
unsigned MS GetEnvironmentVariableW(W key,wchar_t* out,unsigned n){
  assert(eq(key,L"LOCALAPPDATA")); return mode==4?0:put(out,LOCAL);
}
unsigned MS GetFileAttributesW(W p){
  if(eq(p,HERE L"\\launch.pyw")) return mode==2?-1:0;
  if(eq(p,VENV L"\\ready-2.0.txt")) return mode==0?-1:0;
  if(eq(p,VENV L"\\Scripts\\pythonw.exe")) return mode==5?-1:0;
  assert(eq(p,HERE L"\\Start.cmd"));
  return 0;
}
intptr_t MS ShellExecuteW(void* h,W verb,W file,W arg,W folder,int show){
  assert(!h && eq(verb,L"open") && eq(folder,HERE) && show==1);
  ++requests;
  if(mode==1 || (mode==3 && requests==1)){
    assert(eq(file,VENV L"\\Scripts\\pythonw.exe"));
    assert(eq(arg,L"\"" HERE L"\\launch.pyw\""));
    return mode==3?2:80;
  }
  assert(eq(file,HERE L"\\Start.cmd"));assert(!arg);return 33;
}
int MS MessageBoxW(void* h,W msg,W title,unsigned flags){
  assert(!h && *msg && eq(title,L"GlassShot") && flags==16);
  ++alerts; return 1;
}
void MS ExitProcess(unsigned x){
  assert(requests==(mode==3?2:mode==2?0:1));assert(alerts==(mode==2));assert(x==(mode==2));
  printf("launcher branch %d OK\n",mode);exit(0);
}
int main(int argc,char** argv){mode=atoi(argv[1]);start();return 77;}
