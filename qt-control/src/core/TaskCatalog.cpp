#include "TaskCatalog.h"

#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFileInfo>
#include <QHostAddress>
#include <QJsonDocument>
#include <QJsonParseError>
#include <QRegularExpression>
#include <QTcpSocket>

namespace {

bool psTruthy(const QJsonValue& v)
{
    switch (v.type()) {
    case QJsonValue::Null:
    case QJsonValue::Undefined:
        return false;
    case QJsonValue::Bool:
        return v.toBool();
    case QJsonValue::Double:
        return v.toDouble() != 0.0;
    case QJsonValue::String:
        return !v.toString().isEmpty();
    default:
        return true;
    }
}

QString psString(const QJsonValue& v)
{
    switch (v.type()) {
    case QJsonValue::Null:
    case QJsonValue::Undefined:
        return QString();
    case QJsonValue::Bool:
        return v.toBool() ? QStringLiteral("True") : QStringLiteral("False");
    case QJsonValue::Double:
        return QString::number(v.toDouble(), 'g', 15);
    case QJsonValue::String:
        return v.toString();
    default:
        return QString();
    }
}

QString psCompactJson(const QJsonObject& obj)
{
    QString s = QString::fromUtf8(QJsonDocument(obj).toJson(QJsonDocument::Compact));
    s.replace(QLatin1Char('<'), QStringLiteral("\\u003c"));
    s.replace(QLatin1Char('>'), QStringLiteral("\\u003e"));
    s.replace(QLatin1Char('&'), QStringLiteral("\\u0026"));
    s.replace(QLatin1Char('\''), QStringLiteral("\\u0027"));
    return s;
}

QString groupedNumber(qint64 value)
{
    QString digits = QString::number(value < 0 ? -value : value);
    QString out;
    for (int i = 0; i < digits.size(); ++i) {
        if (i > 0 && (digits.size() - i) % 3 == 0)
            out.append(QLatin1Char(','));
        out.append(digits.at(i));
    }
    return value < 0 ? QLatin1Char('-') + out : out;
}

} // namespace

bool TaskCatalog::validTaskId(const QString& id)
{
    static const QRegularExpression re(QStringLiteral("^[a-f0-9]{32}$"));
    return re.match(id).hasMatch();
}

QString TaskCatalog::actionLabel(const QString& action)
{
    if (action == QLatin1String("web_search"))
        return QStringLiteral("Web search");
    if (action == QLatin1String("memory_search"))
        return QStringLiteral("Memory search");
    if (action == QLatin1String("memory_add"))
        return QStringLiteral("Add to memory");
    return action;
}

QString TaskCatalog::taskDescription(const QJsonObject& task)
{
    QJsonObject data;
    bool haveData = false;
    const QJsonValue argsVal = task.value(QStringLiteral("args"));
    if (argsVal.isString()) {
        QJsonParseError err{};
        const QJsonDocument doc = QJsonDocument::fromJson(argsVal.toString().toUtf8(), &err);
        if (err.error == QJsonParseError::NoError && doc.isObject()) {
            data = doc.object();
            haveData = true;
        }
    } else if (argsVal.isObject()) {
        data = argsVal.toObject();
        haveData = true;
    }

    const QString action = task.value(QStringLiteral("action")).toString();
    QString description;
    if (action == QLatin1String("web_search")) {
        const QJsonValue q = data.value(QStringLiteral("query"));
        if (psTruthy(q))
            description = QStringLiteral("Search the web for: ") + psString(q);
    } else if (action == QLatin1String("memory_search")) {
        const QJsonValue q = data.value(QStringLiteral("query"));
        if (psTruthy(q))
            description = QStringLiteral("Search saved memory for: ") + psString(q);
    } else if (action == QLatin1String("memory_add")) {
        QStringList parts;
        const QJsonValue subject = data.value(QStringLiteral("subject"));
        const QJsonValue content = data.value(QStringLiteral("content"));
        if (psTruthy(subject))
            parts << QStringLiteral("Subject: ") + psString(subject);
        if (psTruthy(content))
            parts << QStringLiteral("Content: ") + psString(content);
        description = parts.join(QStringLiteral(" | "));
    }

    if (description.trimmed().isEmpty() && haveData)
        description = psCompactJson(data);
    if (description.trimmed().isEmpty())
        description = QStringLiteral("No task details provided");
    static const QRegularExpression ws(QStringLiteral("\\s+"),
                                       QRegularExpression::UseUnicodePropertiesOption);
    return description.replace(ws, QStringLiteral(" ")).trimmed();
}

QString TaskCatalog::displayDescription(const QString& description)
{
    if (description.size() > 180)
        return description.left(177) + QStringLiteral("\u2026");
    return description;
}

QString TaskCatalog::formatNextDue(const QJsonObject& task)
{
    if (task.value(QStringLiteral("state")).toString() != QLatin1String("active"))
        return QStringLiteral("-");
    const QString raw = task.value(QStringLiteral("next_due_utc")).toString();
    QDateTime dt = QDateTime::fromString(raw, Qt::ISODateWithMs);
    if (!dt.isValid())
        dt = QDateTime::fromString(raw, Qt::ISODate);
    if (!dt.isValid())
        return QStringLiteral("-");
    return dt.toLocalTime().toString(QStringLiteral("yyyy-MM-dd HH:mm:ss"));
}

QVector<TaskRow> TaskCatalog::rows(const QJsonArray& tasks)
{
    QVector<TaskRow> out;
    for (const QJsonValue& v : tasks) {
        if (!v.isObject())
            continue;
        const QJsonObject t = v.toObject();
        TaskRow r;
        r.id = t.value(QStringLiteral("id")).toString();
        r.name = t.value(QStringLiteral("name")).toString();
        r.description = taskDescription(t);
        r.displayDescription = displayDescription(r.description);
        r.actionLabel = actionLabel(t.value(QStringLiteral("action")).toString());
        r.state = t.value(QStringLiteral("state")).toString();
        r.nextLocal = formatNextDue(t);
        r.attempts = t.value(QStringLiteral("attempts")).toInt();
        r.successes = t.value(QStringLiteral("successes")).toInt();
        r.lastStatus = t.value(QStringLiteral("last_status")).toString();
        out.append(r);
    }
    return out;
}

QString TaskCatalog::note(const QString& rootDir)
{
    const QString dbPath = QDir(rootDir).filePath(QStringLiteral("data/qad.sqlite"));
    const QFileInfo fi(dbPath);
    QString dbInfo;
    if (fi.exists()) {
        const qint64 kb = qRound64(fi.size() / 1024.0);
        dbInfo = QStringLiteral("%1 (%2 KB, modified %3)")
                     .arg(QDir::toNativeSeparators(fi.absoluteFilePath()),
                          groupedNumber(kb),
                          fi.lastModified().toLocalTime().toString(QStringLiteral("yyyy-MM-dd HH:mm:ss")));
    } else {
        dbInfo = QStringLiteral("data\\qad.sqlite not found under ") + rootDir;
    }
    return QStringLiteral("Description shows the task parameters/query. Hover over a description to read its full text. Results in History and QAD latest_jobs. DB: ")
           + dbInfo;
}

QString TaskCatalog::schedulerServiceState(const QString& rootDir, bool portBusy)
{
    if (portBusy)
        return QStringLiteral("Port busy / unverified owner");
    const bool exeExists =
        QFileInfo::exists(QDir(rootDir).filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe")));
    if (!exeExists)
        return QStringLiteral("Not installed");
    return QStringLiteral("Stopped");
}

QStringList TaskCatalog::mcpToolNames()
{
    return {QStringLiteral("task_create"), QStringLiteral("task_list"),
            QStringLiteral("task_history"), QStringLiteral("task_control")};
}

bool TaskCatalog::schedulerHealthy(int port)
{
    QTcpSocket sock;
    sock.connectToHost(QHostAddress::LocalHost, static_cast<quint16>(port));
    if (!sock.waitForConnected(1000))
        return false;
    sock.write("GET /health HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n");
    QByteArray resp;
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < 1000) {
        if (sock.waitForReadyRead(100))
            resp += sock.readAll();
        if (sock.state() == QAbstractSocket::UnconnectedState) {
            resp += sock.readAll();
            break;
        }
    }
    return resp.startsWith("HTTP/1.1 200") || resp.startsWith("HTTP/1.0 200");
}
