#pragma once

#include <QObject>
#include <QTimer>

// Disposable test service for the vertical slice: start/stop take time so the
// UI must stay responsive while it transitions.
class SimulatedService : public QObject {
    Q_OBJECT
public:
    explicit SimulatedService(QObject* parent = nullptr);

    QString state() const { return m_state; }
    bool isRunning() const { return m_state == QLatin1String("Healthy"); }
    void setStartDelayMs(int ms) { m_startDelayMs = ms; }
    void setStopDelayMs(int ms) { m_stopDelayMs = ms; }
    int startDelayMs() const { return m_startDelayMs; }
    int stopDelayMs() const { return m_stopDelayMs; }

    void start();
    void stop();
    void crash();

signals:
    void stateChanged(const QString& state);

private:
    void setState(const QString& next);
    QString m_state = QStringLiteral("Stopped");
    int m_startDelayMs = 2000;
    int m_stopDelayMs = 800;
    QTimer* m_timer = nullptr;
};
