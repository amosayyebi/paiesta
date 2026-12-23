#pragma once

#include <QString>
#include <QStringList>
#include <QVector>

// M01: stable model record. The library index (models/library.json) caches
// size/mtime/checksum so unchanged files are not re-hashed on every scan.
struct ModelRecord {
    QString id;
    QString displayName;
    QString path;
    QString ownership;          // "managed" (inside root/models) or "external"
    bool available = false;
    QString availabilityReason; // "" | "no-path" | "file-missing" | "drive-unavailable"
    qint64 sizeBytes = 0;
    QString family;
    QString quantization;
    QString sourceRevision;
    QString sha256;
    qint64 modifiedMs = 0;
    bool loadOnStartup = false;
    bool toolsCapable = false;
    int contextSize = 0;
    int gpuLayers = 0;
    int threads = 0;
    QStringList capabilities;
};

// M02: at most three local recommendations (low memory, balanced, tool-oriented).
struct ModelRecommendation {
    QString tier;
    QString modelId;
    QString fileName;
    qint64 weightsBytes = 0;
    qint64 kvCacheBytes = 0;
    qint64 overheadBytes = 0;
    qint64 headroomBytes = 0;
    qint64 totalBytes = 0;
    bool fits = false;
    bool needsTesting = false;
    QString limitingResource;
    QString rationale;
};

// M04: advice under memory pressure; never interrupts active generation.
struct PressureAdvice {
    bool pressure = false;
    QString limitingResource;
    QStringList options; // "smaller-context" | "release-idle-model" | "smaller-file"
};

// M03: backend availability for the current machine.
struct BackendOption {
    QString name; // "cpu" | "vulkan" | "cuda"
    bool available = false;
    QString note;
};

class ModelLibrary {
public:
    static QString libraryPath(const QString& rootDir);
    static QVector<ModelRecord> scan(const QString& rootDir, bool computeChecksums = false);
    static ModelRecord find(const QString& rootDir, const QString& id);
    static QVector<ModelRecommendation> recommendations(const QString& rootDir);
    static PressureAdvice pressureAdvice(const QString& rootDir, const QString& id);
    static QVector<BackendOption> backendOptions(const QString& rootDir);
    // M05: local copy (atomic, verified) or explicit reference-in-place.
    static bool importModel(const QString& rootDir, const QString& id, const QString& sourcePath,
                            bool copy, QString* error = nullptr);
    // M05: removing a library entry is separate from deleting an owned file.
    static bool removeModel(const QString& rootDir, const QString& id, bool deleteOwnedFile,
                            bool routerBusy, QString* error = nullptr);
    static QString familyFromName(const QString& fileName);
    static QString sha256File(const QString& path);
    static bool isManagedPath(const QString& rootDir, const QString& path);
};
