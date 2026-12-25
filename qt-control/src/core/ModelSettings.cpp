#include "ModelSettings.h"

#include "ConfigStore.h"
#include "ModelInventory.h"

#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>
#include <QSaveFile>

namespace {

QByteArray readBytes(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return QByteArray();
    return f.readAll();
}

QString sha256Of(const QByteArray& data)
{
    return QString::fromLatin1(QCryptographicHash::hash(data, QCryptographicHash::Sha256).toHex());
}

QStringList splitLines(const QString& text)
{
    QStringList lines;
    int start = 0;
    for (int i = 0; i < text.size(); ++i) {
        if (text.at(i) == QLatin1Char('\n')) {
            int end = i;
            if (end > start && text.at(end - 1) == QLatin1Char('\r'))
                --end;
            lines.append(text.mid(start, end - start));
            start = i + 1;
        }
    }
    if (start < text.size())
        lines.append(text.mid(start));
    return lines;
}

QStringList readLines(const QString& path)
{
    return splitLines(QString::fromUtf8(readBytes(path)));
}

QString pendingRestartFile(const QString& rootDir)
{
    return QDir(rootDir).filePath(QStringLiteral("control/pending-restart.json"));
}

void writePendingRestart(const QString& rootDir)
{
    QJsonObject o;
    o[QStringLiteral("components")] = QJsonArray{QStringLiteral("llama.cpp router"),
                                                 QStringLiteral("OpenCode client")};
    o[QStringLiteral("reason")] = QStringLiteral("Model settings changed while the router was running; restart to apply.");
    QDir().mkpath(QDir(rootDir).filePath(QStringLiteral("control")));
    QSaveFile f(pendingRestartFile(rootDir));
    if (f.open(QIODevice::WriteOnly)) {
        f.write(QJsonDocument(o).toJson(QJsonDocument::Indented));
        f.commit();
    }
}

void clearPendingRestart(const QString& rootDir)
{
    QFile::remove(pendingRestartFile(rootDir));
}

struct Section {
    int start = -1;
    int end = 0;
};

Section findSection(const QStringList& lines, const QString& name)
{
    static const QRegularExpression header(QStringLiteral("^\\s*\\[([^\\]]+)\\]"));
    int start = -1;
    int end = lines.size();
    for (int i = 0; i < lines.size(); ++i) {
        const auto m = header.match(lines.at(i));
        if (m.hasMatch()) {
            if (start >= 0) {
                end = i;
                break;
            }
            if (m.captured(1) == name)
                start = i;
        }
    }
    if (start < 0)
        return {};
    return {start, end};
}

int setIniKey(QStringList& lines, int start, int end, const QString& key, const QString& value,
              bool remove)
{
    const QRegularExpression keyRe(
        QStringLiteral("^\\s*") + QRegularExpression::escape(key) + QStringLiteral("\\s*="),
        QRegularExpression::CaseInsensitiveOption);
    for (int i = start + 1; i < end; ++i) {
        if (keyRe.match(lines.at(i)).hasMatch()) {
            if (remove) {
                lines.removeAt(i);
                return end - 1;
            }
            lines[i] = key + QStringLiteral(" = ") + value;
            return end;
        }
    }
    if (remove)
        return end;
    lines.insert(start + 1, key + QStringLiteral(" = ") + value);
    return end + 1;
}

bool readTextFile(const QString& path, QString* out)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return false;
    *out = QString::fromUtf8(f.readAll());
    return true;
}

} // namespace

ModelSettingsValues ModelSettings::current(const QString& rootDir, const QString& name,
                                           QString* error)
{
    ModelSettingsValues v;
    v.name = name;
    const QString iniFile = QDir(rootDir).filePath(QStringLiteral("models/models.ini"));
    const QStringList lines = readLines(iniFile);
    const Section section = findSection(lines, name);
    if (section.start < 0) {
        if (error)
            *error = QStringLiteral("Model not found in models.ini: ") + name;
        return v;
    }
    static const QRegularExpression ctxRe(QStringLiteral("^\\s*ctx-size\\s*=\\s*(\\d+)"));
    static const QRegularExpression nglRe(QStringLiteral("^\\s*ngl\\s*=\\s*(\\d+)"));
    static const QRegularExpression threadsRe(QStringLiteral("^\\s*threads\\s*=\\s*(\\d+)"));
    static const QRegularExpression losRe(QStringLiteral("^\\s*load-on-startup\\s*=\\s*1"));
    static const QRegularExpression modelRe(QStringLiteral("^\\s*model\\s*=\\s*(.+?)\\s*$"));
    static const QRegularExpression mmprojRe(QStringLiteral("^\\s*mmproj\\s*=\\s*(.+?)\\s*$"));
    for (int i = section.start + 1; i < section.end; ++i) {
        const QString& line = lines.at(i);
        auto m = ctxRe.match(line);
        if (m.hasMatch()) {
            v.ctxSize = m.captured(1).toInt();
            continue;
        }
        m = nglRe.match(line);
        if (m.hasMatch()) {
            v.ngl = m.captured(1).toInt();
            continue;
        }
        m = threadsRe.match(line);
        if (m.hasMatch()) {
            v.threads = m.captured(1).toInt();
            continue;
        }
        if (losRe.match(line).hasMatch()) {
            v.loadOnStartup = true;
            continue;
        }
        m = mmprojRe.match(line);
        if (m.hasMatch()) {
            v.mmproj = m.captured(1);
            continue;
        }
        m = modelRe.match(line);
        if (m.hasMatch())
            v.modelPath = m.captured(1);
    }
    v.visionEnabled = !v.mmproj.isEmpty() && QFileInfo(v.mmproj).isFile();
    v.outputLimit = qMin(4096, v.ctxSize);
    v.toolsCapable = false;

    QFile cfgFile(QDir(rootDir).filePath(QStringLiteral("opencode.json")));
    if (cfgFile.open(QIODevice::ReadOnly)) {
        const QJsonDocument doc = QJsonDocument::fromJson(cfgFile.readAll());
        const QJsonValue entry = doc.object()
                                     .value(QStringLiteral("providers")).toObject()
                                     .value(QStringLiteral("paiesta-local")).toObject()
                                     .value(QStringLiteral("models")).toObject()
                                     .value(name);
        if (entry.isObject()) {
            const QJsonObject o = entry.toObject();
            v.toolsCapable = o.value(QStringLiteral("capabilities")).toObject()
                                 .value(QStringLiteral("tools")).toBool();
            const QJsonValue out = o.value(QStringLiteral("limit")).toObject()
                                       .value(QStringLiteral("output"));
            if (out.isDouble())
                v.outputLimit = out.toInt();
        }
        cfgFile.close();
    }
    return v;
}

bool ModelSettings::validate(const ModelSettingsValues& v, QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    static const QRegularExpression nameRe(QStringLiteral("^[A-Za-z0-9._-]+$"));
    if (!nameRe.match(v.name).hasMatch())
        return fail(QStringLiteral("Model name may only contain letters, digits, dot, underscore and hyphen."));
    if (v.ctxSize < 1024 || v.ctxSize > 262144)
        return fail(QStringLiteral("Context must be between 1024 and 262144."));
    if (v.ngl < 0 || v.ngl > 999)
        return fail(QStringLiteral("GPU layers (ngl) must be between 0 and 999."));
    if (v.threads < 1 || v.threads > 256)
        return fail(QStringLiteral("Threads must be between 1 and 256."));
    if (v.outputLimit < 1 || v.outputLimit > v.ctxSize)
        return fail(QStringLiteral("Output limit must be between 1 and the context size."));
    if (v.isNew && v.modelPath.trimmed().isEmpty())
        return fail(QStringLiteral("A new model requires a file path."));
    return true;
}

bool ModelSettings::save(const QString& rootDir, const ModelSettingsValues& v, bool routerBusy,
                         QString* error, bool postpone, bool* restartRequired)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (routerBusy && !postpone)
        return fail(QStringLiteral("Stop llama Router before changing model settings."));
    if (!validate(v, error))
        return false;

    const QString iniFile = QDir(rootDir).filePath(QStringLiteral("models/models.ini"));
    const QString configFile = QDir(rootDir).filePath(QStringLiteral("opencode.json"));
    if (!QFileInfo::exists(iniFile))
        return fail(QStringLiteral("models.ini not found."));
    if (!QFileInfo::exists(configFile))
        return fail(QStringLiteral("opencode.json not found."));

    // Stage 1: compute every change in memory; write nothing yet.
    const QByteArray iniRaw = readBytes(iniFile);
    QStringList lines = splitLines(QString::fromUtf8(iniRaw));
    const Section section = findSection(lines, v.name);
    if (v.isNew && section.start >= 0)
        return fail(QStringLiteral("Model already present in models.ini: ") + v.name);
    if (!v.isNew && section.start < 0)
        return fail(QStringLiteral("Model not found in models.ini: ") + v.name);

    if (v.isNew) {
        if (!lines.isEmpty() && !lines.last().isEmpty())
            lines.append(QString());
        lines.append(QStringLiteral("[") + v.name + QStringLiteral("]"));
        lines.append(QStringLiteral("model = ") + v.modelPath);
        lines.append(QStringLiteral("ctx-size = ") + QString::number(v.ctxSize));
        lines.append(QStringLiteral("ngl = ") + QString::number(v.ngl));
        lines.append(QStringLiteral("threads = ") + QString::number(v.threads));
        if (v.loadOnStartup)
            lines.append(QStringLiteral("load-on-startup = 1"));
        if (v.visionEnabled && !v.mmproj.isEmpty())
            lines.append(QStringLiteral("mmproj = ") + v.mmproj);
    } else {
        int s = section.start;
        int e = section.end;
        e = setIniKey(lines, s, e, QStringLiteral("ctx-size"), QString::number(v.ctxSize), false);
        e = setIniKey(lines, s, e, QStringLiteral("ngl"), QString::number(v.ngl), false);
        e = setIniKey(lines, s, e, QStringLiteral("threads"), QString::number(v.threads), false);
        e = setIniKey(lines, s, e, QStringLiteral("load-on-startup"), QStringLiteral("1"),
                      !v.loadOnStartup);
        e = setIniKey(lines, s, e, QStringLiteral("mmproj"), v.mmproj,
                      !(v.visionEnabled && !v.mmproj.isEmpty()));
    }
    if (v.loadOnStartup) {
        static const QRegularExpression header(QStringLiteral("^\\s*\\[([^\\]]+)\\]"));
        static const QRegularExpression losRe(QStringLiteral("^\\s*load-on-startup\\s*="));
        QString cur;
        for (int i = 0; i < lines.size(); ++i) {
            const auto m = header.match(lines.at(i));
            if (m.hasMatch()) {
                cur = m.captured(1);
                continue;
            }
            if (!cur.isEmpty() && cur != v.name && losRe.match(lines.at(i)).hasMatch()) {
                lines.removeAt(i);
                --i;
            }
        }
    }

    QFile cfgFile(configFile);
    if (!cfgFile.open(QIODevice::ReadOnly))
        return fail(QStringLiteral("opencode.json not found."));
    const QByteArray cfgRaw = cfgFile.readAll();
    QJsonParseError parse{};
    const QJsonDocument cfgDoc = QJsonDocument::fromJson(cfgRaw, &parse);
    cfgFile.close();
    if (parse.error != QJsonParseError::NoError || !cfgDoc.isObject())
        return fail(QStringLiteral("opencode.json is not valid JSON."));
    QJsonObject cfg = cfgDoc.object();
    QJsonObject providers = cfg.value(QStringLiteral("providers")).toObject();
    QJsonObject local = providers.value(QStringLiteral("paiesta-local")).toObject();
    const QJsonValue modelsVal = local.value(QStringLiteral("models"));
    if (!cfg.contains(QStringLiteral("providers")) || !providers.contains(QStringLiteral("paiesta-local"))
        || !modelsVal.isObject())
        return fail(QStringLiteral("Paiesta local model provider is missing from opencode.json."));
    QJsonObject catalog = modelsVal.toObject();
    const bool exists = catalog.contains(v.name);
    if (v.isNew) {
        if (exists)
            return fail(QStringLiteral("Model already present in opencode.json: ") + v.name);
        QJsonObject caps;
        caps[QStringLiteral("tools")] = v.toolsCapable;
        caps[QStringLiteral("input")] = (v.visionEnabled && !v.mmproj.isEmpty())
            ? QJsonArray{QStringLiteral("text"), QStringLiteral("image")}
            : QJsonArray{QStringLiteral("text")};
        caps[QStringLiteral("output")] = QJsonArray{QStringLiteral("text")};
        QJsonObject limit;
        limit[QStringLiteral("context")] = v.ctxSize;
        limit[QStringLiteral("output")] = v.outputLimit;
        QJsonObject entry;
        entry[QStringLiteral("name")] = v.name;
        entry[QStringLiteral("capabilities")] = caps;
        entry[QStringLiteral("limit")] = limit;
        catalog[v.name] = entry;
    } else {
        if (!exists)
            return fail(QStringLiteral("Model missing from opencode.json: ") + v.name);
        QJsonObject entry = catalog.value(v.name).toObject();
        QJsonObject caps = entry.value(QStringLiteral("capabilities")).toObject();
        caps[QStringLiteral("tools")] = v.toolsCapable;
        caps[QStringLiteral("input")] = (v.visionEnabled && !v.mmproj.isEmpty())
            ? QJsonArray{QStringLiteral("text"), QStringLiteral("image")}
            : QJsonArray{QStringLiteral("text")};
        entry[QStringLiteral("capabilities")] = caps;
        QJsonObject limit = entry.value(QStringLiteral("limit")).toObject();
        limit[QStringLiteral("context")] = v.ctxSize;
        limit[QStringLiteral("output")] = v.outputLimit;
        entry[QStringLiteral("limit")] = limit;
        catalog[v.name] = entry;
    }
    local[QStringLiteral("models")] = catalog;
    providers[QStringLiteral("paiesta-local")] = local;
    cfg[QStringLiteral("providers")] = providers;

    // Keep the agent default on a validated model.
    QStringList inventory = ModelInventory::validatedIds(rootDir);
    if (v.isNew)
        inventory.append(v.name);
    QString currentId = cfg.value(QStringLiteral("model")).toString();
    if (currentId.startsWith(QStringLiteral("paiesta-local/")))
        currentId = currentId.mid(QStringLiteral("paiesta-local/").size());
    bool validModel = false;
    for (const QString& id : inventory) {
        if (id.compare(currentId, Qt::CaseInsensitive) == 0) {
            validModel = true;
            break;
        }
    }
    if (!validModel)
        cfg[QStringLiteral("model")] = QStringLiteral("paiesta-local/") + v.name;

    const QString batFile = QDir(rootDir).filePath(QStringLiteral("llama-start.bat"));
    if (!QFileInfo::exists(batFile))
        return fail(QStringLiteral("llama-start.bat not found; cannot verify launcher sync."));
    const QByteArray batRaw = readBytes(batFile);
    if (batRaw.isEmpty())
        return fail(QStringLiteral("llama-start.bat not found; cannot verify launcher sync."));
    const QString batText = QString::fromUtf8(batRaw);
    static const QRegularExpression maxRe(QStringLiteral("--models-max\\s+\\d+"));
    if (!maxRe.match(batText).hasMatch())
        return fail(QStringLiteral("llama-start.bat does not contain --models-max; refusing to guess where to write it."));
    const int limit = ModelInventory::modelLimit(rootDir);
    QString batUpdated = batText;
    batUpdated.replace(maxRe, QStringLiteral("--models-max ") + QString::number(limit));

    // Stage 2: everything above succeeded; now write all three, or none.
    const QString iniText = lines.join(QStringLiteral("\r\n")) + QStringLiteral("\r\n");
    ConfigStore store(rootDir);
    ConfigWrite wIni{iniFile, iniText.toUtf8(), false, sha256Of(iniRaw)};
    ConfigWrite wJson{configFile, QJsonDocument(cfg).toJson(QJsonDocument::Indented), true, sha256Of(cfgRaw)};
    ConfigWrite wBat{batFile, batUpdated.toUtf8(), false, sha256Of(batRaw)};
    if (!store.transaction({wIni, wJson, wBat}, error))
        return false;

    if (restartRequired)
        *restartRequired = routerBusy;
    if (routerBusy)
        writePendingRestart(rootDir);
    else
        clearPendingRestart(rootDir);
    syncInstallationSnapshot(rootDir, ModelInventory::validatedIds(rootDir), nullptr);
    return true;
}

bool ModelSettings::setModelLimit(const QString& rootDir, int limit, bool routerBusy,
                                  QString* error, bool postpone, bool* restartRequired)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (limit < 1 || limit > 3)
        return fail(QStringLiteral("Max models must be between 1 and 3."));
    if (routerBusy && !postpone)
        return fail(QStringLiteral("Stop llama Router before changing max models."));
    const QString limitFile = QDir(rootDir).filePath(QStringLiteral("control/model-limit.txt"));
    const QString batFile = QDir(rootDir).filePath(QStringLiteral("llama-start.bat"));
    if (!QFileInfo::exists(batFile))
        return fail(QStringLiteral("llama-start.bat not found; cannot verify launcher sync."));
    const QByteArray batRaw = readBytes(batFile);
    if (batRaw.isEmpty())
        return fail(QStringLiteral("llama-start.bat not found; cannot verify launcher sync."));
    const QString batText = QString::fromUtf8(batRaw);
    static const QRegularExpression maxRe(QStringLiteral("--models-max\\s+\\d+"));
    if (!maxRe.match(batText).hasMatch())
        return fail(QStringLiteral("llama-start.bat does not contain --models-max; refusing to guess where to write it."));
    QString batUpdated = batText;
    batUpdated.replace(maxRe, QStringLiteral("--models-max ") + QString::number(limit));

    QDir(rootDir).mkpath(QStringLiteral("control"));
    ConfigStore store(rootDir);
    ConfigWrite wLimit{limitFile, QByteArray::number(limit), false,
                       QFileInfo::exists(limitFile) ? sha256Of(readBytes(limitFile)) : QString()};
    ConfigWrite wBat{batFile, batUpdated.toUtf8(), false, sha256Of(batRaw)};
    if (!store.transaction({wLimit, wBat}, error))
        return false;
    if (restartRequired)
        *restartRequired = routerBusy;
    if (routerBusy)
        writePendingRestart(rootDir);
    else
        clearPendingRestart(rootDir);
    return true;
}

QString ModelSettings::pendingRestartPath(const QString& rootDir)
{
    return pendingRestartFile(rootDir);
}

bool ModelSettings::remove(const QString& rootDir, const QString& name, bool routerBusy,
                           QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (routerBusy)
        return fail(QStringLiteral("Stop llama Router before changing model settings."));
    const QString iniFile = QDir(rootDir).filePath(QStringLiteral("models/models.ini"));
    const QString configFile = QDir(rootDir).filePath(QStringLiteral("opencode.json"));
    if (!QFileInfo::exists(iniFile))
        return fail(QStringLiteral("models.ini not found."));
    if (!QFileInfo::exists(configFile))
        return fail(QStringLiteral("opencode.json not found."));

    const QByteArray iniRaw = readBytes(iniFile);
    QStringList lines = splitLines(QString::fromUtf8(iniRaw));
    const Section section = findSection(lines, name);
    if (section.start < 0)
        return fail(QStringLiteral("Model not found in models.ini: ") + name);
    for (int i = section.end - 1; i >= section.start; --i)
        lines.removeAt(i);
    if (section.start > 0 && section.start < lines.size()
        && !lines.at(section.start - 1).trimmed().isEmpty()
        && lines.at(section.start).trimmed().startsWith(QLatin1Char('[')))
        lines.insert(section.start, QString());

    QFile cfgFile(configFile);
    if (!cfgFile.open(QIODevice::ReadOnly))
        return fail(QStringLiteral("opencode.json not found."));
    const QByteArray cfgRaw = cfgFile.readAll();
    cfgFile.close();
    QJsonParseError parse{};
    const QJsonDocument cfgDoc = QJsonDocument::fromJson(cfgRaw, &parse);
    if (parse.error != QJsonParseError::NoError || !cfgDoc.isObject())
        return fail(QStringLiteral("opencode.json is not valid JSON."));
    QJsonObject cfg = cfgDoc.object();
    QJsonObject providers = cfg.value(QStringLiteral("providers")).toObject();
    QJsonObject local = providers.value(QStringLiteral("paiesta-local")).toObject();
    QJsonObject catalog = local.value(QStringLiteral("models")).toObject();
    catalog.remove(name);
    local[QStringLiteral("models")] = catalog;
    providers[QStringLiteral("paiesta-local")] = local;
    cfg[QStringLiteral("providers")] = providers;
    if (cfg.value(QStringLiteral("model")).toString() == QStringLiteral("paiesta-local/") + name) {
        QStringList remaining = ModelInventory::validatedIds(rootDir);
        remaining.removeAll(name);
        cfg[QStringLiteral("model")] = remaining.isEmpty()
            ? QString()
            : QStringLiteral("paiesta-local/") + remaining.first();
    }

    const QString iniText = lines.join(QStringLiteral("\r\n")) + QStringLiteral("\r\n");
    ConfigStore store(rootDir);
    ConfigWrite wIni{iniFile, iniText.toUtf8(), false, sha256Of(iniRaw)};
    ConfigWrite wJson{configFile, QJsonDocument(cfg).toJson(QJsonDocument::Indented), true, sha256Of(cfgRaw)};
    if (!store.transaction({wIni, wJson}, error))
        return false;
    syncInstallationSnapshot(rootDir, ModelInventory::validatedIds(rootDir), nullptr);
    return true;
}

bool ModelSettings::setStartupSelection(const QString& rootDir, const QString& nameOrEmpty,
                                        bool routerBusy, QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (routerBusy)
        return fail(QStringLiteral("Stop llama Router before changing model settings."));
    const QString iniFile = QDir(rootDir).filePath(QStringLiteral("models/models.ini"));
    if (!QFileInfo::exists(iniFile))
        return fail(QStringLiteral("models.ini not found."));
    const QByteArray iniRaw = readBytes(iniFile);
    QStringList lines = splitLines(QString::fromUtf8(iniRaw));
    static const QRegularExpression header(QStringLiteral("^\\s*\\[([^\\]]+)\\]"));
    static const QRegularExpression losRe(QStringLiteral("^\\s*load-on-startup\\s*="));
    QString cur;
    for (int i = 0; i < lines.size();) {
        const auto m = header.match(lines.at(i));
        if (m.hasMatch()) {
            cur = m.captured(1);
            ++i;
            continue;
        }
        if (!cur.isEmpty() && cur != QLatin1String("*") && losRe.match(lines.at(i)).hasMatch()) {
            lines.removeAt(i);
            continue;
        }
        ++i;
    }
    if (!nameOrEmpty.isEmpty()) {
        const Section section = findSection(lines, nameOrEmpty);
        if (section.start < 0)
            return fail(QStringLiteral("Model not found in models.ini: ") + nameOrEmpty);
        int insertAt = section.start + 1;
        for (int i = section.start + 1; i < section.end; ++i) {
            if (lines.at(i).trimmed().startsWith(QStringLiteral("model"), Qt::CaseInsensitive)) {
                insertAt = i + 1;
                break;
            }
        }
        lines.insert(insertAt, QStringLiteral("load-on-startup = 1"));
    }
    const QString iniText = lines.join(QStringLiteral("\r\n")) + QStringLiteral("\r\n");
    ConfigStore store(rootDir);
    ConfigWrite wIni{iniFile, iniText.toUtf8(), false, sha256Of(iniRaw)};
    return store.transaction({wIni}, error);
}

bool ModelSettings::setChatModel(const QString& rootDir, const QString& name, bool routerBusy,
                                 QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    if (routerBusy)
        return fail(QStringLiteral("Stop llama Router before changing model settings."));
    const QStringList valid = ModelInventory::validatedIds(rootDir);
    if (!valid.contains(name))
        return fail(QStringLiteral("Model is not a validated local model: ") + name);
    const QString configFile = QDir(rootDir).filePath(QStringLiteral("opencode.json"));
    if (!QFileInfo::exists(configFile))
        return fail(QStringLiteral("opencode.json not found."));
    const QByteArray cfgRaw = readBytes(configFile);
    QJsonParseError parse{};
    const QJsonDocument cfgDoc = QJsonDocument::fromJson(cfgRaw, &parse);
    if (parse.error != QJsonParseError::NoError || !cfgDoc.isObject())
        return fail(QStringLiteral("opencode.json is not valid JSON."));
    QJsonObject cfg = cfgDoc.object();
    cfg[QStringLiteral("model")] = QStringLiteral("paiesta-local/") + name;
    ConfigStore store(rootDir);
    ConfigWrite wJson{configFile, QJsonDocument(cfg).toJson(QJsonDocument::Indented), true, sha256Of(cfgRaw)};
    return store.transaction({wJson}, error);
}

bool ModelSettings::setVision(const QString& rootDir, const QString& name, bool enabled,
                              const QString& mmprojPath, bool routerBusy,
                              QString* error, bool postpone, bool* restartRequired)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    QString localError;
    ModelSettingsValues v = current(rootDir, name, &localError);
    if (!localError.isEmpty())
        return fail(localError);
    if (enabled) {
        const QString path = mmprojPath.isEmpty() ? v.mmproj : mmprojPath;
        if (path.isEmpty() || !QFileInfo(path).isFile())
            return fail(QStringLiteral("Vision file not found; download the mmproj first."));
        v.mmproj = path;
        v.visionEnabled = true;
    } else {
        v.visionEnabled = false;
    }
    return save(rootDir, v, routerBusy, error, postpone, restartRequired);
}

ModelVisionInfo ModelSettings::vision(const QString& rootDir, const QString& name)
{
    ModelVisionInfo info;
    const ModelSettingsValues v = current(rootDir, name);
    const QString declared = v.mmproj;
    QJsonObject entry;
    bool haveEntry = false;
    QFile compat(QDir(rootDir).filePath(QStringLiteral("models/model-compatibility.json")));
    if (compat.open(QIODevice::ReadOnly)) {
        const QJsonDocument doc = QJsonDocument::fromJson(compat.readAll());
        const QJsonObject models = doc.object().value(QStringLiteral("models")).toObject();
        if (models.contains(name)) {
            entry = models.value(name).toObject();
            haveEntry = true;
        }
        compat.close();
    }
    QString expected;
    if (haveEntry) {
        info.capable = entry.value(QStringLiteral("vision")).toBool();
        expected = entry.value(QStringLiteral("mmproj")).toString();
        info.repo = entry.value(QStringLiteral("repo")).toString();
    }
    const QString modelsDir = QDir(rootDir).filePath(QStringLiteral("models"));
    expected.replace(QStringLiteral("__PAYESTA_MODELS___JSON"), modelsDir);
    expected.replace(QStringLiteral("__PAYESTA_MODELS__"), modelsDir);
    info.expected = expected;
    info.mmproj = declared.isEmpty() ? expected : declared;
    if (!declared.isEmpty() && QFileInfo(declared).isFile())
        info.status = QStringLiteral("enabled");
    else if (!declared.isEmpty())
        info.status = QStringLiteral("missing");
    else if (info.capable && !expected.isEmpty() && QFileInfo(expected).isFile())
        info.status = QStringLiteral("disabled");
    else if (info.capable)
        info.status = QStringLiteral("not_downloaded");
    else
        info.status = QStringLiteral("not_supported");
    return info;
}

bool ModelSettings::syncInstallationSnapshot(const QString& rootDir, const QStringList& inventory,
                                             QString* error)
{
    const QString file = QDir(rootDir).filePath(QStringLiteral("installation.json"));
    QJsonObject cfg;
    bool loaded = false;
    QFile f(file);
    if (f.open(QIODevice::ReadOnly)) {
        const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
        if (doc.isObject()) {
            cfg = doc.object();
            loaded = true;
        }
        f.close();
    }
    if (!loaded) {
        QString version;
        QFile vf(QDir(rootDir).filePath(QStringLiteral("VERSION")));
        if (vf.open(QIODevice::ReadOnly)) {
            version = QString::fromUtf8(vf.readAll()).trimmed();
            vf.close();
        }
        if (version.isEmpty())
            version = QStringLiteral("2.1.1");
        cfg[QStringLiteral("version")] = version;
        cfg[QStringLiteral("available_models")] = QJsonArray();
    }
    QJsonArray arr;
    for (const QString& id : inventory)
        arr.append(id);
    cfg[QStringLiteral("available_models")] = arr;

    ConfigStore store(rootDir);
    ConfigWrite w{file, QJsonDocument(cfg).toJson(QJsonDocument::Indented), true};
    return store.transaction({w}, error);
}
