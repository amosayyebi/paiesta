#pragma once

#include "Notifier.h"
#include "ProcessInspector.h"

#include <QDateTime>
#include <QHash>
#include <QObject>
#include <QVector>

struct ServiceFacts {
    bool owned = false;
    bool portBusy = false;
    bool endpointOwned = false;
    bool healthy = false;
    bool exeExists = true;
    QString modelState;
    double elapsedSeconds = 0;
    bool restartPending = false;
    bool identityVerified = false;
};

struct ServiceEntry {
    QString name;
    QString exePath;
    quint16 port = 0;
    QString healthPath = QStringLiteral("/health");
    bool external = false;
    bool disabled = false;
    bool managed = true;
    ProcessIdentity owner;
    QString state = QStringLiteral("Stopped");
    QString previousState;
    QDateTime startedAt;
    bool restartPending = false;
    bool mutationInFlight = false;
};

// Tracks managed services, ownership records, and lifecycle state (roadmap 5.2).
class ServiceRegistry : public QObject {
    Q_OBJECT
public:
    explicit ServiceRegistry(Notifier* notifier, QObject* parent = nullptr);

    void addService(const ServiceEntry& entry);
    ServiceEntry* find(const QString& name);
    QVector<ServiceEntry> services() const;

    static QString classify(const QString& name, const ServiceFacts& facts);
    QString refreshState(const QString& name, const ServiceFacts& facts);
    void setState(const QString& name, const QString& state, const QString& reason);
    bool setOwner(const QString& name, const ProcessIdentity& identity);
    bool stopOwned(const QString& name);
    void setMutationInFlight(const QString& name, bool inFlight);
    bool isMutationInFlight(const QString& name) const;

signals:
    void serviceStateChanged(const QString& name, const QString& state);

private:
    void record(const ServiceEntry& entry, const QString& reason);

    QHash<QString, ServiceEntry> m_services;
    QVector<QString> m_order;
    Notifier* m_notifier = nullptr;
};
