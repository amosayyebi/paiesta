#include "ModelInventory.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>
#include <QSet>
#include <QStringList>

#include <algorithm>

QString ModelInventory::quantFromName(const QString& fileName)
{
    static const QRegularExpression re(QStringLiteral("(?i)(Q\\d+_K_[MSL]|Q\\d+_\\d+|Q\\d+_K|IQ\\d+_\\w+|F16|BF16|F32)"));
    const auto m = re.match(QFileInfo(fileName).fileName());
    return m.hasMatch() ? m.captured(1).toUpper() : QString();
}

QVector<ModelEntry> ModelInventory::scan(const QString& rootDir)
{
    QVector<ModelEntry> out;
    QFile ini(QDir(rootDir).filePath(QStringLiteral("models/models.ini")));
    if (!ini.open(QIODevice::ReadOnly | QIODevice::Text))
        return out;

    QHash<QString, QHash<QString, QString>> sections;
    QVector<QString> order;
    QString section;
    while (!ini.atEnd()) {
        const QString line = QString::fromUtf8(ini.readLine()).trimmed();
        if (line.isEmpty() || line.startsWith(QLatin1Char(';')) || line.startsWith(QLatin1Char('#')))
            continue;
        if (line.startsWith(QLatin1Char('[')) && line.endsWith(QLatin1Char(']'))) {
            section = line.mid(1, line.size() - 2).trimmed();
            if (!section.isEmpty() && section != QLatin1String("*") && !sections.contains(section)) {
                sections.insert(section, {});
                order.append(section);
            }
            continue;
        }
        const int eq = line.indexOf(QLatin1Char('='));
        if (eq <= 0 || section.isEmpty())
            continue;
        sections[section].insert(line.left(eq).trimmed().toLower(), line.mid(eq + 1).trimmed());
    }
    ini.close();

    QSet<QString> toolCapable;
    QFile cfgFile(QDir(rootDir).filePath(QStringLiteral("opencode.json")));
    if (cfgFile.open(QIODevice::ReadOnly)) {
        const QJsonDocument doc = QJsonDocument::fromJson(cfgFile.readAll());
        const QJsonObject catalog = doc.object()
                                        .value(QStringLiteral("providers")).toObject()
                                        .value(QStringLiteral("paiesta-local")).toObject()
                                        .value(QStringLiteral("models")).toObject();
        for (auto it = catalog.begin(); it != catalog.end(); ++it) {
            if (it.value().toObject().value(QStringLiteral("capabilities")).toObject()
                    .value(QStringLiteral("tools")).toBool())
                toolCapable.insert(it.key());
        }
        cfgFile.close();
    }

    for (const QString& id : order) {
        const auto& keys = sections.value(id);
        if (!keys.contains(QStringLiteral("model")))
            continue;
        ModelEntry e;
        e.id = id;
        e.path = keys.value(QStringLiteral("model"));
        const QFileInfo fi(e.path);
        e.exists = fi.isFile();
        e.sizeBytes = e.exists ? fi.size() : 0;
        e.quant = quantFromName(e.path);
        e.contextSize = keys.value(QStringLiteral("ctx-size")).toInt();
        e.gpuLayers = keys.value(QStringLiteral("ngl")).toInt();
        e.threads = keys.value(QStringLiteral("threads")).toInt();
        e.loadOnStartup = keys.value(QStringLiteral("load-on-startup")) == QLatin1String("1");
        e.toolsCapable = toolCapable.contains(id);
        out.append(e);
    }
    return out;
}

QStringList ModelInventory::validatedIds(const QString& rootDir)
{
    const QString iniFile = QDir(rootDir).filePath(QStringLiteral("models/models.ini"));
    if (!QFileInfo::exists(iniFile))
        return {};

    bool haveCatalog = false;
    QSet<QString> catalog;
    QFile cfgFile(QDir(rootDir).filePath(QStringLiteral("opencode.json")));
    if (cfgFile.open(QIODevice::ReadOnly)) {
        const QJsonDocument doc = QJsonDocument::fromJson(cfgFile.readAll());
        const QJsonValue models = doc.object()
                                      .value(QStringLiteral("providers")).toObject()
                                      .value(QStringLiteral("paiesta-local")).toObject()
                                      .value(QStringLiteral("models"));
        if (models.isObject()) {
            haveCatalog = true;
            const QJsonObject obj = models.toObject();
            for (auto it = obj.begin(); it != obj.end(); ++it)
                catalog.insert(it.key().toLower());
        }
        cfgFile.close();
    }

    static const QRegularExpression header(QStringLiteral("^\\s*\\[([^\\]]+)\\]"));
    static const QRegularExpression keyRe(QStringLiteral("^\\s*([A-Za-z0-9_-]+)\\s*=\\s*(.+?)\\s*$"));
    QHash<QString, QHash<QString, QString>> entries;
    QVector<QString> order;
    QFile ini(iniFile);
    if (!ini.open(QIODevice::ReadOnly | QIODevice::Text))
        return {};
    QString section;
    while (!ini.atEnd()) {
        const QString line = QString::fromUtf8(ini.readLine());
        const auto hm = header.match(line);
        if (hm.hasMatch()) {
            section = hm.captured(1);
            continue;
        }
        if (section.isEmpty() || section == QLatin1String("*"))
            continue;
        const auto km = keyRe.match(line);
        if (!km.hasMatch())
            continue;
        if (!entries.contains(section)) {
            entries.insert(section, {});
            order.append(section);
        }
        entries[section].insert(km.captured(1).toLower(), km.captured(2));
    }
    ini.close();

    QStringList found;
    for (const QString& name : order) {
        const auto& e = entries.value(name);
        if (!e.contains(QStringLiteral("model")))
            continue;
        if (!QFileInfo(e.value(QStringLiteral("model"))).isFile())
            continue;
        if (e.contains(QStringLiteral("mmproj"))
            && !QFileInfo(e.value(QStringLiteral("mmproj"))).isFile())
            continue;
        if (haveCatalog && !catalog.contains(name.toLower()))
            continue;
        found.append(name);
    }
    std::sort(found.begin(), found.end(), [](const QString& a, const QString& b) {
        return a.compare(b, Qt::CaseInsensitive) < 0;
    });
    return found;
}

int ModelInventory::modelLimit(const QString& rootDir)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("control/model-limit.txt")));
    if (f.open(QIODevice::ReadOnly)) {
        bool ok = false;
        const int value = QString::fromUtf8(f.readAll()).trimmed().toInt(&ok);
        if (ok && value >= 1 && value <= 3)
            return value;
    }
    return 1;
}
