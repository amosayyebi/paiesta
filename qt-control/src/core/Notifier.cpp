#include "Notifier.h"

Notifier::Notifier(QObject* parent) : QObject(parent) {}

void Notifier::emitRecord(const StatusRecord& record)
{
    StatusRecord bounded = record;
    if (!bounded.lastSampleUtc.isValid())
        bounded.lastSampleUtc = QDateTime::currentDateTimeUtc();
    m_records.append(bounded);
    if (m_records.size() > kMaxRecords)
        m_records.remove(0, m_records.size() - kMaxRecords);
    emit recordEmitted(bounded);
}

QJsonArray Notifier::recentJson(int limit) const
{
    QJsonArray out;
    const int start = qMax(0, m_records.size() - limit);
    for (int i = start; i < m_records.size(); ++i)
        out.append(m_records.at(i).toJson());
    return out;
}

void Notifier::clear()
{
    m_records.clear();
}
