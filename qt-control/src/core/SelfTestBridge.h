#pragma once

#include <QJsonObject>
#include <QObject>
#include <QProcess>
#include <QString>

struct SelfTestResult {
    bool ok = false;
    QJsonObject report;
    QString error;
};

// Runs the voluntary Paiesta self-test (scripts/selftest.py) off the UI thread
// and returns its structured JSON report. Nothing is uploaded; the report is
// written locally under data/selftest and outputs/selftest.
class SelfTestBridge : public QObject {
    Q_OBJECT
public:
    explicit SelfTestBridge(const QString& rootDir, const QString& pythonPath = QString(),
                            const QString& scriptPath = QString(), QObject* parent = nullptr);

    bool isBusy() const { return m_process != nullptr; }
    QString run(bool deep = false, const QString& label = QString());
    QString lastError() const { return m_lastError; }

signals:
    void finished(const SelfTestResult& result);

private:
    QString m_root;
    QString m_python;
    QString m_script;
    QProcess* m_process = nullptr;
    QString m_lastError;
};
