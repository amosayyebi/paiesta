#include "ProcessInspector.h"

#include <QFileInfo>
#include <QTcpSocket>

#ifdef Q_OS_WIN
#include <windows.h>
#include <tlhelp32.h>
#endif

bool ProcessIdentity::sameAs(const ProcessIdentity& other) const
{
    if (!valid() || !other.valid())
        return false;
    if (pid != other.pid || creationTime100ns != other.creationTime100ns)
        return false;
    return exePath.compare(other.exePath, Qt::CaseInsensitive) == 0;
}

ProcessIdentity ProcessInspector::inspect(qint64 pid)
{
    ProcessIdentity id;
    if (pid <= 0)
        return id;
#ifdef Q_OS_WIN
    HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, static_cast<DWORD>(pid));
    if (!h)
        return id;
    wchar_t buffer[MAX_PATH * 4];
    DWORD size = static_cast<DWORD>(std::size(buffer));
    if (QueryFullProcessImageNameW(h, 0, buffer, &size))
        id.exePath = QString::fromWCharArray(buffer, static_cast<int>(size));
    FILETIME created, exited, kernel, user;
    if (GetProcessTimes(h, &created, &exited, &kernel, &user)) {
        ULARGE_INTEGER t;
        t.LowPart = created.dwLowDateTime;
        t.HighPart = created.dwHighDateTime;
        id.creationTime100ns = static_cast<qint64>(t.QuadPart);
    }
    CloseHandle(h);
    if (id.exePath.isEmpty() || id.creationTime100ns == 0)
        return ProcessIdentity{};
    id.pid = pid;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap != INVALID_HANDLE_VALUE) {
        PROCESSENTRY32W entry;
        entry.dwSize = sizeof(entry);
        if (Process32FirstW(snap, &entry)) {
            do {
                if (static_cast<qint64>(entry.th32ProcessID) == pid) {
                    id.parentPid = static_cast<qint64>(entry.th32ParentProcessID);
                    break;
                }
            } while (Process32NextW(snap, &entry));
        }
        CloseHandle(snap);
    }
    return id;
#else
    Q_UNUSED(pid);
    return id;
#endif
}

bool ProcessInspector::isSameProcess(const ProcessIdentity& expected, qint64 pid)
{
    if (!expected.valid() || pid != expected.pid)
        return false;
    const ProcessIdentity actual = inspect(pid);
    return expected.sameAs(actual);
}

bool ProcessInspector::exeExists(const QString& path)
{
    return !path.isEmpty() && QFileInfo::exists(path);
}

bool ProcessInspector::terminateOwned(const ProcessIdentity& expected)
{
    if (!isSameProcess(expected, expected.pid))
        return false;
#ifdef Q_OS_WIN
    HANDLE h = OpenProcess(PROCESS_TERMINATE, FALSE, static_cast<DWORD>(expected.pid));
    if (!h)
        return false;
    const BOOL ok = TerminateProcess(h, 1);
    CloseHandle(h);
    return ok != FALSE;
#else
    return false;
#endif
}

bool ProcessInspector::portBusy(quint16 port, int timeoutMs)
{
    QTcpSocket socket;
    socket.connectToHost(QStringLiteral("127.0.0.1"), port);
    const bool connected = socket.waitForConnected(timeoutMs);
    socket.abort();
    return connected;
}
