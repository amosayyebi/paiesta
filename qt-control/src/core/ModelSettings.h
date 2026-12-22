#pragma once

#include <QString>
#include <QStringList>

struct ModelSettingsValues {
    QString name;
    QString modelPath;
    bool isNew = false;
    int ctxSize = 8192;
    int ngl = 999;
    int threads = 5;
    bool loadOnStartup = false;
    bool toolsCapable = false;
    int outputLimit = 4096;
};

// Single writer for a model's settings (roadmap 5.1 step 4, parity with
// ModelSettings.ps1: Set-PaiestaModelConfig / Set-PaiestaModelLimit /
// Get-PaiestaModelCurrentSettings / Sync-PaiestaInstallationSnapshot).
// models.ini, opencode.json and llama-start.bat change together or not at all.
class ModelSettings {
public:
    static ModelSettingsValues current(const QString& rootDir, const QString& name,
                                       QString* error = nullptr);
    static bool validate(const ModelSettingsValues& values, QString* error = nullptr);
    static bool save(const QString& rootDir, const ModelSettingsValues& values, bool routerBusy,
                     QString* error = nullptr, bool postpone = false,
                     bool* restartRequired = nullptr);
    static bool setModelLimit(const QString& rootDir, int limit, bool routerBusy,
                              QString* error = nullptr, bool postpone = false,
                              bool* restartRequired = nullptr);
    static bool remove(const QString& rootDir, const QString& name, bool routerBusy,
                       QString* error = nullptr);
    // M04: startup selection (none or one) is independent of the preferred chat model.
    static bool setStartupSelection(const QString& rootDir, const QString& nameOrEmpty,
                                    bool routerBusy, QString* error = nullptr);
    static bool setChatModel(const QString& rootDir, const QString& name, bool routerBusy,
                             QString* error = nullptr);
    static QString pendingRestartPath(const QString& rootDir);
    static bool syncInstallationSnapshot(const QString& rootDir, const QStringList& inventory,
                                         QString* error = nullptr);
};
