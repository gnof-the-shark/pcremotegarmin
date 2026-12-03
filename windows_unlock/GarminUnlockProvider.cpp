#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <credentialprovider.h>
#include <ntsecapi.h>
#include <wincred.h>
#include <shlwapi.h>
#include <strsafe.h>
#include <initguid.h>
#include <new>

#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "secur32.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "ole32.lib")

// {9B4E2D1A-7C3F-4A88-B2E1-6D9F12345678}
DEFINE_GUID(CLSID_GarminUnlockProvider,
    0x9b4e2d1a, 0x7c3f, 0x4a88, 0xb2, 0xe1, 0x6d, 0x9f, 0x12, 0x34, 0x56, 0x78);

static const wchar_t* PIPE_NAME = L"\\\\.\\pipe\\GarminPCUnlock";
static const wchar_t* PROVIDER_NAME = L"GarminUnlockProvider";
static const wchar_t* CLSID_STR = L"{9B4E2D1A-7C3F-4A88-B2E1-6D9F12345678}";

static HINSTANCE g_hInst = nullptr;
static long g_cRef = 0;

static void CpLog(const char* msg) {
    HANDLE h = CreateFileW(L"C:\\Windows\\Temp\\garmin_cp.log", FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h != INVALID_HANDLE_VALUE) {
        DWORD w = 0;
        WriteFile(h, msg, static_cast<DWORD>(strlen(msg)), &w, nullptr);
        WriteFile(h, "\r\n", 2, &w, nullptr);
        CloseHandle(h);
    }
}

void DllAddRef() { InterlockedIncrement(&g_cRef); }
void DllRelease() { InterlockedDecrement(&g_cRef); }

static HRESULT ProtectAndPackKerbUnlock(
    CREDENTIAL_PROVIDER_USAGE_SCENARIO cpus,
    const wchar_t* domain,
    const wchar_t* username,
    const wchar_t* password,
    CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION* pcpcs)
{
    ULONG authPackage = 0;
    HANDLE lsaHandle = nullptr;
    NTSTATUS status = LsaConnectUntrusted(&lsaHandle);
    if (status != 0) {
        return HRESULT_FROM_NT(status);
    }

    LSA_STRING pkgName;
    pkgName.Buffer = const_cast<char*>("Negotiate");
    pkgName.Length = static_cast<USHORT>(strlen(pkgName.Buffer));
    pkgName.MaximumLength = pkgName.Length + 1;
    status = LsaLookupAuthenticationPackage(lsaHandle, &pkgName, &authPackage);
    LsaDeregisterLogonProcess(lsaHandle);
    if (status != 0) {
        return HRESULT_FROM_NT(status);
    }

    // Encrypt password using CredProtectW as required by LogonUI for CPUS_LOGON / CPUS_UNLOCK_WORKSTATION
    PWSTR protPwd = nullptr;
    DWORD protErr = 0;
    BOOL protOk = FALSE;
    if (password && password[0] != L'\0') {
        DWORD cchProt = 0;
        PWSTR pwdCopy = nullptr;
        SHStrDupW(password, &pwdCopy);
        CredProtectW(FALSE, pwdCopy, static_cast<DWORD>(wcslen(pwdCopy) + 1), nullptr, &cchProt, nullptr);
        protErr = GetLastError();
        if (protErr == ERROR_INSUFFICIENT_BUFFER && cchProt > 0) {
            protPwd = static_cast<PWSTR>(CoTaskMemAlloc(cchProt * sizeof(wchar_t)));
            if (protPwd) {
                if (CredProtectW(FALSE, pwdCopy, static_cast<DWORD>(wcslen(pwdCopy) + 1), protPwd, &cchProt, nullptr)) {
                    protOk = TRUE;
                    protErr = 0;
                } else {
                    protErr = GetLastError();
                    CoTaskMemFree(protPwd);
                    protPwd = nullptr;
                }
            }
        }
        if (pwdCopy) {
            SecureZeroMemory(pwdCopy, wcslen(pwdCopy) * sizeof(wchar_t));
            CoTaskMemFree(pwdCopy);
        }
    }
    const wchar_t* finalPwd = protPwd ? protPwd : password;

    KERB_LOGON_SUBMIT_TYPE msgType = (cpus == CPUS_LOGON) ? KerbInteractiveLogon : KerbWorkstationUnlockLogon;

    {
        char diag[256] = {};
        StringCchPrintfA(diag, ARRAYSIZE(diag),
            "Pack: cpus=%d msgType=%d dom=%ls user=%ls credProt=%d err=%lu",
            static_cast<int>(cpus), static_cast<int>(msgType),
            domain, username, protOk ? 1 : 0, static_cast<unsigned long>(protErr));
        CpLog(diag);
    }

    // Microsoft KerbInteractiveUnlockLogonPack: lengths WITHOUT null terminator
    SIZE_T domBytes = wcslen(domain) * sizeof(wchar_t);
    SIZE_T usrBytes = wcslen(username) * sizeof(wchar_t);
    SIZE_T pwdBytes = wcslen(finalPwd) * sizeof(wchar_t);
    SIZE_T totalSize = sizeof(KERB_INTERACTIVE_UNLOCK_LOGON) + domBytes + usrBytes + pwdBytes;

    BYTE* buf = static_cast<BYTE*>(CoTaskMemAlloc(totalSize));
    if (!buf) {
        if (protPwd) CoTaskMemFree(protPwd);
        return E_OUTOFMEMORY;
    }
    ZeroMemory(buf, totalSize);

    KERB_INTERACTIVE_UNLOCK_LOGON* pUnlock = reinterpret_cast<KERB_INTERACTIVE_UNLOCK_LOGON*>(buf);
    pUnlock->Logon.MessageType = msgType;

    BYTE* cursor = buf + sizeof(KERB_INTERACTIVE_UNLOCK_LOGON);

    auto initUS = [&](UNICODE_STRING& us, const wchar_t* src, SIZE_T lenBytes) {
        CopyMemory(cursor, src, lenBytes);
        us.Length = static_cast<USHORT>(lenBytes);
        us.MaximumLength = static_cast<USHORT>(lenBytes);
        us.Buffer = reinterpret_cast<PWSTR>(cursor - buf);
        cursor += lenBytes;
    };

    initUS(pUnlock->Logon.LogonDomainName, domain, domBytes);
    initUS(pUnlock->Logon.UserName, username, usrBytes);
    initUS(pUnlock->Logon.Password, finalPwd, pwdBytes);

    if (protPwd) {
        SecureZeroMemory(protPwd, pwdBytes);
        CoTaskMemFree(protPwd);
    }

    pcpcs->ulAuthenticationPackage = authPackage;
    pcpcs->clsidCredentialProvider = CLSID_GarminUnlockProvider;
    pcpcs->cbSerialization = static_cast<DWORD>(totalSize);
    pcpcs->rgbSerialization = buf;
    return S_OK;
}

class CGarminCredential : public ICredentialProviderCredential {
public:
    CGarminCredential() : _cRef(1), _pEvents(nullptr), _cpus(CPUS_UNLOCK_WORKSTATION) {
        ZeroMemory(_username, sizeof(_username));
        ZeroMemory(_password, sizeof(_password));
        DllAddRef();
    }

    virtual ~CGarminCredential() {
        SecureZeroMemory(_password, sizeof(_password));
        if (_pEvents) _pEvents->Release();
        DllRelease();
    }

    void SetUsageScenario(CREDENTIAL_PROVIDER_USAGE_SCENARIO cpus) {
        _cpus = cpus;
    }

    void SetCredentials(const wchar_t* user, const wchar_t* pass) {
        StringCchCopyW(_username, ARRAYSIZE(_username), user);
        StringCchCopyW(_password, ARRAYSIZE(_password), pass);
    }

    // IUnknown
    IFACEMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&_cRef); }
    IFACEMETHODIMP_(ULONG) Release() override {
        LONG c = InterlockedDecrement(&_cRef);
        if (!c) delete this;
        return c;
    }
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_INVALIDARG;
        if (riid == IID_IUnknown || riid == IID_ICredentialProviderCredential) {
            *ppv = static_cast<ICredentialProviderCredential*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }

    // ICredentialProviderCredential
    IFACEMETHODIMP Advise(ICredentialProviderCredentialEvents* pcpce) override {
        if (_pEvents) _pEvents->Release();
        _pEvents = pcpce;
        if (_pEvents) _pEvents->AddRef();
        return S_OK;
    }
    IFACEMETHODIMP UnAdvise() override {
        if (_pEvents) { _pEvents->Release(); _pEvents = nullptr; }
        return S_OK;
    }
    IFACEMETHODIMP SetSelected(BOOL* pbAutoLogon) override {
        if (pbAutoLogon) *pbAutoLogon = (_username[0] != L'\0');
        return S_OK;
    }
    IFACEMETHODIMP SetDeselected() override { return S_OK; }
    IFACEMETHODIMP GetFieldState(DWORD dwFieldID, CREDENTIAL_PROVIDER_FIELD_STATE* pcpfs, CREDENTIAL_PROVIDER_FIELD_INTERACTIVE_STATE* pcpfis) override {
        if (dwFieldID == 0) {
            *pcpfs = CPFS_DISPLAY_IN_BOTH;
            *pcpfis = CPFIS_NONE;
            return S_OK;
        }
        return E_INVALIDARG;
    }
    IFACEMETHODIMP GetStringValue(DWORD dwFieldID, PWSTR* ppsz) override {
        if (dwFieldID == 0) {
            return SHStrDupW(L"Garmin Watch Unlock", ppsz);
        }
        return E_INVALIDARG;
    }
    IFACEMETHODIMP GetBitmapValue(DWORD, HBITMAP*) override { return E_NOTIMPL; }
    IFACEMETHODIMP GetCheckboxValue(DWORD, BOOL*, PWSTR*) override { return E_NOTIMPL; }
    IFACEMETHODIMP GetSubmitButtonValue(DWORD, DWORD*) override { return E_NOTIMPL; }
    IFACEMETHODIMP GetComboBoxValueCount(DWORD, DWORD*, DWORD*) override { return E_NOTIMPL; }
    IFACEMETHODIMP GetComboBoxValueAt(DWORD, DWORD, PWSTR*) override { return E_NOTIMPL; }
    IFACEMETHODIMP SetStringValue(DWORD, PCWSTR) override { return E_NOTIMPL; }
    IFACEMETHODIMP SetCheckboxValue(DWORD, BOOL) override { return E_NOTIMPL; }
    IFACEMETHODIMP SetComboBoxSelectedValue(DWORD, DWORD) override { return E_NOTIMPL; }
    IFACEMETHODIMP CommandLinkClicked(DWORD) override { return E_NOTIMPL; }
    IFACEMETHODIMP GetSerialization(
        CREDENTIAL_PROVIDER_GET_SERIALIZATION_RESPONSE* pcpgsr,
        CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION* pcpcs,
        PWSTR* ppszOptionalStatusText,
        CREDENTIAL_PROVIDER_STATUS_ICON* pcpsiOptionalStatusIcon) override
    {
        if (_username[0] == L'\0') {
            *pcpgsr = CPGSR_NO_CREDENTIAL_NOT_FINISHED;
            return S_OK;
        }

        wchar_t domBuf[MAX_COMPUTERNAME_LENGTH + 128] = {};
        const wchar_t* userPtr = _username;
        const wchar_t* slash = wcschr(_username, L'\\');
        if (slash) {
            size_t domLen = static_cast<size_t>(slash - _username);
            if (domLen >= ARRAYSIZE(domBuf)) domLen = ARRAYSIZE(domBuf) - 1;
            wcsncpy_s(domBuf, ARRAYSIZE(domBuf), _username, domLen);
            userPtr = slash + 1;
        } else {
            DWORD compLen = ARRAYSIZE(domBuf);
            GetComputerNameW(domBuf, &compLen);
        }

        HRESULT hr = ProtectAndPackKerbUnlock(_cpus, domBuf, userPtr, _password, pcpcs);
        SecureZeroMemory(_password, sizeof(_password));
        if (SUCCEEDED(hr)) {
            *pcpgsr = CPGSR_RETURN_CREDENTIAL_FINISHED;
            CpLog("GetSerialization: OK");
        } else {
            *pcpgsr = CPGSR_NO_CREDENTIAL_FINISHED;
            SHStrDupW(L"Echec serialisation Garmin", ppszOptionalStatusText);
            *pcpsiOptionalStatusIcon = CPSI_ERROR;
            CpLog("GetSerialization: FAILED");
        }
        return hr;
    }
    IFACEMETHODIMP ReportResult(NTSTATUS nts, NTSTATUS sub, PWSTR*, CREDENTIAL_PROVIDER_STATUS_ICON*) override {
        char line[128] = {};
        StringCchPrintfA(line, ARRAYSIZE(line), "ReportResult: status=0x%08X sub=0x%08X", static_cast<unsigned>(nts), static_cast<unsigned>(sub));
        CpLog(line);
        return S_OK;
    }

private:
    LONG _cRef;
    ICredentialProviderCredentialEvents* _pEvents;
    CREDENTIAL_PROVIDER_USAGE_SCENARIO _cpus;
    wchar_t _username[128];
    wchar_t _password[256];
};

class CGarminProvider : public ICredentialProvider {
public:
    CGarminProvider()
        : _cRef(1), _cpus(CPUS_INVALID), _pEvents(nullptr), _upAdviseContext(0),
          _pCred(nullptr), _hPipeThread(nullptr), _stopEvent(nullptr), _hasUnlockRequest(false)
    {
        DllAddRef();
        _stopEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    }

    virtual ~CGarminProvider() {
        StopPipeThread();
        if (_stopEvent) CloseHandle(_stopEvent);
        if (_pCred) _pCred->Release();
        if (_pEvents) _pEvents->Release();
        DllRelease();
    }

    // IUnknown
    IFACEMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&_cRef); }
    IFACEMETHODIMP_(ULONG) Release() override {
        LONG c = InterlockedDecrement(&_cRef);
        if (!c) delete this;
        return c;
    }
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_INVALIDARG;
        if (riid == IID_IUnknown || riid == IID_ICredentialProvider) {
            *ppv = static_cast<ICredentialProvider*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }

    // ICredentialProvider
    IFACEMETHODIMP SetUsageScenario(CREDENTIAL_PROVIDER_USAGE_SCENARIO cpus, DWORD) override {
        _cpus = cpus;
        char line[64] = {};
        StringCchPrintfA(line, ARRAYSIZE(line), "SetUsageScenario: cpus=%d", static_cast<int>(cpus));
        CpLog(line);
        if (cpus == CPUS_UNLOCK_WORKSTATION || cpus == CPUS_LOGON) {
            if (!_pCred) {
                _pCred = new (std::nothrow) CGarminCredential();
            }
            if (_pCred) {
                _pCred->SetUsageScenario(cpus);
            }
            StartPipeThread();
            return S_OK;
        }
        return E_NOTIMPL;
    }
    IFACEMETHODIMP SetSerialization(const CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION*) override { return E_NOTIMPL; }
    IFACEMETHODIMP Advise(ICredentialProviderEvents* pcpe, UINT_PTR upAdviseContext) override {
        if (_pEvents) _pEvents->Release();
        _pEvents = pcpe;
        _upAdviseContext = upAdviseContext;
        if (_pEvents) _pEvents->AddRef();
        return S_OK;
    }
    IFACEMETHODIMP UnAdvise() override {
        if (_pEvents) { _pEvents->Release(); _pEvents = nullptr; }
        return S_OK;
    }
    IFACEMETHODIMP GetFieldDescriptorCount(DWORD* pdwCount) override {
        *pdwCount = 1;
        return S_OK;
    }
    IFACEMETHODIMP GetFieldDescriptorAt(DWORD dwIndex, CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR** ppcpfd) override {
        if (dwIndex != 0) return E_INVALIDARG;
        CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR* pfd = static_cast<CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR*>(
            CoTaskMemAlloc(sizeof(CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR)));
        if (!pfd) return E_OUTOFMEMORY;
        pfd->dwFieldID = 0;
        pfd->cpft = CPFT_LARGE_TEXT;
        SHStrDupW(L"Garmin Watch", &pfd->pszLabel);
        pfd->guidFieldType = GUID_NULL;
        *ppcpfd = pfd;
        return S_OK;
    }
    IFACEMETHODIMP GetCredentialCount(DWORD* pdwCount, DWORD* pdwDefault, BOOL* pbAutoLogonWithDefault) override {
        *pdwCount = (_pCred && _hasUnlockRequest) ? 1 : 0;
        *pdwDefault = 0;
        *pbAutoLogonWithDefault = _hasUnlockRequest ? TRUE : FALSE;
        return S_OK;
    }
    IFACEMETHODIMP GetCredentialAt(DWORD dwIndex, ICredentialProviderCredential** ppcpc) override {
        if (dwIndex != 0 || !_pCred) return E_INVALIDARG;
        *ppcpc = _pCred;
        _pCred->AddRef();
        return S_OK;
    }

private:
    void StartPipeThread() {
        if (!_hPipeThread) {
            _hPipeThread = CreateThread(nullptr, 0, PipeWorker, this, 0, nullptr);
        }
    }

    void StopPipeThread() {
        if (_stopEvent) SetEvent(_stopEvent);
        if (_hPipeThread) {
            HANDLE h = CreateFileW(PIPE_NAME, GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
            if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
            WaitForSingleObject(_hPipeThread, 2000);
            CloseHandle(_hPipeThread);
            _hPipeThread = nullptr;
        }
    }

    static DWORD WINAPI PipeWorker(LPVOID param) {
        CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        CpLog("PipeWorker: started (v3)");
        auto* self = static_cast<CGarminProvider*>(param);
        while (WaitForSingleObject(self->_stopEvent, 0) == WAIT_TIMEOUT) {
            HANDLE hPipe = CreateNamedPipeW(
                PIPE_NAME,
                PIPE_ACCESS_DUPLEX,
                PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE | PIPE_WAIT,
                1, 512, 1024, 0, nullptr);
            if (hPipe == INVALID_HANDLE_VALUE) {
                Sleep(500);
                continue;
            }
            BOOL connected = ConnectNamedPipe(hPipe, nullptr) ? TRUE : (GetLastError() == ERROR_PIPE_CONNECTED);
            if (connected && WaitForSingleObject(self->_stopEvent, 0) == WAIT_TIMEOUT) {
                char buf[1024] = {};
                DWORD readBytes = 0;
                if (ReadFile(hPipe, buf, sizeof(buf) - 1, &readBytes, nullptr) && readBytes > 0) {
                    buf[readBytes] = '\0';
                    wchar_t wbuf[1024] = {};
                    MultiByteToWideChar(CP_UTF8, 0, buf, -1, wbuf, ARRAYSIZE(wbuf));
                    if (wcsncmp(wbuf, L"UNLOCK|", 7) == 0) {
                        wchar_t* user = wbuf + 7;
                        wchar_t* sep = wcschr(user, L'|');
                        if (sep && self->_pCred) {
                            *sep = L'\0';
                            wchar_t* pass = sep + 1;
                            size_t plen = wcslen(pass);
                            while (plen > 0 && (pass[plen - 1] == L'\n' || pass[plen - 1] == L'\r')) {
                                pass[--plen] = L'\0';
                            }
                            self->_pCred->SetCredentials(user, pass);
                            self->_hasUnlockRequest = true;
                            DWORD written = 0;
                            WriteFile(hPipe, "OK\n", 3, &written, nullptr);
                            FlushFileBuffers(hPipe);
                            CpLog("PipeWorker: received UNLOCK");
                            if (self->_pEvents) {
                                HRESULT hr = self->_pEvents->CredentialsChanged(self->_upAdviseContext);
                                char line[96] = {};
                                StringCchPrintfA(line, ARRAYSIZE(line), "CredentialsChanged hr=0x%08X", static_cast<unsigned>(hr));
                                CpLog(line);
                            }
                        }
                    }
                    SecureZeroMemory(buf, sizeof(buf));
                    SecureZeroMemory(wbuf, sizeof(wbuf));
                }
            }
            DisconnectNamedPipe(hPipe);
            CloseHandle(hPipe);
        }
        CoUninitialize();
        return 0;
    }

    LONG _cRef;
    CREDENTIAL_PROVIDER_USAGE_SCENARIO _cpus;
    ICredentialProviderEvents* _pEvents;
    UINT_PTR _upAdviseContext;
    CGarminCredential* _pCred;
    HANDLE _hPipeThread;
    HANDLE _stopEvent;
    bool _hasUnlockRequest;
};

class CClassFactory : public IClassFactory {
public:
    CClassFactory() : _cRef(1) { DllAddRef(); }
    virtual ~CClassFactory() { DllRelease(); }
    IFACEMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&_cRef); }
    IFACEMETHODIMP_(ULONG) Release() override {
        LONG c = InterlockedDecrement(&_cRef);
        if (!c) delete this;
        return c;
    }
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_INVALIDARG;
        if (riid == IID_IUnknown || riid == IID_IClassFactory) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override {
        if (pUnkOuter) return CLASS_E_NOAGGREGATION;
        auto* pProv = new (std::nothrow) CGarminProvider();
        if (!pProv) return E_OUTOFMEMORY;
        HRESULT hr = pProv->QueryInterface(riid, ppv);
        pProv->Release();
        return hr;
    }
    IFACEMETHODIMP LockServer(BOOL fLock) override {
        if (fLock) DllAddRef(); else DllRelease();
        return S_OK;
    }
private:
    LONG _cRef;
};

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason, LPVOID) {
    if (ul_reason == DLL_PROCESS_ATTACH) {
        g_hInst = hModule;
        DisableThreadLibraryCalls(hModule);
    }
    return TRUE;
}

STDAPI DllCanUnloadNow() {
    return (g_cRef == 0) ? S_OK : S_FALSE;
}

STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    if (rclsid != CLSID_GarminUnlockProvider) return CLASS_E_CLASSNOTAVAILABLE;
    auto* pFactory = new (std::nothrow) CClassFactory();
    if (!pFactory) return E_OUTOFMEMORY;
    HRESULT hr = pFactory->QueryInterface(riid, ppv);
    pFactory->Release();
    return hr;
}

static HRESULT SetRegString(HKEY hRoot, const wchar_t* subKey, const wchar_t* valName, const wchar_t* val) {
    HKEY hKey = nullptr;
    LONG res = RegCreateKeyExW(hRoot, subKey, 0, nullptr, REG_OPTION_NON_VOLATILE, KEY_WRITE, nullptr, &hKey, nullptr);
    if (res != ERROR_SUCCESS) return HRESULT_FROM_WIN32(res);
    res = RegSetValueExW(hKey, valName, 0, REG_SZ, reinterpret_cast<const BYTE*>(val), static_cast<DWORD>((wcslen(val) + 1) * sizeof(wchar_t)));
    RegCloseKey(hKey);
    return HRESULT_FROM_WIN32(res);
}

STDAPI DllRegisterServer() {
    wchar_t dllPath[MAX_PATH] = {};
    GetModuleFileNameW(g_hInst, dllPath, ARRAYSIZE(dllPath));

    wchar_t clsidKey[256] = {};
    StringCchPrintfW(clsidKey, ARRAYSIZE(clsidKey), L"CLSID\\%s", CLSID_STR);
    SetRegString(HKEY_CLASSES_ROOT, clsidKey, nullptr, PROVIDER_NAME);

    wchar_t inprocKey[256] = {};
    StringCchPrintfW(inprocKey, ARRAYSIZE(inprocKey), L"CLSID\\%s\\InprocServer32", CLSID_STR);
    SetRegString(HKEY_CLASSES_ROOT, inprocKey, nullptr, dllPath);
    SetRegString(HKEY_CLASSES_ROOT, inprocKey, L"ThreadingModel", L"Apartment");

    wchar_t cpKey[256] = {};
    StringCchPrintfW(cpKey, ARRAYSIZE(cpKey),
        L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Authentication\\Credential Providers\\%s", CLSID_STR);
    return SetRegString(HKEY_LOCAL_MACHINE, cpKey, nullptr, PROVIDER_NAME);
}

STDAPI DllUnregisterServer() {
    wchar_t key[256] = {};
    StringCchPrintfW(key, ARRAYSIZE(key),
        L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Authentication\\Credential Providers\\%s", CLSID_STR);
    RegDeleteTreeW(HKEY_LOCAL_MACHINE, key);
    StringCchPrintfW(key, ARRAYSIZE(key), L"CLSID\\%s", CLSID_STR);
    RegDeleteTreeW(HKEY_CLASSES_ROOT, key);
    return S_OK;
}