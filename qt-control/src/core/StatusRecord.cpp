#include "StatusRecord.h"

QString StatusRecord::bounded(const QString& value, int maxLength)
{
    if (value.size() <= maxLength)
        return value;
    return value.left(maxLength - 1) + QChar(0x2026);
}

QJsonObject StatusRecord::toJson() const
{
    QJsonObject o;
    o["op_id"] = bounded(opId, 64);
    o["component"] = bounded(component, 64);
    o["subject"] = bounded(subject, 120);
    o["state"] = bounded(state, 64);
    o["previous_state"] = bounded(previousState, 64);
    o["reason"] = bounded(reason);
    const QDateTime when = lastSampleUtc.isValid() ? lastSampleUtc : QDateTime::currentDateTimeUtc();
    o["last_sample_utc"] = when.toUTC().toString(Qt::ISODate);
    o["memory_available_mib"] = memoryAvailableMib;
    o["latency_ms"] = latencyMs;
    o["recovery_action"] = bounded(recoveryAction);
    o["managed"] = managed;
    o["owner_pid"] = ownerPid;
    return o;
}
