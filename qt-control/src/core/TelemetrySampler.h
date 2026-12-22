#pragma once

#include <QDateTime>
#include <QObject>
#include <QThread>
#include <QTimer>

struct TelemetrySample {
    qint64 availableMemoryMib = -1;
    qint64 totalMemoryMib = -1;
    qint64 ownPrivateMib = -1;
    double cpuPercent = -1.0;
    qint64 diskFreeMib = -1;
    QDateTime sampledUtc;
};

class TelemetryWorker : public QObject {
    Q_OBJECT
public slots:
    void startTimer(int intervalMs);
    void stopTimer();
    void setActive(bool active);
    void sample();
signals:
    void sampleReady(const TelemetrySample& sample);
private:
    QTimer* m_timer = nullptr;
    bool m_active = false;
    bool m_havePrevCpu = false;
    quint64 m_prevIdle = 0;
    quint64 m_prevKernel = 0;
    quint64 m_prevUser = 0;
};

// Samples memory, CPU, and disk off the GUI thread; only while visible (A04).
class TelemetrySampler : public QObject {
    Q_OBJECT
public:
    explicit TelemetrySampler(QObject* parent = nullptr);
    ~TelemetrySampler() override;

    void start(int intervalMs = 3000);
    void configure(int intervalMs = 3000);
    void stop();
    void setActive(bool active);
    bool isActive() const { return m_active; }
    int sampleCount() const { return m_count; }
    // Cheap one-shot available physical memory for the Home summary (does not
    // start the sampler; sampling stays limited to the Resources page).
    static qint64 availableMemoryMib();

signals:
    void sampleReady(const TelemetrySample& sample);

private:
    QThread m_thread;
    TelemetryWorker* m_worker = nullptr;
    bool m_active = false;
    int m_count = 0;
};
