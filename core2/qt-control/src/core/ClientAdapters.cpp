#include "ClientAdapters.h"

#include "ConfigStore.h"
#include "PreferencesCatalog.h"

#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

namespace {

QJsonObject readJson(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return {};
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
    return doc.isObject() ? doc.object() : QJsonObject();
}

QByteArray readBytes(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return {};
    return f.readAll();
}

QString sha256(const QByteArray& bytes)
{
    return QString::fromLatin1(QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex());
}

QString statePath(const QString& rootDir)
{
    return QDir(rootDir).filePath(QStringLiteral("control/client-adapters.json"));
}

QString verificationPath(const QString& rootDir)
{
    return QDir(rootDir).filePath(QStringLiteral("control/client-verification.json"));
}

bool writeJson(const QString& rootDir, const QString& path, const QJsonObject& obj, QString* error)
{
    QDir(rootDir).mkpath(QStringLiteral("control"));
    const QByteArray bytes = QJsonDocument(obj).toJson(QJsonDocument::Indented);
    ConfigWrite w;
    w.path = path;
    w.content = bytes;
    w.validateJson = true;
    if (QFileInfo::exists(path))
        w.expectedSha256 = sha256(readBytes(path));
    ConfigStore store(rootDir);
    return store.transaction({w}, error);
}

QJsonObject provider(const QString& rootDir)
{
    return readJson(QDir(rootDir).filePath(QStringLiteral("opencode.json")))
        .value(QStringLiteral("providers")).toObject()
        .value(QStringLiteral("paiesta-local")).toObject();
}

QString configuredModel(const QString& rootDir)
{
    const QString value = readJson(QDir(rootDir).filePath(QStringLiteral("opencode.json")))
                              .value(QStringLiteral("model")).toString();
    const int slash = value.indexOf(QLatin1Char('/'));
    return slash >= 0 ? value.mid(slash + 1) : value;
}

QString endpointFor(const QString& rootDir)
{
    const QString base = provider(rootDir).value(QStringLiteral("settings")).toObject()
                             .value(QStringLiteral("baseURL")).toString();
    return base.isEmpty() ? QStringLiteral("http://127.0.0.1:9931/v1") : base;
}

QString agentMode(const QString& rootDir)
{
    return PreferencesCatalog::agentMode(rootDir);
}

QJsonObject adapterState(const QString& rootDir)
{
    return readJson(statePath(rootDir));
}

bool adapterEnabled(const QString& rootDir, const QString& id, bool defaultValue)
{
    const QJsonObject state = adapterState(rootDir);
    const QJsonObject entry = state.value(QStringLiteral("adapters")).toObject()
                                  .value(id).toObject();
    if (entry.contains(QStringLiteral("enabled")))
        return entry.value(QStringLiteral("enabled")).toBool();
    return defaultValue;
}

bool knownId(const QString& id)
{
    return id == QLatin1String("opencode-desktop") || id == QLatin1String("opencode-web")
           || id == QLatin1String("generic-local-api");
}

QString normalizeState(const QJsonValue& value)
{
    const QString s = value.toString();
    if (s == QLatin1String("verified") || s == QLatin1String("failed"))
        return s;
    return QStringLiteral("untested");
}

} // namespace

QVector<ClientAdapterInfo> ClientAdapters::list(const QString& rootDir)
{
    const bool hasConfig = QFileInfo::exists(QDir(rootDir).filePath(QStringLiteral("opencode.json")));
    const bool hasProvider = !provider(rootDir).isEmpty();
    const QString mode = agentMode(rootDir);
    const QString endpoint = endpointFor(rootDir);
    const QString model = configuredModel(rootDir);

    QVector<ClientAdapterInfo> out;
    ClientAdapterInfo desktop;
    desktop.id = QStringLiteral("opencode-desktop");
    desktop.label = QStringLiteral("OpenCode Desktop");
    desktop.kind = QStringLiteral("opencode");
    desktop.detected = hasConfig;
    desktop.enabled = adapterEnabled(rootDir, desktop.id, true);
    desktop.status = !hasConfig ? QStringLiteral("not-detected")
                                : (mode == QLatin1String("Desktop") ? QStringLiteral("configured")
                                                                    : QStringLiteral("available"));
    desktop.endpoint = endpoint;
    desktop.modelId = model;
    if (!hasProvider)
        desktop.error = QStringLiteral("Paiesta-managed provider is missing from opencode.json");
    out.append(desktop);

    ClientAdapterInfo web = desktop;
    web.id = QStringLiteral("opencode-web");
    web.label = QStringLiteral("OpenCode Web");
    web.detected = hasConfig;
    web.enabled = adapterEnabled(rootDir, web.id, true);
    web.status = !hasConfig ? QStringLiteral("not-detected")
                            : (mode == QLatin1String("Web") ? QStringLiteral("configured")
                                                            : QStringLiteral("available"));
    out.append(web);

    ClientAdapterInfo generic;
    generic.id = QStringLiteral("generic-local-api");
    generic.label = QStringLiteral("Generic local API");
    generic.kind = QStringLiteral("openai-compatible");
    generic.detected = hasConfig && hasProvider;
    generic.enabled = adapterEnabled(rootDir, generic.id, false);
    generic.status = generic.detected ? QStringLiteral("available") : QStringLiteral("not-detected");
    generic.endpoint = endpoint;
    generic.modelId = model;
    if (!hasProvider)
        generic.error = QStringLiteral("Paiesta-managed provider is missing from opencode.json");
    out.append(generic);
    return out;
}

QString ClientAdapters::integrationDiagnostics(const QString& rootDir)
{
    const QJsonObject state = readJson(
        QDir(rootDir).filePath(QStringLiteral("data/adapters.json")));
    const QJsonObject adapters = state.value(QStringLiteral("adapters")).toObject();
    QStringList parts;
    for (const QString& id : adapters.keys()) {
        const QJsonObject entry = adapters.value(id).toObject();
        const bool connected = entry.value(QStringLiteral("connected")).toBool(false);
        const bool enabled = entry.value(QStringLiteral("enabled")).toBool(false);
        parts << QStringLiteral("%1=%2/%3").arg(
            id, connected ? QStringLiteral("connected") : QStringLiteral("disconnected"),
            enabled ? QStringLiteral("enabled") : QStringLiteral("disabled"));
    }
    if (parts.isEmpty())
        parts << QStringLiteral("no adapter state yet");
    return parts.join(QStringLiteral(", ")) + QStringLiteral(" | Core API: http://127.0.0.1:8892");
}

bool ClientAdapters::connect(const QString& rootDir, const QString& id, QString* error)
{
    if (!knownId(id)) {
        if (error)
            *error = QStringLiteral("Unknown client adapter");
        return false;
    }
    if (provider(rootDir).isEmpty()) {
        if (error)
            *error = QStringLiteral("Paiesta-managed provider is missing from opencode.json");
        return false;
    }
    QJsonObject state = adapterState(rootDir);
    QJsonObject adapters = state.value(QStringLiteral("adapters")).toObject();
    QJsonObject entry = adapters.value(id).toObject();
    entry[QStringLiteral("enabled")] = true;
    entry[QStringLiteral("managed")] = true;
    entry[QStringLiteral("endpoint")] = endpointFor(rootDir);
    entry[QStringLiteral("model")] = configuredModel(rootDir);
    adapters[id] = entry;
    state[QStringLiteral("adapters")] = adapters;
    return writeJson(rootDir, statePath(rootDir), state, error);
}

bool ClientAdapters::disconnect(const QString& rootDir, const QString& id, QString* error)
{
    if (!knownId(id)) {
        if (error)
            *error = QStringLiteral("Unknown client adapter");
        return false;
    }
    QJsonObject state = adapterState(rootDir);
    QJsonObject adapters = state.value(QStringLiteral("adapters")).toObject();
    QJsonObject entry = adapters.value(id).toObject();
    entry[QStringLiteral("enabled")] = false;
    entry[QStringLiteral("managed")] = true;
    adapters[id] = entry;
    state[QStringLiteral("adapters")] = adapters;
    return writeJson(rootDir, statePath(rootDir), state, error);
}

bool ClientAdapters::validate(const QString& rootDir, const QString& id, QString* error)
{
    if (!knownId(id)) {
        if (error)
            *error = QStringLiteral("Unknown client adapter");
        return false;
    }
    const QJsonObject cfg = readJson(QDir(rootDir).filePath(QStringLiteral("opencode.json")));
    if (cfg.isEmpty()) {
        if (error)
            *error = QStringLiteral("opencode.json is missing or invalid");
        return false;
    }
    const QJsonObject p = provider(rootDir);
    if (p.isEmpty()) {
        if (error)
            *error = QStringLiteral("Paiesta-managed provider is missing from opencode.json");
        return false;
    }
    const QString model = configuredModel(rootDir);
    if (model.isEmpty()) {
        if (error)
            *error = QStringLiteral("No chat model is configured");
        return false;
    }
    const QJsonObject models = p.value(QStringLiteral("models")).toObject();
    if (!models.contains(model)) {
        if (error)
            *error = QStringLiteral("Configured model is not in the Paiesta-managed catalog");
        return false;
    }
    const QString endpoint = endpointFor(rootDir);
    if (!endpoint.startsWith(QStringLiteral("http://127.0.0.1:"))
        && !endpoint.startsWith(QStringLiteral("http://localhost:"))) {
        if (error)
            *error = QStringLiteral("Managed endpoint must be loopback-only");
        return false;
    }
    return true;
}

QString ClientAdapters::preview(const QString& rootDir, const QString& id)
{
    QJsonObject out;
    out[QStringLiteral("id")] = id;
    out[QStringLiteral("endpoint")] = endpointFor(rootDir);
    out[QStringLiteral("model")] = configuredModel(rootDir);
    out[QStringLiteral("managed_entries")] = QJsonArray{QStringLiteral("providers.paiesta-local")};
    out[QStringLiteral("provider_name")] = provider(rootDir).value(QStringLiteral("name")).toString();
    QString error;
    out[QStringLiteral("valid")] = validate(rootDir, id, &error);
    out[QStringLiteral("error")] = error;
    return QString::fromUtf8(QJsonDocument(out).toJson(QJsonDocument::Indented));
}

QString ClientAdapters::fingerprint(const QString& rootDir, const QString& id)
{
    QByteArray material;
    material += id.toUtf8();
    material += '\n';
    material += configuredModel(rootDir).toUtf8();
    material += '\n';
    material += QJsonDocument(provider(rootDir)).toJson(QJsonDocument::Compact);
    material += '\n';
    material += PreferencesCatalog::runtimeVersion(rootDir).toUtf8();
    material += '\n';
    material += agentMode(rootDir).toUtf8();
    return sha256(material);
}

ClientVerification ClientAdapters::verification(const QString& rootDir, const QString& id)
{
    ClientVerification out;
    out.fingerprint = fingerprint(rootDir, id);
    const QJsonObject all = readJson(verificationPath(rootDir));
    const QJsonObject entry = all.value(QStringLiteral("clients")).toObject()
                                  .value(id).toObject();
    if (entry.isEmpty())
        return out;
    if (entry.value(QStringLiteral("fingerprint")).toString() != out.fingerprint) {
        out.stale = true;
        return out;
    }
    out.endpointState = normalizeState(entry.value(QStringLiteral("endpoint")));
    out.persianResponse = normalizeState(entry.value(QStringLiteral("persian_response")));
    out.streaming = normalizeState(entry.value(QStringLiteral("streaming")));
    out.toolInvocation = normalizeState(entry.value(QStringLiteral("tool_invocation")));
    out.resultDelivery = normalizeState(entry.value(QStringLiteral("result_delivery")));
    return out;
}

bool ClientAdapters::recordVerification(const QString& rootDir, const QString& id,
                                        const QJsonObject& results, QString* error)
{
    if (!knownId(id)) {
        if (error)
            *error = QStringLiteral("Unknown client adapter");
        return false;
    }
    QJsonObject all = readJson(verificationPath(rootDir));
    QJsonObject clients = all.value(QStringLiteral("clients")).toObject();
    QJsonObject entry;
    entry[QStringLiteral("fingerprint")] = fingerprint(rootDir, id);
    entry[QStringLiteral("endpoint")] = normalizeState(results.value(QStringLiteral("endpoint")));
    entry[QStringLiteral("persian_response")] = normalizeState(results.value(QStringLiteral("persian_response")));
    entry[QStringLiteral("streaming")] = normalizeState(results.value(QStringLiteral("streaming")));
    entry[QStringLiteral("tool_invocation")] = normalizeState(results.value(QStringLiteral("tool_invocation")));
    entry[QStringLiteral("result_delivery")] = normalizeState(results.value(QStringLiteral("result_delivery")));
    clients[id] = entry;
    all[QStringLiteral("clients")] = clients;
    return writeJson(rootDir, verificationPath(rootDir), all, error);
}
