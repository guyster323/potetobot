/* Linux stub of the few <windows.h> names host/channel.c uses, for static checks only. */
#ifndef WIN_STUB_H
#define WIN_STUB_H
#include <stdint.h>
#include <stddef.h>
typedef void *HANDLE;
typedef unsigned long DWORD;
typedef int BOOL;
typedef unsigned long long ULONGLONG;
typedef char *LPSTR;
typedef const char *LPCSTR;
typedef unsigned short WCHAR;
#define TRUE 1
#define FALSE 0
#define INVALID_HANDLE_VALUE ((HANDLE)(intptr_t)-1)
#define MAX_PATH 260
#define GENERIC_WRITE 0x40000000
#define FILE_SHARE_WRITE 2
#define OPEN_EXISTING 3
#define HANDLE_FLAG_INHERIT 1
#define STARTF_USESTDHANDLES 0x100
#define CREATE_NO_WINDOW 0x08000000
#define WAIT_OBJECT_0 0
#define INFINITE 0xFFFFFFFF
typedef struct { DWORD nLength; void *lpSecurityDescriptor; BOOL bInheritHandle; } SECURITY_ATTRIBUTES;
typedef struct { DWORD cb; char *lpReserved, *lpDesktop, *lpTitle; DWORD dwFlags; HANDLE hStdInput, hStdOutput, hStdError; } STARTUPINFOA;
typedef struct { HANDLE hProcess, hThread; DWORD dwProcessId, dwThreadId; } PROCESS_INFORMATION;
BOOL CreatePipe(HANDLE *, HANDLE *, SECURITY_ATTRIBUTES *, DWORD);
HANDLE CreateFileA(LPCSTR, DWORD, DWORD, SECURITY_ATTRIBUTES *, DWORD, DWORD, HANDLE);
BOOL SetHandleInformation(HANDLE, DWORD, DWORD);
BOOL CloseHandle(HANDLE);
BOOL ReadFile(HANDLE, void *, DWORD, DWORD *, void *);
BOOL CreateProcessA(LPCSTR, LPSTR, void *, void *, BOOL, DWORD, void *, LPCSTR, STARTUPINFOA *, PROCESS_INFORMATION *);
DWORD WaitForSingleObject(HANDLE, DWORD);
BOOL TerminateProcess(HANDLE, unsigned);
BOOL GetExitCodeProcess(HANDLE, DWORD *);
ULONGLONG GetTickCount64(void);
DWORD GetTickCount(void);
char *GetEnvironmentStringsA(void);
BOOL FreeEnvironmentStringsA(char *);
BOOL CreateDirectoryA(LPCSTR, void *);
void Sleep(DWORD);
#endif
DWORD GetEnvironmentVariableA(LPCSTR, LPSTR, DWORD);
DWORD GetTempPathA(DWORD, LPSTR);
unsigned GetTempFileNameA(LPCSTR, LPCSTR, unsigned, LPSTR);
BOOL DeleteFileA(LPCSTR);
