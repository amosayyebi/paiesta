#include "ServiceController.h"

#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTcpSocket>

ServiceController::ServiceController(ServiceRegistry* registry, const ServiceControllerConfig& config,
                                     QObject* parent)
    : QObject(parent), m_registry(registry), m_config(config), m_store(config.rootDir)
{
    if (m_registry && !m_registry->find(m_config.name)) {
        ServiceEntry entry;
        entry.name = m_config.name;
        entry.exePath = m_config.program;
        entry.port = m_config.port;
        entry.healthPath = m_config.healthPath;
        m_registry->addService(entry);
    }
    if (!m_config.rootDir.isEmpty())
        QDir(m_config.rootDir).mkpath(QStringLiteral("control"));
    m_poll = new QTimer(this);
    m_poll->setInterval(100);
    connect(m_poll, &QTimer::timeout, this, &ServiceController::onPoll);
}

ServiceController::~ServiceController()
{
    if (m_proc && m_proc->state() != QProcess::NotRunning) {
        if (m_owner.valid() && ProcessInspector::isSameProcess(m_owner, m_owner.pid))
            ProcessInspector::terminateOwned(m_owner);
        if (!m_proc->waitForFinished(2000))
            m_proc->kill();
        clearOwnershipRecord();
    }
}

QString ServiceController::state() const
{
    if (!m_registry)
        return QString();
    const ServiceEntry* entry = m_registry->find(m_config.name);
    return entry ? entry->state : QString();
}

bool ServiceController::isOwned() const
{
    return m_owner.valid() && ProcessInspector::isSameProcess(m_owner, m_owner.pid);
}

QString ServiceController::ownershipRecordPath() const
{
    return QDir(m_config.rootDir).filePath(QStringLiteral("control/qt-ownership.json"));
}

ProcessIdentity ServiceController::ownershipRecord() const
{
    QFile f(ownershipRecordPath());
    if (!f.open(QIODevice::ReadOnly))
        return ProcessIdentity{};
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
    if (!doc.isObject())
        return ProcessIdentity{};
    const QJsonObject root = doc.object();
    if (root.value(QStringLiteral("service")).toString() != m_config.name)
        return ProcessIdentity{};
    const QJsonObject o = root.value(QStringLiteral("owner")).toObject();
    ProcessIdentity id;
    id.pid = static_cast<qint64>(o.value(QStringLiteral("pid")).toDouble());
    id.exePath = o.value(QStringLiteral("exe_path")).toString();
    id.creationTime100ns = o.value(QStringLiteral("creation_time_100ns")).toString().toLongLong();
    id.parentPid = static_cast<qint64>(o.value(QStringLiteral("parent_pid")).toDouble());
    return id.valid() ? id : ProcessIdentity{};
}

int ServiceController::httpStatus(quint16 port, const QString& path, int timeoutMs)
{
    QTcpSocket socket;
    socket.connectToHost(QStringLiteral("127.0.0.1"), port);
    if (!socket.waitForConnected(timeoutMs))
        return -1;
    const QByteArray request = "GET " + path.toUtf8()
        + " HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n";
    socket.write(request);
    QByteArray data;
    QElapsedTimer timer;
    timer.start();
    while (!data.contains("\r\n") && timer.elapsed() < timeoutMs) {
        if (socket.waitForReadyRead(100))
            data.append(socket.readAll());
        else if (socket.state() != QAbstractSocket::ConnectedState)
            break;
    }
    socket.abort();
    const int space = data.indexOf(' ');
    if (space < 0)
        return -1;
    const int codeStart = space + 1;
    int codeEnd = data.indexOf(' ', codeStart);
    const int crlf = data.indexOf("\r\n", codeStart);
    if (codeEnd < 0 || (crlf >= 0 && crlf < codeEnd))
        codeEnd = crlf;
    if (codeEnd < 0)
        codeEnd = data.size();
    const QByteArray code = data.mid(codeStart, codeEnd - codeStart).trimmed();
    bool ok = false;
    const int status = code.toInt(&ok);
    return ok ? status : -1;
}

ServiceFacts ServiceController::probeFacts() const
{
    ServiceFacts f;
    f.owned = isOwned();
    f.portBusy = ProcessInspector::portBusy(m_config.port);
    f.endpointOwned = f.owned && f.portBusy;
    f.healthy = f.endpointOwned && httpStatus(m_config.port, m_config.healthPath) == 200;
    f.exeExists = ProcessInspector::exeExists(m_config.program);
    if (m_registry) {
        const ServiceEntry* entry = m_registry->find(m_config.name);
        if (entry && entry->startedAt.isValid())
            f.elapsedSeconds = entry->startedAt.secsTo(QDateTime::currentDateTimeUtc());
    }
    return f;
}

void ServiceController::refresh()
{
    if (!m_registry || busy())
        return;
    m_registry->refreshState(m_config.name, probeFacts());
}

void ServiceController::setPending(const QString& op)
{
    m_pendingOp = op;
    if (m_registry)
        m_registry->setMutationInFlight(m_config.name, true);
}

void ServiceController::clearPending()
{
    m_pendingOp.clear();
    m_startPhase = false;
    m_stopping = false;
    if (m_registry)
        m_registry->setMutationInFlight(m_config.name, false);
}

bool ServiceController::writeOwnershipRecord(const ProcessIdentity& identity)
{
    QDir(m_config.rootDir).mkpath(QStringLiteral("control"));
    QJsonObject owner;
    owner[QStringLiteral("pid")] = static_cast<double>(identity.pid);
    owner[QStringLiteral("exe_path")] = identity.exePath;
    // FILETIME ticks exceed 2^53; keep them as text so JSON cannot round them.
    owner[QStringLiteral("creation_time_100ns")] = QString::number(identity.creationTime100ns);
    owner[QStringLiteral("parent_pid")] = static_cast<double>(identity.parentPid);
    QJsonObject rec;
    rec[QStringLiteral("version")] = 1;
    rec[QStringLiteral("service")] = m_config.name;
    rec[QStringLiteral("port")] = static_cast<int>(m_config.port);
    rec[QStringLiteral("owner")] = owner;
    rec[QStringLiteral("started_utc")] = QDateTime::currentDateTimeUtc().toString(Qt::ISODate);
    ConfigWrite write{ownershipRecordPath(), QJsonDocument(rec).toJson(QJsonDocument::Indented), true};
    return m_store.transaction({write}, nullptr);
}

void ServiceController::clearOwnershipRecord()
{
    if (m_config.rootDir.isEmpty())
        return;
    QJsonObject rec;
    rec[QStringLiteral("version")] = 1;
    rec[QStringLiteral("service")] = m_config.name;
    rec[QStringLiteral("port")] = static_cast<int>(m_config.port);
    rec[QStringLiteral("owner")] = QJsonValue::Null;
    ConfigWrite write{ownershipRecordPath(), QJsonDocument(rec).toJson(QJsonDocument::Indented), true};
    m_store.transaction({write}, nullptr);
}

bool ServiceController::start(QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (busy())
        return fail(QStringLiteral("mutation in flight"));
    if (isOwned())
        return fail(QStringLiteral("already running"));
    if (ProcessInspector::portBusy(m_config.port)) {
        refresh();
        return fail(QStringLiteral("port busy / unverified owner"));
    }
    if (m_config.program.isEmpty() || !ProcessInspector::exeExists(m_config.program))
        return fail(QStringLiteral("program not installed"));
    setPending(QStringLiteral("start"));
    beginStart();
    return true;
}

void ServiceController::beginStart()
{
    m_startPhase = true;
    if (!m_proc) {
        m_proc = new QProcess(this);
        connect(m_proc, QOverload<int, QProcess::ExitStatus>::of(&QProcess::finished), this,
                [this](int, QProcess::ExitStatus) { onProcessFinished(); });
    }
    m_proc->setProgram(m_config.program);
    m_proc->setArguments(m_config.arguments);
    m_proc->setWorkingDirectory(m_config.rootDir);
    m_proc->setStandardOutputFile(QProcess::nullDevice());
    m_proc->setStandardErrorFile(QProcess::nullDevice());
    m_proc->start();
    if (!m_proc->waitForStarted(3000)) {
        finishStart(false, QStringLiteral("spawn_failed"));
        return;
    }
    const ProcessIdentity id = ProcessInspector::inspect(m_proc->processId());
    if (!id.valid()) {
        m_proc->kill();
        m_proc->waitForFinished(1000);
        finishStart(false, QStringLiteral("identity_unavailable"));
        return;
    }
    m_owner = id;
    m_registry->setOwner(m_config.name, id);
    m_registry->setState(m_config.name, QStringLiteral("Starting"), QStringLiteral("start_requested"));
    if (!writeOwnershipRecord(id)) {
        finishStart(false, QStringLiteral("ownership_record_failed"));
        return;
    }
    m_opTimer.start();
    m_poll->start();
}

void ServiceController::onPoll()
{
    if (m_startPhase) {
        if (m_proc && m_proc->state() == QProcess::NotRunning) {
            finishStart(false, QStringLiteral("exited_during_start"));
            return;
        }
        const ServiceFacts facts = probeFacts();
        if (facts.owned && facts.portBusy && facts.healthy) {
            m_registry->refreshState(m_config.name, facts);
            finishStart(true, QStringLiteral("healthy"));
            return;
        }
        if (m_opTimer.elapsed() > m_config.startTimeoutMs) {
            m_registry->setState(m_config.name, QStringLiteral("Unhealthy"), QStringLiteral("start_timeout"));
            finishStart(false, QStringLiteral("start_timeout"));
        }
        return;
    }
    if (!m_stopping)
        return;
    const bool alive = m_owner.valid() && ProcessInspector::isSameProcess(m_owner, m_owner.pid);
    const bool busyPort = ProcessInspector::portBusy(m_config.port, 100);
    if (!alive && !busyPort) {
        finishStop(true, QStringLiteral("stopped"));
        return;
    }
    if (m_opTimer.elapsed() > m_config.stopTimeoutMs)
        finishStop(false, alive ? QStringLiteral("stop_timeout") : QStringLiteral("port_still_busy"));
}

void ServiceController::beginStop()
{
    m_startPhase = false;
    m_stopping = false;
    if (!m_owner.valid())
        m_owner = ownershipRecord();
    if (!m_owner.valid()) {
        finishStop(false, QStringLiteral("no_ownership_record"));
        return;
    }
    if (!ProcessInspector::isSameProcess(m_owner, m_owner.pid)) {
        m_owner = ProcessIdentity{};
        clearOwnershipRecord();
        if (ProcessInspector::portBusy(m_config.port))
            m_registry->setState(m_config.name, QStringLiteral("Ownership unknown"),
                                 QStringLiteral("identity_mismatch"));
        else
            m_registry->setState(m_config.name, QStringLiteral("Stopped"),
                                 QStringLiteral("identity_mismatch"));
        finishStop(false, QStringLiteral("identity_mismatch"));
        return;
    }
    m_stopping = true;
    if (!ProcessInspector::terminateOwned(m_owner)) {
        m_stopping = false;
        finishStop(false, QStringLiteral("terminate_failed"));
        return;
    }
    m_opTimer.start();
    m_poll->start();
}

void ServiceController::finishStart(bool ok, const QString& detail)
{
    m_poll->stop();
    m_lastDetail = detail;
    if (!ok) {
        if (m_proc && m_proc->state() != QProcess::NotRunning) {
            m_proc->kill();
            m_proc->waitForFinished(2000);
        }
        m_owner = ProcessIdentity{};
        clearOwnershipRecord();
        const ServiceEntry* entry = m_registry->find(m_config.name);
        if (entry && entry->state != QLatin1String("Unhealthy"))
            m_registry->setState(m_config.name, QStringLiteral("Stopped"), detail);
    }
    const QString op = m_pendingOp;
    if (op == QLatin1String("restart") && ok) {
        const bool samePid = m_owner.pid == m_restartOldPid;
        clearPending();
        emit operationFinished(op, !samePid, samePid ? QStringLiteral("pid_not_changed") : detail);
        return;
    }
    clearPending();
    emit operationFinished(op, ok, detail);
}

void ServiceController::finishStop(bool ok, const QString& detail)
{
    m_poll->stop();
    m_lastDetail = detail;
    m_stopping = false;
    if (ok) {
        m_owner = ProcessIdentity{};
        clearOwnershipRecord();
        m_registry->setState(m_config.name, QStringLiteral("Stopped"), QStringLiteral("stopped_owned"));
    }
    if (m_pendingOp == QLatin1String("restart") && ok) {
        beginStart();
        return;
    }
    const QString op = m_pendingOp;
    clearPending();
    emit operationFinished(op, ok, detail);
}

bool ServiceController::stop(QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (busy())
        return fail(QStringLiteral("mutation in flight"));
    if (!m_owner.valid() && !ownershipRecord().valid())
        return fail(QStringLiteral("no ownership record"));
    setPending(QStringLiteral("stop"));
    beginStop();
    if (!busy()) {
        if (error)
            *error = m_lastDetail.isEmpty() ? QStringLiteral("stop refused") : m_lastDetail;
        return false;
    }
    return true;
}

bool ServiceController::restart(QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (busy())
        return fail(QStringLiteral("mutation in flight"));
    if (!isOwned())
        return fail(QStringLiteral("restart requires an owned running service"));
    m_restartOldPid = m_owner.pid;
    setPending(QStringLiteral("restart"));
    beginStop();
    if (!busy()) {
        if (error)
            *error = m_lastDetail.isEmpty() ? QStringLiteral("restart refused") : m_lastDetail;
        return false;
    }
    return true;
}

void ServiceController::onProcessFinished()
{
    if (m_startPhase || m_stopping || !m_pendingOp.isEmpty())
        return;
    if (!m_owner.valid())
        return;
    handleUnexpectedExit();
}

void ServiceController::handleUnexpectedExit()
{
    m_owner = ProcessIdentity{};
    clearOwnershipRecord();
    m_registry->setState(m_config.name, QStringLiteral("Stopped"),
                         QStringLiteral("process_exited_unexpectedly"));
    refresh();
}

void ServiceController::recover()
{
    const ProcessIdentity record = ownershipRecord();
    if (record.valid()) {
        if (ProcessInspector::isSameProcess(record, record.pid)) {
            m_owner = record;
            m_registry->setOwner(m_config.name, record);
            refresh();
            return;
        }
        clearOwnershipRecord();
        m_owner = ProcessIdentity{};
        if (ProcessInspector::portBusy(m_config.port)) {
            m_registry->setState(m_config.name, QStringLiteral("Ownership unknown"),
                                 QStringLiteral("ownership_record_mismatch"));
            return;
        }
        m_registry->setState(m_config.name, QStringLiteral("Stopped"),
                             QStringLiteral("stale_ownership_record"));
        return;
    }
    m_owner = ProcessIdentity{};
    refresh();
}
