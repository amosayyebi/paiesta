#pragma once

#include <QDateTime>
#include <QJsonDocument>
#include <QJsonObject>
#include <QObject>
#include <QProcess>
#include <QString>

struct TaskResult {
    QString opId;
    bool ok = false;
    QJsonDocument json;
    QString error;
    qint64 latencyMs = 0;
};

// Talks to the scheduler CLI and QAD; decodes UTF-8 explicitly and never
// cleans up before a result is received (roadmap 5.2 / F03).
class TaskBridge : public QObject {
    Q_OBJECT
public:
    explicit TaskBridge(const QString& rootDir, const QString& pythonPath = QString(),
                        const QString& enginePath = QString(), QObject* parent = nullptr);

    bool isBusy() const { return m_process != nullptr; }
    QString runCommand(const QString& command, const QString& id = QString(),
                       const QJsonObject& input = QJsonObject());
    QString lastError() const { return m_lastError; }

signals:
    void finished(const TaskResult& result);

private:
    QString m_root;
    QString m_python;
    QString m_engine;
    QProcess* m_process = nullptr;
    QString m_opId;
    QString m_inputFile;
    QDateTime m_startedAt;
    QString m_lastError;
};
