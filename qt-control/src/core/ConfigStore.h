#pragma once

#include <QByteArray>
#include <QString>
#include <QVector>

struct ConfigWrite {
    QString path;
    QByteArray content;
    bool validateJson = false;
    // When set, the transaction fails if the existing file no longer matches
    // this SHA-256 (external edit detected before overwriting, roadmap M06).
    QString expectedSha256;
};

// Staged, validated, journaled configuration transaction (roadmap 5.2 / F06).
// Never partially replaces a configuration set.
class ConfigStore {
public:
    explicit ConfigStore(const QString& rootDir);

    bool transaction(const QVector<ConfigWrite>& writes, QString* error = nullptr);
    bool repairJournal(QString* error = nullptr);
    bool journalExists() const;
    QString journalPath() const;

private:
    QString m_root;
};
