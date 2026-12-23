#pragma once

#include <QString>
#include <QStringList>
#include <QVector>

struct ToolPackageManifest {
    QString id;
    int contractVersion = 0;
    QString labelEn;
    QString labelFa;
    QString entry;
    QStringList dependencies;
    bool permissionRead = false;
    bool permissionWrite = false;
    bool permissionOutbound = false;
    bool network = false;
    int timeoutSeconds = 0;
    QString healthCheck;
    QString disableBehavior;
    QString path;
    bool valid = false;
    QString error;
};

struct ToolProfile {
    QString id;
    QString labelEn;
    QString labelFa;
    QStringList servers;
};

// Tool packages and profiles (roadmap 9.2 T01-T05). Reading manifests never
// executes package code. Profiles only toggle Paiesta-managed MCP servers.
class ToolPackages {
public:
    static QVector<ToolPackageManifest> manifests(const QString& rootDir);
    static QVector<ToolProfile> profiles();
    static QStringList profileServers(const QString& profileId);
    static bool applyProfile(const QString& rootDir, const QString& profileId, QString* error = nullptr);
    static bool setEnabled(const QString& rootDir, const QString& packageId, bool enabled,
                           QString* error = nullptr);
    static bool isEnabled(const QString& rootDir, const QString& packageId);
    static bool authorize(const ToolPackageManifest& manifest, const QString& action,
                          QString* reason = nullptr);
    static bool recordOperation(const QString& rootDir, const QString& opId,
                                const QString& packageId, const QString& action,
                                const QString& outcome, QString* error = nullptr);
};
