"""Compile a throwaway launcher that execs tests/fake_orca.py or tests/fake_gbot.py."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
import mvp_host


def build_launcher(directory, script, exe_name):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    c_path = directory / (Path(exe_name).stem + "_launch.c")
    exe = directory / exe_name
    py = str(Path(sys.executable)).replace("\\", "\\\\")
    sc = str(Path(script)).replace("\\", "\\\\")
    c_path.write_text(
        "#include <windows.h>\n"
        "#include <stdio.h>\n"
        "int main(void) {\n"
        "    char *full = GetCommandLineA();\n"
        "    char *rest = full;\n"
        "    char line[8192];\n"
        "    STARTUPINFOA si;\n"
        "    PROCESS_INFORMATION pi;\n"
        "    DWORD code = 1;\n"
        "    if (*rest == '\"') {\n"
        "        rest++;\n"
        "        while (*rest && *rest != '\"') rest++;\n"
        "        if (*rest == '\"') rest++;\n"
        "    } else {\n"
        "        while (*rest && *rest != ' ') rest++;\n"
        "    }\n"
        "    while (*rest == ' ') rest++;\n"
        f'    snprintf(line, sizeof(line), "\\"%s\\" \\"%s\\" %s", "{py}", "{sc}", rest);\n'
        "    memset(&si, 0, sizeof(si));\n"
        "    si.cb = sizeof(si);\n"
        "    if (!CreateProcessA(NULL, line, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi)) return 1;\n"
        "    WaitForSingleObject(pi.hProcess, 30000);\n"
        "    GetExitCodeProcess(pi.hProcess, &code);\n"
        "    CloseHandle(pi.hThread);\n"
        "    CloseHandle(pi.hProcess);\n"
        "    if (code == STILL_ACTIVE) return 1;\n"
        "    return (int)code;\n"
        "}\n",
        encoding="utf-8",
    )
    mvp_host.run_compile(f'cl /nologo /O2 /Fe:"{exe}" "{c_path}"')
    if not exe.is_file():
        raise RuntimeError(f"{exe_name} missing")
    return exe
