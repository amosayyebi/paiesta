#include "MindBridge.h"

#include <QDir>
#include <QFileInfo>
#include <QJsonParseError>

MindBridge::MindBridge(const QString& rootDir, const QString& pythonPath,
                       const QString& cliPath, QObject* parent)
    : QObject(parent),
      m_root(QDir(rootDir).absolutePath()),
      m_python(pythonPath.isEmpty()
                   ? QDir(m_root).filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe"))
                   : pythonPath),
      m_cli(cliPath.isEmpty() ? QDir(m_root).filePath(QStringLiteral("scripts/mind_cli.py"))
                              : cliPath)
{}

QString MindBridge::run(const QString& command, const QStringList& args)
{
    m_lastError.clear();
    if (m_process) {
        m_lastError = QStringLiteral("A Mind request is already running; please wait.");
        return QString();
    }
    if (!QFileInfo::exists(m_python) || !QFileInfo::exists(m_cli)) {
        m_lastError = QStringLiteral("Mind CLI or Python environment not installed");
        return QString();
    }
    QStringList full{m_cli, command};
    full << args;
    m_process = new QProcess(this);
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("PYTHONUTF8"), QStringLiteral("1"));
    env.insert(QStringLiteral("PYTHONIOENCODING"), QStringLiteral("utf-8"));
    m_process->setProcessEnvironment(env);
    m_process->setWorkingDirectory(m_root);
    connect(m_process, QOverload<int, QProcess::ExitStatus>::of(&QProcess::finished), this,
            [this](int exitCode, QProcess::ExitStatus status) {
                MindResult result;
                const QByteArray out = m_process->readAllStandardOutput();
                const QByteArray err = m_process->readAllStandardError();
                if (status == QProcess::NormalExit && exitCode == 0) {
                    QJsonParseError parse{};
                    result.json = QJsonDocument::fromJson(out, &parse);
                    if (parse.error == QJsonParseError::NoError) {
                        result.ok = true;
                    } else {
                        result.error = QStringLiteral("Unparseable Mind output: ") + parse.errorString();
                    }
                } else {
                    result.error = QStringLiteral("Mind command failed (exit %1): %2")
                                       .arg(exitCode)
                                       .arg(QString::fromUtf8(err).trimmed());
                }
                m_process->deleteLater();
                m_process = nullptr;
                emit finished(result);
            });
    m_process->start(m_python, full);
    return command;
}
