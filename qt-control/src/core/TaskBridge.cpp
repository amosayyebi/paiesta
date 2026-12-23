#include "TaskBridge.h"

#include "TaskCatalog.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonParseError>
#include <QUuid>

TaskBridge::TaskBridge(const QString& rootDir, const QString& pythonPath,
                       const QString& enginePath, QObject* parent)
    : QObject(parent),
      m_root(QDir(rootDir).absolutePath()),
      m_python(pythonPath.isEmpty()
                   ? QDir(m_root).filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe"))
                   : pythonPath),
      m_engine(enginePath.isEmpty() ? QDir(m_root).filePath(QStringLiteral("scheduler/engine.py"))
                                    : enginePath)
{}

QString TaskBridge::runCommand(const QString& command, const QString& id, const QJsonObject& input)
{
    m_lastError.clear();
    if (m_process) {
        m_lastError = QStringLiteral("A scheduler request is already running; please wait.");
        return QString();
    }
    if (!id.isEmpty() && !TaskCatalog::validTaskId(id)) {
        m_lastError = QStringLiteral("Invalid task ID");
        return QString();
    }
    const QString python = m_python;
    const QString engine = m_engine;
    if (!QFileInfo::exists(python) || !QFileInfo::exists(engine)) {
        m_lastError = QStringLiteral("Scheduler engine or Python environment not installed");
        return QString();
    }
    QStringList args{engine, command};
    if (!id.isEmpty())
        args << id;
    m_opId = QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
    if (!input.isEmpty()) {
        QDir(m_root).mkpath(QStringLiteral("logs"));
        m_inputFile = QDir(m_root).filePath(QStringLiteral("logs/qt-task-") + m_opId + QStringLiteral(".json"));
        QFile f(m_inputFile);
        if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
            m_lastError = QStringLiteral("Cannot write task input file");
            m_inputFile.clear();
            return QString();
        }
        f.write(QJsonDocument(input).toJson(QJsonDocument::Compact));
        f.close();
        args << QStringLiteral("--input-file") << m_inputFile;
    }
    m_process = new QProcess(this);
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("PYTHONUTF8"), QStringLiteral("1"));
    env.insert(QStringLiteral("PYTHONIOENCODING"), QStringLiteral("utf-8"));
    m_process->setProcessEnvironment(env);
    m_process->setWorkingDirectory(m_root);
    m_startedAt = QDateTime::currentDateTimeUtc();
    connect(m_process, QOverload<int, QProcess::ExitStatus>::of(&QProcess::finished), this,
            [this](int exitCode, QProcess::ExitStatus status) {
                TaskResult result;
                result.opId = m_opId;
                result.latencyMs = m_startedAt.msecsTo(QDateTime::currentDateTimeUtc());
                const QByteArray out = m_process->readAllStandardOutput();
                const QByteArray err = m_process->readAllStandardError();
                if (status == QProcess::NormalExit && exitCode == 0) {
                    QJsonParseError parse{};
                    result.json = QJsonDocument::fromJson(out, &parse);
                    if (parse.error == QJsonParseError::NoError) {
                        result.ok = true;
                    } else {
                        result.error = QStringLiteral("Unparseable scheduler output: ") + parse.errorString();
                    }
                } else {
                    result.error = QStringLiteral("Scheduler command failed (exit %1): %2")
                                       .arg(exitCode)
                                       .arg(QString::fromUtf8(err).trimmed());
                }
                // Cleanup only after the result is in hand.
                m_process->deleteLater();
                m_process = nullptr;
                if (!m_inputFile.isEmpty()) {
                    QFile::remove(m_inputFile);
                    m_inputFile.clear();
                }
                emit finished(result);
            });
    m_process->start(python, args);
    return m_opId;
}
