#pragma once

#include <QJsonArray>
#include <QJsonObject>
#include <QString>
#include <QStringList>
#include <QVector>

struct TaskRow {
    QString id;
    QString name;
    QString description;
    QString displayDescription;
    QString actionLabel;
    QString state;
    QString nextLocal;
    int attempts = 0;
    int successes = 0;
    QString lastStatus;
};

// Tasks feature group (roadmap 5.1 step 4): parity with the corrected WinForms
// candidate's Tasks.ps1 presentation (action labels, descriptions, row
// formatting, DB note, selection/ID errors) and the Services grid state for
// the Scheduler Service (port 8891, /health). The scheduler engine itself is
// shared and invoked through TaskBridge.
class TaskCatalog {
public:
    static bool validTaskId(const QString& id);
    static QString actionLabel(const QString& action);
    static QString taskDescription(const QJsonObject& task);
    static QString displayDescription(const QString& description);
    static QString formatNextDue(const QJsonObject& task);
    static QVector<TaskRow> rows(const QJsonArray& tasks);
    static QString note(const QString& rootDir);
    static QString schedulerServiceState(const QString& rootDir, bool portBusy);
    static QStringList mcpToolNames();
    static bool schedulerHealthy(int port = 8891);
};
