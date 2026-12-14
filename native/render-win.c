// One document per worker. The OS command line is also read by the library.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <string.h>

typedef void (__cdecl *Init)(int, char **);
typedef void (__cdecl *Finish)(void);
typedef int (__cdecl *Convert)(void);

int main(int argc, char **argv) {
    static const char *args[] = {
        "--headless", "--nologo", "--norestore", "--nodefault", "--nofirststartwizard",
        "--convert-to", "pdf", "--outdir", "."
    };
    if (argc != 12) return 64;
    for (int i = 0; i < 9; ++i)
        if (strcmp(argv[i + 1], args[i])) return 64;
    const char *profile = "-env:UserInstallation=file:///";
    if (strncmp(argv[10], profile, strlen(profile))) return 64;
    if (strcmp(argv[11], "input.docx") && strcmp(argv[11], "input.pptx") &&
        strcmp(argv[11], "input.xlsx")) return 64;

    if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32)) return 65;
    HMODULE sal = LoadLibraryW(L"sal3.dll");
    HMODULE office = LoadLibraryW(L"mergedlo.dll");
    if (!sal || !office) return 66;
    Init init = (Init)GetProcAddress(sal, "sal_detail_initialize");
    Finish finish = (Finish)GetProcAddress(sal, "sal_detail_deinitialize");
    Convert convert = (Convert)GetProcAddress(office, "soffice_main");
    if (!init || !finish || !convert) return 67;
    init(argc, argv);
    int status = convert();
    finish();
    return status;
}
