#include "ToolPackages.h"

#include "ConfigStore.h"

#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

namespace {

constexpr int kSupportedContract = 1;

QByteArray readBytes(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return {};
    return f.readAll();
}

QJsonObject readJson(const QString& path)
{
    const QByteArray bytes = readBytes(path);
    const QJsonDocument doc = QJsonDocument::fromJson(bytes);
    return doc.isObject() ? doc.object() : QJsonObject();
}

QString sha256(const QByteArray& bytes)
{
    return QString::fromLatin1(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex());
}

bool writeJson(const QString& rootDir, const QString& path, const QJsonObject& obj, QString* error)
{
    QDir(rootDir).mkpath(QStringLiteral("control"));
    ConfigWrite w;
    w.path = path;
    w.content = QJsonDocument(obj).toJson(QJsonDocument::Indented);
    w.validateJson = true;
    if (QFileInfo::exists(path))
        w.expectedSha256 = sha256(readBytes(path));
    ConfigStore store(rootDir);
    return store.transaction({w}, error);
}

QString statePath(const QString& rootDir)
{
    return QDir(rootDir).filePath(QStringLiteral("control/tool-packages.json"));
}

QJsonObject state(const QString& rootDir)
{
    return readJson(statePath(rootDir));
}

QStringList managedServers()
{
    return {QStringLiteral("general-tools"), QStringLiteral("qad-memory"),
            QStringLiteral("office-documents"), QStringLiteral("searxng-search"),
            QStringLiteral("user-documents"), QStringLiteral("paiesta-scheduler"),
            QStringLiteral("mizito")};
}

} // namespace

QVector<ToolPackageManifest> ToolPackages::manifests(const QString& rootDir)
{
    QVector<ToolPackageManifest> out;
    const QDir base(QDir(rootDir).filePath(QStringLiteral("tool-packages")));
    if (!base.exists())
        return out;
    const QFileInfoList dirs = base.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name);
    for (const QFileInfo& dir : dirs) {
        const QString manifestPath = QDir(dir.absoluteFilePath()).filePath(QStringLiteral("manifest.json"));
        if (!QFileInfo::exists(manifestPath))
            continue;
        const QJsonObject obj = readJson(manifestPath);
        ToolPackageManifest m;
        m.path = dir.absoluteFilePath();
        m.id = obj.value(QStringLiteral("package_id")).toString();
        m.contractVersion = obj.value(QStringLiteral("contract_version")).toInt(0);
        const QJsonObject labels = obj.value(QStringLiteral("labels")).toObject();
        m.labelEn = labels.value(QStringLiteral("en")).toString();
        m.labelFa = labels.value(QStringLiteral("fa")).toString();
        const QJsonObject mcp = obj.value(QStringLiteral("mcp")).toObject();
        m.entry = mcp.value(QStringLiteral("entry")).toString();
        for (const QJsonValue& v : obj.value(QStringLiteral("dependencies")).toArray())
            m.dependencies << v.toString();
        const QJsonObject perms = obj.value(QStringLiteral("permissions")).toObject();
        m.permissionRead = perms.value(QStringLiteral("read")).toBool(false);
        m.permissionWrite = perms.value(QStringLiteral("write")).toBool(false);
        m.permissionOutbound = perms.value(QStringLiteral("outbound")).toBool(false);
        m.network = obj.value(QStringLiteral("network")).toBool(false);
        m.timeoutSeconds = obj.value(QStringLiteral("timeout_seconds")).toInt(0);
        m.healthCheck = obj.value(QStringLiteral("health_check")).toString();
        m.disableBehavior = obj.value(QStringLiteral("disable_behavior")).toString();
        if (m.contractVersion != kSupportedContract) {
            m.error = QStringLiteral("Unsupported tool package contract version: %1 (supported: %2)")
                          .arg(m.contractVersion).arg(kSupportedContract);
        } else if (m.id.isEmpty() || m.entry.isEmpty()) {
            m.error = QStringLiteral("Manifest is missing package_id or mcp.entry");
        } else if (!QFileInfo::exists(QDir(dir.absoluteFilePath()).filePath(m.entry))) {
            m.error = QStringLiteral("MCP entry point not found: %1").arg(m.entry);
        } else {
            m.valid = true;
        }
        out.append(m);
    }
    return out;
}

QVector<ToolProfile> ToolPackages::profiles()
{
    return {
        {QStringLiteral("chat-only"), QStringLiteral("Chat only"), QStringLiteral("فقط گفتگو"), {}},
        {QStringLiteral("documents-ocr"), QStringLiteral("Documents and OCR"),
         QStringLiteral("اسناد و OCR"),
         {QStringLiteral("office-documents"), QStringLiteral("user-documents")}},
        {QStringLiteral("web-research"), QStringLiteral("Web research"),
         QStringLiteral("پژوهش وب"), {QStringLiteral("searxng-search")}},
        {QStringLiteral("qad-scheduling"), QStringLiteral("QAD memory and scheduling"),
         QStringLiteral("حافظهٔ QAD و زمان‌بندی"),
         {QStringLiteral("general-tools"), QStringLiteral("qad-memory"),
          QStringLiteral("paiesta-scheduler")}},
        {QStringLiteral("mizito"), QStringLiteral("Mizito"), QStringLiteral("میزیتو"),
         {QStringLiteral("mizito")}},
    };
}

QStringList ToolPackages::profileServers(const QString& profileId)
{
    for (const ToolProfile& p : profiles()) {
        if (p.id == profileId)
            return p.servers;
    }
    return {};
}

bool ToolPackages::applyProfile(const QString& rootDir, const QString& profileId, QString* error)
{
    QDir(rootDir).mkpath(QStringLiteral("control"));
    bool found = false;
    const QStringList selected = profileServers(profileId);
    for (const ToolProfile& p : profiles()) {
        if (p.id == profileId) {
            found = true;
            break;
        }
    }
    if (!found) {
        if (error)
            *error = QStringLiteral("Unknown tool profile: %1").arg(profileId);
        return false;
    }
    const QString cfgPath = QDir(rootDir).filePath(QStringLiteral("opencode.json"));
    const QByteArray raw = readBytes(cfgPath);
    const QJsonDocument doc = QJsonDocument::fromJson(raw);
    if (!doc.isObject()) {
        if (error)
            *error = QStringLiteral("opencode.json is missing or invalid");
        return false;
    }
    QJsonObject cfg = doc.object();
    QJsonObject mcp = cfg.value(QStringLiteral("mcp")).toObject();
    QJsonObject servers = mcp.value(QStringLiteral("servers")).toObject();
    for (const QString& name : managedServers()) {
        if (!servers.contains(name))
            continue;
        QJsonObject s = servers.value(name).toObject();
        s[QStringLiteral("disabled")] = !selected.contains(name);
        servers[name] = s;
    }
    mcp[QStringLiteral("servers")] = servers;
    cfg[QStringLiteral("mcp")] = mcp;

    QJsonObject st = state(rootDir);
    st[QStringLiteral("profile")] = profileId;
    st[QStringLiteral("enabled_servers")] = QJsonArray::fromStringList(selected);
    ConfigWrite cfgWrite;
    cfgWrite.path = cfgPath;
    cfgWrite.content = QJsonDocument(cfg).toJson(QJsonDocument::Indented);
    cfgWrite.validateJson = true;
    cfgWrite.expectedSha256 = sha256(raw);
    ConfigWrite stateWrite;
    stateWrite.path = statePath(rootDir);
    stateWrite.content = QJsonDocument(st).toJson(QJsonDocument::Indented);
    stateWrite.validateJson = true;
    if (QFileInfo::exists(stateWrite.path))
        stateWrite.expectedSha256 = sha256(readBytes(stateWrite.path));
    ConfigStore store(rootDir);
    return store.transaction({cfgWrite, stateWrite}, error);
}

bool ToolPackages::setEnabled(const QString& rootDir, const QString& packageId, bool enabled,
                              QString* error)
{
    QJsonObject st = state(rootDir);
    QJsonObject packages = st.value(QStringLiteral("packages")).toObject();
    QJsonObject entry = packages.value(packageId).toObject();
    entry[QStringLiteral("enabled")] = enabled;
    packages[packageId] = entry;
    st[QStringLiteral("packages")] = packages;
    return writeJson(rootDir, statePath(rootDir), st, error);
}

bool ToolPackages::isEnabled(const QString& rootDir, const QString& packageId)
{
    return state(rootDir).value(QStringLiteral("packages")).toObject()
        .value(packageId).toObject().value(QStringLiteral("enabled")).toBool(false);
}

bool ToolPackages::authorize(const ToolPackageManifest& manifest, const QString& action,
                             QString* reason)
{
    if (!manifest.valid) {
        if (reason)
            *reason = manifest.error;
        return false;
    }
    if (action == QLatin1String("read"))
        return manifest.permissionRead;
    if (action == QLatin1String("write")) {
        if (manifest.permissionWrite)
            return true;
        if (reason)
            *reason = QStringLiteral("Write permission denied for package %1").arg(manifest.id);
        return false;
    }
    if (action == QLatin1String("outbound")) {
        if (manifest.permissionOutbound && manifest.network)
            return true;
        if (reason)
            *reason = QStringLiteral("Outbound network permission denied for package %1").arg(manifest.id);
        return false;
    }
    if (reason)
        *reason = QStringLiteral("Unknown action: %1").arg(action);
    return false;
}

bool ToolPackages::recordOperation(const QString& rootDir, const QString& opId,
                                   const QString& packageId, const QString& action,
                                   const QString& outcome, QString* error)
{
    const QString path = QDir(rootDir).filePath(QStringLiteral("control/tool-operations.jsonl"));
    QDir().mkpath(QFileInfo(path).absolutePath());
    QFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Append | QIODevice::Text)) {
        if (error)
            *error = QStringLiteral("Cannot append tool operation log");
        return false;
    }
    QJsonObject line;
    line[QStringLiteral("op_id")] = opId;
    line[QStringLiteral("package_id")] = packageId;
    line[QStringLiteral("action")] = action;
    line[QStringLiteral("outcome")] = outcome;
    line[QStringLiteral("time_utc")] = QDateTime::currentDateTimeUtc().toString(Qt::ISODate);
    f.write(QJsonDocument(line).toJson(QJsonDocument::Compact));
    f.write("\n");
    f.close();
    return true;
}
