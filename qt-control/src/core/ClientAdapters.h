#pragma once

#include <QJsonObject>
#include <QString>
#include <QVector>

struct ClientAdapterInfo {
    QString id;
    QString label;
    QString kind;
    bool detected = false;
    bool enabled = false;
    QString status;
    QString endpoint;
    QString modelId;
    QString error;
};

struct ClientVerification {
    QString endpointState = QStringLiteral("untested");
    QString persianResponse = QStringLiteral("untested");
    QString streaming = QStringLiteral("untested");
    QString toolInvocation = QStringLiteral("untested");
    QString resultDelivery = QStringLiteral("untested");
    QString fingerprint;
    bool stale = false;
};

// Client adapters (roadmap 9.1 C01-C03): detect OpenCode Desktop, OpenCode Web
// and a generic local API card independently. Only Paiesta-managed entries are
// written; user-managed entries in opencode.json are never rewritten.
class ClientAdapters {
public:
    static QVector<ClientAdapterInfo> list(const QString& rootDir);
    static QString integrationDiagnostics(const QString& rootDir);
    static bool connect(const QString& rootDir, const QString& id, QString* error = nullptr);
    static bool disconnect(const QString& rootDir, const QString& id, QString* error = nullptr);
    static bool validate(const QString& rootDir, const QString& id, QString* error = nullptr);
    static QString preview(const QString& rootDir, const QString& id);
    static QString fingerprint(const QString& rootDir, const QString& id);
    static ClientVerification verification(const QString& rootDir, const QString& id);
    static bool recordVerification(const QString& rootDir, const QString& id,
                                   const QJsonObject& results, QString* error = nullptr);
};
