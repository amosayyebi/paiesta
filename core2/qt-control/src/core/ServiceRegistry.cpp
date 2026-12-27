#include "ServiceRegistry.h"

#include <QUuid>

ServiceRegistry::ServiceRegistry(Notifier* notifier, QObject* parent)
    : QObject(parent), m_notifier(notifier) {}

void ServiceRegistry::addService(const ServiceEntry& entry)
{
    if (!m_services.contains(entry.name))
        m_order.append(entry.name);
    m_services.insert(entry.name, entry);
}

ServiceEntry* ServiceRegistry::find(const QString& name)
{
    auto it = m_services.find(name);
    return it == m_services.end() ? nullptr : &it.value();
}

QVector<ServiceEntry> ServiceRegistry::services() const
{
    QVector<ServiceEntry> out;
    out.reserve(m_order.size());
    for (const QString& name : m_order)
        out.append(m_services.value(name));
    return out;
}

QString ServiceRegistry::classify(const QString& name, const ServiceFacts& f)
{
    QString state = QStringLiteral("Stopped");
    if (f.owned) {
        if (f.portBusy && f.endpointOwned && f.healthy) {
            state = QStringLiteral("Healthy");
            if (name == QLatin1String("llama.cpp")) {
                if (f.modelState == QLatin1String("Loaded"))
                    state = QStringLiteral("Healthy");
                else if (f.modelState == QLatin1String("Loading"))
                    state = QStringLiteral("Model loading");
                else if (f.modelState == QLatin1String("Not loaded"))
                    state = QStringLiteral("Router ready / no model loaded");
                else
                    state = QStringLiteral("Router ready / model unverified");
            }
        } else if (f.portBusy && !f.endpointOwned) {
            state = QStringLiteral("Port ownership unverified");
        } else if (f.elapsedSeconds < 120.0) {
            state = QStringLiteral("Starting");
        } else {
            state = QStringLiteral("Unhealthy");
        }
        if (f.restartPending
            && (state == QLatin1String("Starting") || state == QLatin1String("Model loading")))
            state = QStringLiteral("Restarting");
    } else if (f.portBusy) {
        if (f.identityVerified)
            state = QStringLiteral("External / verified");
        else
            state = QStringLiteral("Port busy / unverified owner");
    } else if (!f.exeExists) {
        state = QStringLiteral("Not installed");
    }
    return state;
}

void ServiceRegistry::record(const ServiceEntry& entry, const QString& reason)
{
    if (!m_notifier)
        return;
    StatusRecord r;
    r.opId = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    r.component = QStringLiteral("service_registry");
    r.subject = entry.name;
    r.state = entry.state;
    r.previousState = entry.previousState;
    r.reason = reason;
    r.lastSampleUtc = QDateTime::currentDateTimeUtc();
    r.managed = entry.managed;
    r.ownerPid = entry.owner.valid() ? entry.owner.pid : -1;
    r.recoveryAction = entry.external ? QStringLiteral("left_alone")
                     : entry.owner.valid() ? QStringLiteral("owned_by_this_manager")
                                           : QStringLiteral("none");
    m_notifier->emitRecord(r);
}

QString ServiceRegistry::refreshState(const QString& name, const ServiceFacts& facts)
{
    auto it = m_services.find(name);
    if (it == m_services.end())
        return QString();
    ServiceEntry& entry = it.value();
    // External and disabled services are never managed by this process.
    ServiceFacts f = facts;
    if (entry.external || entry.disabled) {
        f.owned = false;
        f.endpointOwned = false;
        f.healthy = false;
    }
    const QString next = entry.disabled ? QStringLiteral("Disabled")
                                        : classify(name, f);
    if (next != entry.state) {
        entry.previousState = entry.state;
        entry.state = next;
        record(entry, QStringLiteral("state_refresh"));
        emit serviceStateChanged(name, next);
    }
    return next;
}

void ServiceRegistry::setState(const QString& name, const QString& state, const QString& reason)
{
    auto it = m_services.find(name);
    if (it == m_services.end())
        return;
    ServiceEntry& entry = it.value();
    if (entry.state == state)
        return;
    entry.previousState = entry.state;
    entry.state = state;
    record(entry, reason);
    emit serviceStateChanged(name, state);
}

bool ServiceRegistry::setOwner(const QString& name, const ProcessIdentity& identity)
{
    auto it = m_services.find(name);
    if (it == m_services.end() || !identity.valid())
        return false;
    it.value().owner = identity;
    it.value().startedAt = QDateTime::currentDateTimeUtc();
    return true;
}

bool ServiceRegistry::stopOwned(const QString& name)
{
    auto it = m_services.find(name);
    if (it == m_services.end())
        return false;
    ServiceEntry& entry = it.value();
    if (entry.external || entry.disabled || !entry.owner.valid())
        return false;
    // A01: identity-checked termination; a reused PID or busy port is not enough.
    if (!ProcessInspector::isSameProcess(entry.owner, entry.owner.pid)) {
        entry.previousState = entry.state;
        entry.state = QStringLiteral("Ownership unknown");
        record(entry, QStringLiteral("identity_mismatch"));
        emit serviceStateChanged(name, entry.state);
        entry.owner = ProcessIdentity{};
        return false;
    }
    const bool ok = ProcessInspector::terminateOwned(entry.owner);
    entry.owner = ProcessIdentity{};
    entry.previousState = entry.state;
    entry.state = ok ? QStringLiteral("Stopped") : QStringLiteral("Unhealthy");
    record(entry, ok ? QStringLiteral("stopped_owned") : QStringLiteral("terminate_failed"));
    emit serviceStateChanged(name, entry.state);
    return ok;
}

void ServiceRegistry::setMutationInFlight(const QString& name, bool inFlight)
{
    if (auto* entry = find(name))
        entry->mutationInFlight = inFlight;
}

bool ServiceRegistry::isMutationInFlight(const QString& name) const
{
    auto it = m_services.constFind(name);
    return it != m_services.constEnd() && it.value().mutationInFlight;
}
