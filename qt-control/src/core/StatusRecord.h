#pragma once

#include <QDateTime>
#include <QJsonArray>
#include <QJsonObject>
#include <QString>

// One bounded, structured status record (roadmap section 5.3).
// Never carries arguments, document content, or credentials.
struct StatusRecord {
    QString opId;
    QString component;
    QString subject;
    QString state;
    QString previousState;
    QString reason;
    QDateTime lastSampleUtc;
    qint64 memoryAvailableMib = -1;
    qint64 latencyMs = -1;
    QString recoveryAction;
    bool managed = true;
    qint64 ownerPid = -1;

    QJsonObject toJson() const;
    static QString bounded(const QString& value, int maxLength = 200);
};
