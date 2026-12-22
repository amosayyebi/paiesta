#pragma once

#include <QString>
#include <QStringList>
#include <QVector>

// M03: one backend run. Unknown telemetry stays -1 (never reported as zero).
struct BackendResult {
    QString backend;
    bool ok = false;
    QString error;
    double firstTokenMs = -1.0;
    double tokensPerSecond = -1.0;
    qint64 peakMemoryBytes = -1;
    bool telemetryKnown = false;
};

class BackendBench {
public:
    // Runs the same model and prompt sequentially on each backend (cpu, vulkan,
    // cuda) and reports first-token latency, throughput, and peak memory.
    static QVector<BackendResult> compare(const QString& rootDir, const QString& modelId,
                                          const QStringList& backends, const QString& prompt,
                                          int nPredict = 8, int timeoutMs = 180000);
};
