#include "SimulatedService.h"

SimulatedService::SimulatedService(QObject* parent) : QObject(parent)
{
    m_timer = new QTimer(this);
    m_timer->setSingleShot(true);
}

void SimulatedService::setState(const QString& next)
{
    if (m_state == next)
        return;
    m_state = next;
    emit stateChanged(m_state);
}

void SimulatedService::start()
{
    if (m_state == QLatin1String("Healthy") || m_state == QLatin1String("Starting"))
        return;
    setState(QStringLiteral("Starting"));
    m_timer->disconnect();
    connect(m_timer, &QTimer::timeout, this, [this]() { setState(QStringLiteral("Healthy")); });
    m_timer->start(m_startDelayMs);
}

void SimulatedService::stop()
{
    if (m_state == QLatin1String("Stopped") || m_state == QLatin1String("Stopping"))
        return;
    setState(QStringLiteral("Stopping"));
    m_timer->disconnect();
    connect(m_timer, &QTimer::timeout, this, [this]() { setState(QStringLiteral("Stopped")); });
    m_timer->start(m_stopDelayMs);
}

void SimulatedService::crash()
{
    m_timer->disconnect();
    m_timer->stop();
    setState(QStringLiteral("Exited"));
}
