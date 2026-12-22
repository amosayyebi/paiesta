#include "ModuleSupervisor.h"

#include <QDateTime>
#include <QUuid>

namespace {
QString stateName(ModuleState s)
{
    switch (s) {
    case ModuleState::Unloaded: return QStringLiteral("unloaded");
    case ModuleState::Starting: return QStringLiteral("starting");
    case ModuleState::Busy: return QStringLiteral("busy");
    case ModuleState::Cooling: return QStringLiteral("cooling");
    case ModuleState::Unloading: return QStringLiteral("unloading");
    }
    return QStringLiteral("unknown");
}
} // namespace

ModuleSupervisor::ModuleSupervisor(Notifier* notifier, QObject* parent)
    : QObject(parent), m_notifier(notifier) {}

void ModuleSupervisor::registerModule(const QString& name)
{
    if (!m_modules.contains(name)) {
        ModuleStatus m;
        m.name = name;
        m_modules.insert(name, m);
    }
}

qint64 ModuleSupervisor::retentionMs(qint64 availableMib, qint64 lastCallAtMs, qint64 nowMs)
{
    if (availableMib < 0)
        return 3000; // memory reading unavailable: conservative policy
    if (availableMib < 768)
        return 0;
    if (availableMib < 1536)
        return 3000;
    if (lastCallAtMs >= 0 && nowMs - lastCallAtMs < 60000)
        return 60000;
    return 15000;
}

void ModuleSupervisor::emitRecord(const ModuleStatus& m, const QString& reason)
{
    if (!m_notifier)
        return;
    StatusRecord r;
    r.opId = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    r.component = QStringLiteral("module_supervisor");
    r.subject = m.name;
    r.state = stateName(m.state);
    r.reason = reason;
    r.lastSampleUtc = QDateTime::currentDateTimeUtc();
    r.memoryAvailableMib = m_memoryAvailableMib;
    r.managed = m.policy != ModulePolicy::Off;
    r.recoveryAction = m.state == ModuleState::Unloaded
                           ? QStringLiteral("worker_starts_on_next_call")
                           : QString();
    m_notifier->emitRecord(r);
}

void ModuleSupervisor::transition(ModuleStatus& m, ModuleState next, const QString& reason)
{
    if (m.state == next)
        return;
    m.state = next;
    m.lastReason = reason;
    emitRecord(m, reason);
    emit stateChanged(m.name, next, reason);
}

void ModuleSupervisor::setPolicy(const QString& name, ModulePolicy policy)
{
    auto it = m_modules.find(name);
    if (it == m_modules.end())
        return;
    ModuleStatus& m = it.value();
    m.policy = policy;
    if (policy == ModulePolicy::Off && m.pendingCalls == 0 && m.workerRunning) {
        transition(m, ModuleState::Unloading, QStringLiteral("policy_off"));
        emit workerStopRequested(name);
    } else if (policy == ModulePolicy::Off)
        m.lastReason = QStringLiteral("policy_off_pending_work");
}

void ModuleSupervisor::setMemoryAvailableMib(qint64 mib)
{
    m_memoryAvailableMib = mib;
}

void ModuleSupervisor::onCallStarted(const QString& name, qint64 nowMs)
{
    auto it = m_modules.find(name);
    if (it == m_modules.end())
        return;
    ModuleStatus& m = it.value();
    m.lastCallAtMs = nowMs;
    if (m.policy == ModulePolicy::Off) {
        ++m.pendingCalls;
        m.lastReason = QStringLiteral("policy_off_discovery_only");
        return;
    }
    ++m.pendingCalls;
    if (m.state == ModuleState::Unloaded) {
        transition(m, ModuleState::Starting, QStringLiteral("tool_call"));
        m.workerRunning = true;
        emit workerStartRequested(name);
        transition(m, ModuleState::Busy, QStringLiteral("spawn_ok"));
    } else if (m.state == ModuleState::Cooling) {
        m.evictAtMs = -1;
        transition(m, ModuleState::Busy, QStringLiteral("eviction_cancelled"));
    } else if (m.state == ModuleState::Unloading) {
        m.workerRunning = true;
        m.evictAtMs = -1;
        transition(m, ModuleState::Busy, QStringLiteral("reused_worker"));
    }
}

void ModuleSupervisor::onCallFinished(const QString& name, qint64 nowMs)
{
    auto it = m_modules.find(name);
    if (it == m_modules.end())
        return;
    ModuleStatus& m = it.value();
    if (m.pendingCalls > 0)
        --m.pendingCalls;
    if (m.pendingCalls > 0)
        return;
    if (m.policy == ModulePolicy::Off) {
        if (m.workerRunning) {
            transition(m, ModuleState::Unloading, QStringLiteral("policy_off"));
            emit workerStopRequested(name);
        } else {
            m.lastReason = QStringLiteral("policy_off_discovery_only");
        }
        return;
    }
    if (m.policy == ModulePolicy::Resident) {
        m.lastReason = QStringLiteral("policy_resident");
        return;
    }
    const qint64 retention = retentionMs(m_memoryAvailableMib, m.lastCallAtMs, nowMs);
    if (retention <= 0) {
        transition(m, ModuleState::Unloading, QStringLiteral("low_memory_immediate_release"));
        emit workerStopRequested(name);
    } else {
        m.evictAtMs = nowMs + retention;
        transition(m, ModuleState::Cooling,
                   QStringLiteral("retention_%1s").arg(retention / 1000));
    }
}

void ModuleSupervisor::onWorkerExited(const QString& name)
{
    auto it = m_modules.find(name);
    if (it == m_modules.end())
        return;
    ModuleStatus& m = it.value();
    m.workerRunning = false;
    m.evictAtMs = -1;
    transition(m, ModuleState::Unloaded, QStringLiteral("worker_exited"));
}

void ModuleSupervisor::tick(qint64 nowMs)
{
    for (auto it = m_modules.begin(); it != m_modules.end(); ++it) {
        ModuleStatus& m = it.value();
        if (m.state == ModuleState::Cooling && m.pendingCalls == 0 && m.evictAtMs >= 0 && nowMs >= m.evictAtMs) {
            transition(m, ModuleState::Unloading, QStringLiteral("idle_evicted"));
            emit workerStopRequested(m.name);
        }
    }
}

ModuleStatus ModuleSupervisor::status(const QString& name) const
{
    return m_modules.value(name);
}
