#pragma once

#include <QString>
#include <QStringList>
#include <QVector>

struct ModelEntry {
    QString id;
    QString path;
    bool exists = false;
    QString quant;
    int contextSize = 0;
    int gpuLayers = 0;
    int threads = 0;
    bool loadOnStartup = false;
    bool toolsCapable = false;
    qint64 sizeBytes = 0;
};

// Read-only view of model IDs, paths, quant, and capabilities (roadmap 5.2).
// Never copies or moves user files during a scan.
class ModelInventory {
public:
    static QVector<ModelEntry> scan(const QString& rootDir);
    static QString quantFromName(const QString& fileName);
    // Parity with Get-PaiestaModelInventory: model file exists, mmproj exists
    // when declared, and the ID is in the opencode catalog when one exists.
    static QStringList validatedIds(const QString& rootDir);
    // control/model-limit.txt clamped to 1..3, default 1 (GetModelLimit).
    static int modelLimit(const QString& rootDir);
};
