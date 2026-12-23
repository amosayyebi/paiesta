#include <QtTest>

#include "ConfigStore.h"
#include "AgentCatalog.h"
#include "ClientAdapters.h"
#include "HomeCatalog.h"
#include "ModelInventory.h"
#include "ModelLibrary.h"
#include "ModelSettings.h"
#include "ModuleSupervisor.h"
#include "Notifier.h"
#include "PreferencesCatalog.h"
#include "ProcessInspector.h"
#include "ServiceController.h"
#include "ServiceRegistry.h"
#include "SelfTestBridge.h"
#include "SimulatedService.h"
#include "TaskBridge.h"
#include "TaskCatalog.h"
#include "TelemetrySampler.h"
#include "ToolPackages.h"

#include <QDir>
#include <QDateTime>
#include <QCryptographicHash>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QHostAddress>
#include <QProcess>
#include <QStandardPaths>
#include <QTcpServer>
#include <QTemporaryDir>

class CoreTests : public QObject {
    Q_OBJECT
private slots:
    void statusRecordIsBounded();
    void processIdentityDetectsReuse();
    void serviceClassification();
    void serviceStopRefusesUnownedAndReused();
    void telemetrySamplerRunsOffThread();
    void modelInventoryReadsWithoutCopying();
    void modelSettingsEditKeepsSingleStartupAndUnknownFields();
    void modelSettingsAddNewModel();
    void modelSettingsRejectsInvalidInput();
    void modelSettingsLimit();
    void modelLibraryInventoryAndCache();
    void modelLibraryRecommendationsAndPolicy();
    void modelLibraryAcquisitionAndRemoval();
    void modelSettingsStartupAndChatIndependent();
    void configStoreExternalEditAndJournalReconcile();
    void modelSettingsPostponeRestart();
    void modelSettingsVisionStatusAndToggle();
    void clientAdaptersIndependentAndReversible();
    void clientVerificationInvalidatesOnChange();
    void toolPackagesManifestAndProfiles();
    void toolPackagesPermissionsAndOperationLog();
    void agentValidateConfig();
    void agentMcpServersAndToolStates();
    void agentStateClassification();
    void configStoreTransactionAndRollback();
    void configStoreRepairsJournal();
    void taskBridgeDecodesUtf8AndCleansUp();
    void taskCatalogLabelsAndDescriptions();
    void taskCatalogRowsAndNote();
    void taskCatalogServiceStateAndMcpTools();
    void taskBridgeRejectsInvalidId();
    void preferencesAgentModeAndAbout();
    void preferencesLogAndStatusColors();
    void preferencesUiLanguage();
    void homeCatalogStates();
    void moduleSupervisorRetentionPolicy();
    void moduleSupervisorPendingCallBlocksEviction();
    void moduleSupervisorOffAlwaysWins();
    void simulatedServiceStaysResponsive();
    void serviceControllerLifecycle();
    void serviceControllerRestart();
    void serviceControllerCrashRecovery();
    void serviceControllerRefusesForeignAndStale();
    void selfTestBridgeRunsAndParsesReport();
};

namespace {
QByteArray readAll(const QString& path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return QByteArray();
    return f.readAll();
}

quint16 freePort()
{
    QTcpServer server;
    if (!server.listen(QHostAddress::LocalHost, 0))
        return 0;
    const quint16 port = server.serverPort();
    server.close();
    return port;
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

bool writeText(const QString& path, const QByteArray& data)
{
    QDir().mkpath(QFileInfo(path).absolutePath());
    QFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate))
        return false;
    return f.write(data) == data.size();
}

bool buildModelFixture(const QString& root)
{
    QDir(root).mkpath(QStringLiteral("models"));
    QDir(root).mkpath(QStringLiteral("control"));
    const QByteArray tiny = (root + QStringLiteral("/models/tiny-Q4_K_M.gguf")).toUtf8();
    const QByteArray small = (root + QStringLiteral("/models/small-Q4_K_M.gguf")).toUtf8();
    const QByteArray mmproj = (root + QStringLiteral("/models/mmproj.gguf")).toUtf8();
    if (!writeText(root + "/models/tiny-Q4_K_M.gguf", "GGUF"))
        return false;
    if (!writeText(root + "/models/small-Q4_K_M.gguf", "GGUF"))
        return false;
    if (!writeText(root + "/models/mmproj.gguf", "MM"))
        return false;
    const QByteArray ini =
        "[*]\r\ncache-type-k = q8_0\r\n\r\n"
        "[Tiny]\r\nmodel = " + tiny + "\r\nctx-size = 4096\r\nngl = 999\r\nthreads = 5\r\nload-on-startup = 1\r\n\r\n"
        "[Small]\r\nmodel = " + small + "\r\nctx-size = 8192\r\nngl = 999\r\nthreads = 5\r\nmmproj = " + mmproj + "\r\n";
    if (!writeText(root + "/models/models.ini", ini))
        return false;
    const QByteArray cfg = R"({
  "model": "paiesta-local/Tiny",
  "theme": "dark",
  "mcp": {"custom": {"type": "local", "enabled": true}},
  "providers": {
    "other": {"models": {"x": {"name": "x"}}},
    "paiesta-local": {
      "models": {
        "Tiny": {"name": "Tiny", "capabilities": {"tools": false, "input": ["text"], "output": ["text"]}, "limit": {"context": 4096, "output": 2048}},
        "Small": {"name": "Small", "capabilities": {"tools": false, "input": ["text"], "output": ["text"]}, "limit": {"context": 8192, "output": 4096}}
      }
    }
  }
})";
    if (!writeText(root + "/opencode.json", cfg))
        return false;
    if (!writeText(root + "/llama-start.bat", "@echo off\r\nllama-server.exe --models-max 1 --port 9931\r\n"))
        return false;
    if (!writeText(root + "/control/model-limit.txt", "1"))
        return false;
    return writeText(root + "/installation.json",
                     R"({"version":"0.1.0","available_models":["Tiny"],"install_dir":"C:/x"})");
}

bool buildAgentFixture(const QString& root)
{
    QDir(root).mkpath(QStringLiteral("mcp"));
    QDir(root).mkpath(QStringLiteral(".venv-mcp1/Scripts"));
    QDir(root).mkpath(QStringLiteral("data"));
    if (!writeText(root + "/mcp/general.py", "print('ok')"))
        return false;
    if (!writeText(root + "/mcp/gateway.py", "print('ok')"))
        return false;
    if (!writeText(root + "/.venv-mcp1/Scripts/python.exe", "MZ"))
        return false;
    if (!writeText(root + "/data/qad.sqlite", "SQLite"))
        return false;
    const QString py = root + QStringLiteral("/.venv-mcp1/Scripts/python.exe");
    const QString general = root + QStringLiteral("/mcp/general.py");
    const QString gateway = root + QStringLiteral("/mcp/gateway.py");
    QJsonObject servers;
    servers["general-tools"] = QJsonObject{
        {"type", "local"},
        {"command", QJsonArray{py, general}},
    };
    servers["mizito"] = QJsonObject{
        {"type", "local"},
        {"command", QJsonArray{py, gateway}},
        {"disabled", true},
    };
    servers["remote-one"] = QJsonObject{
        {"type", "remote"},
        {"url", "http://127.0.0.1:1"},
    };
    QJsonObject cfg;
    cfg["providers"] = QJsonObject{{"paiesta-local", QJsonObject{{"models", QJsonObject{}}}}};
    cfg["mcp"] = QJsonObject{{"servers", servers}};
    return writeText(root + "/opencode.json", QJsonDocument(cfg).toJson());
}
} // namespace

void CoreTests::statusRecordIsBounded()
{
    StatusRecord r;
    r.opId = QString(100, QLatin1Char('a'));
    r.component = QStringLiteral("module_supervisor");
    r.subject = QString(300, QLatin1Char('s'));
    r.state = QStringLiteral("unloaded");
    r.previousState = QStringLiteral("resident");
    r.reason = QString(500, QLatin1Char('r'));
    r.recoveryAction = QStringLiteral("worker_starts_on_next_call");
    r.managed = true;
    r.ownerPid = 24412;
    const QJsonObject o = r.toJson();
    QVERIFY(o.value("op_id").toString().size() <= 64);
    QVERIFY(o.value("subject").toString().size() <= 120);
    QVERIFY(o.value("reason").toString().size() <= 200);
    QVERIFY(!o.contains("arguments"));
    QVERIFY(!o.contains("content"));
    QVERIFY(!o.contains("credentials"));
    QCOMPARE(o.value("managed").toBool(), true);
    QCOMPARE(o.value("owner_pid").toInt(), 24412);
    QVERIFY(QDateTime::fromString(o.value("last_sample_utc").toString(), Qt::ISODate).isValid());
}

void CoreTests::processIdentityDetectsReuse()
{
    const ProcessIdentity self = ProcessInspector::inspect(QCoreApplication::applicationPid());
    QVERIFY(self.valid());
    QVERIFY(!self.exePath.isEmpty());
    QVERIFY(self.parentPid > 0);
    QVERIFY(ProcessInspector::isSameProcess(self, self.pid));

    ProcessIdentity reused = self;
    reused.creationTime100ns += 1; // same PID, different creation time
    QVERIFY(!ProcessInspector::isSameProcess(reused, reused.pid));
    QVERIFY(!ProcessInspector::terminateOwned(reused));
    QVERIFY(!ProcessInspector::terminateOwned(ProcessIdentity{}));
}

void CoreTests::serviceClassification()
{
    QCOMPARE(ServiceRegistry::classify("x", [] { ServiceFacts f; f.owned = true; f.portBusy = true; f.endpointOwned = true; f.healthy = true; return f; }()),
             QStringLiteral("Healthy"));
    QCOMPARE(ServiceRegistry::classify("x", [] { ServiceFacts f; f.owned = true; f.portBusy = true; f.endpointOwned = false; return f; }()),
             QStringLiteral("Port ownership unverified"));
    QCOMPARE(ServiceRegistry::classify("x", [] { ServiceFacts f; f.owned = true; f.elapsedSeconds = 5; return f; }()),
             QStringLiteral("Starting"));
    QCOMPARE(ServiceRegistry::classify("x", [] { ServiceFacts f; f.owned = true; f.elapsedSeconds = 300; return f; }()),
             QStringLiteral("Unhealthy"));
    QCOMPARE(ServiceRegistry::classify("llama.cpp", [] { ServiceFacts f; f.owned = true; f.portBusy = true; f.endpointOwned = true; f.healthy = true; f.modelState = "Not loaded"; return f; }()),
             QStringLiteral("Router ready / no model loaded"));
    QCOMPARE(ServiceRegistry::classify("llama.cpp", [] { ServiceFacts f; f.owned = true; f.portBusy = true; f.endpointOwned = true; f.healthy = true; f.modelState = "Loading"; return f; }()),
             QStringLiteral("Model loading"));
    QCOMPARE(ServiceRegistry::classify("x", [] { ServiceFacts f; f.portBusy = true; f.identityVerified = true; return f; }()),
             QStringLiteral("External / verified"));
    QCOMPARE(ServiceRegistry::classify("x", [] { ServiceFacts f; f.portBusy = true; return f; }()),
             QStringLiteral("Port busy / unverified owner"));
    QCOMPARE(ServiceRegistry::classify("x", [] { ServiceFacts f; f.exeExists = false; return f; }()),
             QStringLiteral("Not installed"));
    QCOMPARE(ServiceRegistry::classify("x", [] { return ServiceFacts{}; }()),
             QStringLiteral("Stopped"));

    Notifier notifier;
    ServiceRegistry registry(&notifier);
    ServiceEntry external;
    external.name = QStringLiteral("searxng");
    external.external = true;
    registry.addService(external);
    ServiceFacts busy;
    busy.portBusy = true;
    busy.owned = true; // must be ignored for external services
    QCOMPARE(registry.refreshState("searxng", busy), QStringLiteral("Port busy / unverified owner"));
    QVERIFY(!registry.stopOwned("searxng"));
}

void CoreTests::serviceStopRefusesUnownedAndReused()
{
    Notifier notifier;
    ServiceRegistry registry(&notifier);
    ServiceEntry e;
    e.name = QStringLiteral("test-service");
    registry.addService(e);
    QVERIFY(!registry.stopOwned("test-service")); // unowned: never terminate

    ProcessIdentity fake;
    fake.pid = QCoreApplication::applicationPid();
    fake.exePath = QStringLiteral("C:/nowhere.exe");
    fake.creationTime100ns = 12345;
    QVERIFY(registry.setOwner("test-service", fake));
    QVERIFY(!registry.stopOwned("test-service")); // identity mismatch -> Ownership unknown
    QCOMPARE(registry.find("test-service")->state, QStringLiteral("Ownership unknown"));
    QVERIFY(!registry.find("test-service")->owner.valid());
}

void CoreTests::telemetrySamplerRunsOffThread()
{
    TelemetrySampler sampler;
    QSignalSpy spy(&sampler, &TelemetrySampler::sampleReady);
    sampler.start(300);
    QTRY_VERIFY_WITH_TIMEOUT(spy.count() >= 1, 5000);
    const auto sample = spy.at(0).at(0).value<TelemetrySample>();
    QVERIFY(sample.totalMemoryMib > 0);
    QVERIFY(sample.availableMemoryMib > 0);
    QVERIFY(sample.ownPrivateMib > 0);
    QVERIFY(sample.diskFreeMib > 0);
    sampler.setActive(false);
    QTest::qWait(400);
    const int afterPause = spy.count();
    QTest::qWait(900);
    QCOMPARE(spy.count(), afterPause); // no polling while hidden/inactive
    sampler.stop();
}

void CoreTests::modelInventoryReadsWithoutCopying()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QDir root(dir.path());
    QVERIFY(root.mkpath("models"));
    const QString gguf = root.filePath("models/tiny-Q4_K_M.gguf");
    {
        QFile f(gguf);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("GGUF");
    }
    const qint64 sizeBefore = QFileInfo(gguf).size();
    const QDateTime mtimeBefore = QFileInfo(gguf).lastModified();

    QFile ini(root.filePath("models/models.ini"));
    QVERIFY(ini.open(QIODevice::WriteOnly));
    ini.write("[*]\ncache-type-k = q8_0\n\n"
              "[Tiny]\nmodel = " + gguf.toUtf8() + "\nctx-size = 4096\nngl = 999\nthreads = 5\nload-on-startup = 1\n\n"
              "[Missing]\nmodel = " + root.filePath("models/missing.gguf").toUtf8() + "\n");
    ini.close();
    QFile cfg(root.filePath("opencode.json"));
    QVERIFY(cfg.open(QIODevice::WriteOnly));
    cfg.write(R"({"providers":{"paiesta-local":{"models":{"Tiny":{"capabilities":{"tools":true}}}}}})");
    cfg.close();

    const auto entries = ModelInventory::scan(dir.path());
    QCOMPARE(entries.size(), 2);
    const ModelEntry tiny = entries.at(0);
    QCOMPARE(tiny.id, QStringLiteral("Tiny"));
    QVERIFY(tiny.exists);
    QCOMPARE(tiny.quant, QStringLiteral("Q4_K_M"));
    QCOMPARE(tiny.contextSize, 4096);
    QVERIFY(tiny.loadOnStartup);
    QVERIFY(tiny.toolsCapable);
    QVERIFY(!entries.at(1).exists);
    QCOMPARE(QFileInfo(gguf).size(), sizeBefore);
    QCOMPARE(QFileInfo(gguf).lastModified(), mtimeBefore);
}

void CoreTests::modelSettingsEditKeepsSingleStartupAndUnknownFields()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildModelFixture(dir.path()));

    QString error;
    const ModelSettingsValues before = ModelSettings::current(dir.path(), QStringLiteral("Small"), &error);
    QVERIFY2(error.isEmpty(), qPrintable(error));
    QCOMPARE(before.ctxSize, 8192);
    QCOMPARE(before.ngl, 999);
    QCOMPARE(before.threads, 5);
    QCOMPARE(before.outputLimit, 4096);
    QCOMPARE(before.loadOnStartup, false);
    QCOMPARE(before.toolsCapable, false);

    ModelSettingsValues v = before;
    v.ctxSize = 16384;
    v.ngl = 500;
    v.threads = 4;
    v.loadOnStartup = true;
    v.toolsCapable = true;
    v.outputLimit = 8192;
    QVERIFY2(ModelSettings::save(dir.path(), v, false, &error), qPrintable(error));

    const QString ini = QString::fromUtf8(readAll(dir.filePath(QStringLiteral("models/models.ini"))));
    const int smallSection = ini.indexOf(QStringLiteral("[Small]"));
    QVERIFY(smallSection >= 0);
    QVERIFY(ini.mid(smallSection).contains(QStringLiteral("model = ")));
    QVERIFY(ini.contains(QStringLiteral("ctx-size = 16384\r\n")));
    QVERIFY(ini.contains(QStringLiteral("ngl = 500\r\n")));
    QVERIFY(ini.contains(QStringLiteral("threads = 4\r\n")));
    QVERIFY(ini.contains(QStringLiteral("load-on-startup = 1\r\n")));
    QVERIFY(ini.contains(QStringLiteral("mmproj = "))); // untouched key preserved
    // Exactly one model may auto-load: Tiny's load-on-startup was cleared.
    const int losCount = ini.count(QStringLiteral("load-on-startup"));
    QCOMPARE(losCount, 1);
    const int tinyPos = ini.indexOf(QStringLiteral("[Tiny]"));
    const int smallPos = ini.indexOf(QStringLiteral("[Small]"));
    QVERIFY(tinyPos >= 0 && smallPos > tinyPos);
    QVERIFY(!ini.mid(tinyPos, smallPos - tinyPos).contains(QStringLiteral("load-on-startup")));

    const QJsonObject cfg = QJsonDocument::fromJson(readAll(dir.filePath(QStringLiteral("opencode.json")))).object();
    QCOMPARE(cfg.value(QStringLiteral("theme")).toString(), QStringLiteral("dark")); // unknown field preserved
    QVERIFY(cfg.value(QStringLiteral("mcp")).toObject().contains(QStringLiteral("custom")));
    QVERIFY(cfg.value(QStringLiteral("providers")).toObject().contains(QStringLiteral("other")));
    const QJsonObject small = cfg.value(QStringLiteral("providers")).toObject()
                                  .value(QStringLiteral("paiesta-local")).toObject()
                                  .value(QStringLiteral("models")).toObject()
                                  .value(QStringLiteral("Small")).toObject();
    QCOMPARE(small.value(QStringLiteral("capabilities")).toObject().value(QStringLiteral("tools")).toBool(), true);
    QCOMPARE(small.value(QStringLiteral("limit")).toObject().value(QStringLiteral("context")).toInt(), 16384);
    QCOMPARE(small.value(QStringLiteral("limit")).toObject().value(QStringLiteral("output")).toInt(), 8192);
    QCOMPARE(cfg.value(QStringLiteral("model")).toString(), QStringLiteral("paiesta-local/Tiny"));

    const QString bat = QString::fromUtf8(readAll(dir.filePath(QStringLiteral("llama-start.bat"))));
    QVERIFY(bat.contains(QStringLiteral("--models-max 1")));
    const QJsonObject inst = QJsonDocument::fromJson(readAll(dir.filePath(QStringLiteral("installation.json")))).object();
    QCOMPARE(inst.value(QStringLiteral("install_dir")).toString(), QStringLiteral("C:/x"));
    const QJsonArray available = inst.value(QStringLiteral("available_models")).toArray();
    QCOMPARE(available.size(), 2);
    QCOMPARE(available.at(0).toString(), QStringLiteral("Small"));
    QCOMPARE(available.at(1).toString(), QStringLiteral("Tiny"));

    const ModelSettingsValues after = ModelSettings::current(dir.path(), QStringLiteral("Small"), &error);
    QCOMPARE(after.ctxSize, 16384);
    QCOMPARE(after.ngl, 500);
    QCOMPARE(after.threads, 4);
    QCOMPARE(after.outputLimit, 8192);
    QCOMPARE(after.loadOnStartup, true);
    QCOMPARE(after.toolsCapable, true);
}

void CoreTests::modelSettingsAddNewModel()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildModelFixture(dir.path()));

    // Model-free install: the agent default points at a model whose file is missing.
    QJsonObject cfg = QJsonDocument::fromJson(readAll(dir.filePath(QStringLiteral("opencode.json")))).object();
    cfg[QStringLiteral("model")] = QStringLiteral("paiesta-local/Missing");
    QJsonObject providers = cfg.value(QStringLiteral("providers")).toObject();
    QJsonObject local = providers.value(QStringLiteral("paiesta-local")).toObject();
    QJsonObject catalog = local.value(QStringLiteral("models")).toObject();
    QJsonObject missing;
    missing[QStringLiteral("name")] = QStringLiteral("Missing");
    missing[QStringLiteral("capabilities")] = QJsonObject{{QStringLiteral("tools"), false}};
    missing[QStringLiteral("limit")] = QJsonObject{{QStringLiteral("context"), 4096}, {QStringLiteral("output"), 2048}};
    catalog[QStringLiteral("Missing")] = missing;
    local[QStringLiteral("models")] = catalog;
    providers[QStringLiteral("paiesta-local")] = local;
    cfg[QStringLiteral("providers")] = providers;
    QVERIFY(writeText(dir.filePath(QStringLiteral("opencode.json")), QJsonDocument(cfg).toJson()));
    QVERIFY(writeText(dir.filePath(QStringLiteral("models/new-Q4_K_M.gguf")), "GGUF"));

    ModelSettingsValues v;
    v.name = QStringLiteral("NewModel");
    v.isNew = true;
    v.modelPath = dir.filePath(QStringLiteral("models/new-Q4_K_M.gguf"));
    v.ctxSize = 8192;
    v.ngl = 999;
    v.threads = 5;
    v.loadOnStartup = false;
    v.toolsCapable = true;
    v.outputLimit = 4096;
    QString error;
    QVERIFY2(ModelSettings::save(dir.path(), v, false, &error), qPrintable(error));

    const QString ini = QString::fromUtf8(readAll(dir.filePath(QStringLiteral("models/models.ini"))));
    QVERIFY(ini.endsWith(QStringLiteral("[NewModel]\r\nmodel = ") + v.modelPath
                         + QStringLiteral("\r\nctx-size = 8192\r\nngl = 999\r\nthreads = 5\r\n")));
    // The new model has no load-on-startup; Tiny's existing startup flag is untouched.
    QVERIFY(!ini.mid(ini.indexOf(QStringLiteral("[NewModel]"))).contains(QStringLiteral("load-on-startup")));
    QVERIFY(ini.mid(ini.indexOf(QStringLiteral("[Tiny]")), ini.indexOf(QStringLiteral("[Small]")) - ini.indexOf(QStringLiteral("[Tiny]")))
                .contains(QStringLiteral("load-on-startup = 1")));

    const QJsonObject outCfg = QJsonDocument::fromJson(readAll(dir.filePath(QStringLiteral("opencode.json")))).object();
    QCOMPARE(outCfg.value(QStringLiteral("model")).toString(), QStringLiteral("paiesta-local/NewModel"));
    const QJsonObject entry = outCfg.value(QStringLiteral("providers")).toObject()
                                  .value(QStringLiteral("paiesta-local")).toObject()
                                  .value(QStringLiteral("models")).toObject()
                                  .value(QStringLiteral("NewModel")).toObject();
    QCOMPARE(entry.value(QStringLiteral("name")).toString(), QStringLiteral("NewModel"));
    QCOMPARE(entry.value(QStringLiteral("capabilities")).toObject().value(QStringLiteral("tools")).toBool(), true);
    QCOMPARE(entry.value(QStringLiteral("capabilities")).toObject().value(QStringLiteral("input")).toArray().at(0).toString(),
             QStringLiteral("text"));
    QCOMPARE(entry.value(QStringLiteral("limit")).toObject().value(QStringLiteral("context")).toInt(), 8192);
    QCOMPARE(entry.value(QStringLiteral("limit")).toObject().value(QStringLiteral("output")).toInt(), 4096);

    const QJsonArray available = QJsonDocument::fromJson(readAll(dir.filePath(QStringLiteral("installation.json"))))
                                     .object().value(QStringLiteral("available_models")).toArray();
    QCOMPARE(available.size(), 3);
    QCOMPARE(available.at(0).toString(), QStringLiteral("NewModel"));
    QCOMPARE(available.at(1).toString(), QStringLiteral("Small"));
    QCOMPARE(available.at(2).toString(), QStringLiteral("Tiny"));
}

void CoreTests::modelSettingsRejectsInvalidInput()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildModelFixture(dir.path()));
    const QByteArray iniBefore = readAll(dir.filePath(QStringLiteral("models/models.ini")));
    const QByteArray cfgBefore = readAll(dir.filePath(QStringLiteral("opencode.json")));
    const QByteArray batBefore = readAll(dir.filePath(QStringLiteral("llama-start.bat")));

    ModelSettingsValues base = ModelSettings::current(dir.path(), QStringLiteral("Small"));
    QString error;

    ModelSettingsValues bad = base;
    bad.name = QStringLiteral("bad name!");
    QVERIFY(!ModelSettings::save(dir.path(), bad, false, &error));
    QCOMPARE(error, QStringLiteral("Model name may only contain letters, digits, dot, underscore and hyphen."));

    bad = base;
    bad.ctxSize = 512;
    QVERIFY(!ModelSettings::save(dir.path(), bad, false, &error));
    QCOMPARE(error, QStringLiteral("Context must be between 1024 and 262144."));

    bad = base;
    bad.outputLimit = 9000; // > ctxSize
    QVERIFY(!ModelSettings::save(dir.path(), bad, false, &error));
    QCOMPARE(error, QStringLiteral("Output limit must be between 1 and the context size."));

    bad = base;
    bad.ngl = 1000;
    QVERIFY(!ModelSettings::save(dir.path(), bad, false, &error));
    QCOMPARE(error, QStringLiteral("GPU layers (ngl) must be between 0 and 999."));

    bad = base;
    bad.threads = 0;
    QVERIFY(!ModelSettings::save(dir.path(), bad, false, &error));
    QCOMPARE(error, QStringLiteral("Threads must be between 1 and 256."));

    bad = base;
    bad.isNew = true;
    bad.name = QStringLiteral("Tiny");
    bad.modelPath = dir.filePath(QStringLiteral("models/tiny-Q4_K_M.gguf"));
    QVERIFY(!ModelSettings::save(dir.path(), bad, false, &error));
    QCOMPARE(error, QStringLiteral("Model already present in models.ini: Tiny"));

    bad = base;
    bad.isNew = true;
    bad.name = QStringLiteral("Fresh");
    bad.modelPath.clear();
    QVERIFY(!ModelSettings::save(dir.path(), bad, false, &error));
    QCOMPARE(error, QStringLiteral("A new model requires a file path."));

    QVERIFY(!ModelSettings::save(dir.path(), base, true, &error));
    QCOMPARE(error, QStringLiteral("Stop llama Router before changing model settings."));

    // Nothing was written by any rejected call.
    QCOMPARE(readAll(dir.filePath(QStringLiteral("models/models.ini"))), iniBefore);
    QCOMPARE(readAll(dir.filePath(QStringLiteral("opencode.json"))), cfgBefore);
    QCOMPARE(readAll(dir.filePath(QStringLiteral("llama-start.bat"))), batBefore);
}

void CoreTests::modelSettingsLimit()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildModelFixture(dir.path()));
    QString error;
    QVERIFY2(ModelSettings::setModelLimit(dir.path(), 2, false, &error), qPrintable(error));
    QCOMPARE(readAll(dir.filePath(QStringLiteral("control/model-limit.txt"))), QByteArray("2"));
    QVERIFY(QString::fromUtf8(readAll(dir.filePath(QStringLiteral("llama-start.bat"))))
                .contains(QStringLiteral("--models-max 2")));
    QCOMPARE(ModelInventory::modelLimit(dir.path()), 2);

    QVERIFY(!ModelSettings::setModelLimit(dir.path(), 4, false, &error));
    QCOMPARE(error, QStringLiteral("Max models must be between 1 and 3."));
    QVERIFY(!ModelSettings::setModelLimit(dir.path(), 1, true, &error));
    QCOMPARE(error, QStringLiteral("Stop llama Router before changing max models."));

    // A subsequent model save keeps --models-max in lockstep with model-limit.txt.
    ModelSettingsValues v = ModelSettings::current(dir.path(), QStringLiteral("Small"));
    v.threads = 3;
    QVERIFY2(ModelSettings::save(dir.path(), v, false, &error), qPrintable(error));
    QVERIFY(QString::fromUtf8(readAll(dir.filePath(QStringLiteral("llama-start.bat"))))
                .contains(QStringLiteral("--models-max 2")));
}

void CoreTests::agentValidateConfig()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildAgentFixture(dir.path()));
    QCOMPARE(AgentCatalog::validateAgentConfig(dir.path()), QString());

    QVERIFY(writeText(dir.filePath(QStringLiteral("INSTALL-INCOMPLETE")), "x"));
    QCOMPARE(AgentCatalog::validateAgentConfig(dir.path()), QStringLiteral("Installation incomplete."));
    QVERIFY(QFile::remove(dir.filePath(QStringLiteral("INSTALL-INCOMPLETE"))));

    const QString cfgPath = dir.filePath(QStringLiteral("opencode.json"));
    const QByteArray cfgSaved = readAll(cfgPath);
    QVERIFY(QFile::remove(cfgPath));
    QCOMPARE(AgentCatalog::validateAgentConfig(dir.path()), QStringLiteral("Paiesta opencode.json not found."));
    QVERIFY(writeText(cfgPath, cfgSaved));

    {
        QJsonObject cfg = QJsonDocument::fromJson(cfgSaved).object();
        cfg.remove(QStringLiteral("providers"));
        QVERIFY(writeText(cfgPath, QJsonDocument(cfg).toJson()));
        QCOMPARE(AgentCatalog::validateAgentConfig(dir.path()),
                 QStringLiteral("Missing Paiesta project configuration."));
        QVERIFY(writeText(cfgPath, cfgSaved));
    }
    {
        QJsonObject cfg = QJsonDocument::fromJson(cfgSaved).object();
        QJsonObject mcp = cfg.value(QStringLiteral("mcp")).toObject();
        QJsonObject servers = mcp.value(QStringLiteral("servers")).toObject();
        servers[QStringLiteral("badcmd")] = QJsonObject{
            {"type", "local"}, {"command", QJsonArray{QStringLiteral("onlyone")}}};
        mcp[QStringLiteral("servers")] = servers;
        cfg[QStringLiteral("mcp")] = mcp;
        QVERIFY(writeText(cfgPath, QJsonDocument(cfg).toJson()));
        QCOMPARE(AgentCatalog::validateAgentConfig(dir.path()),
                 QStringLiteral("Invalid local MCP command: badcmd"));
    }
    {
        QJsonObject cfg = QJsonDocument::fromJson(cfgSaved).object();
        QJsonObject mcp = cfg.value(QStringLiteral("mcp")).toObject();
        QJsonObject servers = mcp.value(QStringLiteral("servers")).toObject();
        servers[QStringLiteral("outside")] = QJsonObject{
            {"type", "local"},
            {"command", QJsonArray{QDir::temp().filePath(QStringLiteral("outside.exe")),
                                   QDir::temp().filePath(QStringLiteral("outside.py"))}}};
        mcp[QStringLiteral("servers")] = servers;
        cfg[QStringLiteral("mcp")] = mcp;
        QVERIFY(writeText(cfgPath, QJsonDocument(cfg).toJson()));
        QCOMPARE(AgentCatalog::validateAgentConfig(dir.path()),
                 QStringLiteral("Local MCP outside Paiesta: outside"));
    }
}

void CoreTests::agentMcpServersAndToolStates()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildAgentFixture(dir.path()));

    const QVector<McpServer> servers = AgentCatalog::mcpServers(dir.path());
    QCOMPARE(servers.size(), 3);
    QCOMPARE(servers.at(0).name, QStringLiteral("general-tools"));
    QCOMPARE(servers.at(0).type, QStringLiteral("local"));
    QCOMPARE(servers.at(0).enabled, true);
    QCOMPARE(servers.at(0).commandInsideRoot, true);
    QCOMPARE(servers.at(0).error, QString());
    QCOMPARE(servers.at(1).name, QStringLiteral("mizito"));
    QCOMPARE(servers.at(1).enabled, false);
    QCOMPARE(servers.at(2).name, QStringLiteral("remote-one"));
    QCOMPARE(servers.at(2).type, QStringLiteral("remote"));

    const QVector<ToolRuntimeState> tools = AgentCatalog::toolStates(dir.path());
    QCOMPARE(tools.size(), 4);
    QCOMPARE(tools.at(0).name, QStringLiteral("QAD SQLite"));
    QCOMPARE(tools.at(0).state, QStringLiteral("Local DB present; not probed"));
    QCOMPARE(tools.at(1).state, QStringLiteral("Installed; on demand"));
    QCOMPARE(tools.at(2).state, QStringLiteral("Missing"));
    QCOMPARE(tools.at(3).state, QStringLiteral("Not installed"));
}

void CoreTests::agentStateClassification()
{
    QCOMPARE(AgentCatalog::classifyAgentState(false, false, QString()),
             QStringLiteral("Stopped / not owned"));
    QCOMPARE(AgentCatalog::classifyAgentState(true, false, QStringLiteral("Desktop")),
             QStringLiteral("Root exited / check backend"));
    QCOMPARE(AgentCatalog::classifyAgentState(true, true, QStringLiteral("Desktop")),
             QStringLiteral("Desktop running"));
    QCOMPARE(AgentCatalog::classifyAgentState(true, true, QStringLiteral("Web")),
             QStringLiteral("Web process running"));

    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const AgentStatus st = AgentCatalog::agentStatus(dir.path());
    QCOMPARE(st.state, QStringLiteral("Stopped / not owned"));
    QCOMPARE(st.pid, qint64(-1));
    QCOMPARE(st.endpoint, QStringLiteral("-"));
    QCOMPARE(st.owned, false);
}

void CoreTests::configStoreTransactionAndRollback()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QDir root(dir.path());
    const QString a = root.filePath("models.ini");
    const QString b = root.filePath("opencode.json");
    {
        QFile f(a);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("old-a");
    }
    {
        QFile f(b);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("{\"old\":true}");
    }
    ConfigStore store(dir.path());
    ConfigWrite wa{a, QByteArray("new-a"), false};
    ConfigWrite wb{b, QByteArray("{\"new\":true}"), true};
    QString error;
    QVERIFY2(store.transaction({wa, wb}, &error), qPrintable(error));
    QCOMPARE(readAll(a), QByteArray("new-a"));
    QCOMPARE(readAll(b), QByteArray("{\"new\":true}"));
    QVERIFY(!store.journalExists());
    const QStringList backups = root.entryList({"*.qt-bak-*"}, QDir::Files);
    QCOMPARE(backups.size(), 2);

    // Invalid JSON is rejected before touching any target.
    ConfigWrite bad{b, QByteArray("{not json"), true};
    QVERIFY(!store.transaction({ConfigWrite{a, QByteArray("changed"), false}, bad}, &error));
    QCOMPARE(readAll(a), QByteArray("new-a"));
    QCOMPARE(readAll(b), QByteArray("{\"new\":true}"));
    QVERIFY(!store.journalExists());

    // Target outside the approved root is rejected.
    ConfigWrite outside{QDir::temp().filePath("paiesta-outside-test.txt"), QByteArray("x"), false};
    QVERIFY(!store.transaction({outside}, &error));
}

void CoreTests::configStoreRepairsJournal()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QDir root(dir.path());
    QVERIFY(root.mkpath("control"));
    const QString target = root.filePath("opencode.json");
    const QString backup = target + ".qt-bak-test";
    const QString temp = target + ".qt-tmp-test";
    {
        QFile f(backup);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("{\"complete\":true}");
    }
    {
        QFile f(target);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("{\"partial\"");
    }
    {
        QFile f(temp);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("temp");
    }
    QJsonObject entry;
    entry["path"] = target;
    entry["temp"] = temp;
    entry["backup"] = backup;
    entry["existed"] = true;
    QJsonObject journal;
    journal["entries"] = QJsonArray{entry};
    QFile jf(root.filePath("control/qt-config-journal.json"));
    QVERIFY(jf.open(QIODevice::WriteOnly));
    jf.write(QJsonDocument(journal).toJson());
    jf.close();

    ConfigStore store(dir.path());
    QVERIFY(store.journalExists());
    QString error;
    QVERIFY2(store.repairJournal(&error), qPrintable(error));
    QVERIFY(!store.journalExists());
    QCOMPARE(readAll(target), QByteArray("{\"complete\":true}"));
    QVERIFY(!QFileInfo::exists(temp));
}

void CoreTests::taskBridgeDecodesUtf8AndCleansUp()
{
    const QString python = QStandardPaths::findExecutable(QStringLiteral("python"));
    if (python.isEmpty())
        QSKIP("python not found on PATH");
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QDir root(dir.path());
    QVERIFY(root.mkpath("scheduler"));
    const QString stub = root.filePath("scheduler/engine.py");
    {
        QFile f(stub);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("import json, sys\n"
                "args = sys.argv[1:]\n"
                "payload = {'command': args[0] if args else '', 'name': 'یادآوری فارسی'}\n"
                "print(json.dumps(payload, ensure_ascii=False))\n");
    }
    TaskBridge bridge(dir.path(), python, stub);
    QSignalSpy spy(&bridge, &TaskBridge::finished);
    const QString opId = bridge.runCommand(QStringLiteral("list"));
    QVERIFY(!opId.isEmpty());
    QVERIFY(bridge.isBusy());
    QVERIFY(bridge.runCommand(QStringLiteral("list")).isEmpty()); // one pending request at a time
    QTRY_VERIFY_WITH_TIMEOUT(spy.count() == 1, 10000);
    const auto result = spy.at(0).at(0).value<TaskResult>();
    QVERIFY2(result.ok, qPrintable(result.error));
    QCOMPARE(result.json.object().value("name").toString(), QStringLiteral("یادآوری فارسی"));
    QVERIFY(!bridge.isBusy());
    QVERIFY(root.entryList({"qt-task-*"}, QDir::Files).isEmpty()); // temp input removed after result
}

void CoreTests::taskCatalogLabelsAndDescriptions()
{
    QCOMPARE(TaskCatalog::actionLabel(QStringLiteral("web_search")), QStringLiteral("Web search"));
    QCOMPARE(TaskCatalog::actionLabel(QStringLiteral("memory_search")), QStringLiteral("Memory search"));
    QCOMPARE(TaskCatalog::actionLabel(QStringLiteral("memory_add")), QStringLiteral("Add to memory"));
    QCOMPARE(TaskCatalog::actionLabel(QStringLiteral("custom")), QStringLiteral("custom"));

    QCOMPARE(TaskCatalog::validTaskId(QStringLiteral("0123456789abcdef0123456789abcdef")), true);
    QCOMPARE(TaskCatalog::validTaskId(QStringLiteral("0123456789ABCDEF0123456789abcdef")), false);
    QCOMPARE(TaskCatalog::validTaskId(QStringLiteral("abc")), false);

    auto task = [](const QString& action, const QJsonValue& args) {
        QJsonObject t;
        t[QStringLiteral("action")] = action;
        t[QStringLiteral("args")] = args;
        return t;
    };
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("web_search"),
                                               QStringLiteral("{\"query\":\"سلام دنیا\"}"))),
             QStringLiteral("Search the web for: سلام دنیا"));
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("memory_search"),
                                               QStringLiteral("{\"query\":\"  خط اول\nخط\tدوم  \"}"))),
             QStringLiteral("Search saved memory for: خط اول خط دوم"));
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("memory_add"),
                                               QStringLiteral("{\"content\":\"متن\",\"subject\":\"عنوان\"}"))),
             QStringLiteral("Subject: عنوان | Content: متن"));
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("memory_add"),
                                               QStringLiteral("{\"content\":\"only\"}"))),
             QStringLiteral("Content: only"));
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("custom"),
                                               QStringLiteral("{\"a\":\"x<y\"}"))),
             QStringLiteral("{\"a\":\"x\\u003cy\"}"));
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("web_search"), QStringLiteral("not json"))),
             QStringLiteral("No task details provided"));
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("web_search"), QJsonObject())),
             QStringLiteral("{}"));
    QCOMPARE(TaskCatalog::taskDescription(task(QStringLiteral("web_search"), QJsonValue::Null)),
             QStringLiteral("No task details provided"));

    const QString shortDesc = QString(180, QLatin1Char('a'));
    QCOMPARE(TaskCatalog::displayDescription(shortDesc), shortDesc);
    const QString longDesc = QString(181, QLatin1Char('b'));
    QCOMPARE(TaskCatalog::displayDescription(longDesc).size(), 178);
    QVERIFY(TaskCatalog::displayDescription(longDesc).endsWith(QStringLiteral("\u2026")));
}

void CoreTests::taskCatalogRowsAndNote()
{
    QJsonObject active;
    active[QStringLiteral("id")] = QStringLiteral("0123456789abcdef0123456789abcdef");
    active[QStringLiteral("name")] = QStringLiteral("یادآوری");
    active[QStringLiteral("action")] = QStringLiteral("memory_search");
    active[QStringLiteral("args")] = QStringLiteral("{\"query\":\"پرسش\"}");
    active[QStringLiteral("state")] = QStringLiteral("active");
    active[QStringLiteral("next_due_utc")] = QStringLiteral("2026-12-18T14:05:00.123456+00:00");
    active[QStringLiteral("attempts")] = 2;
    active[QStringLiteral("successes")] = 1;
    active[QStringLiteral("last_status")] = QStringLiteral("success");
    QJsonObject paused = active;
    paused[QStringLiteral("state")] = QStringLiteral("paused");
    paused[QStringLiteral("last_status")] = QJsonValue::Null;

    const QVector<TaskRow> rows = TaskCatalog::rows(QJsonArray{active, paused});
    QCOMPARE(rows.size(), 2);
    QCOMPARE(rows.at(0).name, QStringLiteral("یادآوری"));
    QCOMPARE(rows.at(0).actionLabel, QStringLiteral("Memory search"));
    QCOMPARE(rows.at(0).attempts, 2);
    QCOMPARE(rows.at(0).successes, 1);
    QCOMPARE(rows.at(0).lastStatus, QStringLiteral("success"));
    const QString expectedNext =
        QDateTime::fromString(QStringLiteral("2026-12-18T14:05:00.123456+00:00"), Qt::ISODateWithMs)
            .toLocalTime()
            .toString(QStringLiteral("yyyy-MM-dd HH:mm:ss"));
    QCOMPARE(rows.at(0).nextLocal, expectedNext);
    QVERIFY(rows.at(0).nextLocal != QStringLiteral("-"));
    QCOMPARE(rows.at(1).nextLocal, QStringLiteral("-"));
    QCOMPARE(rows.at(1).lastStatus, QString());

    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QCOMPARE(TaskCatalog::note(dir.path()),
             QStringLiteral("Description shows the task parameters/query. Hover over a description to read its full text. Results in History and QAD latest_jobs. DB: data\\qad.sqlite not found under ")
                 + dir.path());
    QVERIFY(QDir(dir.path()).mkpath(QStringLiteral("data")));
    {
        QFile f(dir.filePath(QStringLiteral("data/qad.sqlite")));
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write(QByteArray(2048, 'x'));
    }
    const QString note = TaskCatalog::note(dir.path());
    QVERIFY2(note.contains(QStringLiteral("(2 KB, modified ")), qPrintable(note));
    QVERIFY(note.contains(QDir::toNativeSeparators(QDir(dir.path()).filePath(QStringLiteral("data/qad.sqlite")))));
}

void CoreTests::taskCatalogServiceStateAndMcpTools()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QCOMPARE(TaskCatalog::schedulerServiceState(dir.path(), false), QStringLiteral("Not installed"));
    QVERIFY(QDir(dir.path()).mkpath(QStringLiteral(".venv-mcp1/Scripts")));
    {
        QFile f(dir.filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe")));
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("x");
    }
    QCOMPARE(TaskCatalog::schedulerServiceState(dir.path(), false), QStringLiteral("Stopped"));
    QCOMPARE(TaskCatalog::schedulerServiceState(dir.path(), true),
             QStringLiteral("Port busy / unverified owner"));
    QCOMPARE(TaskCatalog::mcpToolNames(),
             QStringList({QStringLiteral("task_create"), QStringLiteral("task_list"),
                          QStringLiteral("task_history"), QStringLiteral("task_control")}));
}

void CoreTests::taskBridgeRejectsInvalidId()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    TaskBridge bridge(dir.path(), QStringLiteral("python"), dir.filePath(QStringLiteral("scheduler/engine.py")));
    QVERIFY(bridge.runCommand(QStringLiteral("pause"), QStringLiteral("NOT-A-VALID-ID")).isEmpty());
    QCOMPARE(bridge.lastError(), QStringLiteral("Invalid task ID"));
    QVERIFY(!bridge.isBusy());
}

void CoreTests::preferencesAgentModeAndAbout()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QCOMPARE(PreferencesCatalog::agentMode(dir.path()), QStringLiteral("Auto"));
    QString error;
    QVERIFY(PreferencesCatalog::setAgentMode(dir.path(), QStringLiteral("Web"), &error));
    QCOMPARE(readAll(dir.filePath(QStringLiteral("control/agent-mode.txt"))), QByteArray("Web\r\n"));
    QCOMPARE(PreferencesCatalog::agentMode(dir.path()), QStringLiteral("Web"));
    QVERIFY(!PreferencesCatalog::setAgentMode(dir.path(), QStringLiteral("Bogus"), &error));
    QCOMPARE(error, QStringLiteral("Invalid agent mode: Bogus"));
    QCOMPARE(PreferencesCatalog::agentMode(dir.path()), QStringLiteral("Web"));
    QVERIFY(writeText(dir.filePath(QStringLiteral("control/agent-mode.txt")), "Desktop"));
    QCOMPARE(PreferencesCatalog::agentMode(dir.path()), QStringLiteral("Desktop"));
    QVERIFY(writeText(dir.filePath(QStringLiteral("control/agent-mode.txt")), "Nonsense"));
    QCOMPARE(PreferencesCatalog::agentMode(dir.path()), QStringLiteral("Auto"));

    QCOMPARE(PreferencesCatalog::version(dir.path()), QStringLiteral("نامشخص"));
    QVERIFY(writeText(dir.filePath(QStringLiteral("VERSION")), "0.1.0\n"));
    QCOMPARE(PreferencesCatalog::version(dir.path()), QStringLiteral("0.1.0"));
    QCOMPARE(PreferencesCatalog::runtimeVersion(dir.path()), QString());
    QVERIFY(QDir(dir.path()).mkpath(QStringLiteral("logs")));
    QVERIFY(writeText(dir.filePath(QStringLiteral("logs/runtime-version.txt")), "b1234\nsecond\n"));
    QCOMPARE(PreferencesCatalog::runtimeVersion(dir.path()), QStringLiteral("b1234"));

    const AboutInfo info = PreferencesCatalog::about(dir.path());
    QCOMPARE(info.version, QStringLiteral("0.1.0"));
    QCOMPARE(info.runtimeVersion, QStringLiteral("b1234"));
    QCOMPARE(info.installPath, dir.path());
    QCOMPARE(info.website, QStringLiteral("https://paiesta.com"));
    QCOMPARE(info.hasLicense, false);
    QCOMPARE(info.hasThirdParty, false);
    QCOMPARE(info.hasRuntimeVersionFile, true);
    QVERIFY(writeText(dir.filePath(QStringLiteral("LICENSE.md")), "x"));
    QVERIFY(writeText(dir.filePath(QStringLiteral("THIRD-PARTY-NOTICES.md")), "x"));
    const AboutInfo info2 = PreferencesCatalog::about(dir.path());
    QCOMPARE(info2.hasLicense, true);
    QCOMPARE(info2.hasThirdParty, true);
}

void CoreTests::preferencesLogAndStatusColors()
{
    const QDateTime when(QDate(2026, 12, 18), QTime(10, 0, 0));
    QCOMPARE(PreferencesCatalog::logLine(when, QStringLiteral("hello")), QStringLiteral("10:00:00  hello"));

    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(PreferencesCatalog::readLogTail(dir.path(), 10).isEmpty());
    QVERIFY(PreferencesCatalog::appendLog(dir.path(), QStringLiteral("first"), when));
    QVERIFY(PreferencesCatalog::appendLog(dir.path(), QStringLiteral("دوم"), when.addSecs(1)));
    const QByteArray raw = readAll(dir.filePath(QStringLiteral("logs/control.log")));
    QVERIFY(raw.startsWith("\xEF\xBB\xBF"));
    const QStringList lines = PreferencesCatalog::readLogTail(dir.path(), 10);
    QCOMPARE(lines.size(), 2);
    QCOMPARE(lines.at(0), QStringLiteral("10:00:00  first"));
    QCOMPARE(lines.at(1), QStringLiteral("10:00:01  دوم"));
    const QStringList tail = PreferencesCatalog::readLogTail(dir.path(), 1);
    QCOMPARE(tail.size(), 1);
    QCOMPARE(tail.at(0), QStringLiteral("10:00:01  دوم"));

    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Healthy")), QStringLiteral("Good"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Stopped")), QStringLiteral("Neutral"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Not installed")), QStringLiteral("Neutral"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Not loaded")), QStringLiteral("Neutral"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Unverified")), QStringLiteral("Info"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Failed")), QStringLiteral("Bad"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Port busy / unverified owner")),
             QStringLiteral("Warn"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Router ready / no model loaded")),
             QStringLiteral("Info"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QString()), QStringLiteral("TextDim"));
    QCOMPARE(PreferencesCatalog::statusColorKey(QStringLiteral("Something new")), QStringLiteral("Neutral"));

    const QMap<QString, QString> pal = PreferencesCatalog::palette();
    QCOMPARE(pal.size(), 14);
    QCOMPARE(pal.value(QStringLiteral("Bg0")), QStringLiteral("#0a0e14"));
    QCOMPARE(pal.value(QStringLiteral("Accent")), QStringLiteral("#38bdf8"));
    QCOMPARE(pal.value(QStringLiteral("Neutral")), QStringLiteral("#6b7280"));
}

void CoreTests::preferencesUiLanguage()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QCOMPARE(PreferencesCatalog::uiLanguage(dir.path()), QStringLiteral("en"));
    QString error;
    QVERIFY(!PreferencesCatalog::setUiLanguage(dir.path(), QStringLiteral("de"), &error));
    QCOMPARE(error, QStringLiteral("Invalid UI language: de"));
    QVERIFY(PreferencesCatalog::setUiLanguage(dir.path(), QStringLiteral("fa"), &error));
    QCOMPARE(readAll(dir.filePath(QStringLiteral("control/ui-language.txt"))), QByteArray("fa\r\n"));
    QCOMPARE(PreferencesCatalog::uiLanguage(dir.path()), QStringLiteral("fa"));
    QVERIFY(PreferencesCatalog::setUiLanguage(dir.path(), QStringLiteral("EN"), &error));
    QCOMPARE(PreferencesCatalog::uiLanguage(dir.path()), QStringLiteral("en"));
    QCOMPARE(PreferencesCatalog::uiLanguages(), QStringList({QStringLiteral("en"), QStringLiteral("fa")}));
}

void CoreTests::homeCatalogStates()
{
    QCOMPARE(HomeCatalog::states().size(), 6);
    QCOMPARE(HomeCatalog::primaryActionFor(QStringLiteral("NoModel")), QStringLiteral("add-model"));
    QCOMPARE(HomeCatalog::secondaryActionFor(QStringLiteral("NoModel")),
             QStringLiteral("settings-no-inference"));
    QCOMPARE(HomeCatalog::primaryActionFor(QStringLiteral("ModelCannotLoad")),
             QStringLiteral("show-remedy"));
    QCOMPARE(HomeCatalog::secondaryActionFor(QStringLiteral("ModelCannotLoad")),
             QStringLiteral("change-model"));
    QCOMPARE(HomeCatalog::primaryActionFor(QStringLiteral("RouterStopped")),
             QStringLiteral("start-chat"));
    QCOMPARE(HomeCatalog::secondaryActionFor(QStringLiteral("RouterStopped")),
             QStringLiteral("review-resources"));
    QCOMPARE(HomeCatalog::primaryActionFor(QStringLiteral("RouterReadyClientMissing")),
             QStringLiteral("connect-app"));
    QCOMPARE(HomeCatalog::secondaryActionFor(QStringLiteral("RouterReadyClientMissing")),
             QStringLiteral("copy-api"));
    QCOMPARE(HomeCatalog::primaryActionFor(QStringLiteral("ClientReady")),
             QStringLiteral("open-conversation"));
    QCOMPARE(HomeCatalog::secondaryActionFor(QStringLiteral("ClientReady")),
             QStringLiteral("change-model"));
    QCOMPARE(HomeCatalog::primaryActionFor(QStringLiteral("SearchUnavailable")),
             QStringLiteral("continue-local"));
    QCOMPARE(HomeCatalog::secondaryActionFor(QStringLiteral("SearchUnavailable")),
             QStringLiteral("repair-search"));

    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QDir root(dir.path());
    QVERIFY(root.mkpath(QStringLiteral("models")));
    QVERIFY(root.mkpath(QStringLiteral("logs")));

    HomeState st = HomeCatalog::evaluate(dir.path(), QStringLiteral("Stopped"), 4096);
    QCOMPARE(st.state, QStringLiteral("NoModel"));
    QCOMPARE(st.primaryAction, QStringLiteral("add-model"));
    QCOMPARE(st.availableMemoryMib, qint64(4096));

    const QString missing = root.filePath(QStringLiteral("models/missing.gguf"));
    QVERIFY(writeText(root.filePath(QStringLiteral("models/models.ini")),
                      "[Missing]\r\nmodel = " + missing.toUtf8() +
                          "\r\nload-on-startup = 1\r\n"));
    st = HomeCatalog::evaluate(dir.path(), QStringLiteral("Stopped"), 4096);
    QCOMPARE(st.state, QStringLiteral("ModelCannotLoad"));
    QCOMPARE(st.modelId, QStringLiteral("Missing"));
    QVERIFY(st.remedy.contains(QStringLiteral("missing.gguf")));
    QVERIFY(!st.modelLoadable);

    const QString present = root.filePath(QStringLiteral("models/present.gguf"));
    QVERIFY(writeText(present, "GGUF"));
    QVERIFY(writeText(root.filePath(QStringLiteral("models/models.ini")),
                      "[Present]\r\nmodel = " + present.toUtf8() +
                          "\r\nload-on-startup = 1\r\n"));
    st = HomeCatalog::evaluate(dir.path(), QStringLiteral("Stopped"), 4096);
    QCOMPARE(st.state, QStringLiteral("RouterStopped"));
    QCOMPARE(st.modelId, QStringLiteral("Present"));
    QVERIFY(st.modelLoadable);

    st = HomeCatalog::evaluate(dir.path(), QStringLiteral("Healthy"), 4096);
    QCOMPARE(st.state, QStringLiteral("RouterReadyClientMissing"));
    QVERIFY(!st.clientReady);

    QVERIFY(writeText(root.filePath(QStringLiteral("opencode.json")),
                      "{\"mcp\":{\"servers\":{\"searxng-search\":{\"disabled\":false}}}}"));
    const ProcessIdentity self = ProcessInspector::inspect(QCoreApplication::applicationPid());
    QVERIFY(self.valid());
    QJsonObject rec;
    rec["pid"] = static_cast<double>(self.pid);
    rec["mode"] = QStringLiteral("Desktop");
    rec["exe"] = self.exePath;
    rec["created"] = QString::number(self.creationTime100ns);
    QVERIFY(writeText(root.filePath(QStringLiteral("logs/agent-owner.json")),
                      QJsonDocument(rec).toJson(QJsonDocument::Compact)));
    st = HomeCatalog::evaluate(dir.path(), QStringLiteral("Healthy"), 4096);
    QCOMPARE(st.state, QStringLiteral("ClientReady"));
    QVERIFY(st.clientReady);
    QVERIFY(st.searchAvailable);

    QVERIFY(writeText(root.filePath(QStringLiteral("opencode.json")),
                      "{\"mcp\":{\"servers\":{\"searxng-search\":{\"disabled\":true}}}}"));
    st = HomeCatalog::evaluate(dir.path(), QStringLiteral("Healthy"), 4096);
    QCOMPARE(st.state, QStringLiteral("SearchUnavailable"));
    QCOMPARE(st.primaryAction, QStringLiteral("continue-local"));
    QVERIFY(!HomeCatalog::searchAvailable(dir.path()));
}

void CoreTests::moduleSupervisorRetentionPolicy()
{
    QCOMPARE(ModuleSupervisor::retentionMs(-1, 1000, 5000), 3000);
    QCOMPARE(ModuleSupervisor::retentionMs(500, 1000, 5000), 0);
    QCOMPARE(ModuleSupervisor::retentionMs(1000, 1000, 5000), 3000);
    QCOMPARE(ModuleSupervisor::retentionMs(2000, 1000, 5000), 60000);
    QCOMPARE(ModuleSupervisor::retentionMs(2000, 1000, 70000), 15000);

    Notifier notifier;
    ModuleSupervisor sup(&notifier);
    sup.registerModule(QStringLiteral("office"));
    sup.setMemoryAvailableMib(2000);
    sup.onCallStarted("office", 1000);
    QCOMPARE(sup.status("office").state, ModuleState::Busy);
    sup.onCallFinished("office", 1500);
    QCOMPARE(sup.status("office").state, ModuleState::Cooling);
    QCOMPARE(sup.status("office").evictAtMs, 1500 + 60000);
    sup.tick(20000);
    QCOMPARE(sup.status("office").state, ModuleState::Cooling);
    sup.tick(1500 + 60000);
    QCOMPARE(sup.status("office").state, ModuleState::Unloading);
    sup.onWorkerExited("office");
    QCOMPARE(sup.status("office").state, ModuleState::Unloaded);
    QVERIFY(!sup.status("office").workerRunning);
    QVERIFY(notifier.recent().size() >= 3);
}

void CoreTests::moduleSupervisorPendingCallBlocksEviction()
{
    Notifier notifier;
    ModuleSupervisor sup(&notifier);
    sup.registerModule(QStringLiteral("general"));
    sup.setMemoryAvailableMib(500); // low memory: immediate release after last call
    sup.onCallStarted("general", 100);
    sup.onCallStarted("general", 110);
    sup.onCallFinished("general", 120);
    QCOMPARE(sup.status("general").state, ModuleState::Busy); // one call still pending
    sup.tick(5000);
    QCOMPARE(sup.status("general").state, ModuleState::Busy);
    sup.onCallFinished("general", 5100);
    QCOMPARE(sup.status("general").state, ModuleState::Unloading);
    sup.onWorkerExited("general");
    QCOMPARE(sup.status("general").state, ModuleState::Unloaded);

    // Cooling + new call cancels eviction.
    sup.setMemoryAvailableMib(2000);
    sup.onCallStarted("general", 6000);
    sup.onCallFinished("general", 6100);
    QCOMPARE(sup.status("general").state, ModuleState::Cooling);
    sup.onCallStarted("general", 6200);
    QCOMPARE(sup.status("general").state, ModuleState::Busy);
    QCOMPARE(sup.status("general").evictAtMs, -1);
}

void CoreTests::moduleSupervisorOffAlwaysWins()
{
    Notifier notifier;
    ModuleSupervisor sup(&notifier);
    sup.registerModule(QStringLiteral("qad"));
    sup.setPolicy("qad", ModulePolicy::Off);
    sup.onCallStarted("qad", 100);
    QCOMPARE(sup.status("qad").state, ModuleState::Unloaded); // no worker started
    sup.onCallFinished("qad", 200);
    QCOMPARE(sup.status("qad").state, ModuleState::Unloaded);

    sup.setPolicy("qad", ModulePolicy::Resident);
    sup.onCallStarted("qad", 300);
    sup.onCallFinished("qad", 400);
    QCOMPARE(sup.status("qad").state, ModuleState::Busy); // resident: stays
    sup.setPolicy("qad", ModulePolicy::Off);
    QCOMPARE(sup.status("qad").state, ModuleState::Unloading);
    sup.onWorkerExited("qad");
    QCOMPARE(sup.status("qad").state, ModuleState::Unloaded);
}

void CoreTests::simulatedServiceStaysResponsive()
{
    SimulatedService service;
    service.setStartDelayMs(600);
    int ticks = 0;
    QTimer ticker;
    connect(&ticker, &QTimer::timeout, [&ticks]() { ++ticks; });
    ticker.start(50);
    QSignalSpy spy(&service, &SimulatedService::stateChanged);
    service.start();
    QCOMPARE(service.state(), QStringLiteral("Starting"));
    QTRY_COMPARE_WITH_TIMEOUT(service.state(), QStringLiteral("Healthy"), 3000);
    QVERIFY(ticks >= 5); // the event loop kept running during the slow start
    QVERIFY(spy.count() >= 2);
}

void CoreTests::serviceControllerLifecycle()
{
    const QString python = QStandardPaths::findExecutable(QStringLiteral("python"));
    if (python.isEmpty())
        QSKIP("python not found on PATH");
    const QString script = QFINDTESTDATA("disposable_service.py");
    QVERIFY(!script.isEmpty());
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const quint16 port = freePort();
    QVERIFY(port != 0);

    Notifier notifier;
    ServiceRegistry registry(&notifier);
    ServiceControllerConfig cfg;
    cfg.name = QStringLiteral("test-service");
    cfg.rootDir = dir.path();
    cfg.program = python;
    cfg.arguments = {script, QString::number(port)};
    cfg.port = port;
    ServiceController ctl(&registry, cfg);
    QSignalSpy opSpy(&ctl, &ServiceController::operationFinished);

    QString error;
    QVERIFY2(ctl.start(&error), qPrintable(error));
    QVERIFY(!ctl.start(&error)); // serialized: one mutation at a time
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Healthy"), 20000);
    QVERIFY(ctl.isOwned());
    const ProcessIdentity id = ctl.owner();
    QVERIFY(id.valid());
    QVERIFY(ctl.ownershipRecord().sameAs(id));
    ctl.refresh();
    QCOMPARE(ctl.state(), QStringLiteral("Healthy"));
    QVERIFY(!ctl.start(&error)); // already running: no duplicate

    QVERIFY2(ctl.stop(&error), qPrintable(error));
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Stopped"), 10000);
    QVERIFY(!ctl.isOwned());
    QVERIFY(!ctl.owner().valid());
    QVERIFY(!ProcessInspector::isSameProcess(id, id.pid));
    QVERIFY(!ProcessInspector::portBusy(port));
    QVERIFY(!ctl.ownershipRecord().valid());
    QVERIFY(opSpy.count() >= 2);
    QCOMPARE(opSpy.at(0).at(0).toString(), QStringLiteral("start"));
    QCOMPARE(opSpy.at(0).at(1).toBool(), true);
    QCOMPARE(opSpy.at(1).at(0).toString(), QStringLiteral("stop"));
    QCOMPARE(opSpy.at(1).at(1).toBool(), true);
}

void CoreTests::serviceControllerRestart()
{
    const QString python = QStandardPaths::findExecutable(QStringLiteral("python"));
    if (python.isEmpty())
        QSKIP("python not found on PATH");
    const QString script = QFINDTESTDATA("disposable_service.py");
    QVERIFY(!script.isEmpty());
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const quint16 port = freePort();
    QVERIFY(port != 0);

    Notifier notifier;
    ServiceRegistry registry(&notifier);
    ServiceControllerConfig cfg;
    cfg.name = QStringLiteral("test-service");
    cfg.rootDir = dir.path();
    cfg.program = python;
    cfg.arguments = {script, QString::number(port)};
    cfg.port = port;
    ServiceController ctl(&registry, cfg);
    QSignalSpy opSpy(&ctl, &ServiceController::operationFinished);

    QString error;
    QVERIFY2(ctl.start(&error), qPrintable(error));
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Healthy"), 20000);
    const ProcessIdentity first = ctl.owner();
    QVERIFY(first.valid());

    QVERIFY2(ctl.restart(&error), qPrintable(error));
    QTRY_VERIFY_WITH_TIMEOUT(opSpy.count() >= 2, 20000);
    QTRY_VERIFY_WITH_TIMEOUT(ctl.state() == QLatin1String("Healthy") && ctl.owner().pid != first.pid, 20000);
    QCOMPARE(opSpy.at(1).at(0).toString(), QStringLiteral("restart"));
    QCOMPARE(opSpy.at(1).at(1).toBool(), true);
    QVERIFY(!ProcessInspector::isSameProcess(first, first.pid));
    QVERIFY(ctl.isOwned());
    QVERIFY(ctl.ownershipRecord().sameAs(ctl.owner()));

    QVERIFY2(ctl.stop(&error), qPrintable(error));
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Stopped"), 10000);
    QVERIFY(!ProcessInspector::portBusy(port));
}

void CoreTests::serviceControllerCrashRecovery()
{
    const QString python = QStandardPaths::findExecutable(QStringLiteral("python"));
    if (python.isEmpty())
        QSKIP("python not found on PATH");
    const QString script = QFINDTESTDATA("disposable_service.py");
    QVERIFY(!script.isEmpty());
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const quint16 port = freePort();
    QVERIFY(port != 0);

    Notifier notifier;
    ServiceRegistry registry(&notifier);
    ServiceControllerConfig cfg;
    cfg.name = QStringLiteral("test-service");
    cfg.rootDir = dir.path();
    cfg.program = python;
    cfg.arguments = {script, QString::number(port)};
    cfg.port = port;
    ServiceController ctl(&registry, cfg);

    QString error;
    QVERIFY2(ctl.start(&error), qPrintable(error));
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Healthy"), 20000);
    const ProcessIdentity first = ctl.owner();
    QVERIFY(first.valid());

    QVERIFY(ProcessInspector::terminateOwned(first)); // simulate an external crash
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Stopped"), 5000);
    QVERIFY(!ctl.isOwned());
    QVERIFY(!ctl.owner().valid());
    QVERIFY(!ctl.ownershipRecord().valid());
    QVERIFY(!ProcessInspector::portBusy(port));
    bool sawUnexpectedExit = false;
    for (const StatusRecord& r : notifier.recent()) {
        if (r.reason == QLatin1String("process_exited_unexpectedly"))
            sawUnexpectedExit = true;
    }
    QVERIFY(sawUnexpectedExit);

    // Recovery: a fresh start works and does not duplicate the dead process.
    QVERIFY2(ctl.start(&error), qPrintable(error));
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Healthy"), 20000);
    QVERIFY(ctl.owner().pid != first.pid);
    QVERIFY2(ctl.stop(&error), qPrintable(error));
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Stopped"), 10000);
}

void CoreTests::serviceControllerRefusesForeignAndStale()
{
    const QString python = QStandardPaths::findExecutable(QStringLiteral("python"));
    if (python.isEmpty())
        QSKIP("python not found on PATH");
    const QString script = QFINDTESTDATA("disposable_service.py");
    QVERIFY(!script.isEmpty());
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const quint16 port = freePort();
    QVERIFY(port != 0);

    // A foreign process (not started by this controller) owns the port.
    QProcess foreign;
    foreign.setProgram(python);
    foreign.setArguments({script, QString::number(port)});
    foreign.setStandardOutputFile(QProcess::nullDevice());
    foreign.setStandardErrorFile(QProcess::nullDevice());
    foreign.start();
    QVERIFY(foreign.waitForStarted(3000));
    QTRY_VERIFY_WITH_TIMEOUT(ProcessInspector::portBusy(port)
                                 && ServiceController::httpStatus(port, QStringLiteral("/health")) == 200,
                             10000);
    const qint64 foreignPid = foreign.processId();
    const ProcessIdentity foreignId = ProcessInspector::inspect(foreignPid);
    QVERIFY(foreignId.valid());

    Notifier notifier;
    ServiceRegistry registry(&notifier);
    ServiceControllerConfig cfg;
    cfg.name = QStringLiteral("test-service");
    cfg.rootDir = dir.path();
    cfg.program = python;
    cfg.arguments = {script, QString::number(port)};
    cfg.port = port;
    ServiceController ctl(&registry, cfg);
    QString error;

    ctl.recover();
    QCOMPARE(ctl.state(), QStringLiteral("Port busy / unverified owner"));
    QVERIFY(!ctl.start(&error)); // never start a duplicate on a busy port
    QVERIFY(!ctl.stop(&error));  // no ownership record: never stop a foreign process
    QVERIFY(ProcessInspector::isSameProcess(foreignId, foreignPid));
    QCOMPARE(foreign.state(), QProcess::Running);

    // Stale record: same PID, different creation time (PID reuse).
    QVERIFY(QDir(dir.path()).mkpath(QStringLiteral("control")));
    ProcessIdentity stale = foreignId;
    stale.creationTime100ns += 1;
    QVERIFY(writeOwnershipRecordFile(ctl.ownershipRecordPath(), cfg.name, port, stale));
    ctl.recover();
    QCOMPARE(ctl.state(), QStringLiteral("Ownership unknown"));
    QVERIFY(!ctl.stop(&error));
    QVERIFY(ProcessInspector::isSameProcess(foreignId, foreignPid));
    QCOMPARE(foreign.state(), QProcess::Running);

    // Verified handoff: the record matches the running process -> adopt, then stop.
    QVERIFY(writeOwnershipRecordFile(ctl.ownershipRecordPath(), cfg.name, port, foreignId));
    ctl.recover();
    QCOMPARE(ctl.state(), QStringLiteral("Healthy"));
    QVERIFY(ctl.isOwned());
    QVERIFY2(ctl.stop(&error), qPrintable(error));
    QTRY_COMPARE_WITH_TIMEOUT(ctl.state(), QStringLiteral("Stopped"), 10000);
    QVERIFY(!ProcessInspector::isSameProcess(foreignId, foreignPid));
    QVERIFY(!ProcessInspector::portBusy(port));
    QVERIFY(!ctl.ownershipRecord().valid());
}

void CoreTests::modelLibraryInventoryAndCache()
{
    QTemporaryDir dir;
    QTemporaryDir extDir;
    QVERIFY(dir.isValid() && extDir.isValid());
    QVERIFY(buildModelFixture(dir.path()));
    const QString ext = extDir.filePath(QStringLiteral("Qwen2.5-3B-Instruct-Q4_K_M.gguf"));
    QVERIFY(writeText(ext, QByteArray("GGUF") + QByteArray(2048, 'x')));
    QString missingDrive;
    for (char c = 'Z'; c >= 'D'; --c) {
        const QString root = QString(QChar(c)) + QStringLiteral(":/");
        if (!QDir(root).exists()) {
            missingDrive = QString(QChar(c)) + QStringLiteral(":/missing/model.gguf");
            break;
        }
    }
    QFile ini(QDir(dir.path()).filePath(QStringLiteral("models/models.ini")));
    QVERIFY(ini.open(QIODevice::Append));
    ini.write("\n[External]\nmodel = " + ext.toUtf8() + "\nctx-size = 8192\nngl = 999\nthreads = 5\n");
    ini.write("\n[Missing]\nmodel = " + QDir(dir.path()).filePath(QStringLiteral("models/missing.gguf")).toUtf8() + "\n");
    if (!missingDrive.isEmpty())
        ini.write("\n[Gone]\nmodel = " + missingDrive.toUtf8() + "\n");
    ini.close();

    auto byId = [](const QVector<ModelRecord>& records, const QString& id) {
        for (const ModelRecord& r : records)
            if (r.id == id)
                return r;
        return ModelRecord();
    };
    const QVector<ModelRecord> records = ModelLibrary::scan(dir.path(), true);
    const ModelRecord tiny = byId(records, QStringLiteral("Tiny"));
    QCOMPARE(tiny.ownership, QStringLiteral("managed"));
    QVERIFY(tiny.available);
    QCOMPARE(tiny.quantization, QStringLiteral("Q4_K_M"));
    QCOMPARE(tiny.sha256.size(), 64);
    QVERIFY(tiny.capabilities.contains(QStringLiteral("text")));
    const ModelRecord external = byId(records, QStringLiteral("External"));
    QCOMPARE(external.ownership, QStringLiteral("external"));
    QCOMPARE(external.family, QStringLiteral("Qwen"));
    QCOMPARE(external.sizeBytes, qint64(2052));
    QCOMPARE(external.sha256.size(), 64);
    const ModelRecord missing = byId(records, QStringLiteral("Missing"));
    QVERIFY(!missing.available);
    QCOMPARE(missing.availabilityReason, QStringLiteral("file-missing"));
    if (!missingDrive.isEmpty()) {
        const ModelRecord gone = byId(records, QStringLiteral("Gone"));
        QVERIFY(!gone.available);
        QCOMPARE(gone.availabilityReason, QStringLiteral("drive-unavailable"));
    }
    QVERIFY(QFileInfo::exists(ModelLibrary::libraryPath(dir.path())));

    // Changed file: cached checksum is not reused; it is recomputed only when asked.
    const QString firstSha = external.sha256;
    QVERIFY(writeText(ext, QByteArray("GGUF") + QByteArray(4096, 'y')));
    const ModelRecord changed = byId(ModelLibrary::scan(dir.path(), false), QStringLiteral("External"));
    QCOMPARE(changed.sizeBytes, qint64(4100));
    QVERIFY(changed.sha256.isEmpty());
    const ModelRecord recomputed = byId(ModelLibrary::scan(dir.path(), true), QStringLiteral("External"));
    QVERIFY(!recomputed.sha256.isEmpty());
    QVERIFY(recomputed.sha256 != firstSha);
}

void CoreTests::modelLibraryRecommendationsAndPolicy()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildModelFixture(dir.path()));
    const QByteArray hw = R"({"detected":{"ram_gib":8.0,"ram_free_gib":2.5,"disk_free_gib":50.0,"gpus":[{"vendor":"intel","vram_gib":1.0,"discrete":false}],"vulkan_available":true},"backend":"vulkan"})";
    QVERIFY(writeText(QDir(dir.path()).filePath(QStringLiteral("models/hardware.json")), hw));
    const QVector<ModelRecommendation> recs = ModelLibrary::recommendations(dir.path());
    QCOMPARE(recs.size(), 3);
    QCOMPARE(recs.at(0).tier, QStringLiteral("low-memory"));
    QVERIFY(recs.at(0).fits);
    QCOMPARE(recs.at(0).limitingResource, QStringLiteral("system RAM"));
    QCOMPARE(recs.at(0).totalBytes,
             recs.at(0).weightsBytes + recs.at(0).kvCacheBytes + recs.at(0).overheadBytes + recs.at(0).headroomBytes);
    QVERIFY(!recs.at(1).fits);
    QVERIFY(recs.at(1).needsTesting);
    QVERIFY(recs.at(2).rationale.contains(QStringLiteral("does not fit")));
    const QVector<BackendOption> backends = ModelLibrary::backendOptions(dir.path());
    QCOMPARE(backends.size(), 3);
    QVERIFY(backends.at(0).available);
    QVERIFY(backends.at(1).available);
    QVERIFY(!backends.at(2).available);

    QVERIFY(writeText(QDir(dir.path()).filePath(QStringLiteral("models/hardware.json")),
                      R"({"detected":{"ram_gib":8.0,"ram_free_gib":0.01,"disk_free_gib":50.0,"gpus":[],"vulkan_available":false},"backend":"cpu"})"));
    const PressureAdvice advice = ModelLibrary::pressureAdvice(dir.path(), QStringLiteral("Tiny"));
    QVERIFY(advice.pressure);
    QCOMPARE(advice.limitingResource, QStringLiteral("system RAM"));
    QVERIFY(advice.options.contains(QStringLiteral("smaller-context")));
    QVERIFY(advice.options.contains(QStringLiteral("release-idle-model")));
    QVERIFY(advice.options.contains(QStringLiteral("smaller-file")));
}

void CoreTests::modelLibraryAcquisitionAndRemoval()
{
    QTemporaryDir dir;
    QTemporaryDir srcDir;
    QVERIFY(dir.isValid() && srcDir.isValid());
    QVERIFY(buildModelFixture(dir.path()));
    const QString source = srcDir.filePath(QStringLiteral("Qwen2.5-3B-Instruct-Q4_K_M.gguf"));
    QVERIFY(writeText(source, QByteArray("GGUF") + QByteArray(4096, 'z')));
    QString error;
    QVERIFY2(ModelLibrary::importModel(dir.path(), QStringLiteral("Imported"), source, true, &error),
             qPrintable(error));
    const QString copied = QDir(dir.path()).filePath(QStringLiteral("models/Imported/Qwen2.5-3B-Instruct-Q4_K_M.gguf"));
    QVERIFY(QFileInfo::exists(copied));
    QCOMPARE(readAll(copied), readAll(source));
    const ModelRecord imported = ModelLibrary::find(dir.path(), QStringLiteral("Imported"));
    QCOMPARE(imported.ownership, QStringLiteral("managed"));
    QVERIFY(imported.available);
    QVERIFY(!imported.sha256.isEmpty());
    QCOMPARE(ModelSettings::current(dir.path(), QStringLiteral("Imported")).modelPath, copied);

    QVERIFY2(ModelLibrary::importModel(dir.path(), QStringLiteral("Ref"), source, false, &error),
             qPrintable(error));
    const ModelRecord ref = ModelLibrary::find(dir.path(), QStringLiteral("Ref"));
    QCOMPARE(ref.ownership, QStringLiteral("external"));
    QCOMPARE(QDir::cleanPath(ref.path), QDir::cleanPath(QFileInfo(source).absoluteFilePath()));

    QVERIFY2(ModelLibrary::removeModel(dir.path(), QStringLiteral("Imported"), false, false, &error),
             qPrintable(error));
    QVERIFY(QFileInfo::exists(copied));
    QVERIFY(ModelLibrary::find(dir.path(), QStringLiteral("Imported")).id.isEmpty());

    QVERIFY2(ModelLibrary::importModel(dir.path(), QStringLiteral("Imported2"), source, true, &error),
             qPrintable(error));
    const QString copied2 = QDir(dir.path()).filePath(QStringLiteral("models/Imported2/Qwen2.5-3B-Instruct-Q4_K_M.gguf"));
    QVERIFY(QFileInfo::exists(copied2));
    QVERIFY2(ModelLibrary::removeModel(dir.path(), QStringLiteral("Imported2"), true, false, &error),
             qPrintable(error));
    QVERIFY(!QFileInfo::exists(copied2));

    QVERIFY2(ModelLibrary::removeModel(dir.path(), QStringLiteral("Ref"), true, false, &error),
             qPrintable(error));
    QVERIFY(QFileInfo::exists(source));

    const QString bad = srcDir.filePath(QStringLiteral("bad.gguf"));
    QVERIFY(writeText(bad, "NOPE"));
    QVERIFY(!ModelLibrary::importModel(dir.path(), QStringLiteral("Bad"), bad, true, &error));
    QVERIFY(error.contains(QStringLiteral("Invalid GGUF header")));
}

void CoreTests::modelSettingsStartupAndChatIndependent()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildModelFixture(dir.path()));
    QString error;
    QVERIFY2(ModelSettings::setStartupSelection(dir.path(), QStringLiteral("Small"), false, &error),
             qPrintable(error));
    QVERIFY(!ModelSettings::current(dir.path(), QStringLiteral("Tiny")).loadOnStartup);
    QVERIFY(ModelSettings::current(dir.path(), QStringLiteral("Small")).loadOnStartup);
    QJsonObject cfg = QJsonDocument::fromJson(readAll(QDir(dir.path()).filePath(QStringLiteral("opencode.json")))).object();
    QCOMPARE(cfg.value(QStringLiteral("model")).toString(), QStringLiteral("paiesta-local/Tiny"));

    QVERIFY2(ModelSettings::setChatModel(dir.path(), QStringLiteral("Small"), false, &error), qPrintable(error));
    cfg = QJsonDocument::fromJson(readAll(QDir(dir.path()).filePath(QStringLiteral("opencode.json")))).object();
    QCOMPARE(cfg.value(QStringLiteral("model")).toString(), QStringLiteral("paiesta-local/Small"));
    QVERIFY(ModelSettings::current(dir.path(), QStringLiteral("Small")).loadOnStartup);
    QVERIFY(!ModelSettings::current(dir.path(), QStringLiteral("Tiny")).loadOnStartup);

    QVERIFY2(ModelSettings::setStartupSelection(dir.path(), QString(), false, &error), qPrintable(error));
    QVERIFY(!ModelSettings::current(dir.path(), QStringLiteral("Small")).loadOnStartup);
    QVERIFY(!ModelLibrary::find(dir.path(), QStringLiteral("Small")).loadOnStartup);
    QVERIFY(!ModelSettings::setChatModel(dir.path(), QStringLiteral("Nope"), false, &error));
}

void CoreTests::configStoreExternalEditAndJournalReconcile()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const QString a = QDir(dir.path()).filePath(QStringLiteral("a.txt"));
    QVERIFY(writeText(a, "one"));
    ConfigStore store(dir.path());
    QString error;
    const QString expected = QString::fromLatin1(
        QCryptographicHash::hash("one", QCryptographicHash::Sha256).toHex());
    QVERIFY2(store.transaction({ConfigWrite{a, "two", false, expected}}, &error), qPrintable(error));
    QCOMPARE(readAll(a), QByteArray("two"));
    QVERIFY(!store.transaction({ConfigWrite{a, "three", false, expected}}, &error));
    QVERIFY(error.contains(QStringLiteral("Configuration changed externally")));
    QCOMPARE(readAll(a), QByteArray("two"));

    const QString b = QDir(dir.path()).filePath(QStringLiteral("b.txt"));
    QVERIFY(writeText(b, "stale"));
    QJsonObject entry;
    entry[QStringLiteral("path")] = b;
    entry[QStringLiteral("temp")] = b + QStringLiteral(".qt-tmp-x");
    entry[QStringLiteral("backup")] = b + QStringLiteral(".qt-bak-x");
    entry[QStringLiteral("existed")] = false;
    QJsonObject journal;
    journal[QStringLiteral("created")] = QStringLiteral("x");
    journal[QStringLiteral("entries")] = QJsonArray{entry};
    QVERIFY(writeText(QDir(dir.path()).filePath(QStringLiteral("control/qt-config-journal.json")),
                      QJsonDocument(journal).toJson()));
    QVERIFY(store.journalExists());
    const QString c = QDir(dir.path()).filePath(QStringLiteral("c.txt"));
    QVERIFY2(store.transaction({ConfigWrite{c, "new", false, QString()}}, &error), qPrintable(error));
    QVERIFY(!store.journalExists());
    QVERIFY(!QFileInfo::exists(b));
    QCOMPARE(readAll(c), QByteArray("new"));
}

void CoreTests::modelSettingsPostponeRestart()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QVERIFY(buildModelFixture(dir.path()));
    ModelSettingsValues v = ModelSettings::current(dir.path(), QStringLiteral("Tiny"));
    v.ctxSize = 8192;
    QString error;
    QVERIFY(!ModelSettings::save(dir.path(), v, true, &error));
    QVERIFY(error.contains(QStringLiteral("Stop llama Router")));
    bool restartRequired = false;
    QVERIFY2(ModelSettings::save(dir.path(), v, true, &error, true, &restartRequired), qPrintable(error));
    QVERIFY(restartRequired);
    QVERIFY(QFileInfo::exists(ModelSettings::pendingRestartPath(dir.path())));
    const QJsonObject pending = QJsonDocument::fromJson(
        readAll(ModelSettings::pendingRestartPath(dir.path()))).object();
    QVERIFY(pending.value(QStringLiteral("components")).toArray().size() >= 1);
    QVERIFY2(ModelSettings::save(dir.path(), v, false, &error, false, &restartRequired), qPrintable(error));
    QVERIFY(!restartRequired);
    QVERIFY(!QFileInfo::exists(ModelSettings::pendingRestartPath(dir.path())));
}

void CoreTests::modelSettingsVisionStatusAndToggle()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const QString root = dir.path();
    QVERIFY(buildModelFixture(root));

    ModelVisionInfo small = ModelSettings::vision(root, QStringLiteral("Small"));
    QCOMPARE(small.status, QStringLiteral("enabled"));
    QVERIFY(!small.capable);
    ModelVisionInfo tiny = ModelSettings::vision(root, QStringLiteral("Tiny"));
    QCOMPARE(tiny.status, QStringLiteral("not_supported"));

    const QString compat = QStringLiteral(
        "{\"version\":1,\"models\":{\"Tiny\":{\"vision\":true,\"repo\":\"org/tiny-vl\","
        "\"mmproj\":\"__PAYESTA_MODELS___JSON\\\\mmproj.gguf\"}}}");
    QVERIFY(writeText(QDir(root).filePath(QStringLiteral("models/model-compatibility.json")), compat.toUtf8()));
    tiny = ModelSettings::vision(root, QStringLiteral("Tiny"));
    QVERIFY(tiny.capable);
    QCOMPARE(tiny.repo, QStringLiteral("org/tiny-vl"));
    QCOMPARE(tiny.status, QStringLiteral("disabled"));

    QString error;
    QVERIFY2(ModelSettings::setVision(root, QStringLiteral("Tiny"), true, tiny.expected, false, &error),
             qPrintable(error));
    tiny = ModelSettings::vision(root, QStringLiteral("Tiny"));
    QCOMPARE(tiny.status, QStringLiteral("enabled"));
    QVERIFY(ModelSettings::current(root, QStringLiteral("Tiny")).visionEnabled);
    const QJsonObject cfg = QJsonDocument::fromJson(
        readAll(QDir(root).filePath(QStringLiteral("opencode.json")))).object();
    const QJsonArray input = cfg.value(QStringLiteral("providers")).toObject()
        .value(QStringLiteral("paiesta-local")).toObject().value(QStringLiteral("models")).toObject()
        .value(QStringLiteral("Tiny")).toObject().value(QStringLiteral("capabilities")).toObject()
        .value(QStringLiteral("input")).toArray();
    QVERIFY(input.contains(QStringLiteral("image")));

    QVERIFY2(ModelSettings::setVision(root, QStringLiteral("Tiny"), false, QString(), false, &error),
             qPrintable(error));
    tiny = ModelSettings::vision(root, QStringLiteral("Tiny"));
    QCOMPARE(tiny.status, QStringLiteral("disabled"));
    QVERIFY(!ModelSettings::current(root, QStringLiteral("Tiny")).visionEnabled);
    const QString ini = QString::fromUtf8(readAll(QDir(root).filePath(QStringLiteral("models/models.ini"))));
    const int tinyPos = ini.indexOf(QStringLiteral("[Tiny]"));
    const int smallPos = ini.indexOf(QStringLiteral("[Small]"));
    QVERIFY(tinyPos >= 0 && smallPos > tinyPos);
    QVERIFY(!ini.mid(tinyPos, smallPos - tinyPos).contains(QStringLiteral("mmproj")));

    QVERIFY(!ModelSettings::setVision(root, QStringLiteral("Tiny"), true,
                                      QDir(root).filePath(QStringLiteral("models/nope.gguf")), false, &error));
    QVERIFY(error.contains(QStringLiteral("Vision file not found")));
}

void CoreTests::clientAdaptersIndependentAndReversible()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const QString root = dir.path();
    const QString cfg = QDir(root).filePath(QStringLiteral("opencode.json"));
    const QByteArray original = QByteArray(
        "{\"model\":\"paiesta-local/Tiny\",\"providers\":{"
        "\"paiesta-local\":{\"name\":\"Paiesta local\","
        "\"settings\":{\"baseURL\":\"http://127.0.0.1:9931/v1\"},"
        "\"models\":{\"Tiny\":{\"name\":\"Tiny\"}}},"
        "\"user-provider\":{\"name\":\"User\",\"models\":{\"M\":{}}}}}");
    QVERIFY(writeText(cfg, original));
    QVERIFY(writeText(QDir(root).filePath(QStringLiteral("installation.json")), "{}"));
    QVERIFY(writeText(QDir(root).filePath(QStringLiteral("VERSION")), "0.2.0\n"));
    QVERIFY(writeText(QDir(root).filePath(QStringLiteral("control/agent-mode.txt")), "Desktop"));

    const QVector<ClientAdapterInfo> list = ClientAdapters::list(root);
    QCOMPARE(list.size(), 3);
    QCOMPARE(list.at(0).id, QStringLiteral("opencode-desktop"));
    QCOMPARE(list.at(0).status, QStringLiteral("configured"));
    QCOMPARE(list.at(1).id, QStringLiteral("opencode-web"));
    QCOMPARE(list.at(1).status, QStringLiteral("available"));
    QCOMPARE(list.at(2).id, QStringLiteral("generic-local-api"));
    QCOMPARE(list.at(2).modelId, QStringLiteral("Tiny"));
    QCOMPARE(list.at(2).endpoint, QStringLiteral("http://127.0.0.1:9931/v1"));

    QString error;
    QVERIFY2(ClientAdapters::validate(root, QStringLiteral("opencode-web"), &error), qPrintable(error));
    QVERIFY2(ClientAdapters::connect(root, QStringLiteral("generic-local-api"), &error), qPrintable(error));
    QVERIFY(ClientAdapters::list(root).at(2).enabled);
    QCOMPARE(readAll(cfg), original);
    QVERIFY2(ClientAdapters::disconnect(root, QStringLiteral("generic-local-api"), &error), qPrintable(error));
    QVERIFY(!ClientAdapters::list(root).at(2).enabled);
    QCOMPARE(readAll(cfg), original);

    const QString preview = ClientAdapters::preview(root, QStringLiteral("opencode-desktop"));
    QVERIFY(preview.contains(QStringLiteral("http://127.0.0.1:9931/v1")));
    QVERIFY(preview.contains(QStringLiteral("Tiny")));
    QVERIFY(preview.contains(QStringLiteral("providers.paiesta-local")));
}

void CoreTests::clientVerificationInvalidatesOnChange()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const QString root = dir.path();
    const QString cfg = QDir(root).filePath(QStringLiteral("opencode.json"));
    QVERIFY(writeText(cfg, "{\"model\":\"paiesta-local/Tiny\",\"providers\":{\"paiesta-local\":{\"settings\":{\"baseURL\":\"http://127.0.0.1:9931/v1\"},\"models\":{\"Tiny\":{\"name\":\"Tiny\"}}}}}"));
    QVERIFY(writeText(QDir(root).filePath(QStringLiteral("VERSION")), "0.2.0\n"));
    QString error;
    QJsonObject results;
    results[QStringLiteral("endpoint")] = QStringLiteral("verified");
    results[QStringLiteral("persian_response")] = QStringLiteral("verified");
    results[QStringLiteral("streaming")] = QStringLiteral("failed");
    results[QStringLiteral("tool_invocation")] = QStringLiteral("untested");
    results[QStringLiteral("result_delivery")] = QStringLiteral("untested");
    QVERIFY2(ClientAdapters::recordVerification(root, QStringLiteral("opencode-desktop"), results, &error),
             qPrintable(error));
    ClientVerification v = ClientAdapters::verification(root, QStringLiteral("opencode-desktop"));
    QVERIFY(!v.stale);
    QCOMPARE(v.endpointState, QStringLiteral("verified"));
    QCOMPARE(v.streaming, QStringLiteral("failed"));
    QVERIFY(writeText(cfg, "{\"model\":\"paiesta-local/Other\",\"providers\":{\"paiesta-local\":{\"settings\":{\"baseURL\":\"http://127.0.0.1:9931/v1\"},\"models\":{\"Other\":{\"name\":\"Other\"}}}}}"));
    v = ClientAdapters::verification(root, QStringLiteral("opencode-desktop"));
    QVERIFY(v.stale);
    QCOMPARE(v.endpointState, QStringLiteral("untested"));
    QCOMPARE(v.persianResponse, QStringLiteral("untested"));
}

void CoreTests::toolPackagesManifestAndProfiles()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const QString root = dir.path();
    const QString cfg = QDir(root).filePath(QStringLiteral("opencode.json"));
    const QByteArray cfgJson = QByteArray(
        "{\"mcp\":{\"servers\":{"
        "\"general-tools\":{\"type\":\"local\",\"disabled\":false},"
        "\"qad-memory\":{\"type\":\"local\",\"disabled\":false},"
        "\"office-documents\":{\"type\":\"local\",\"disabled\":false},"
        "\"searxng-search\":{\"type\":\"local\",\"disabled\":false},"
        "\"user-documents\":{\"type\":\"local\",\"disabled\":false},"
        "\"paiesta-scheduler\":{\"type\":\"local\",\"disabled\":false},"
        "\"mizito\":{\"type\":\"local\",\"disabled\":true},"
        "\"user-custom\":{\"type\":\"local\",\"disabled\":false}}}}");
    QVERIFY(writeText(cfg, cfgJson));
    const QString pkg = QDir(root).filePath(QStringLiteral("tool-packages/word-count"));
    QVERIFY(QDir().mkpath(pkg));
    QVERIFY(writeText(QDir(pkg).filePath(QStringLiteral("server.py")), "raise SystemExit('must not execute')\n"));
    const QByteArray wordManifest = QByteArray(
        "{\"package_id\":\"paiesta.word-count\",\"contract_version\":1,"
        "\"labels\":{\"en\":\"Word count\",\"fa\":\"شمارش\"},"
        "\"mcp\":{\"entry\":\"server.py\"},\"dependencies\":[],"
        "\"permissions\":{\"read\":true,\"write\":false,\"outbound\":false},"
        "\"network\":false,\"timeout_seconds\":10,\"health_check\":\"tools/list\","
        "\"disable_behavior\":\"no resident worker\"}");
    QVERIFY(writeText(QDir(pkg).filePath(QStringLiteral("manifest.json")), wordManifest));
    const QString bad = QDir(root).filePath(QStringLiteral("tool-packages/future"));
    QVERIFY(QDir().mkpath(bad));
    QVERIFY(writeText(QDir(bad).filePath(QStringLiteral("server.py")), "pass\n"));
    const QByteArray futureManifest = QByteArray(
        "{\"package_id\":\"future.pkg\",\"contract_version\":99,\"mcp\":{\"entry\":\"server.py\"}}");
    QVERIFY(writeText(QDir(bad).filePath(QStringLiteral("manifest.json")), futureManifest));

    const QVector<ToolPackageManifest> manifests = ToolPackages::manifests(root);
    QCOMPARE(manifests.size(), 2);
    bool foundWord = false, foundFuture = false;
    for (const ToolPackageManifest& m : manifests) {
        if (m.id == QLatin1String("paiesta.word-count")) {
            foundWord = true;
            QVERIFY(m.valid);
            QVERIFY(m.permissionRead);
            QVERIFY(!m.permissionWrite);
            QCOMPARE(m.timeoutSeconds, 10);
        } else if (m.id == QLatin1String("future.pkg")) {
            foundFuture = true;
            QVERIFY(!m.valid);
            QVERIFY(m.error.contains(QStringLiteral("Unsupported tool package contract version")));
        }
    }
    QVERIFY(foundWord && foundFuture);
    QCOMPARE(ToolPackages::profiles().size(), 5);

    QString error;
    QVERIFY2(ToolPackages::applyProfile(root, QStringLiteral("qad-scheduling"), &error), qPrintable(error));
    const QJsonObject after = QJsonDocument::fromJson(readAll(cfg)).object();
    const QJsonObject servers = after.value(QStringLiteral("mcp")).toObject()
                                    .value(QStringLiteral("servers")).toObject();
    QVERIFY(!servers.value(QStringLiteral("general-tools")).toObject().value(QStringLiteral("disabled")).toBool());
    QVERIFY(!servers.value(QStringLiteral("paiesta-scheduler")).toObject().value(QStringLiteral("disabled")).toBool());
    QVERIFY(servers.value(QStringLiteral("office-documents")).toObject().value(QStringLiteral("disabled")).toBool());
    QVERIFY(!servers.value(QStringLiteral("user-custom")).toObject().value(QStringLiteral("disabled")).toBool());

    QVERIFY2(ToolPackages::setEnabled(root, QStringLiteral("paiesta.word-count"), true, &error), qPrintable(error));
    QVERIFY(ToolPackages::isEnabled(root, QStringLiteral("paiesta.word-count")));
    QVERIFY2(ToolPackages::setEnabled(root, QStringLiteral("paiesta.word-count"), false, &error), qPrintable(error));
    QVERIFY(!ToolPackages::isEnabled(root, QStringLiteral("paiesta.word-count")));
    const QJsonObject serversAfter = QJsonDocument::fromJson(readAll(cfg)).object()
                                         .value(QStringLiteral("mcp")).toObject()
                                         .value(QStringLiteral("servers")).toObject();
    QVERIFY(!serversAfter.value(QStringLiteral("general-tools")).toObject().value(QStringLiteral("disabled")).toBool());
}

void CoreTests::toolPackagesPermissionsAndOperationLog()
{
    ToolPackageManifest m;
    m.id = QStringLiteral("paiesta.word-count");
    m.valid = true;
    m.permissionRead = true;
    m.permissionWrite = false;
    m.permissionOutbound = false;
    QString reason;
    QVERIFY(ToolPackages::authorize(m, QStringLiteral("read"), &reason));
    QVERIFY(!ToolPackages::authorize(m, QStringLiteral("write"), &reason));
    QVERIFY(reason.contains(QStringLiteral("Write permission denied")));
    QVERIFY(!ToolPackages::authorize(m, QStringLiteral("outbound"), &reason));
    QVERIFY(reason.contains(QStringLiteral("Outbound network permission denied")));

    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QString error;
    QVERIFY2(ToolPackages::recordOperation(dir.path(), QStringLiteral("op-1"),
                                           QStringLiteral("paiesta.word-count"),
                                           QStringLiteral("read"), QStringLiteral("ok"), &error),
             qPrintable(error));
    const QByteArray log = readAll(QDir(dir.path()).filePath(QStringLiteral("control/tool-operations.jsonl")));
    QVERIFY(log.contains("op-1"));
    QVERIFY(log.contains("paiesta.word-count"));
    QVERIFY(!log.contains("body"));
}

void CoreTests::selfTestBridgeRunsAndParsesReport()
{
    const QString python = QStandardPaths::findExecutable(QStringLiteral("python"));
    if (python.isEmpty())
        QSKIP("python not found on PATH");
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    QDir root(dir.path());
    QVERIFY(root.mkpath("scripts"));
    const QString stub = root.filePath("scripts/selftest.py");
    {
        QFile f(stub);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("import json, sys\n"
                "args = sys.argv[1:]\n"
                "report = {'schema': 'paiesta-selftest/1',\n"
                "          'mode': 'deep' if '--deep' in args else 'standard',\n"
                "          'summary': {'total': 1, 'pass': 1, 'fail': 0, 'skip': 0, 'blocked': 0},\n"
                "          'checks': [{'id': 'ENV-01', 'category': 'environment', 'name': 'Version',\n"
                "                      'status': 'pass', 'detail': '2.0.0'}]}\n"
                "print(json.dumps(report, ensure_ascii=False))\n");
    }
    SelfTestBridge bridge(dir.path(), python, stub);
    QSignalSpy spy(&bridge, &SelfTestBridge::finished);
    QVERIFY(!bridge.run(true, QStringLiteral("unit")).isEmpty());
    QVERIFY(bridge.isBusy());
    QVERIFY(bridge.run(false).isEmpty()); // one pending request at a time
    QTRY_VERIFY_WITH_TIMEOUT(spy.count() == 1, 10000);
    const auto result = spy.at(0).at(0).value<SelfTestResult>();
    QVERIFY2(result.ok, qPrintable(result.error));
    QCOMPARE(result.report.value("mode").toString(), QStringLiteral("deep"));
    QCOMPARE(result.report.value("summary").toObject().value("pass").toInt(), 1);
    QVERIFY(!bridge.isBusy());
}

QTEST_GUILESS_MAIN(CoreTests)
#include "tst_core.moc"
