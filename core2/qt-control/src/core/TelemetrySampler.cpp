#include "TelemetrySampler.h"

#ifdef Q_OS_WIN
#include <windows.h>
#include <psapi.h>
#endif

void TelemetryWorker::startTimer(int intervalMs)
{
    if (!m_timer) {
        m_timer = new QTimer(this);
        connect(m_timer, &QTimer::timeout, this, &TelemetryWorker::sample);
    }
    m_timer->setInterval(qMax(250, intervalMs));
    m_timer->start();
    sample();
}

qint64 TelemetrySampler::availableMemoryMib()
{
#ifdef Q_OS_WIN
    MEMORYSTATUSEX mem;
    mem.dwLength = sizeof(mem);
    if (GlobalMemoryStatusEx(&mem))
        return static_cast<qint64>(mem.ullAvailPhys / (1024 * 1024));
#endif
    return -1;
}

void TelemetryWorker::stopTimer()
{
    if (m_timer)
        m_timer->stop();
}

void TelemetryWorker::setActive(bool active)
{
    m_active = active;
    if (m_timer) {
        if (active && !m_timer->isActive()) {
            m_timer->start();
            sample();
        } else if (!active) {
            m_timer->stop();
        }
    }
}

void TelemetryWorker::sample()
{
    if (!m_active)
        return;
    TelemetrySample s;
    s.sampledUtc = QDateTime::currentDateTimeUtc();
#ifdef Q_OS_WIN
    MEMORYSTATUSEX mem;
    mem.dwLength = sizeof(mem);
    if (GlobalMemoryStatusEx(&mem)) {
        s.availableMemoryMib = static_cast<qint64>(mem.ullAvailPhys / (1024 * 1024));
        s.totalMemoryMib = static_cast<qint64>(mem.ullTotalPhys / (1024 * 1024));
    }
    PROCESS_MEMORY_COUNTERS_EX pmc;
    pmc.cb = sizeof(pmc);
    if (GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&pmc), sizeof(pmc)))
        s.ownPrivateMib = static_cast<qint64>(pmc.PrivateUsage / (1024 * 1024));
    FILETIME idle, kernel, user;
    if (GetSystemTimes(&idle, &kernel, &user)) {
        auto to64 = [](const FILETIME& ft) -> quint64 {
            ULARGE_INTEGER u;
            u.LowPart = ft.dwLowDateTime;
            u.HighPart = ft.dwHighDateTime;
            return u.QuadPart;
        };
        const quint64 i = to64(idle), k = to64(kernel), u = to64(user);
        if (m_havePrevCpu) {
            const quint64 di = i - m_prevIdle;
            const quint64 dk = k - m_prevKernel;
            const quint64 du = u - m_prevUser;
            const quint64 total = dk + du;
            if (total > 0)
                s.cpuPercent = 100.0 * static_cast<double>(total - di) / static_cast<double>(total);
        }
        m_prevIdle = i;
        m_prevKernel = k;
        m_prevUser = u;
        m_havePrevCpu = true;
    }
    ULARGE_INTEGER freeBytes, totalBytes, totalFree;
    if (GetDiskFreeSpaceExW(L"C:\\", &freeBytes, &totalBytes, &totalFree))
        s.diskFreeMib = static_cast<qint64>(freeBytes.QuadPart / (1024 * 1024));
#endif
    emit sampleReady(s);
}

TelemetrySampler::TelemetrySampler(QObject* parent) : QObject(parent)
{
    m_worker = new TelemetryWorker;
    m_worker->moveToThread(&m_thread);
    connect(&m_thread, &QThread::finished, m_worker, &QObject::deleteLater);
    connect(m_worker, &TelemetryWorker::sampleReady, this, [this](const TelemetrySample& s) {
        ++m_count;
        emit sampleReady(s);
    });
    m_thread.start();
}

TelemetrySampler::~TelemetrySampler()
{
    QMetaObject::invokeMethod(m_worker, "stopTimer", Qt::BlockingQueuedConnection);
    m_thread.quit();
    m_thread.wait();
}

void TelemetrySampler::start(int intervalMs)
{
    m_active = true;
    QMetaObject::invokeMethod(m_worker, "setActive", Qt::QueuedConnection, Q_ARG(bool, true));
    QMetaObject::invokeMethod(m_worker, "startTimer", Qt::QueuedConnection, Q_ARG(int, intervalMs));
}

void TelemetrySampler::configure(int intervalMs)
{
    QMetaObject::invokeMethod(m_worker, "startTimer", Qt::QueuedConnection, Q_ARG(int, intervalMs));
}

void TelemetrySampler::stop()
{
    m_active = false;
    QMetaObject::invokeMethod(m_worker, "stopTimer", Qt::QueuedConnection);
}

void TelemetrySampler::setActive(bool active)
{
    m_active = active;
    QMetaObject::invokeMethod(m_worker, "setActive", Qt::QueuedConnection, Q_ARG(bool, active));
}
