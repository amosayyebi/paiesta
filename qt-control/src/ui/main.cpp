#include "MainWindow.h"
#include "AgentCatalog.h"
#include "BackendBench.h"
#include "ClientAdapters.h"
#include "HomeCatalog.h"
#include "ModelLibrary.h"
#include "ModelSettings.h"
#include "PreferencesCatalog.h"
#include "ProcessInspector.h"
#include "ServiceController.h"
#include "TaskBridge.h"
#include "TaskCatalog.h"
#include "ToolPackages.h"

#include <QApplication>
#include <QCommandLineParser>
#include <QCoreApplication>
#include <QElapsedTimer>
#include <QEventLoop>
#include <QFile>
#include <QFileInfo>
#include <QDir>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QScreen>
#include <QThread>
#include <QTimer>
#include <QVector>

#include <algorithm>
#include <functional>

#ifdef Q_OS_WIN
#include <windows.h>
#include <psapi.h>
#endif

namespace {

#ifdef Q_OS_WIN
double processCpuSeconds()
{
    FILETIME created, exited, kernel, user;
    if (!GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel, &user))
        return 0.0;
    ULARGE_INTEGER k, u;
    k.LowPart = kernel.dwLowDateTime;
    k.HighPart = kernel.dwHighDateTime;
    u.LowPart = user.dwLowDateTime;
    u.HighPart = user.dwHighDateTime;
    return static_cast<double>(k.QuadPart + u.QuadPart) / 1e7;
}

int logicalProcessors()
{
    SYSTEM_INFO si;
    GetSystemInfo(&si);
    return si.dwNumberOfProcessors > 0 ? static_cast<int>(si.dwNumberOfProcessors) : 1;
}

QJsonObject sampleSelf(double cpuDeltaSeconds, double wallDeltaSeconds, int cores)
{
    QJsonObject o;
    PROCESS_MEMORY_COUNTERS_EX pmc;
    pmc.cb = sizeof(pmc);
    if (GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&pmc), sizeof(pmc))) {
        o["private_mib"] = static_cast<double>(pmc.PrivateUsage) / (1024.0 * 1024.0);
        o["working_set_mib"] = static_cast<double>(pmc.WorkingSetSize) / (1024.0 * 1024.0);
    }
    DWORD handles = 0;
    if (GetProcessHandleCount(GetCurrentProcess(), &handles))
        o["handles"] = static_cast<int>(handles);
    if (wallDeltaSeconds > 0 && cores > 0)
        o["cpu_percent"] = (cpuDeltaSeconds / (wallDeltaSeconds * cores)) * 100.0;
    return o;
}
#endif

double median(QVector<double> values)
{
    if (values.isEmpty())
        return 0.0;
    std::sort(values.begin(), values.end());
    const int n = values.size();
    return (n % 2 == 1) ? values.at(n / 2) : (values.at(n / 2 - 1) + values.at(n / 2)) / 2.0;
}

void writeJson(const QString& path, const QJsonObject& o)
{
    QFile f(path);
    if (f.open(QIODevice::WriteOnly | QIODevice::Truncate))
        f.write(QJsonDocument(o).toJson(QJsonDocument::Indented));
}

bool waitUntil(const std::function<bool()>& pred, int timeoutMs)
{
    QElapsedTimer timer;
    timer.start();
    while (!pred()) {
        if (timer.elapsed() > timeoutMs)
            return false;
        QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
        QThread::msleep(20);
    }
    return true;
}

bool writeOwnershipRecordFile(const QString& path, const QString& service, quint16 port,
                              const ProcessIdentity& identity)
{
    QJsonObject owner;
    owner["pid"] = static_cast<double>(identity.pid);
    owner["exe_path"] = identity.exePath;
    owner["creation_time_100ns"] = QString::number(identity.creationTime100ns);
    owner["parent_pid"] = static_cast<double>(identity.parentPid);
    QJsonObject rec;
    rec["version"] = 1;
    rec["service"] = service;
    rec["port"] = static_cast<int>(port);
    rec["owner"] = owner;
    QFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate))
        return false;
    f.write(QJsonDocument(rec).toJson());
    return true;
}

QJsonObject runServiceDemo(const QString& rootDir, const QString& python, const QString& script,
                           quint16 port)
{
    Notifier notifier;
    ServiceRegistry registry(&notifier);
    ServiceControllerConfig cfg;
    cfg.name = QStringLiteral("test-service");
    cfg.rootDir = rootDir;
    cfg.program = python;
    cfg.arguments = {script, QString::number(port)};
    cfg.port = port;
    ServiceController ctl(&registry, cfg);

    QJsonArray steps;
    bool allOk = true;
    auto step = [&](const QString& name, bool ok, const QString& detail) {
        QJsonObject o;
        o["step"] = name;
        o["ok"] = ok;
        o["detail"] = detail;
        o["state"] = ctl.state();
        steps.append(o);
        if (!ok)
            allOk = false;
    };
    auto waitState = [&](const QString& state, int ms) {
        return waitUntil([&]() { return ctl.state() == state; }, ms);
    };
    QString error;

    ctl.recover();
    step(QStringLiteral("recover_initial"), ctl.state() == QLatin1String("Stopped"),
         QStringLiteral("no ownership record"));

    bool ok = ctl.start(&error) && waitState(QStringLiteral("Healthy"), 20000);
    const ProcessIdentity first = ctl.owner();
    step(QStringLiteral("start"), ok && first.valid() && ctl.ownershipRecord().sameAs(first),
         QStringLiteral("pid=%1 record=%2").arg(first.pid).arg(ctl.ownershipRecordPath()));

    ctl.refresh();
    step(QStringLiteral("status"), ctl.state() == QLatin1String("Healthy"),
         QStringLiteral("refresh -> %1").arg(ctl.state()));

    ok = ctl.stop(&error) && waitState(QStringLiteral("Stopped"), 10000);
    step(QStringLiteral("stop"),
         ok && !ctl.isOwned() && !ProcessInspector::portBusy(port) && !ctl.ownershipRecord().valid(),
         QStringLiteral("port free, ownership record cleared"));

    ok = ctl.start(&error) && waitState(QStringLiteral("Healthy"), 20000);
    const ProcessIdentity second = ctl.owner();
    step(QStringLiteral("start_again"), ok && second.valid() && second.pid != first.pid,
         QStringLiteral("pid=%1").arg(second.pid));

    ok = ctl.restart(&error)
        && waitUntil([&]() { return ctl.state() == QLatin1String("Healthy") && ctl.owner().pid != second.pid; }, 20000);
    const ProcessIdentity third = ctl.owner();
    step(QStringLiteral("restart"), ok && third.valid() && third.pid != second.pid,
         QStringLiteral("old pid=%1 new pid=%2").arg(second.pid).arg(third.pid));

    const bool crashed = ProcessInspector::terminateOwned(third);
    ok = crashed && waitState(QStringLiteral("Stopped"), 5000);
    step(QStringLiteral("crash_detected"),
         ok && !ctl.isOwned() && !ctl.ownershipRecord().valid() && !ProcessInspector::portBusy(port),
         QStringLiteral("external termination detected; record cleared"));

    ctl.recover();
    step(QStringLiteral("recover_after_crash"), ctl.state() == QLatin1String("Stopped"),
         QStringLiteral("no duplicate started"));

    QProcess foreign;
    foreign.setProgram(python);
    foreign.setArguments({script, QString::number(port)});
    foreign.setStandardOutputFile(QProcess::nullDevice());
    foreign.setStandardErrorFile(QProcess::nullDevice());
    foreign.start();
    const bool foreignUp = foreign.waitForStarted(3000)
        && waitUntil([&]() {
               return ProcessInspector::portBusy(port)
                   && ServiceController::httpStatus(port, QStringLiteral("/health")) == 200;
           }, 10000);
    const ProcessIdentity foreignId = ProcessInspector::inspect(foreign.processId());
    ctl.recover();
    const bool foreignState = ctl.state() == QLatin1String("Port busy / unverified owner");
    const bool startRefused = !ctl.start(&error);
    const bool stopRefused = !ctl.stop(&error);
    const bool foreignAlive = ProcessInspector::isSameProcess(foreignId, foreignId.pid);
    step(QStringLiteral("foreign_port"),
         foreignUp && foreignState && startRefused && stopRefused && foreignAlive,
         QStringLiteral("classified '%1'; start refused; stop refused; foreign pid %2 alive")
             .arg(ctl.state()).arg(foreignId.pid));

    QDir(rootDir).mkpath(QStringLiteral("control"));
    ProcessIdentity stale = foreignId;
    stale.creationTime100ns += 1;
    const bool staleWritten = writeOwnershipRecordFile(ctl.ownershipRecordPath(), cfg.name, port, stale);
    ctl.recover();
    const bool staleState = ctl.state() == QLatin1String("Ownership unknown");
    const bool staleStopRefused = !ctl.stop(&error);
    const bool foreignStillAlive = ProcessInspector::isSameProcess(foreignId, foreignId.pid);
    step(QStringLiteral("stale_record"),
         staleWritten && staleState && staleStopRefused && foreignStillAlive,
         QStringLiteral("reused-PID record -> '%1'; stop refused; foreign pid %2 alive")
             .arg(ctl.state()).arg(foreignId.pid));

    const bool handoffWritten = writeOwnershipRecordFile(ctl.ownershipRecordPath(), cfg.name, port, foreignId);
    ctl.recover();
    const bool adopted = ctl.state() == QLatin1String("Healthy") && ctl.isOwned();
    ok = ctl.stop(&error) && waitState(QStringLiteral("Stopped"), 10000);
    step(QStringLiteral("verified_handoff"),
         handoffWritten && adopted && ok && !ProcessInspector::isSameProcess(foreignId, foreignId.pid)
             && !ProcessInspector::portBusy(port),
         QStringLiteral("matching record adopted, then stopped via identity-checked terminate"));
    if (foreign.state() != QProcess::NotRunning) {
        foreign.kill();
        foreign.waitForFinished(2000);
    }

    QJsonObject out;
    out["demo"] = QStringLiteral("ownership-transfer");
    out["service"] = cfg.name;
    out["port"] = static_cast<int>(port);
    out["all_ok"] = allOk;
    out["steps"] = steps;
    out["records"] = notifier.recentJson(100);
    return out;
}

QJsonObject runModelsOp(const QString& rootDir, const QString& op, const QString& inputPath)
{
    QJsonObject out;
    QJsonObject input;
    if (!inputPath.isEmpty()) {
        QFile in(inputPath);
        if (!in.open(QIODevice::ReadOnly)) {
            out["ok"] = false;
            out["error"] = QStringLiteral("cannot read input");
            return out;
        }
        input = QJsonDocument::fromJson(in.readAll()).object();
        in.close();
    }
    QString error;
    bool ok = false;
    if (op == QLatin1String("inventory")) {
        QJsonArray arr;
        for (const ModelRecord& r : ModelLibrary::scan(rootDir, input.value(QStringLiteral("checksums")).toBool(false))) {
            QJsonObject o;
            o[QStringLiteral("id")] = r.id;
            o[QStringLiteral("display_name")] = r.displayName;
            o[QStringLiteral("path")] = r.path;
            o[QStringLiteral("ownership")] = r.ownership;
            o[QStringLiteral("available")] = r.available;
            o[QStringLiteral("availability_reason")] = r.availabilityReason;
            o[QStringLiteral("size_bytes")] = static_cast<double>(r.sizeBytes);
            o[QStringLiteral("family")] = r.family;
            o[QStringLiteral("quantization")] = r.quantization;
            o[QStringLiteral("source_revision")] = r.sourceRevision;
            o[QStringLiteral("sha256")] = r.sha256;
            o[QStringLiteral("load_on_startup")] = r.loadOnStartup;
            o[QStringLiteral("tools_capable")] = r.toolsCapable;
            o[QStringLiteral("context_size")] = r.contextSize;
            o[QStringLiteral("capabilities")] = QJsonArray::fromStringList(r.capabilities);
            arr.append(o);
        }
        out[QStringLiteral("models")] = arr;
        ok = true;
    } else if (op == QLatin1String("recommend")) {
        QJsonArray arr;
        for (const ModelRecommendation& r : ModelLibrary::recommendations(rootDir)) {
            QJsonObject o;
            o[QStringLiteral("tier")] = r.tier;
            o[QStringLiteral("model_id")] = r.modelId;
            o[QStringLiteral("file")] = r.fileName;
            o[QStringLiteral("weights_bytes")] = static_cast<double>(r.weightsBytes);
            o[QStringLiteral("kv_cache_bytes")] = static_cast<double>(r.kvCacheBytes);
            o[QStringLiteral("overhead_bytes")] = static_cast<double>(r.overheadBytes);
            o[QStringLiteral("headroom_bytes")] = static_cast<double>(r.headroomBytes);
            o[QStringLiteral("total_bytes")] = static_cast<double>(r.totalBytes);
            o[QStringLiteral("fits")] = r.fits;
            o[QStringLiteral("needs_testing")] = r.needsTesting;
            o[QStringLiteral("limiting_resource")] = r.limitingResource;
            o[QStringLiteral("rationale")] = r.rationale;
            arr.append(o);
        }
        out[QStringLiteral("recommendations")] = arr;
        ok = true;
    } else if (op == QLatin1String("pressure")) {
        const PressureAdvice a = ModelLibrary::pressureAdvice(rootDir, input.value(QStringLiteral("id")).toString());
        out[QStringLiteral("pressure")] = a.pressure;
        out[QStringLiteral("limiting_resource")] = a.limitingResource;
        out[QStringLiteral("options")] = QJsonArray::fromStringList(a.options);
        ok = true;
    } else if (op == QLatin1String("backends")) {
        QJsonArray arr;
        for (const BackendOption& b : ModelLibrary::backendOptions(rootDir)) {
            QJsonObject o;
            o[QStringLiteral("name")] = b.name;
            o[QStringLiteral("available")] = b.available;
            o[QStringLiteral("note")] = b.note;
            arr.append(o);
        }
        out[QStringLiteral("backends")] = arr;
        ok = true;
    } else if (op == QLatin1String("scan-folder")) {
        const QString python = QDir(rootDir).filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe"));
        const QString script = QDir(rootDir).filePath(QStringLiteral("scripts/model_folder.py"));
        if (!QFileInfo::exists(python) || !QFileInfo::exists(script)) {
            error = QStringLiteral("model folder scanner not found");
        } else {
            QProcess proc;
            proc.start(python, {script, QStringLiteral("--root"), rootDir});
            if (proc.waitForStarted(5000) && proc.waitForFinished(20000) && proc.exitCode() == 0) {
                out[QStringLiteral("scan")] = QJsonDocument::fromJson(proc.readAllStandardOutput()).object();
                ok = true;
            } else {
                error = QString::fromUtf8(proc.readAllStandardError()).trimmed();
            }
        }
    } else if (op == QLatin1String("import")) {
        ok = ModelLibrary::importModel(rootDir, input.value(QStringLiteral("id")).toString(),
                                       input.value(QStringLiteral("path")).toString(),
                                       input.value(QStringLiteral("copy")).toBool(true), &error);
    } else if (op == QLatin1String("remove")) {
        ok = ModelLibrary::removeModel(rootDir, input.value(QStringLiteral("id")).toString(),
                                       input.value(QStringLiteral("delete_file")).toBool(false),
                                       input.value(QStringLiteral("router_busy")).toBool(false), &error);
    } else if (op == QLatin1String("startup")) {
        ok = ModelSettings::setStartupSelection(rootDir, input.value(QStringLiteral("id")).toString(),
                                                input.value(QStringLiteral("router_busy")).toBool(false), &error);
    } else if (op == QLatin1String("chat-model")) {
        ok = ModelSettings::setChatModel(rootDir, input.value(QStringLiteral("id")).toString(),
                                         input.value(QStringLiteral("router_busy")).toBool(false), &error);
    } else if (op == QLatin1String("backend-compare")) {
        QStringList backends;
        for (const QJsonValue& v : input.value(QStringLiteral("backends")).toArray())
            backends << v.toString();
        if (backends.isEmpty())
            backends << QStringLiteral("cpu") << QStringLiteral("vulkan");
        const QString prompt = input.value(QStringLiteral("prompt")).toString(QStringLiteral("سلام"));
        const int nPredict = input.value(QStringLiteral("n_predict")).toInt(8);
        const int timeoutMs = input.value(QStringLiteral("timeout_ms")).toInt(180000);
        QJsonArray arr;
        bool anyOk = false;
        for (const BackendResult& r : BackendBench::compare(rootDir, input.value(QStringLiteral("id")).toString(),
                                                            backends, prompt, nPredict, timeoutMs)) {
            QJsonObject o;
            o[QStringLiteral("backend")] = r.backend;
            o[QStringLiteral("ok")] = r.ok;
            o[QStringLiteral("error")] = r.error;
            o[QStringLiteral("first_token_ms")] = r.firstTokenMs;
            o[QStringLiteral("tokens_per_second")] = r.tokensPerSecond;
            o[QStringLiteral("peak_memory_bytes")] = static_cast<double>(r.peakMemoryBytes);
            o[QStringLiteral("telemetry_known")] = r.telemetryKnown;
            arr.append(o);
            anyOk = anyOk || r.ok;
        }
        out[QStringLiteral("results")] = arr;
        ok = anyOk;
        if (!anyOk)
            error = QStringLiteral("no backend completed the comparison");
    } else if (op == QLatin1String("save")) {
        ModelSettingsValues v;
        v.name = input.value(QStringLiteral("name")).toString();
        v.isNew = input.value(QStringLiteral("is_new")).toBool();
        v.modelPath = input.value(QStringLiteral("model_path")).toString();
        v.ctxSize = input.value(QStringLiteral("ctx_size")).toInt(8192);
        v.ngl = input.value(QStringLiteral("ngl")).toInt(999);
        v.threads = input.value(QStringLiteral("threads")).toInt(5);
        v.loadOnStartup = input.value(QStringLiteral("load_on_startup")).toBool();
        v.toolsCapable = input.value(QStringLiteral("tools_capable")).toBool();
        v.outputLimit = input.value(QStringLiteral("output_limit")).toInt(4096);
        const bool routerBusy = input.value(QStringLiteral("router_busy")).toBool();
        const bool postpone = input.value(QStringLiteral("postpone")).toBool();
        bool restartRequired = false;
        ok = ModelSettings::save(rootDir, v, routerBusy, &error, postpone, &restartRequired);
        out[QStringLiteral("restart_required")] = restartRequired;
        out[QStringLiteral("pending_restart")] = QFileInfo::exists(ModelSettings::pendingRestartPath(rootDir));
    } else if (op == QLatin1String("limit")) {
        const int limit = input.value(QStringLiteral("limit")).toInt();
        const bool routerBusy = input.value(QStringLiteral("router_busy")).toBool();
        const bool postpone = input.value(QStringLiteral("postpone")).toBool();
        bool restartRequired = false;
        ok = ModelSettings::setModelLimit(rootDir, limit, routerBusy, &error, postpone, &restartRequired);
        out[QStringLiteral("restart_required")] = restartRequired;
        out[QStringLiteral("pending_restart")] = QFileInfo::exists(ModelSettings::pendingRestartPath(rootDir));
    } else {
        error = QStringLiteral("unknown op");
    }
    out["ok"] = ok;
    out["error"] = error;
    return out;
}

QJsonObject readOpInput(const QString& inputPath)
{
    QJsonObject input;
    if (inputPath.isEmpty())
        return input;
    QFile in(inputPath);
    if (!in.open(QIODevice::ReadOnly))
        return input;
    input = QJsonDocument::fromJson(in.readAll()).object();
    in.close();
    return input;
}

QJsonObject runClientsOp(const QString& rootDir, const QString& op, const QString& inputPath)
{
    QJsonObject out;
    const QJsonObject input = readOpInput(inputPath);
    QString error;
    bool ok = false;
    if (op == QLatin1String("list")) {
        QJsonArray arr;
        for (const ClientAdapterInfo& c : ClientAdapters::list(rootDir)) {
            QJsonObject o;
            o[QStringLiteral("id")] = c.id;
            o[QStringLiteral("label")] = c.label;
            o[QStringLiteral("kind")] = c.kind;
            o[QStringLiteral("detected")] = c.detected;
            o[QStringLiteral("enabled")] = c.enabled;
            o[QStringLiteral("status")] = c.status;
            o[QStringLiteral("endpoint")] = c.endpoint;
            o[QStringLiteral("model_id")] = c.modelId;
            o[QStringLiteral("error")] = c.error;
            arr.append(o);
        }
        out[QStringLiteral("adapters")] = arr;
        ok = true;
    } else if (op == QLatin1String("preview")) {
        out[QStringLiteral("preview")] = QJsonDocument::fromJson(
            ClientAdapters::preview(rootDir, input.value(QStringLiteral("id")).toString()).toUtf8()).object();
        ok = true;
    } else if (op == QLatin1String("connect")) {
        ok = ClientAdapters::connect(rootDir, input.value(QStringLiteral("id")).toString(), &error);
    } else if (op == QLatin1String("disconnect")) {
        ok = ClientAdapters::disconnect(rootDir, input.value(QStringLiteral("id")).toString(), &error);
    } else if (op == QLatin1String("validate")) {
        ok = ClientAdapters::validate(rootDir, input.value(QStringLiteral("id")).toString(), &error);
    } else if (op == QLatin1String("verification")) {
        const ClientVerification v = ClientAdapters::verification(
            rootDir, input.value(QStringLiteral("id")).toString());
        out[QStringLiteral("endpoint")] = v.endpointState;
        out[QStringLiteral("persian_response")] = v.persianResponse;
        out[QStringLiteral("streaming")] = v.streaming;
        out[QStringLiteral("tool_invocation")] = v.toolInvocation;
        out[QStringLiteral("result_delivery")] = v.resultDelivery;
        out[QStringLiteral("fingerprint")] = v.fingerprint;
        out[QStringLiteral("stale")] = v.stale;
        ok = true;
    } else if (op == QLatin1String("record-verification")) {
        ok = ClientAdapters::recordVerification(
            rootDir, input.value(QStringLiteral("id")).toString(),
            input.value(QStringLiteral("results")).toObject(), &error);
    } else {
        error = QStringLiteral("unknown client operation");
    }
    out[QStringLiteral("ok")] = ok;
    out[QStringLiteral("error")] = error;
    return out;
}

QJsonObject runPackagesOp(const QString& rootDir, const QString& op, const QString& inputPath)
{
    QJsonObject out;
    const QJsonObject input = readOpInput(inputPath);
    QString error;
    bool ok = false;
    if (op == QLatin1String("list")) {
        QJsonArray arr;
        for (const ToolPackageManifest& m : ToolPackages::manifests(rootDir)) {
            QJsonObject o;
            o[QStringLiteral("id")] = m.id;
            o[QStringLiteral("contract_version")] = m.contractVersion;
            o[QStringLiteral("label_en")] = m.labelEn;
            o[QStringLiteral("label_fa")] = m.labelFa;
            o[QStringLiteral("entry")] = m.entry;
            o[QStringLiteral("dependencies")] = QJsonArray::fromStringList(m.dependencies);
            QJsonObject perms;
            perms[QStringLiteral("read")] = m.permissionRead;
            perms[QStringLiteral("write")] = m.permissionWrite;
            perms[QStringLiteral("outbound")] = m.permissionOutbound;
            o[QStringLiteral("permissions")] = perms;
            o[QStringLiteral("network")] = m.network;
            o[QStringLiteral("timeout_seconds")] = m.timeoutSeconds;
            o[QStringLiteral("health_check")] = m.healthCheck;
            o[QStringLiteral("disable_behavior")] = m.disableBehavior;
            o[QStringLiteral("valid")] = m.valid;
            o[QStringLiteral("error")] = m.error;
            o[QStringLiteral("enabled")] = ToolPackages::isEnabled(rootDir, m.id);
            arr.append(o);
        }
        out[QStringLiteral("packages")] = arr;
        ok = true;
    } else if (op == QLatin1String("profiles")) {
        QJsonArray arr;
        for (const ToolProfile& p : ToolPackages::profiles()) {
            QJsonObject o;
            o[QStringLiteral("id")] = p.id;
            o[QStringLiteral("label_en")] = p.labelEn;
            o[QStringLiteral("label_fa")] = p.labelFa;
            o[QStringLiteral("servers")] = QJsonArray::fromStringList(p.servers);
            arr.append(o);
        }
        out[QStringLiteral("profiles")] = arr;
        ok = true;
    } else if (op == QLatin1String("apply-profile")) {
        ok = ToolPackages::applyProfile(rootDir, input.value(QStringLiteral("profile")).toString(), &error);
    } else if (op == QLatin1String("enable") || op == QLatin1String("disable")) {
        const bool enabled = op == QLatin1String("enable");
        ok = ToolPackages::setEnabled(rootDir, input.value(QStringLiteral("id")).toString(),
                                      input.value(QStringLiteral("enabled")).toBool(enabled), &error);
    } else if (op == QLatin1String("authorize")) {
        const QString id = input.value(QStringLiteral("id")).toString();
        for (const ToolPackageManifest& m : ToolPackages::manifests(rootDir)) {
            if (m.id == id) {
                QString reason;
                ok = ToolPackages::authorize(m, input.value(QStringLiteral("action")).toString(), &reason);
                error = reason;
                break;
            }
        }
        if (!ok && error.isEmpty())
            error = QStringLiteral("Tool package not found: %1").arg(id);
    } else if (op == QLatin1String("record-operation")) {
        ok = ToolPackages::recordOperation(
            rootDir, input.value(QStringLiteral("op_id")).toString(),
            input.value(QStringLiteral("package_id")).toString(),
            input.value(QStringLiteral("action")).toString(),
            input.value(QStringLiteral("outcome")).toString(), &error);
    } else {
        error = QStringLiteral("unknown tool-package operation");
    }
    out[QStringLiteral("ok")] = ok;
    out[QStringLiteral("error")] = error;
    return out;
}

QJsonObject runAgentOp(const QString& rootDir)
{
    QJsonObject out;
    out["validate_error"] = AgentCatalog::validateAgentConfig(rootDir);
    QJsonArray servers;
    for (const McpServer& s : AgentCatalog::mcpServers(rootDir)) {
        QJsonObject o;
        o["name"] = s.name;
        o["type"] = s.type;
        o["enabled"] = s.enabled;
        o["command"] = QJsonArray::fromStringList(s.command);
        o["command_inside_root"] = s.commandInsideRoot;
        o["error"] = s.error;
        servers.append(o);
    }
    out["servers"] = servers;
    QJsonArray tools;
    for (const ToolRuntimeState& t : AgentCatalog::toolStates(rootDir)) {
        QJsonObject o;
        o["name"] = t.name;
        o["state"] = t.state;
        o["present"] = t.present;
        tools.append(o);
    }
    out["tools"] = tools;
    const AgentStatus a = AgentCatalog::agentStatus(rootDir);
    QJsonObject ao;
    ao["state"] = a.state;
    ao["endpoint"] = a.endpoint;
    ao["pid"] = static_cast<double>(a.pid);
    ao["mode"] = a.mode;
    ao["owned"] = a.owned;
    out["agent"] = ao;
    return out;
}

QJsonObject runTasksOp(const QString& rootDir, const QString& op, const QString& inputPath,
                       const QString& id, const QString& command, const QString& python)
{
    QJsonObject out;
    if (op == QLatin1String("catalog")) {
        QFile in(inputPath);
        if (!in.open(QIODevice::ReadOnly)) {
            out["ok"] = false;
            out["error"] = QStringLiteral("cannot read input");
            return out;
        }
        const QJsonArray tasks = QJsonDocument::fromJson(in.readAll()).array();
        in.close();
        QJsonArray rows;
        for (const TaskRow& r : TaskCatalog::rows(tasks)) {
            QJsonObject o;
            o["id"] = r.id;
            o["name"] = r.name;
            o["description"] = r.description;
            o["display_description"] = r.displayDescription;
            o["action_label"] = r.actionLabel;
            o["state"] = r.state;
            o["next_local"] = r.nextLocal;
            o["attempts"] = r.attempts;
            o["successes"] = r.successes;
            o["last_status"] = r.lastStatus;
            rows.append(o);
        }
        out["ok"] = true;
        out["rows"] = rows;
        out["note"] = TaskCatalog::note(rootDir);
        out["no_selection_error"] = QStringLiteral("Select a task first");
        out["invalid_id_error"] = QStringLiteral("Invalid task ID");
        out["valid_id"] = TaskCatalog::validTaskId(QStringLiteral("0123456789abcdef0123456789abcdef"));
        QJsonObject states;
        states["stopped"] = TaskCatalog::schedulerServiceState(rootDir, false);
        states["port_busy"] = TaskCatalog::schedulerServiceState(rootDir, true);
        states["not_installed"] =
            TaskCatalog::schedulerServiceState(QDir(rootDir).filePath(QStringLiteral("__missing__")), false);
        out["service_states"] = states;
        out["mcp_tools"] = QJsonArray::fromStringList(TaskCatalog::mcpToolNames());
        return out;
    }
    if (op == QLatin1String("service")) {
        const bool busy = ProcessInspector::portBusy(8891);
        out["ok"] = true;
        out["port_busy"] = busy;
        out["healthy"] = busy ? TaskCatalog::schedulerHealthy(8891) : false;
        out["state"] = TaskCatalog::schedulerServiceState(rootDir, busy);
        return out;
    }
    if (op == QLatin1String("mcp")) {
        out["ok"] = true;
        out["tools"] = QJsonArray::fromStringList(TaskCatalog::mcpToolNames());
        return out;
    }
    if (op == QLatin1String("engine")) {
        QJsonObject input;
        if (!inputPath.isEmpty()) {
            QFile in(inputPath);
            if (!in.open(QIODevice::ReadOnly)) {
                out["ok"] = false;
                out["error"] = QStringLiteral("cannot read input");
                return out;
            }
            input = QJsonDocument::fromJson(in.readAll()).object();
            in.close();
        }
        TaskBridge bridge(rootDir, python);
        QEventLoop loop;
        TaskResult result;
        bool got = false;
        QObject::connect(&bridge, &TaskBridge::finished, &loop,
                         [&result, &got, &loop](const TaskResult& r) {
                             result = r;
                             got = true;
                             loop.quit();
                         });
        const QString opId = bridge.runCommand(command, id, input);
        out["op_id"] = opId;
        if (opId.isEmpty()) {
            out["ok"] = false;
            out["error"] = bridge.lastError();
            out["result"] = QJsonValue::Null;
            out["input_removed"] = true;
            return out;
        }
        QTimer::singleShot(30000, &loop, &QEventLoop::quit);
        loop.exec();
        out["ok"] = got && result.ok;
        out["error"] = got ? result.error : QStringLiteral("timeout");
        out["result"] = got ? result.json.toVariant().toJsonValue() : QJsonValue::Null;
        out["input_removed"] =
            QDir(QDir(rootDir).filePath(QStringLiteral("logs")))
                .entryList({QStringLiteral("qt-task-*.json")}, QDir::Files)
                .isEmpty();
        return out;
    }
    out["ok"] = false;
    out["error"] = QStringLiteral("unknown op");
    return out;
}

QJsonObject aboutToJson(const AboutInfo& info)
{
    QJsonObject o;
    o["version"] = info.version;
    o["runtime_version"] = info.runtimeVersion;
    o["install_path"] = info.installPath;
    o["website"] = info.website;
    o["has_license"] = info.hasLicense;
    o["has_third_party"] = info.hasThirdParty;
    o["has_runtime_version_file"] = info.hasRuntimeVersionFile;
    return o;
}

QJsonObject runPrefsOp(const QString& rootDir, const QString& op, const QString& inputPath)
{
    QJsonObject out;
    QJsonObject input;
    if (!inputPath.isEmpty()) {
        QFile in(inputPath);
        if (in.open(QIODevice::ReadOnly)) {
            input = QJsonDocument::fromJson(in.readAll()).object();
            in.close();
        }
    }
    if (op == QLatin1String("read")) {
        out["ok"] = true;
        out["agent_mode"] = PreferencesCatalog::agentMode(rootDir);
        out["ui_language"] = PreferencesCatalog::uiLanguage(rootDir);
        out["version"] = PreferencesCatalog::version(rootDir);
        out["runtime_version"] = PreferencesCatalog::runtimeVersion(rootDir);
        out["about"] = aboutToJson(PreferencesCatalog::about(rootDir));
        return out;
    }
    if (op == QLatin1String("about")) {
        out["ok"] = true;
        out["about"] = aboutToJson(PreferencesCatalog::about(rootDir));
        return out;
    }
    if (op == QLatin1String("set-agent-mode")) {
        QString error;
        const bool ok = PreferencesCatalog::setAgentMode(
            rootDir, input.value(QStringLiteral("mode")).toString(), &error);
        out["ok"] = ok;
        out["error"] = error;
        out["agent_mode"] = PreferencesCatalog::agentMode(rootDir);
        return out;
    }
    if (op == QLatin1String("log")) {
        const QDateTime now = QDateTime::currentDateTime();
        const QString message = input.value(QStringLiteral("message")).toString();
        const bool ok = PreferencesCatalog::appendLog(rootDir, message, now);
        out["ok"] = ok;
        out["line"] = PreferencesCatalog::logLine(now, message);
        return out;
    }
    if (op == QLatin1String("log-tail")) {
        const int lines = input.value(QStringLiteral("lines")).toInt(50);
        out["ok"] = true;
        out["lines"] = QJsonArray::fromStringList(PreferencesCatalog::readLogTail(rootDir, lines));
        return out;
    }
    if (op == QLatin1String("status-colors")) {
        QStringList states = {
            QStringLiteral("Healthy"), QStringLiteral("Stopped"), QStringLiteral("Not installed"),
            QStringLiteral("Not loaded"), QStringLiteral("Unverified"), QStringLiteral("Failed"),
            QStringLiteral("Port busy / unverified owner"), QStringLiteral("Router ready / no model loaded"),
            QStringLiteral("Unknown"), QStringLiteral(""), QStringLiteral("Something new")};
        if (input.value(QStringLiteral("states")).isArray()) {
            states.clear();
            for (const QJsonValue& v : input.value(QStringLiteral("states")).toArray())
                states << v.toString();
        }
        QJsonArray samples;
        const QMap<QString, QString> pal = PreferencesCatalog::palette();
        for (const QString& s : states) {
            const QString key = PreferencesCatalog::statusColorKey(s);
            QJsonObject row;
            row["state"] = s;
            row["key"] = key;
            row["color"] = pal.value(key);
            samples.append(row);
        }
        out["ok"] = true;
        out["samples"] = samples;
        return out;
    }
    if (op == QLatin1String("palette")) {
        QJsonObject pal;
        const QMap<QString, QString> p = PreferencesCatalog::palette();
        for (auto it = p.begin(); it != p.end(); ++it)
            pal[it.key()] = it.value();
        out["ok"] = true;
        out["palette"] = pal;
        return out;
    }
    if (op == QLatin1String("ui-language")) {
        out["ok"] = true;
        out["ui_language"] = PreferencesCatalog::uiLanguage(rootDir);
        return out;
    }
    if (op == QLatin1String("set-ui-language")) {
        QString error;
        const bool ok = PreferencesCatalog::setUiLanguage(
            rootDir, input.value(QStringLiteral("language")).toString(), &error);
        out["ok"] = ok;
        out["error"] = error;
        out["ui_language"] = PreferencesCatalog::uiLanguage(rootDir);
        return out;
    }
    out["ok"] = false;
    out["error"] = QStringLiteral("unknown op");
    return out;
}

QJsonObject homeToJson(const HomeState& h)
{
    QJsonObject o;
    o["state"] = h.state;
    o["primary_action"] = h.primaryAction;
    o["secondary_action"] = h.secondaryAction;
    o["model_id"] = h.modelId;
    o["model_path"] = h.modelPath;
    o["remedy"] = h.remedy;
    o["router_state"] = h.routerState;
    o["client_state"] = h.clientState;
    o["model_registered"] = h.modelRegistered;
    o["model_loadable"] = h.modelLoadable;
    o["router_ready"] = h.routerReady;
    o["client_ready"] = h.clientReady;
    o["search_available"] = h.searchAvailable;
    o["available_memory_mib"] = static_cast<double>(h.availableMemoryMib);
    return o;
}

QJsonObject runHomeOp(const QString& rootDir, const QString& op, const QString& inputPath)
{
    QJsonObject out;
    QJsonObject input;
    if (!inputPath.isEmpty()) {
        QFile in(inputPath);
        if (in.open(QIODevice::ReadOnly)) {
            input = QJsonDocument::fromJson(in.readAll()).object();
            in.close();
        }
    }
    if (op == QLatin1String("states")) {
        QJsonArray arr;
        for (const QString& s : HomeCatalog::states()) {
            QJsonObject o;
            o["state"] = s;
            o["primary_action"] = HomeCatalog::primaryActionFor(s);
            o["secondary_action"] = HomeCatalog::secondaryActionFor(s);
            arr.append(o);
        }
        out["ok"] = true;
        out["states"] = arr;
        return out;
    }
    if (op == QLatin1String("state") || op.isEmpty()) {
        const QString routerState = input.value(QStringLiteral("router_state")).toString(QStringLiteral("Stopped"));
        const qint64 mem = static_cast<qint64>(input.value(QStringLiteral("available_memory_mib")).toDouble(-1));
        out["ok"] = true;
        out["home"] = homeToJson(HomeCatalog::evaluate(rootDir, routerState, mem));
        return out;
    }
    out["ok"] = false;
    out["error"] = QStringLiteral("unknown op");
    return out;
}

} // namespace

int main(int argc, char** argv)
{
    QElapsedTimer startupTimer;
    startupTimer.start();
    QApplication app(argc, argv);
    QApplication::setApplicationName(QStringLiteral("PaiestaControl"));
    QApplication::setApplicationVersion(QStringLiteral("2.1.0"));

    QCommandLineParser parser;
    parser.addHelpOption();
    parser.addVersionOption();
    QCommandLineOption rootOption(QStringLiteral("root"), QStringLiteral("Paiesta install root"), QStringLiteral("dir"));
    QCommandLineOption smokeOption(QStringLiteral("smoke"), QStringLiteral("Run the smoke sequence and exit"), QStringLiteral("log"));
    QCommandLineOption probeOption(QStringLiteral("probe"), QStringLiteral("Measure startup and private memory, then exit"), QStringLiteral("log"));
    QCommandLineOption measureOption(QStringLiteral("measure"), QStringLiteral("Sample own memory/CPU for --seconds, then exit"), QStringLiteral("log"));
    QCommandLineOption secondsOption(QStringLiteral("seconds"), QStringLiteral("Sampling duration for --measure"), QStringLiteral("n"), QStringLiteral("30"));
    QCommandLineOption trayOption(QStringLiteral("tray"), QStringLiteral("Hide the window after startup (tray state)"));
    QCommandLineOption shotOption(QStringLiteral("screenshot"), QStringLiteral("Save a window screenshot (visible mode)"), QStringLiteral("png"));
    QCommandLineOption tabOption(QStringLiteral("tab"), QStringLiteral("Tab index to show for --measure/--screenshot"), QStringLiteral("n"));
    QCommandLineOption subTabOption(QStringLiteral("subtab"), QStringLiteral("Sub-tab index for Settings/Diagnostics screenshots"), QStringLiteral("n"));
    QCommandLineOption demoOption(QStringLiteral("demo-service"), QStringLiteral("Run the headless ownership-transfer demo and exit"), QStringLiteral("log"));
    QCommandLineOption pythonOption(QStringLiteral("python"), QStringLiteral("Python executable for --demo-service"), QStringLiteral("exe"));
    QCommandLineOption scriptOption(QStringLiteral("script"), QStringLiteral("Disposable service script for --demo-service"), QStringLiteral("py"));
    QCommandLineOption portOption(QStringLiteral("port"), QStringLiteral("Port for --demo-service"), QStringLiteral("n"), QStringLiteral("18991"));
    QCommandLineOption modelsOpOption(QStringLiteral("models-op"), QStringLiteral("Run one headless model-settings operation and exit"), QStringLiteral("log"));
    QCommandLineOption clientsOpOption(QStringLiteral("clients-op"), QStringLiteral("Run one headless client-adapter operation and exit"), QStringLiteral("log"));
    QCommandLineOption packagesOpOption(QStringLiteral("packages-op"), QStringLiteral("Run one headless tool-package operation and exit"), QStringLiteral("log"));
    QCommandLineOption agentOpOption(QStringLiteral("agent-op"), QStringLiteral("Run one headless agent-layer query and exit"), QStringLiteral("log"));
    QCommandLineOption tasksOpOption(QStringLiteral("tasks-op"), QStringLiteral("Run one headless tasks-layer operation and exit"), QStringLiteral("log"));
    QCommandLineOption prefsOpOption(QStringLiteral("prefs-op"), QStringLiteral("Run one headless preferences/diagnostics operation and exit"), QStringLiteral("log"));
    QCommandLineOption homeOpOption(QStringLiteral("home-op"), QStringLiteral("Run one headless Home state query and exit"), QStringLiteral("log"));
    QCommandLineOption uiCheckOption(QStringLiteral("ui-check"), QStringLiteral("Report navigation/accessibility facts and exit"), QStringLiteral("log"));
    QCommandLineOption idOption(QStringLiteral("id"), QStringLiteral("Task ID for --tasks-op"), QStringLiteral("id"));
    QCommandLineOption commandOption(QStringLiteral("command"), QStringLiteral("Engine command for --tasks-op"), QStringLiteral("name"));
    QCommandLineOption opOption(QStringLiteral("op"), QStringLiteral("Operation for --models-op/--clients-op/--packages-op"), QStringLiteral("name"));
    QCommandLineOption inputOption(QStringLiteral("input"), QStringLiteral("JSON input for --models-op"), QStringLiteral("json"));
    parser.addOption(rootOption);
    parser.addOption(smokeOption);
    parser.addOption(probeOption);
    parser.addOption(measureOption);
    parser.addOption(secondsOption);
    parser.addOption(trayOption);
    parser.addOption(shotOption);
    parser.addOption(tabOption);
    parser.addOption(subTabOption);
    parser.addOption(demoOption);
    parser.addOption(pythonOption);
    parser.addOption(scriptOption);
    parser.addOption(portOption);
    parser.addOption(modelsOpOption);
    parser.addOption(clientsOpOption);
    parser.addOption(packagesOpOption);
    parser.addOption(agentOpOption);
    parser.addOption(tasksOpOption);
    parser.addOption(prefsOpOption);
    parser.addOption(homeOpOption);
    parser.addOption(uiCheckOption);
    parser.addOption(idOption);
    parser.addOption(commandOption);
    parser.addOption(opOption);
    parser.addOption(inputOption);
    parser.process(app);
    {
        QFile versionFile(QDir(parser.value(rootOption)).filePath(QStringLiteral("VERSION")));
        if (versionFile.open(QIODevice::ReadOnly)) {
            const QString version = QString::fromUtf8(versionFile.readAll()).trimmed();
            if (!version.isEmpty())
                QApplication::setApplicationVersion(version);
        }
    }

    if (parser.isSet(demoOption)) {
        const QString logPath = parser.value(demoOption);
        const QString rootDir = parser.value(rootOption);
        const QString python = parser.value(pythonOption);
        const QString script = parser.value(scriptOption);
        const quint16 port = static_cast<quint16>(parser.value(portOption).toUShort());
        QJsonObject out = runServiceDemo(rootDir, python, script, port);
        writeJson(logPath, out);
        return out.value(QStringLiteral("all_ok")).toBool() ? 0 : 1;
    }
    if (parser.isSet(modelsOpOption)) {
        const QJsonObject out = runModelsOp(parser.value(rootOption), parser.value(opOption),
                                            parser.value(inputOption));
        writeJson(parser.value(modelsOpOption), out);
        return out.value(QStringLiteral("ok")).toBool() ? 0 : 1;
    }
    if (parser.isSet(clientsOpOption)) {
        const QJsonObject out = runClientsOp(parser.value(rootOption), parser.value(opOption),
                                             parser.value(inputOption));
        writeJson(parser.value(clientsOpOption), out);
        return out.value(QStringLiteral("ok")).toBool() ? 0 : 1;
    }
    if (parser.isSet(packagesOpOption)) {
        const QJsonObject out = runPackagesOp(parser.value(rootOption), parser.value(opOption),
                                              parser.value(inputOption));
        writeJson(parser.value(packagesOpOption), out);
        return out.value(QStringLiteral("ok")).toBool() ? 0 : 1;
    }
    if (parser.isSet(agentOpOption)) {
        writeJson(parser.value(agentOpOption), runAgentOp(parser.value(rootOption)));
        return 0;
    }
    if (parser.isSet(tasksOpOption)) {
        const QJsonObject out = runTasksOp(parser.value(rootOption), parser.value(opOption),
                                           parser.value(inputOption), parser.value(idOption),
                                           parser.value(commandOption), parser.value(pythonOption));
        writeJson(parser.value(tasksOpOption), out);
        return out.value(QStringLiteral("ok")).toBool() ? 0 : 1;
    }
    if (parser.isSet(prefsOpOption)) {
        const QJsonObject out = runPrefsOp(parser.value(rootOption), parser.value(opOption),
                                           parser.value(inputOption));
        writeJson(parser.value(prefsOpOption), out);
        return out.value(QStringLiteral("ok")).toBool() ? 0 : 1;
    }
    if (parser.isSet(homeOpOption)) {
        const QJsonObject out = runHomeOp(parser.value(rootOption), parser.value(opOption),
                                          parser.value(inputOption));
        writeJson(parser.value(homeOpOption), out);
        return out.value(QStringLiteral("ok")).toBool() ? 0 : 1;
    }

    MainWindow window(parser.value(rootOption));
    if (parser.isSet(uiCheckOption)) {
        window.runUiCheck(parser.value(uiCheckOption));
        return 0;
    }
    if (parser.isSet(probeOption)) {
        window.show();
        QCoreApplication::processEvents();
        const qint64 startupMs = startupTimer.elapsed();
        const QString logPath = parser.value(probeOption);
        QTimer::singleShot(500, &app, [&app, &window, startupMs, logPath]() {
            QJsonObject o;
            o["startup_ms"] = static_cast<double>(startupMs);
            o["qt_version"] = QString::fromLatin1(qVersion());
            o["device_pixel_ratio"] = window.devicePixelRatioF();
            o["screen_dpr"] = window.screen() ? window.screen()->devicePixelRatio() : 1.0;
#ifdef Q_OS_WIN
            const QJsonObject s = sampleSelf(0.0, 0.0, logicalProcessors());
            o["private_mib"] = s.value("private_mib");
            o["working_set_mib"] = s.value("working_set_mib");
            o["handles"] = s.value("handles");
#endif
            writeJson(logPath, o);
            app.quit();
        });
    } else if (parser.isSet(measureOption)) {
        const QString logPath = parser.value(measureOption);
        const int seconds = qMax(1, parser.value(secondsOption).toInt());
        const bool tray = parser.isSet(trayOption);
        const QString shotPath = parser.value(shotOption);
        window.show();
        QCoreApplication::processEvents();
        const qint64 startupMs = startupTimer.elapsed();

        QJsonArray samples;
        QVector<double> privateValues;
        QVector<double> cpuValues;
        int tick = 0;
#ifdef Q_OS_WIN
        const int cores = logicalProcessors();
        double lastCpu = processCpuSeconds();
        QElapsedTimer wall;
        wall.start();
#endif
        if (tray)
            QTimer::singleShot(400, &window, [&window]() { window.hide(); });
        if (parser.isSet(tabOption)) {
            const int tabIndex = parser.value(tabOption).toInt();
            QTimer::singleShot(650, &window, [&window, tabIndex]() { window.selectTab(tabIndex); });
        }
        if (parser.isSet(subTabOption)) {
            const int subIndex = parser.value(subTabOption).toInt();
            QTimer::singleShot(720, &window, [&window, subIndex]() { window.selectSubTab(subIndex); });
        }
        if (!shotPath.isEmpty() && !tray)
            QTimer::singleShot(850, &window, [&window, shotPath]() { window.grab().save(shotPath); });

        auto* timer = new QTimer(&app);
        timer->setInterval(1000);
        QObject::connect(timer, &QTimer::timeout, &app, [&, timer]() {
            ++tick;
#ifdef Q_OS_WIN
            const double nowCpu = processCpuSeconds();
            const double wallSeconds = wall.elapsed() / 1000.0;
            QJsonObject s = sampleSelf(nowCpu - lastCpu, wallSeconds, cores);
            lastCpu = nowCpu;
            wall.restart();
            s["t"] = tick;
            samples.append(s);
            privateValues.append(s.value("private_mib").toDouble());
            cpuValues.append(s.value("cpu_percent").toDouble());
#endif
            if (tick >= seconds) {
                timer->stop();
                QJsonObject o;
                o["startup_ms"] = static_cast<double>(startupMs);
                o["seconds"] = seconds;
                o["tray"] = tray;
                o["qt_version"] = QString::fromLatin1(qVersion());
                o["device_pixel_ratio"] = window.devicePixelRatioF();
                o["screen_dpr"] = window.screen() ? window.screen()->devicePixelRatio() : 1.0;
                o["samples"] = samples;
                o["median_private_mib"] = median(privateValues);
                o["peak_private_mib"] = privateValues.isEmpty() ? 0.0 : *std::max_element(privateValues.begin(), privateValues.end());
                o["median_cpu_percent"] = median(cpuValues);
                o["peak_cpu_percent"] = cpuValues.isEmpty() ? 0.0 : *std::max_element(cpuValues.begin(), cpuValues.end());
                o["helper_processes"] = 0;
                writeJson(logPath, o);
                app.quit();
            }
        });
        timer->start();
    } else if (parser.isSet(smokeOption)) {
        window.runSmoke(parser.value(smokeOption));
    } else {
        window.show();
    }
    return app.exec();
}
