#pragma once

#include <QString>

// A01: executable identity, creation time, PID, parent relationship, owner.
// A reused PID or an occupied port never authorizes termination.
struct ProcessIdentity {
    qint64 pid = -1;
    QString exePath;
    qint64 creationTime100ns = 0;
    qint64 parentPid = -1;

    bool valid() const { return pid > 0 && creationTime100ns > 0; }
    bool sameAs(const ProcessIdentity& other) const;
};

class ProcessInspector {
public:
    static ProcessIdentity inspect(qint64 pid);
    static bool isSameProcess(const ProcessIdentity& expected, qint64 pid);
    static bool exeExists(const QString& path);
    static bool terminateOwned(const ProcessIdentity& expected);
    static bool portBusy(quint16 port, int timeoutMs = 250);
};
