#pragma once

#include <QDateTime>
#include <QMap>
#include <QString>
#include <QStringList>

struct AboutInfo {
    QString version;
    QString runtimeVersion;
    QString installPath;
    QString website;
    bool hasLicense = false;
    bool hasThirdParty = false;
    bool hasRuntimeVersionFile = false;
};

// Diagnostics and preferences feature group (roadmap 5.1 step 4): parity with
// the corrected WinForms candidate's Settings tab (control\agent-mode.txt),
// Logs tab (logs\control.log, "HH:mm:ss  message"), About.ps1 (VERSION,
// logs\runtime-version.txt, LICENSE.md, THIRD-PARTY-NOTICES.md) and Theme.ps1
// (dark palette and the explicit state -> color table).
class PreferencesCatalog {
public:
    static QStringList agentModes();
    static QString agentMode(const QString& rootDir);
    static bool setAgentMode(const QString& rootDir, const QString& mode, QString* error = nullptr);
    static QStringList uiLanguages();
    static QString uiLanguage(const QString& rootDir);
    static bool setUiLanguage(const QString& rootDir, const QString& language, QString* error = nullptr);

    static QString version(const QString& rootDir);
    static QString runtimeVersion(const QString& rootDir);
    static AboutInfo about(const QString& rootDir);

    static QString logLine(const QDateTime& localTime, const QString& message);
    static bool appendLog(const QString& rootDir, const QString& message,
                          const QDateTime& localTime = QDateTime::currentDateTime());
    static QStringList readLogTail(const QString& rootDir, int maxLines);

    static QString statusColorKey(const QString& state);
    static QMap<QString, QString> palette();
};
