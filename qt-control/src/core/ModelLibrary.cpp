#include "ModelLibrary.h"

#include "ModelInventory.h"
#include "ModelSettings.h"
#include "TelemetrySampler.h"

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

constexpr double kGiB = 1024.0 * 1024.0 * 1024.0;

QJsonObject readJson(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return {};
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
    return doc.isObject() ? doc.object() : QJsonObject();
}

bool writeJsonAtomic(const QString& path, const QJsonObject& obj)
{
    QDir().mkpath(QFileInfo(path).absolutePath());
    QSaveFile f(path);
    if (!f.open(QIODevice::WriteOnly))
        return false;
    f.write(QJsonDocument(obj).toJson(QJsonDocument::Indented));
    return f.commit();
}

QString driveRootFor(const QString& path)
{
    if (path.size() >= 2 && path.at(1) == QLatin1Char(':'))
        return path.left(2) + QStringLiteral("/");
    return {};
}

QString ownershipFor(const QString& rootDir, const QString& path)
{
    return ModelLibrary::isManagedPath(rootDir, path) ? QStringLiteral("managed")
                                                      : QStringLiteral("external");
}

} // namespace

QString ModelLibrary::libraryPath(const QString& rootDir)
{
    return QDir(rootDir).filePath(QStringLiteral("models/library.json"));
}

QString ModelLibrary::familyFromName(const QString& fileName)
{
    const QString lower = QFileInfo(fileName).fileName().toLower();
    static const QVector<QPair<QString, QString>> families = {
        {QStringLiteral("deepseek"), QStringLiteral("DeepSeek")},
        {QStringLiteral("qwen"), QStringLiteral("Qwen")},
        {QStringLiteral("gemma"), QStringLiteral("Gemma")},
        {QStringLiteral("llama"), QStringLiteral("Llama")},
        {QStringLiteral("mistral"), QStringLiteral("Mistral")},
        {QStringLiteral("phi"), QStringLiteral("Phi")},
        {QStringLiteral("granite"), QStringLiteral("Granite")},
    };
    for (const auto& f : families) {
        if (lower.contains(f.first))
            return f.second;
    }
    return QStringLiteral("unknown");
}

QString ModelLibrary::sha256File(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return {};
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if (!hash.addData(&f))
        return {};
    return QString::fromLatin1(hash.result().toHex());
}

bool ModelLibrary::isManagedPath(const QString& rootDir, const QString& path)
{
    if (path.trimmed().isEmpty())
        return false;
    const QString modelsDir = QDir::cleanPath(QDir(rootDir).absoluteFilePath(QStringLiteral("models")));
    const QString abs = QDir::cleanPath(QFileInfo(path).absoluteFilePath());
    const QString prefix = modelsDir + QLatin1Char('/');
    return abs.startsWith(prefix, Qt::CaseInsensitive);
}

QVector<ModelRecord> ModelLibrary::scan(const QString& rootDir, bool computeChecksums)
{
    const QJsonObject index = readJson(libraryPath(rootDir));
    const QJsonObject cachedModels = index.value(QStringLiteral("models")).toObject();
    QJsonObject updatedModels;
    QVector<ModelRecord> out;

    const QVector<ModelEntry> entries = ModelInventory::scan(rootDir);
    for (const ModelEntry& e : entries) {
        ModelRecord r;
        r.id = e.id;
        r.path = e.path;
        r.quantization = e.quant;
        r.contextSize = e.contextSize;
        r.gpuLayers = e.gpuLayers;
        r.threads = e.threads;
        r.loadOnStartup = e.loadOnStartup;
        r.toolsCapable = e.toolsCapable;
        r.family = familyFromName(e.path);
        r.ownership = ownershipFor(rootDir, e.path);
        r.capabilities << QStringLiteral("text");
        if (e.toolsCapable)
            r.capabilities << QStringLiteral("tools");

        if (e.path.trimmed().isEmpty()) {
            r.availabilityReason = QStringLiteral("no-path");
        } else {
            const QString driveRoot = driveRootFor(e.path);
            const QFileInfo fi(e.path);
            if (!driveRoot.isEmpty() && !QDir(driveRoot).exists()) {
                r.availabilityReason = QStringLiteral("drive-unavailable");
            } else if (!fi.isFile()) {
                r.availabilityReason = QStringLiteral("file-missing");
            } else {
                r.available = true;
                r.sizeBytes = fi.size();
                r.modifiedMs = fi.lastModified().toMSecsSinceEpoch();
            }
        }

        const QJsonObject cached = cachedModels.value(e.id).toObject();
        r.displayName = cached.value(QStringLiteral("display_name")).toString(e.id);
        r.sourceRevision = cached.value(QStringLiteral("source_revision")).toString();
        const bool cacheMatches = r.available
            && cached.value(QStringLiteral("path")).toString() == r.path
            && static_cast<qint64>(cached.value(QStringLiteral("size")).toDouble()) == r.sizeBytes
            && static_cast<qint64>(cached.value(QStringLiteral("mtime")).toDouble()) == r.modifiedMs;
        if (cacheMatches)
            r.sha256 = cached.value(QStringLiteral("sha256")).toString();
        // Reinspect changed files only: hash only when the file is new/changed
        // and the caller asked for checksums.
        if (r.available && computeChecksums && r.sha256.isEmpty())
            r.sha256 = sha256File(r.path);

        QJsonObject c;
        c[QStringLiteral("path")] = r.path;
        c[QStringLiteral("size")] = static_cast<double>(r.sizeBytes);
        c[QStringLiteral("mtime")] = static_cast<double>(r.modifiedMs);
        c[QStringLiteral("sha256")] = r.sha256;
        c[QStringLiteral("source_revision")] = r.sourceRevision;
        c[QStringLiteral("ownership")] = r.ownership;
        c[QStringLiteral("display_name")] = r.displayName;
        updatedModels[e.id] = c;
        out.append(r);
    }

    QJsonObject next;
    next[QStringLiteral("version")] = 1;
    next[QStringLiteral("models")] = updatedModels;
    writeJsonAtomic(libraryPath(rootDir), next);
    return out;
}

ModelRecord ModelLibrary::find(const QString& rootDir, const QString& id)
{
    const QVector<ModelRecord> records = scan(rootDir, false);
    for (const ModelRecord& r : records) {
        if (r.id == id)
            return r;
    }
    return {};
}

QVector<ModelRecommendation> ModelLibrary::recommendations(const QString& rootDir)
{
    const QJsonObject hardware = readJson(QDir(rootDir).filePath(QStringLiteral("models/hardware.json")));
    const QJsonObject detected = hardware.value(QStringLiteral("detected")).toObject();
    const double ramFree = detected.value(QStringLiteral("ram_free_gib")).toDouble(0.0);
    const double diskFree = detected.value(QStringLiteral("disk_free_gib")).toDouble(0.0);
    const double availableGiB = ramFree; // system RAM only; shared GPU memory is never added

    struct Candidate {
        const char* tier;
        const char* id;
        const char* file;
        qint64 weights;
    };
    static const Candidate candidates[] = {
        {"low-memory", "DeepSeek-R1-Distill-Qwen-1.5B", "DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf", 1090000000LL},
        {"balanced", "Qwen2.5-3B-Instruct", "Qwen2.5-3B-Instruct-Q4_K_M.gguf", 1929903264LL},
        {"tool-oriented", "Qwen2.5-7B-Instruct", "Qwen2.5-7B-Instruct-Q4_K_M.gguf", 4683074240LL},
    };

    QVector<ModelRecommendation> out;
    for (const Candidate& c : candidates) {
        ModelRecommendation r;
        r.tier = QString::fromLatin1(c.tier);
        r.modelId = QString::fromLatin1(c.id);
        r.fileName = QString::fromLatin1(c.file);
        r.weightsBytes = c.weights;
        // Provisional estimates (roadmap 8.3 worked example): 8K context.
        const double kvGiB = c.weights <= 2.0 * kGiB ? 0.5 : (c.weights <= 5.0 * kGiB ? 1.0 : 2.0);
        const double overheadGiB = c.weights <= 2.0 * kGiB ? 0.4 : (c.weights <= 5.0 * kGiB ? 0.5 : 0.8);
        const double headroomGiB = 0.5;
        r.kvCacheBytes = static_cast<qint64>(kvGiB * kGiB);
        r.overheadBytes = static_cast<qint64>(overheadGiB * kGiB);
        r.headroomBytes = static_cast<qint64>(headroomGiB * kGiB);
        r.totalBytes = r.weightsBytes + r.kvCacheBytes + r.overheadBytes + r.headroomBytes;
        const bool ramOk = availableGiB > 0.0 && availableGiB * kGiB >= r.totalBytes;
        const bool diskOk = diskFree <= 0.0 || diskFree * kGiB >= r.weightsBytes * 1.2;
        r.fits = ramOk && diskOk;
        r.limitingResource = !diskOk ? QStringLiteral("disk") : QStringLiteral("system RAM");
        r.needsTesting = !r.fits || availableGiB <= 0.0
                         || availableGiB * kGiB < r.totalBytes * 1.15;
        r.rationale = QStringLiteral("%1 GiB weights + %2 GiB KV cache + %3 GiB overhead + %4 GiB headroom = %5 GiB of %6 GiB free system RAM")
                          .arg(r.weightsBytes / kGiB, 0, 'f', 2)
                          .arg(r.kvCacheBytes / kGiB, 0, 'f', 2)
                          .arg(r.overheadBytes / kGiB, 0, 'f', 2)
                          .arg(r.headroomBytes / kGiB, 0, 'f', 2)
                          .arg(r.totalBytes / kGiB, 0, 'f', 2)
                          .arg(availableGiB, 0, 'f', 2);
        if (!r.fits) {
            if (!ramOk) {
                const double missing = (r.totalBytes - availableGiB * kGiB) / kGiB;
                r.rationale += QStringLiteral("; does not fit (needs %1 GiB more; do not recommend)")
                                   .arg(missing, 0, 'f', 2);
            } else {
                const double missingDisk = (r.weightsBytes * 1.2 / kGiB) - diskFree;
                r.rationale += QStringLiteral("; insufficient disk space (needs %1 GiB more; do not recommend)")
                                   .arg(missingDisk, 0, 'f', 2);
            }
        }
        out.append(r);
    }
    return out;
}

PressureAdvice ModelLibrary::pressureAdvice(const QString& rootDir, const QString& id)
{
    PressureAdvice advice;
    const ModelRecord record = find(rootDir, id);
    const QJsonObject hardware = readJson(QDir(rootDir).filePath(QStringLiteral("models/hardware.json")));
    const QJsonObject detected = hardware.value(QStringLiteral("detected")).toObject();
    double availableGiB = detected.value(QStringLiteral("ram_free_gib")).toDouble(0.0);
    if (availableGiB <= 0.0) {
        const qint64 mib = TelemetrySampler::availableMemoryMib();
        if (mib > 0)
            availableGiB = mib / 1024.0;
    }
    if (availableGiB <= 0.0 || record.sizeBytes <= 0)
        return advice;
    const int ctx = record.contextSize > 0 ? record.contextSize : 8192;
    const double kvGiB = (record.sizeBytes <= 2.0 * kGiB ? 0.5 : (record.sizeBytes <= 5.0 * kGiB ? 1.0 : 2.0))
                         * (ctx / 8192.0);
    const double overheadGiB = record.sizeBytes <= 2.0 * kGiB ? 0.4 : 0.5;
    const double neededGiB = record.sizeBytes / kGiB + kvGiB + overheadGiB;
    advice.limitingResource = QStringLiteral("system RAM");
    if (availableGiB < neededGiB) {
        advice.pressure = true;
        advice.options << QStringLiteral("smaller-context")
                       << QStringLiteral("release-idle-model")
                       << QStringLiteral("smaller-file");
    }
    return advice;
}

QVector<BackendOption> ModelLibrary::backendOptions(const QString& rootDir)
{
    const QJsonObject hardware = readJson(QDir(rootDir).filePath(QStringLiteral("models/hardware.json")));
    const QJsonObject detected = hardware.value(QStringLiteral("detected")).toObject();
    const QString configured = hardware.value(QStringLiteral("backend")).toString();
    QVector<BackendOption> out;
    out.append({QStringLiteral("cpu"), true,
                QStringLiteral("Always available; recovery path after a failed GPU load")});
    const bool vulkan = detected.value(QStringLiteral("vulkan_available")).toBool(false)
                        || configured == QLatin1String("vulkan");
    out.append({QStringLiteral("vulkan"), vulkan,
                vulkan ? QStringLiteral("GPU via Vulkan") : QStringLiteral("Vulkan loader not detected")});
    bool nvidia = configured == QLatin1String("cuda");
    const QJsonArray gpus = detected.value(QStringLiteral("gpus")).toArray();
    for (const QJsonValue& g : gpus) {
        if (g.toObject().value(QStringLiteral("vendor")).toString() == QLatin1String("nvidia"))
            nvidia = true;
    }
    out.append({QStringLiteral("cuda"), nvidia,
                nvidia ? QStringLiteral("NVIDIA CUDA") : QStringLiteral("No NVIDIA GPU detected")});
    return out;
}

bool ModelLibrary::importModel(const QString& rootDir, const QString& id, const QString& sourcePath,
                               bool copy, QString* error)
{
    auto fail = [error](const QString& message) {
        if (error)
            *error = message;
        return false;
    };
    static const QRegularExpression nameRe(QStringLiteral("^[A-Za-z0-9._-]+$"));
    if (!nameRe.match(id).hasMatch())
        return fail(QStringLiteral("Model name may only contain letters, digits, dot, underscore and hyphen."));
    const QFileInfo source(sourcePath);
    if (!source.isFile())
        return fail(QStringLiteral("Model file not found: ") + sourcePath);
    if (source.suffix().compare(QStringLiteral("gguf"), Qt::CaseInsensitive) != 0)
        return fail(QStringLiteral("Not a GGUF file: ") + sourcePath);
    {
        QFile f(source.absoluteFilePath());
        if (!f.open(QIODevice::ReadOnly) || f.read(4) != QByteArray("GGUF"))
            return fail(QStringLiteral("Invalid GGUF header: ") + sourcePath);
    }

    QString registeredPath = source.absoluteFilePath();
    QString copiedPath;
    QString digest = sha256File(registeredPath);
    if (copy) {
        const QString targetDir = QDir(rootDir).filePath(QStringLiteral("models/") + id);
        QDir().mkpath(targetDir);
        const QString target = QDir(targetDir).filePath(source.fileName());
        if (QFileInfo::exists(target))
            return fail(QStringLiteral("Model file already exists: ") + target);
        const QString partial = target + QStringLiteral(".partial");
        QFile::remove(partial);
        if (!QFile::copy(registeredPath, partial))
            return fail(QStringLiteral("Cannot copy model file to ") + partial);
        if (QFileInfo(partial).size() != source.size() || sha256File(partial) != digest) {
            QFile::remove(partial);
            return fail(QStringLiteral("Model copy verification failed: ") + sourcePath);
        }
        if (!QFile::rename(partial, target)) {
            QFile::remove(partial);
            return fail(QStringLiteral("Cannot finalize model copy: ") + target);
        }
        copiedPath = target;
        registeredPath = target;
    }

    ModelSettingsValues v;
    v.name = id;
    v.isNew = true;
    v.modelPath = registeredPath;
    v.ctxSize = 8192;
    v.ngl = 999;
    v.threads = 5;
    v.loadOnStartup = false;
    v.toolsCapable = false;
    v.outputLimit = 4096;
    if (!ModelSettings::save(rootDir, v, false, error)) {
        if (!copiedPath.isEmpty())
            QFile::remove(copiedPath);
        return false;
    }

    const QJsonObject index = readJson(libraryPath(rootDir));
    QJsonObject models = index.value(QStringLiteral("models")).toObject();
    QJsonObject entry;
    const QFileInfo targetInfo(registeredPath);
    entry[QStringLiteral("path")] = registeredPath;
    entry[QStringLiteral("size")] = static_cast<double>(targetInfo.size());
    entry[QStringLiteral("mtime")] = static_cast<double>(targetInfo.lastModified().toMSecsSinceEpoch());
    entry[QStringLiteral("sha256")] = digest;
    entry[QStringLiteral("source_revision")] = QString();
    entry[QStringLiteral("ownership")] = ownershipFor(rootDir, registeredPath);
    entry[QStringLiteral("display_name")] = id;
    models[id] = entry;
    QJsonObject next;
    next[QStringLiteral("version")] = 1;
    next[QStringLiteral("models")] = models;
    writeJsonAtomic(libraryPath(rootDir), next);
    return true;
}

bool ModelLibrary::removeModel(const QString& rootDir, const QString& id, bool deleteOwnedFile,
                               bool routerBusy, QString* error)
{
    const ModelRecord record = find(rootDir, id);
    if (!ModelSettings::remove(rootDir, id, routerBusy, error))
        return false;
    if (deleteOwnedFile && record.ownership == QLatin1String("managed")
        && !record.path.isEmpty() && QFileInfo::exists(record.path)) {
        QFile::remove(record.path);
    }
    const QJsonObject index = readJson(libraryPath(rootDir));
    QJsonObject models = index.value(QStringLiteral("models")).toObject();
    models.remove(id);
    QJsonObject next;
    next[QStringLiteral("version")] = 1;
    next[QStringLiteral("models")] = models;
    writeJsonAtomic(libraryPath(rootDir), next);
    return true;
}
