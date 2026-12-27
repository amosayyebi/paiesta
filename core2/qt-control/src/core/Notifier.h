#pragma once

#include "StatusRecord.h"

#include <QJsonArray>
#include <QObject>
#include <QVector>

// Single source the UI, Diagnostics, and the evidence bundle read from.
class Notifier : public QObject {
    Q_OBJECT
public:
    explicit Notifier(QObject* parent = nullptr);

    void emitRecord(const StatusRecord& record);
    QVector<StatusRecord> recent() const { return m_records; }
    QJsonArray recentJson(int limit = 100) const;
    void clear();

signals:
    void recordEmitted(const StatusRecord& record);

private:
    static constexpr int kMaxRecords = 500;
    QVector<StatusRecord> m_records;
};
