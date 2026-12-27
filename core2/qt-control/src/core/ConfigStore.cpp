#include "ConfigStore.h"

#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QUuid>

#ifdef Q_OS_WIN
#include <windows.h>
#endif

namespace {
QString sha256Bytes(const QByteArray& data)
{
    return QString::fromLatin1(QCryptographicHash::hash(data, QCryptographicHash::Sha256).toHex());
}

QString sha256File(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return {};
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if (!hash.addData(&f))
        return {};
    return QString::fromLatin1(hash.result().toHex());
}

bool atomicReplace(const QString& temp, const QString& target)
{
#ifdef Q_OS_WIN
    return MoveFileExW(reinterpret_cast<const wchar_t*>(temp.utf16()),
                       reinterpret_cast<const wchar_t*>(target.utf16()),
                       MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0;
#else
    return QFile::remove(target) && QFile::rename(temp, target);
#endif
}
} // namespace

ConfigStore::ConfigStore(const QString& rootDir) : m_root(QDir(rootDir).absolutePath()) {}

QString ConfigStore::journalPath() const
{
    return QDir(m_root).filePath(QStringLiteral("control/qt-config-journal.json"));
}

bool ConfigStore::journalExists() const
{
    return QFileInfo::exists(journalPath());
}

bool ConfigStore::transaction(const QVector<ConfigWrite>& writes, QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (writes.isEmpty())
        return fail(QStringLiteral("No writes requested"));
    // Reconcile an interrupted transaction before allowing another write.
    if (journalExists()) {
        QString repairError;
        if (!repairJournal(&repairError))
            return fail(QStringLiteral("Unreconciled configuration journal: ") + repairError);
    }

    const QString rootCanonical = QFileInfo(m_root).canonicalFilePath();
    const QString stamp = QDateTime::currentDateTimeUtc().toString(QStringLiteral("yyyyMMdd-HHmmss-zzz"))
                          + QStringLiteral("-")
                          + QUuid::createUuid().toString(QUuid::Id128).left(8);
    struct Entry {
        QString path, temp, backup;
        bool existed = false;
    };
    QVector<Entry> entries;

    // Stage 1: validate everything before touching any target.
    for (const ConfigWrite& w : writes) {
        const QFileInfo fi(w.path);
        const QString canonicalDir = QFileInfo(fi.absolutePath()).canonicalFilePath();
        if (rootCanonical.isEmpty() || !canonicalDir.startsWith(rootCanonical, Qt::CaseInsensitive))
            return fail(QStringLiteral("Target outside approved root: ") + w.path);
        if (w.validateJson) {
            QJsonParseError parse{};
            QJsonDocument::fromJson(w.content, &parse);
            if (parse.error != QJsonParseError::NoError)
                return fail(QStringLiteral("Invalid JSON for ") + w.path + QStringLiteral(": ") + parse.errorString());
        }
        Entry e;
        e.path = fi.absoluteFilePath();
        e.existed = fi.exists();
        if (!w.expectedSha256.isEmpty()) {
            if (!e.existed || sha256File(e.path) != w.expectedSha256)
                return fail(QStringLiteral("Configuration changed externally: ") + w.path);
        }
        e.temp = e.path + QStringLiteral(".qt-tmp-") + stamp;
        e.backup = e.path + QStringLiteral(".qt-bak-") + stamp;
        QFile tmp(e.temp);
        if (!tmp.open(QIODevice::WriteOnly | QIODevice::Truncate))
            return fail(QStringLiteral("Cannot stage ") + e.temp);
        tmp.write(w.content);
        tmp.close();
        if (sha256File(e.temp) != sha256Bytes(w.content)) {
            QFile::remove(e.temp);
            return fail(QStringLiteral("Staged file readback mismatch: ") + e.temp);
        }
        if (e.existed) {
            if (!QFile::copy(e.path, e.backup))
                return fail(QStringLiteral("Cannot back up ") + e.path);
        }
        entries.append(e);
    }

    // Stage 2: write the recovery journal before replacing any target.
    QJsonArray journalEntries;
    for (const Entry& e : entries) {
        QJsonObject o;
        o["path"] = e.path;
        o["temp"] = e.temp;
        o["backup"] = e.backup;
        o["existed"] = e.existed;
        journalEntries.append(o);
    }
    QJsonObject journal;
    journal["created"] = QDateTime::currentDateTimeUtc().toString(Qt::ISODate);
    journal["entries"] = journalEntries;
    QDir(m_root).mkpath(QStringLiteral("control"));
    QFile jf(journalPath());
    if (!jf.open(QIODevice::WriteOnly | QIODevice::Truncate))
        return fail(QStringLiteral("Cannot write journal"));
    jf.write(QJsonDocument(journal).toJson(QJsonDocument::Indented));
    jf.close();

    // Stage 3: replace each target atomically; roll back all on any failure.
    for (const Entry& e : entries) {
        if (!atomicReplace(e.temp, e.path)) {
            for (const Entry& r : entries) {
                if (r.existed)
                    QFile::copy(r.backup, r.path);
                else
                    QFile::remove(r.path);
                QFile::remove(r.temp);
            }
            QFile::remove(journalPath());
            return fail(QStringLiteral("Replace failed for ") + e.path);
        }
    }
    // Verify the complete set before committing the transaction.
    for (int i = 0; i < entries.size(); ++i) {
        if (sha256File(entries.at(i).path) != sha256Bytes(writes.at(i).content)) {
            for (const Entry& r : entries) {
                if (r.existed)
                    QFile::copy(r.backup, r.path);
                else
                    QFile::remove(r.path);
                QFile::remove(r.temp);
            }
            QFile::remove(journalPath());
            return fail(QStringLiteral("Configuration verification failed for ") + entries.at(i).path);
        }
    }
    QFile::remove(journalPath());
    return true;
}

bool ConfigStore::repairJournal(QString* error)
{
    if (!journalExists())
        return true;
    QFile jf(journalPath());
    if (!jf.open(QIODevice::ReadOnly)) {
        if (error)
            *error = QStringLiteral("Cannot read journal");
        return false;
    }
    const QJsonDocument doc = QJsonDocument::fromJson(jf.readAll());
    jf.close();
    if (!doc.isObject()) {
        if (error)
            *error = QStringLiteral("Journal is corrupt");
        return false;
    }
    const QJsonArray entries = doc.object().value(QStringLiteral("entries")).toArray();
    for (const QJsonValue& v : entries) {
        const QJsonObject o = v.toObject();
        const QString path = o.value(QStringLiteral("path")).toString();
        const QString backup = o.value(QStringLiteral("backup")).toString();
        const QString temp = o.value(QStringLiteral("temp")).toString();
        if (o.value(QStringLiteral("existed")).toBool()) {
            if (!QFileInfo::exists(backup)) {
                if (error)
                    *error = QStringLiteral("Cannot restore ") + path;
                return false;
            }
            QFile::remove(path);
            if (!QFile::copy(backup, path)) {
                if (error)
                    *error = QStringLiteral("Cannot restore ") + path;
                return false;
            }
        } else {
            QFile::remove(path);
        }
        QFile::remove(temp);
    }
    QFile::remove(journalPath());
    return true;
}
