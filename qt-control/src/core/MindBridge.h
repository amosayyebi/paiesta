#pragma once

#include <QJsonDocument>
#include <QJsonObject>
#include <QObject>
#include <QProcess>
#include <QString>
#include <QStringList>

struct MindResult {
    bool ok = false;
    QJsonDocument json;
    QString error;
};

// Talks to the Paiesta Mind CLI (scripts/mind_cli.py) for the Control Center
// Mind tab: QAD, Skillbook, Chronicle, proposals, learning switch, backup.
class MindBridge : public QObject {
    Q_OBJECT
public:
    explicit MindBridge(const QString& rootDir, const QString& pythonPath = QString(),
                        const QString& cliPath = QString(), QObject* parent = nullptr);

    bool isBusy() const { return m_process != nullptr; }
    QString run(const QString& command, const QStringList& args = QStringList());
    QString lastError() const { return m_lastError; }

signals:
    void finished(const MindResult& result);

private:
    QString m_root;
    QString m_python;
    QString m_cli;
    QProcess* m_process = nullptr;
    QString m_lastError;
};
