#include "SelfTestBridge.h"

#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonParseError>

SelfTestBridge::SelfTestBridge(const QString& rootDir, const QString& pythonPath,
                               const QString& scriptPath, QObject* parent)
    : QObject(parent),
      m_root(QDir(rootDir).absolutePath()),
      m_python(pythonPath.isEmpty()
                   ? QDir(m_root).filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe"))
                   : pythonPath),
      m_script(scriptPath.isEmpty() ? QDir(m_root).filePath(QStringLiteral("scripts/selftest.py"))
                                    : scriptPath)
{}

QString SelfTestBridge::run(bool deep, const QString& label)
{
    m_lastError.clear();
    if (m_process) {
        m_lastError = QStringLiteral("A self-test is already running; please wait.");
        return QString();
    }
    if (!QFileInfo::exists(m_python) || !QFileInfo::exists(m_script)) {
        m_lastError = QStringLiteral("Self-test script or Python environment not installed");
        return QString();
    }
    QStringList args{QStringLiteral("-X"), QStringLiteral("utf8"), m_script,
                     QStringLiteral("--json")};
    if (deep)
        args << QStringLiteral("--deep");
    if (!label.isEmpty())
        args << QStringLiteral("--label") << label;
    m_process = new QProcess(this);
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("PYTHONUTF8"), QStringLiteral("1"));
    env.insert(QStringLiteral("PYTHONIOENCODING"), QStringLiteral("utf-8"));
    env.insert(QStringLiteral("PAYESTA_ROOT"), m_root);
    m_process->setProcessEnvironment(env);
    m_process->setWorkingDirectory(m_root);
    connect(m_process, QOverload<int, QProcess::ExitStatus>::of(&QProcess::finished), this,
            [this](int exitCode, QProcess::ExitStatus status) {
                SelfTestResult result;
                const QByteArray out = m_process->readAllStandardOutput();
                const QByteArray err = m_process->readAllStandardError();
                // Exit 0 = all checks passed; exit 2 = report written with failures.
                if (status == QProcess::NormalExit && (exitCode == 0 || exitCode == 2)) {
                    QJsonParseError parse{};
                    const QJsonDocument doc = QJsonDocument::fromJson(out, &parse);
                    if (parse.error == QJsonParseError::NoError && doc.isObject()) {
                        result.ok = true;
                        result.report = doc.object();
                    } else {
                        result.error = QStringLiteral("Unparseable self-test output: ") +
                                       parse.errorString();
                    }
                } else {
                    result.error = QStringLiteral("Self-test failed (exit %1): %2")
                                       .arg(exitCode)
                                       .arg(QString::fromUtf8(err).trimmed());
                }
                m_process->deleteLater();
                m_process = nullptr;
                emit finished(result);
            });
    m_process->start(m_python, args);
    return m_script;
}
