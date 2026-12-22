#pragma once

#include "Notifier.h"

#include <QHash>
#include <QObject>
#include <QString>

enum class ModulePolicy { Auto, Resident, Off };
enum class ModuleState { Unloaded, Starting, Busy, Cooling, Unloading };

struct ModuleStatus {
    QString name;
    ModulePolicy policy = ModulePolicy::Auto;
    ModuleState state = ModuleState::Unloaded;
    int pendingCalls = 0;
    qint64 lastCallAtMs = -1;
    qint64 evictAtMs = -1;
    QString lastReason;
    bool workerRunning = false;
};

// Owns MCP front ends and workers; applies the retention policy (roadmap 6.2/6.3).
// A pending call prevents idle eviction; Off always wins.
class ModuleSupervisor : public QObject {
    Q_OBJECT
public:
    explicit ModuleSupervisor(Notifier* notifier, QObject* parent = nullptr);

    void registerModule(const QString& name);
    void setPolicy(const QString& name, ModulePolicy policy);
    void setMemoryAvailableMib(qint64 mib);
    void onCallStarted(const QString& name, qint64 nowMs);
    void onCallFinished(const QString& name, qint64 nowMs);
    void onWorkerExited(const QString& name);
    void tick(qint64 nowMs);
    ModuleStatus status(const QString& name) const;

    static qint64 retentionMs(qint64 availableMib, qint64 lastCallAtMs, qint64 nowMs);

signals:
    void workerStartRequested(const QString& name);
    void workerStopRequested(const QString& name);
    void stateChanged(const QString& name, ModuleState state, const QString& reason);

private:
    void transition(ModuleStatus& m, ModuleState next, const QString& reason);
    void emitRecord(const ModuleStatus& m, const QString& reason);

    QHash<QString, ModuleStatus> m_modules;
    qint64 m_memoryAvailableMib = -1;
    Notifier* m_notifier = nullptr;
};
