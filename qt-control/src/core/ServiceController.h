#pragma once

#include "ConfigStore.h"
#include "ProcessInspector.h"
#include "ServiceRegistry.h"

#include <QElapsedTimer>
#include <QObject>
#include <QProcess>
#include <QStringList>
#include <QTimer>

struct ServiceControllerConfig {
    QString name = QStringLiteral("test-service");
    QString rootDir;
    QString program;
    QStringList arguments;
    quint16 port = 18991;
    QString healthPath = QStringLiteral("/health");
    int startTimeoutMs = 15000;
    int stopTimeoutMs = 5000;
};

// A01/A03/A05: owns one disposable service end to end.
// Mutations are serialized per service; state is reconciled from facts, never
// assumed. A busy port or a reused PID never authorizes termination.
class ServiceController : public QObject {
    Q_OBJECT
public:
    ServiceController(ServiceRegistry* registry, const ServiceControllerConfig& config,
                      QObject* parent = nullptr);
    ~ServiceController() override;

    QString name() const { return m_config.name; }
    quint16 port() const { return m_config.port; }
    QString state() const;
    ProcessIdentity owner() const { return m_owner; }
    bool isOwned() const;
    bool busy() const { return !m_pendingOp.isEmpty(); }
    QString ownershipRecordPath() const;
    ProcessIdentity ownershipRecord() const;

    bool start(QString* error = nullptr);
    bool stop(QString* error = nullptr);
    bool restart(QString* error = nullptr);
    void refresh();
    void recover();

    ServiceFacts probeFacts() const;
    static int httpStatus(quint16 port, const QString& path, int timeoutMs = 800);

signals:
    void operationFinished(const QString& operation, bool ok, const QString& detail);

private:
    void beginStart();
    void beginStop();
    void finishStart(bool ok, const QString& detail);
    void finishStop(bool ok, const QString& detail);
    void onPoll();
    void onProcessFinished();
    void setPending(const QString& op);
    void clearPending();
    bool writeOwnershipRecord(const ProcessIdentity& identity);
    void clearOwnershipRecord();
    void handleUnexpectedExit();

    ServiceRegistry* m_registry = nullptr;
    ServiceControllerConfig m_config;
    ConfigStore m_store;
    QProcess* m_proc = nullptr;
    QTimer* m_poll = nullptr;
    QElapsedTimer m_opTimer;
    ProcessIdentity m_owner;
    QString m_pendingOp;
    qint64 m_restartOldPid = -1;
    bool m_startPhase = false;
    bool m_stopping = false;
    QString m_lastDetail;
};
