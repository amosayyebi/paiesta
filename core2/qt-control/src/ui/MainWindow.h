#pragma once

#include "ModuleSupervisor.h"
#include "MindBridge.h"
#include "Notifier.h"
#include "HomeCatalog.h"
#include "SelfTestBridge.h"
#include "ServiceRegistry.h"
#include "SimulatedService.h"
#include "TaskBridge.h"
#include "TelemetrySampler.h"

#include <QMainWindow>
#include <QJsonArray>
#include <QJsonObject>
#include <QStringList>
#include <QSystemTrayIcon>

class QComboBox;
class QCheckBox;
class QFormLayout;
class QLabel;
class QLineEdit;
class QPlainTextEdit;
class QProcess;
class QPushButton;
class QSpinBox;
class QTableWidget;
class QTabWidget;

class MainWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit MainWindow(const QString& rootDir = QString(), QWidget* parent = nullptr);

    void setLanguage(bool persian);
    void runSmoke(const QString& logPath);
    void runUiCheck(const QString& logPath);
    void selectTab(int index);
    void selectSubTab(int index);

protected:
    void closeEvent(QCloseEvent* event) override;

private slots:
    void onSimulatedState(const QString& state);
    void onSample(const TelemetrySample& sample);
    void onRecord(const StatusRecord& record);
    void onLanguageChanged(int index);
    void onStart();
    void onStop();
    void onRestart();
    void onCrash();
    void onTrayActivated(QSystemTrayIcon::ActivationReason reason);
    void onModelSelectionChanged();
    void onSaveModel();
    void onSaveModelLimit();
    void onDownloadVision();
    void onScanModelFolder();
    void onSetChatModel();
    void onRemoveModel();
    void onNewTask();
    void onTaskFinished(const TaskResult& result);
    void onSaveAgentMode();
    void onHomePrimary();
    void onHomeSecondary();
    void onMindFinished(const MindResult& result);
    void onSelfTestFinished(const SelfTestResult& result);

private:
    void buildUi();
    void refreshServiceRow();
    void refreshStatus();
    void refreshModels();
    void refreshAgent();
    void refreshTasks();
    void fillTaskTable(const QJsonArray& items);
    void runTaskCommand(const QString& command, const QString& id, const QJsonObject& input, int purpose);
    QString selectedTaskId();
    void refreshLogs();
    void refreshAbout();
    void refreshHome();
    void buildMindTab();
    void refreshMind();
    void applyMindStatus(const QJsonObject& status);
    void applyMindMemories(const QJsonArray& items);
    void applyMindSkills(const QJsonArray& items);
    void applyMindChronicle(const QJsonObject& data);
    void applyMindProposals(const QJsonArray& items);
    void runMind(const QString& command, const QStringList& args, int purpose);
    QString selectedMindId(QTableWidget* table) const;
    void updateTelemetryActive();
    void applyTheme();
    void logEvent(const QString& message);
    QString stateColor(const QString& state) const;
    void loadModelIntoEditors();
    bool runModelFolderScan(QString* error = nullptr);
    bool routerBusy() const;
    QString L(const QString& key) const;
    void applyLanguage();

    QString m_rootDir;
    bool m_persian = false;
    Notifier m_notifier;
    ServiceRegistry m_registry;
    TelemetrySampler m_telemetry;
    SimulatedService m_simulated;
    ModuleSupervisor m_modules;

    QComboBox* m_language = nullptr;
    QTabWidget* m_tabs = nullptr;
    QTabWidget* m_settingsTabs = nullptr;
    QTabWidget* m_diagTabs = nullptr;
    QTableWidget* m_serviceTable = nullptr;
    QLabel* m_homeNote = nullptr;
    QLabel* m_homeStateTitle = nullptr;
    QLabel* m_homeModel = nullptr;
    QLabel* m_homeClient = nullptr;
    QLabel* m_homeMemory = nullptr;
    QLabel* m_homeRemedy = nullptr;
    QPushButton* m_homePrimaryBtn = nullptr;
    QPushButton* m_homeSecondaryBtn = nullptr;
    QWidget* m_advancedBody = nullptr;
    HomeState m_homeState;
    QLabel* m_settingsVersion = nullptr;
    QPushButton* m_startBtn = nullptr;
    QPushButton* m_stopBtn = nullptr;
    QPushButton* m_restartBtn = nullptr;
    QPushButton* m_crashBtn = nullptr;
    QLabel* m_memLabel = nullptr;
    QLabel* m_ownMemLabel = nullptr;
    QLabel* m_cpuLabel = nullptr;
    QLabel* m_diskLabel = nullptr;
    QLabel* m_sampleLabel = nullptr;
    QLabel* m_samplingLabel = nullptr;
    QTableWidget* m_recordTable = nullptr;
    QSystemTrayIcon* m_tray = nullptr;
    QTimer* m_statusTimer = nullptr;
    QTableWidget* m_modelTable = nullptr;
    QLabel* m_modelLibraryNote = nullptr;
    QPushButton* m_setChatBtn = nullptr;
    QPushButton* m_removeModelBtn = nullptr;
    QLabel* m_agentStatus = nullptr;
    QLabel* m_clientNote = nullptr;
    QLabel* m_integrationNote = nullptr;
    QLabel* m_packageNote = nullptr;
    QTableWidget* m_toolTable = nullptr;
    QTableWidget* m_mcpTable = nullptr;
    TaskBridge* m_tasks = nullptr;
    QLabel* m_taskStatus = nullptr;
    QLabel* m_taskNote = nullptr;
    QTableWidget* m_taskTable = nullptr;
    QPlainTextEdit* m_taskHistory = nullptr;
    QPlainTextEdit* m_logView = nullptr;
    QComboBox* m_agentModeCombo = nullptr;
    QPushButton* m_saveAgentModeBtn = nullptr;
    QLabel* m_settingsInfo = nullptr;
    QLabel* m_settingsNote = nullptr;
    QPushButton* m_openLogsBtn = nullptr;
    QLabel* m_aboutTitle = nullptr;
    QLabel* m_aboutVersion = nullptr;
    QLabel* m_aboutDesc = nullptr;
    QLabel* m_aboutPath = nullptr;
    QLabel* m_aboutRuntime = nullptr;
    QLabel* m_aboutLicense = nullptr;
    QLabel* m_aboutUpdate = nullptr;
    QPushButton* m_licenseBtn = nullptr;
    QPushButton* m_thirdPartyBtn = nullptr;
    QPushButton* m_updateBtn = nullptr;
    QPushButton* m_taskNewBtn = nullptr;
    QPushButton* m_taskRefreshBtn = nullptr;
    QPushButton* m_taskHistoryBtn = nullptr;
    QPushButton* m_taskPauseBtn = nullptr;
    QPushButton* m_taskResumeBtn = nullptr;
    QPushButton* m_taskRunNowBtn = nullptr;
    QPushButton* m_taskDeleteBtn = nullptr;
    MindBridge* m_mind = nullptr;
    QTabWidget* m_mindTabs = nullptr;
    QLabel* m_mindStatus = nullptr;
    QLabel* m_mindNote = nullptr;
    QLabel* m_mindLearningNote = nullptr;
    QCheckBox* m_mindLearningCheck = nullptr;
    QLineEdit* m_mindSearch = nullptr;
    QTableWidget* m_mindMemoryTable = nullptr;
    QTableWidget* m_mindSkillTable = nullptr;
    QTableWidget* m_mindChronicleTable = nullptr;
    QLabel* m_mindChronicleStats = nullptr;
    QTableWidget* m_mindProposalTable = nullptr;
    QPushButton* m_mindRefreshBtn = nullptr;
    QPushButton* m_mindSearchBtn = nullptr;
    QPushButton* m_mindEditBtn = nullptr;
    QPushButton* m_mindDeleteBtn = nullptr;
    QPushButton* m_mindSkillActivateBtn = nullptr;
    QPushButton* m_mindSkillRetireBtn = nullptr;
    QPushButton* m_mindSkillRollbackBtn = nullptr;
    QPushButton* m_mindProposalApproveBtn = nullptr;
    QPushButton* m_mindProposalRejectBtn = nullptr;
    QPushButton* m_mindBackupBtn = nullptr;
    QPushButton* m_mindExportBtn = nullptr;
    QPushButton* m_mindWipeBtn = nullptr;
    int m_mindPurpose = 0;
    SelfTestBridge* m_selfTest = nullptr;
    QLabel* m_selfTestNote = nullptr;
    QLabel* m_selfTestStatus = nullptr;
    QCheckBox* m_selfTestConsent = nullptr;
    QCheckBox* m_selfTestDeep = nullptr;
    QPushButton* m_selfTestRunBtn = nullptr;
    QTableWidget* m_selfTestTable = nullptr;
    QStringList m_taskIds;
    int m_taskPurpose = 0;
    QFormLayout* m_modelForm = nullptr;
    QSpinBox* m_modelLimitSpin = nullptr;
    QSpinBox* m_ctxSpin = nullptr;
    QSpinBox* m_nglSpin = nullptr;
    QSpinBox* m_threadsSpin = nullptr;
    QSpinBox* m_outputSpin = nullptr;
    QCheckBox* m_autoLoadCheck = nullptr;
    QCheckBox* m_toolsCheck = nullptr;
    QCheckBox* m_visionCheck = nullptr;
    QLabel* m_visionStatus = nullptr;
    QPushButton* m_downloadVisionBtn = nullptr;
    QPushButton* m_scanFolderBtn = nullptr;
    QProcess* m_visionProc = nullptr;
    QString m_visionModelName;
    QString m_visionRepo;
    QString m_visionExpectedLeaf;
    int m_visionStage = 0;
    QPushButton* m_saveModelBtn = nullptr;
    QPushButton* m_saveLimitBtn = nullptr;
    QLabel* m_modelNote = nullptr;
    QStringList m_modelIds;
    QAction* m_trayOpen = nullptr;
    QAction* m_trayExit = nullptr;
    bool m_trayHintShown = false;
    bool m_quitting = false;
};
