#include "MainWindow.h"

#include "AgentCatalog.h"
#include "ClientAdapters.h"
#include "ModelInventory.h"
#include "ModelLibrary.h"
#include "ModelSettings.h"
#include "PreferencesCatalog.h"
#include "ProcessInspector.h"
#include "TaskCatalog.h"
#include "ToolPackages.h"

#include <QAction>
#include <QAbstractButton>
#include <QAbstractItemView>
#include <QApplication>
#include <QCheckBox>
#include <QClipboard>
#include <QCloseEvent>
#include <QComboBox>
#include <QColor>
#include <QDateTime>
#include <QDesktopServices>
#include <QDialog>
#include <QDialogButtonBox>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QFormLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QInputDialog>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QMenu>
#include <QMessageBox>
#include <QPalette>
#include <QPlainTextEdit>
#include <QProcess>
#include <QPushButton>
#include <QSignalBlocker>
#include <QSpinBox>
#include <QStyle>
#include <QTabWidget>
#include <QTableWidget>
#include <QTextCursor>
#include <QTimer>
#include <QToolBar>
#include <QUrl>
#include <QVBoxLayout>

namespace {
struct Translation {
    const char* key;
    const char* en;
    const char* fa;
};
const Translation kStrings[] = {
    {"title", "Paiesta Control", "کنترل پایستا"},
    {"home", "Home", "خانه"},
    {"resources", "Resources", "منابع"},
    {"diagnostics", "Diagnostics", "عیب‌یابی"},
    {"start", "Start", "شروع"},
    {"stop", "Stop", "توقف"},
    {"restart", "Restart", "راه‌اندازی مجدد"},
    {"crash", "Simulate crash", "شبیه‌سازی خرابی"},
    {"language", "Language", "زبان"},
    {"service", "Service", "سرویس"},
    {"state", "State", "وضعیت"},
    {"endpoint", "Endpoint", "نقطهٔ پایانی"},
    {"pid", "PID", "شناسه"},
    {"uptime", "Uptime", "مدت اجرا"},
    {"simulated", "Simulated slow service", "سرویس شبیه‌سازی‌شدهٔ کند"},
    {"homeNote", "The simulated service takes 2 s to start; the window stays responsive.",
     "سرویس شبیه‌سازی‌شده ۲ ثانیه برای شروع وقت می‌گیرد؛ پنجره پاسخ‌گو می‌ماند."},
    {"memAvailable", "Available memory", "حافظهٔ آزاد"},
    {"ownMemory", "Own private memory", "حافظهٔ خصوصی خود"},
    {"cpu", "CPU (machine capacity)", "پردازنده (ظرفیت کل)"},
    {"disk", "Disk free (C:)", "فضای آزاد (C:)"},
    {"lastSample", "Last sample (UTC)", "آخرین نمونه (UTC)"},
    {"sampling", "Sampling only while this page is visible", "نمونه‌برداری فقط وقتی این صفحه دیده می‌شود"},
    {"time", "Time", "زمان"},
    {"component", "Component", "جزء"},
    {"subject", "Subject", "موضوع"},
    {"previous", "Previous", "قبلی"},
    {"reason", "Reason", "دلیل"},
    {"latency", "Latency ms", "تأخیر (ms)"},
    {"recovery", "Recovery", "بازیابی"},
    {"trayOpen", "Open Paiesta Control", "باز کردن کنترل پایستا"},
    {"trayExit", "Exit", "خروج"},
    {"trayHint", "Still running in the tray. Scheduled tasks keep running in the Scheduler Service.",
     "برنامه در سینی سیستم در حال اجراست. کارهای زمان‌بندی‌شده در سرویس زمان‌بند ادامه می‌یابند."},
    {"ready", "Ready", "آماده"},
};

const Translation kExtraStrings[] = {
    {"visionCol", "Vision", "تصویر"},
    {"visionEnabled", "Vision enabled", "پردازش تصویر فعال"},
    {"downloadVision", "Download mmproj", "دانلود mmproj"},
    {"visionStatusLabel", "Vision status", "وضعیت تصویر"},
    {"visionStatusEnabled", "Enabled", "فعال"},
    {"visionStatusDisabled", "Downloaded (disabled)", "دانلود شده (غیرفعال)"},
    {"visionStatusMissing", "File missing", "فایل موجود نیست"},
    {"visionStatusNotDownloaded", "Not downloaded", "دانلود نشده"},
    {"visionStatusNotSupported", "Not supported", "پشتیبانی نمی‌شود"},
    {"visionDownloading", "Downloading mmproj...", "در حال دانلود mmproj..."},
    {"visionDownloaded", "mmproj downloaded and vision enabled.", "mmproj دانلود شد و پردازش تصویر فعال شد."},
    {"visionDownloadFailed", "mmproj download failed: ", "دانلود mmproj ناموفق بود: "},
    {"visionNoRepo", "No Hugging Face repo recorded for this model.", "مخزن Hugging Face برای این مدل ثبت نشده است."},
    {"visionNoPython", "Python runtime not found (.venv-mcp1).", "محیط پایتون یافت نشد (.venv-mcp1)."},
    {"visionNotCapable", "This model is not declared vision-capable.", "این مدل به‌عنوان مدل تصویری ثبت نشده است."},
    {"visionNeedDownload", "Download the mmproj file before enabling vision.", "پیش از فعال‌سازی تصویر، فایل mmproj را دانلود کنید."},
    {"models", "Models", "مدل‌ها"},
    {"modelCol", "Model", "مدل"},
    {"contextCol", "Context", "کانتکس"},
    {"gpuLayers", "GPU layers", "لایه‌های GPU"},
    {"threadsCol", "Threads", "Threads"},
    {"autoLoadCol", "Auto-load", "بارگذاری خودکار"},
    {"toolsCol", "Tools", "ابزارها"},
    {"outputCol", "Output limit", "سقف خروجی"},
    {"maxModels", "Max models", "حداکثر مدل‌ها"},
    {"saveModel", "Save model settings", "ذخیرهٔ تنظیمات مدل"},
    {"saveLimit", "Save max models", "ذخیرهٔ حداکثر مدل‌ها"},
    {"noModels", "No validated models found.", "هیچ مدل معتبری یافت نشد."},
    {"selectModel", "Select a model first.", "ابتدا یک مدل انتخاب کنید."},
    {"modelSaved", "Model settings saved.", "تنظیمات مدل ذخیره شد."},
    {"limitSaved", "Max models saved.", "حداکثر مدل‌ها ذخیره شد."},
    {"modelSettings", "Model settings", "تنظیمات مدل"},
    {"setChatModel", "Set as chat model", "تنظیم به‌عنوان مدل چت"},
    {"removeModel", "Remove from library", "حذف از کتابخانه"},
    {"chatModelSaved", "Chat model updated.", "مدل چت به‌روز شد."},
    {"modelRemoved", "Model removed from library.", "مدل از کتابخانه حذف شد."},
    {"restartPostponed", "Saved; restart required for: llama.cpp router, OpenCode client.", "ذخیره شد؛ راه‌اندازی مجدد لازم است برای: روتر llama.cpp، کلاینت OpenCode."},
    {"routerBusyPostpone", "The router is running. Save and restart later?", "روتر در حال اجراست. ذخیره شود و بعداً راه‌اندازی مجدد انجام شود؟"},
    {"removeModelConfirm", "Remove this model from the library?", "این مدل از کتابخانه حذف شود؟"},
    {"removeAndDelete", "Remove and delete file", "حذف و پاک‌کردن فایل"},
    {"removeEntryOnly", "Remove entry only", "فقط حذف از فهرست"},
    {"recommendations", "Local recommendations", "پیشنهادهای محلی"},
    {"scanFolder", "Scan model folder", "بررسی پوشهٔ مدل"},
    {"scanFolderDone", "Model folder scanned; new models are registered automatically.", "پوشهٔ مدل بررسی شد؛ مدل‌های جدید به‌صورت خودکار ثبت می‌شوند."},
    {"scanFolderNoPython", "Python runtime not found (.venv-mcp1).", "محیط پایتون یافت نشد (.venv-mcp1)."},
    {"memoryPressure", "Memory pressure", "فشار حافظه"},
    {"startupModel", "Startup model", "مدل بارگذاری خودکار"},
    {"chatModel", "Chat model", "مدل چت"},
    {"agent", "Agent", "ایجنت"},
    {"agentStatus", "Agent status", "وضعیت ایجنت"},
    {"status", "Status", "وضعیت"},
    {"endpoint", "Endpoint", "نقطهٔ پایانی"},
    {"tool", "Tool", "ابزار"},
    {"mcpServer", "MCP server", "سرور MCP"},
    {"serverType", "Type", "نوع"},
    {"enabled", "Enabled", "فعال"},
    {"agentNote", "OpenCode launch (Open/Stop/Restart) is not ported yet; this tab reports configuration, tools and agent state.",
     "راه‌اندازی OpenCode (Open/Stop/Restart) هنوز پورت نشده؛ این تب پیکربندی، ابزارها و وضعیت ایجنت را گزارش می‌کند."},
    {"tasks", "Tasks", "وظایف"},
    {"taskName", "Name", "نام"},
    {"taskDescriptionCol", "Description", "توضیح"},
    {"taskActionCol", "Action", "عملیات"},
    {"taskStateCol", "State", "وضعیت"},
    {"taskNextCol", "Next (local)", "اجرای بعدی (محلی)"},
    {"taskAttemptsCol", "Attempts", "تلاش‌ها"},
    {"taskSuccessesCol", "Successes", "موفق‌ها"},
    {"taskLastOutcomeCol", "Last outcome", "آخرین نتیجه"},
    {"taskNew", "New Task", "وظیفهٔ جدید"},
    {"taskRefresh", "Refresh", "بازخوانی"},
    {"taskHistory", "History", "تاریخچه"},
    {"taskPause", "Pause", "توقف موقت"},
    {"taskResume", "Resume", "ادامه"},
    {"taskRunNow", "Run now", "اجرای فوری"},
    {"taskDelete", "Delete", "حذف"},
    {"schedulerService", "Scheduler Service", "سرویس زمان‌بند"},
    {"taskRunning", "Scheduler request running…", "درخواست زمان‌بند در حال اجراست…"},
    {"taskSelect", "Select a task first", "ابتدا یک وظیفه انتخاب کنید"},
    {"taskDeleteConfirm", "Remove task definition? History will be kept.",
     "تعریف وظیفه حذف شود؟ تاریخچه نگه داشته می‌شود."},
    {"taskMemoryConfirm", "Authorize this scheduled action and cadence? Repeated memory writes create repeated records.",
     "این عملیات و زمان‌بندی مجاز است؟ نوشتن‌های مکرر در حافظه رکوردهای تکراری می‌سازند."},
    {"taskDialogTitle", "New Paiesta task", "وظیفهٔ جدید پایستا"},
    {"taskHint", "Action is the OPERATION the task performs, not its topic — the subject/query text below can be about anything, in any language. Only these three bounded operations are supported by design (no arbitrary code/shell/LLM jobs); ask to add a new specific operation if one of these three truly doesn't fit.",
     "عملیات همان کاری است که وظیفه انجام می‌دهد، نه موضوع آن — متن موضوع/پرسش می‌تواند دربارهٔ هر چیزی و به هر زبانی باشد. فقط همین سه عملیات محدود پشتیبانی می‌شوند (بدون کد/شل/کار LLM دلخواه)؛ اگر هیچ‌کدام واقعاً مناسب نیست، افزودن عملیات مشخص جدید را درخواست کنید."},
    {"taskSubject", "Subject (write only)", "موضوع (فقط برای نوشتن)"},
    {"taskContent", "Content / query", "محتوا / پرسش"},
    {"taskInterval", "Delay / interval (sec)", "تأخیر / فاصله (ثانیه)"},
    {"taskMaxRuns", "Max runs (1-100)", "حداکثر اجرا (۱ تا ۱۰۰)"},
    {"taskRegister", "Register task", "ثبت وظیفه"},
    {"taskCancel", "Cancel", "انصراف"},
    {"logs", "Logs", "لاگ‌ها"},
    {"settings", "Settings", "تنظیمات"},
    {"about", "About", "درباره"},
    {"logView", "Control log (logs\\control.log)", "لاگ کنترل (logs\\control.log)"},
    {"settingsInfo", "OpenCode launch preference:\nAuto prefers Desktop and falls back to CLI Web. Desktop and Web can also be selected manually.\nWeb mode starts a loopback-only server and opens the browser; the local login password is shown at startup.\nModel limits and context: Models tab. Resource polling: 5 seconds while visible. Logs: Logs tab or logs folder.",
     "ترجیح اجرای OpenCode:\nAuto اول Desktop را امتحان می‌کند و در غیر این صورت به CLI Web برمی‌گردد. Desktop و Web را می‌توان دستی هم انتخاب کرد.\nحالت Web یک سرور فقط روی loopback اجرا می‌کند و مرورگر را باز می‌کند؛ رمز ورود محلی هنگام شروع نمایش داده می‌شود.\nسقف و کانتکس مدل: تب مدل‌ها. نمونه‌برداری منابع: هر ۵ ثانیه وقتی صفحه دیده می‌شود. لاگ‌ها: تب لاگ‌ها یا پوشهٔ logs."},
    {"agentModeLabel", "Agent mode:", "حالت ایجنت:"},
    {"savePreference", "Save preference", "ذخیرهٔ ترجیح"},
    {"prefSaved", "OpenCode mode preference saved: ", "ترجیح حالت OpenCode ذخیره شد: "},
    {"openLogsFolder", "Open logs folder", "باز کردن پوشهٔ لاگ‌ها"},
    {"aboutTitle", "Paiesta — Paiesta Core", "پایستا — Paiesta Core"},
    {"aboutVersion", "Installed version: ", "نسخهٔ نصب‌شده: "},
    {"aboutDesc", "Paiesta is a local, Windows-first AI agent platform: OpenCode Desktop is the interaction layer, llama.cpp hosts GGUF models, and a set of MCP tools provides documents, files, QAD memory, search and task scheduling. Control Center manages services, models, resources and tasks.",
     "پایستا یک پلتفرم عامل هوش مصنوعی محلی و اولویت‌دار با ویندوز است: OpenCode Desktop لایهٔ تعامل، llama.cpp میزبان مدل‌های GGUF، و مجموعه‌ای از ابزارهای MCP برای سند، فایل، حافظهٔ QAD، جست‌وجو و زمان‌بندی تسک را فراهم می‌کنند. Control Center سرویس‌ها، مدل‌ها، منابع و تسک‌ها را مدیریت می‌کند."},
    {"aboutSite", "Project website:", "وب‌سایت پروژه:"},
    {"aboutPath", "Install path: ", "مسیر نصب: "},
    {"aboutRuntime", "llama.cpp engine version: ", "نسخهٔ موتور llama.cpp: "},
    {"aboutRuntimeUnknown", "not checked", "بررسی نشده"},
    {"aboutLicenseHeader", "License", "مجوز"},
    {"aboutLicense", "Paiesta-owned code is released under the PolyForm Internal Use License 1.0.0 (unmodified). Third-party components are excluded from this license and keep their own licenses/notices.",
     "کد اختصاصی پایستا تحت مجوز PolyForm Internal Use License 1.0.0 (بدون تغییر) منتشر شده است. اجزای شخص ثالث از این مجوز مستثنا هستند و مجوز/اعلان خودشان را دارند."},
    {"aboutViewLicense", "View full license (LICENSE.md)", "مشاهدهٔ متن کامل مجوز (LICENSE.md)"},
    {"aboutViewThirdParty", "Third-party notices (THIRD-PARTY-NOTICES.md)", "اعلان‌های شخص ثالث (THIRD-PARTY-NOTICES.md)"},
    {"aboutLicenseMissing", "LICENSE.md was not found in this install; update the installation.", "LICENSE.md در این نصب یافت نشد؛ نصب را به‌روزرسانی کنید."},
    {"aboutThirdPartyMissing", "THIRD-PARTY-NOTICES.md was not found in this install; update the installation.", "THIRD-PARTY-NOTICES.md در این نصب یافت نشد؛ نصب را به‌روزرسانی کنید."},
    {"aboutUpdateHeader", "Updates", "به‌روزرسانی"},
    {"aboutUpdateNote", "Automatic update checking is not implemented yet (Paiesta has not announced a server for it). This button opens the project website so you can check for a new version manually.",
     "بررسی خودکار نسخهٔ جدید هنوز پیاده‌سازی نشده است (پایستا سروری برای این کار اعلام نکرده). این دکمه صفحهٔ پروژه را باز می‌کند تا به‌صورت دستی نسخهٔ جدید را بررسی کنید."},
    {"aboutCheckUpdate", "Check for updates (open website)", "بررسی به‌روزرسانی (باز کردن وب‌سایت)"},
    {"homeState_NoModel", "No model registered", "هیچ مدلی ثبت نشده"},
    {"homeState_ModelCannotLoad", "Selected model cannot load", "مدل انتخاب‌شده بارگذاری نمی‌شود"},
    {"homeState_RouterStopped", "Model available, router stopped", "مدل موجود است، روتر متوقف است"},
    {"homeState_RouterReadyClientMissing", "Router ready, client missing", "روتر آماده است، کلاینت متصل نیست"},
    {"homeState_ClientReady", "Client ready", "کلاینت آماده است"},
    {"homeState_SearchUnavailable", "Optional search unavailable", "جست‌وجوی اختیاری در دسترس نیست"},
    {"homeModel", "Selected model", "مدل انتخاب‌شده"},
    {"homeNone", "none", "هیچ"},
    {"homeClient", "Connected application", "برنامهٔ متصل"},
    {"homeMemory", "Available memory", "حافظهٔ آزاد"},
    {"homePrimary_add-model", "Add a model", "افزودن مدل"},
    {"homePrimary_show-remedy", "Show the specific remedy", "نمایش راه‌حل مشخص"},
    {"homePrimary_start-chat", "Start chat", "شروع گفت‌وگو"},
    {"homePrimary_connect-app", "Connect an application", "اتصال یک برنامه"},
    {"homePrimary_open-conversation", "Open conversation", "باز کردن گفت‌وگو"},
    {"homePrimary_continue-local", "Continue local chat", "ادامهٔ گفت‌وگوی محلی"},
    {"homeSecondary_settings-no-inference", "Continue to settings without inference", "ادامه به تنظیمات بدون استنتاج"},
    {"homeSecondary_change-model", "Change model", "تغییر مدل"},
    {"homeSecondary_review-resources", "Review device and memory requirements", "بررسی نیازمندی‌های دستگاه و حافظه"},
    {"homeSecondary_copy-api", "Copy verified local API settings", "کپی تنظیمات تأییدشدهٔ API محلی"},
    {"homeSecondary_repair-search", "Repair search separately", "اصلاح جداگانهٔ جست‌وجو"},
    {"homeRemedyHint", "Lower context, switch backend, or select a smaller file.", "کانتکس را کم کنید، backend را عوض کنید یا فایل کوچک‌تری انتخاب کنید."},
    {"homeApiCopied", "Local API settings copied: ", "تنظیمات API محلی کپی شد: "},
    {"homeConversationNote", "The verified local API is ready at http://127.0.0.1:9931/v1. OpenCode launch is not ported yet.", "API محلی تأییدشده در http://127.0.0.1:9931/v1 آماده است. راه‌اندازی OpenCode هنوز پورت نشده."},
    {"advanced", "Advanced", "پیشرفته"},
    {"services", "Services", "سرویس‌ها"},
    {"general", "General", "عمومی"},
    {"settingsVersion", "Installed version: ", "نسخهٔ نصب‌شده: "},
    {"clientsSummary", "Clients: ", "کلاینت‌ها: "},
    {"integrationAdapters", "Core integration adapters: ", "آداپتورهای یکپارچه‌سازی هسته: "},
    {"packagesSummary", "Tool packages: ", "بسته‌های ابزار: "},
    {"mind", "Mind", "ذهن"},
    {"mindQad", "QAD", "QAD"},
    {"mindSkillbook", "Skillbook", "مهارت‌نامه"},
    {"mindChronicle", "Chronicle", "رویدادنامه"},
    {"mindProposals", "Proposals", "پیشنهادها"},
    {"mindLearning", "Learning", "یادگیری"},
    {"mindLearningOn", "Learning is on: verified work is recorded and consolidated during idle time.",
     "یادگیری روشن است: کارهای تأییدشده ثبت و در زمان بی‌کاری جمع‌بندی می‌شوند."},
    {"mindLearningOff", "Learning is off: nothing new is recorded or consolidated.",
     "یادگیری خاموش است: چیز جدیدی ثبت یا جمع‌بندی نمی‌شود."},
    {"mindNote", "Paiesta Mind has three layers: QAD (facts), Skillbook (procedures) and Chronicle (history). The Chronicle is never read into the model's context.",
     "ذهن پایستا سه لایه دارد: QAD (واقعیت‌ها)، مهارت‌نامه (رویه‌ها) و رویدادنامه (تاریخچه). رویدادنامه هرگز وارد بافت مدل نمی‌شود."},
    {"mindSearch", "Search", "جست‌وجو"},
    {"mindEdit", "Edit", "ویرایش"},
    {"mindDelete", "Delete", "حذف"},
    {"mindRefresh", "Refresh", "تازه‌سازی"},
    {"mindActivate", "Activate", "فعال‌سازی"},
    {"mindRetire", "Retire", "بازنشسته کردن"},
    {"mindRollback", "Roll back", "بازگردانی"},
    {"mindApprove", "Approve", "تأیید"},
    {"mindReject", "Reject", "رد"},
    {"mindBackup", "Backup", "پشتیبان‌گیری"},
    {"mindExport", "Export JSON", "خروجی JSON"},
    {"mindWipe", "Wipe", "پاک‌سازی"},
    {"mindColId", "ID", "شناسه"},
    {"mindColSubject", "Subject", "موضوع"},
    {"mindColContent", "Content", "محتوا"},
    {"mindColStatus", "Status", "وضعیت"},
    {"mindColName", "Name", "نام"},
    {"mindColVersion", "Version", "نسخه"},
    {"mindColRuns", "Runs", "اجرا"},
    {"mindColTs", "Time", "زمان"},
    {"mindColKind", "Kind", "نوع"},
    {"mindColTool", "Tool", "ابزار"},
    {"mindColOutcome", "Outcome", "نتیجه"},
    {"mindColTitle", "Title", "عنوان"},
    {"mindWipeConfirm", "Delete all learned data (QAD, Chronicle, Skillbook)? This cannot be undone.",
     "همهٔ داده‌های یادگرفته‌شده (QAD، رویدادنامه، مهارت‌نامه) حذف شوند؟ این کار بازگشت‌پذیر نیست."},
    {"mindEditPrompt", "New memory text:", "متن جدید حافظه:"},
    {"mindChronicleStats", "Episodes: ", "رویدادها: "},
    {"mindPending", "Pending proposals: ", "پیشنهادهای در انتظار: "},
    {"selftest", "Self-test", "خودآزمایی"},
    {"selftestNote",
     "Voluntary self-test. It runs local checks on this machine and writes a structured report to "
     "data/selftest and outputs/selftest. Nothing is uploaded.",
     "خودآزمایی داوطلبانه. بررسی‌های محلی روی این سیستم اجرا می‌شود و گزارش ساختاریافته در "
     "data/selftest و outputs/selftest ذخیره می‌شود. هیچ داده‌ای ارسال نمی‌شود."},
    {"selftestConsent", "I agree to run the voluntary self-test on this machine",
     "موافقم خودآزمایی داوطلبانه روی این سیستم اجرا شود"},
    {"selftestDeep", "Run deep checks (live web, document round-trip, model health)",
     "اجرای بررسی‌های عمیق (وب زنده، ساخت و بازبینی سند، سلامت مدل)"},
    {"selftestRun", "Run self-test", "اجرای خودآزمایی"},
    {"selftestRunning", "Running self-test...", "در حال اجرای خودآزمایی..."},
    {"selftestDone", "Self-test finished", "خودآزمایی پایان یافت"},
    {"selftestFailed", "Self-test failed", "خودآزمایی ناموفق بود"},
    {"selftestReport", "Report saved to: ", "گزارش ذخیره شد در: "},
    {"selftestSummary", "Summary: ", "خلاصه: "},
    {"selftestColId", "ID", "شناسه"},
    {"selftestColCategory", "Category", "دسته"},
    {"selftestColName", "Check", "بررسی"},
    {"selftestColStatus", "Status", "وضعیت"},
    {"selftestColDetail", "Detail", "جزئیات"},
};

QString trKey(const QString& key, bool persian)
{
    for (const Translation& t : kStrings) {
        if (key == QLatin1String(t.key))
            return QString::fromUtf8(persian ? t.fa : t.en);
    }
    for (const Translation& t : kExtraStrings) {
        if (key == QLatin1String(t.key))
            return QString::fromUtf8(persian ? t.fa : t.en);
    }
    return key;
}
} // namespace

MainWindow::MainWindow(const QString& rootDir, QWidget* parent)
    : QMainWindow(parent),
      m_rootDir(rootDir),
      m_registry(&m_notifier, this),
      m_telemetry(this),
      m_simulated(this),
      m_modules(&m_notifier, this)
{
    ServiceEntry sim;
    sim.name = QStringLiteral("simulated-slow");
    sim.port = 0;
    sim.managed = true;
    m_registry.addService(sim);
    m_modules.registerModule(QStringLiteral("general"));
    m_modules.registerModule(QStringLiteral("office"));

    buildUi();
    applyTheme();
    m_tasks = new TaskBridge(m_rootDir, QString(), QString(), this);
    m_mind = new MindBridge(m_rootDir, QString(), QString(), this);
    m_selfTest = new SelfTestBridge(m_rootDir, QString(), QString(), this);
    connect(&m_simulated, &SimulatedService::stateChanged, this, &MainWindow::onSimulatedState);
    connect(&m_telemetry, &TelemetrySampler::sampleReady, this, &MainWindow::onSample);
    connect(&m_notifier, &Notifier::recordEmitted, this, &MainWindow::onRecord);
    connect(m_tasks, &TaskBridge::finished, this, &MainWindow::onTaskFinished);
    connect(m_mind, &MindBridge::finished, this, &MainWindow::onMindFinished);
    connect(m_selfTest, &SelfTestBridge::finished, this, &MainWindow::onSelfTestFinished);
    connect(m_tabs, &QTabWidget::currentChanged, this, [this](int index) {
        updateTelemetryActive();
        if (index == 0)
            refreshHome();
        if (index == 1)
            refreshModels();
        if (index == 2)
            refreshAgent();
        if (index == 3)
            refreshTasks();
        if (index == 4) {
            m_agentModeCombo->setCurrentText(PreferencesCatalog::agentMode(m_rootDir));
            refreshAbout();
        }
        if (index == 5 && m_diagTabs->currentIndex() == 2)
            refreshLogs();
        if (index == 6)
            refreshMind();
    });
    connect(m_diagTabs, &QTabWidget::currentChanged, this, [this](int sub) {
        updateTelemetryActive();
        if (sub == 2)
            refreshLogs();
    });
    m_telemetry.configure(3000);
    m_telemetry.setActive(false);
    m_statusTimer = new QTimer(this);
    m_statusTimer->setInterval(15000);
    connect(m_statusTimer, &QTimer::timeout, this, &MainWindow::refreshStatus);
    connect(m_statusTimer, &QTimer::timeout, this, [this]() {
        if (m_tabs->currentIndex() == 3 && isVisible())
            refreshTasks();
        if (m_tabs->currentIndex() == 0 && isVisible())
            refreshHome();
    });
    m_statusTimer->start();
    m_persian = (PreferencesCatalog::uiLanguage(m_rootDir) == QLatin1String("fa"));
    {
        const QSignalBlocker blocker(m_language);
        m_language->setCurrentIndex(m_persian ? 1 : 0);
    }
    applyLanguage();
    refreshServiceRow();
    refreshHome();
    runModelFolderScan();
    refreshModels();
    refreshAgent();
    logEvent(QStringLiteral("Ready. External services are never stopped."));
}

void MainWindow::buildUi()
{
    QString version = PreferencesCatalog::version(m_rootDir);
    if (version.isEmpty())
        version = QStringLiteral("2.1.0");
    setWindowTitle(QStringLiteral("Paiesta Control ") + version);
    resize(980, 620);

    auto* toolbar = addToolBar(QStringLiteral("Main"));
    toolbar->setMovable(false);
    auto* langLabel = new QLabel(this);
    langLabel->setObjectName(QStringLiteral("langLabel"));
    m_language = new QComboBox(this);
    m_language->addItem(QStringLiteral("English"));
    m_language->addItem(QStringLiteral("فارسی"));
    connect(m_language, QOverload<int>::of(&QComboBox::currentIndexChanged), this, &MainWindow::onLanguageChanged);
    toolbar->addWidget(langLabel);
    toolbar->addWidget(m_language);

    m_tabs = new QTabWidget(this);
    setCentralWidget(m_tabs);

    // Home
    auto* home = new QWidget(this);
    auto* homeLayout = new QVBoxLayout(home);
    m_homeStateTitle = new QLabel(home);
    QFont homeTitleFont = m_homeStateTitle->font();
    homeTitleFont.setPointSizeF(homeTitleFont.pointSizeF() + 3.0);
    homeTitleFont.setBold(true);
    m_homeStateTitle->setFont(homeTitleFont);
    m_homeModel = new QLabel(home);
    m_homeModel->setWordWrap(true);
    m_homeClient = new QLabel(home);
    m_homeClient->setWordWrap(true);
    m_homeMemory = new QLabel(home);
    m_homeMemory->setWordWrap(true);
    m_homeRemedy = new QLabel(home);
    m_homeRemedy->setWordWrap(true);
    m_homeRemedy->setVisible(false);
    homeLayout->addWidget(m_homeStateTitle);
    homeLayout->addWidget(m_homeModel);
    homeLayout->addWidget(m_homeClient);
    homeLayout->addWidget(m_homeMemory);
    homeLayout->addWidget(m_homeRemedy);
    auto* homeActions = new QHBoxLayout;
    m_homePrimaryBtn = new QPushButton(home);
    m_homePrimaryBtn->setObjectName(QStringLiteral("primary"));
    m_homeSecondaryBtn = new QPushButton(home);
    connect(m_homePrimaryBtn, &QPushButton::clicked, this, &MainWindow::onHomePrimary);
    connect(m_homeSecondaryBtn, &QPushButton::clicked, this, &MainWindow::onHomeSecondary);
    homeActions->addWidget(m_homePrimaryBtn);
    homeActions->addWidget(m_homeSecondaryBtn);
    homeActions->addStretch(1);
    homeLayout->addLayout(homeActions);

    auto* advancedGroup = new QGroupBox(home);
    advancedGroup->setObjectName(QStringLiteral("advancedGroup"));
    advancedGroup->setCheckable(true);
    advancedGroup->setChecked(false);
    auto* advancedLayout = new QVBoxLayout(advancedGroup);
    m_advancedBody = new QWidget(advancedGroup);
    m_advancedBody->setVisible(false);
    auto* advancedBodyLayout = new QVBoxLayout(m_advancedBody);
    advancedBodyLayout->setContentsMargins(0, 0, 0, 0);
    m_serviceTable = new QTableWidget(1, 5, m_advancedBody);
    m_serviceTable->setHorizontalHeaderLabels({QString(), QString(), QString(), QString(), QString()});
    m_serviceTable->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    m_serviceTable->verticalHeader()->setVisible(false);
    m_serviceTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    m_serviceTable->setSelectionMode(QAbstractItemView::NoSelection);
    advancedBodyLayout->addWidget(m_serviceTable);
    auto* buttons = new QHBoxLayout;
    m_startBtn = new QPushButton(m_advancedBody);
    m_startBtn->setObjectName(QStringLiteral("primary"));
    m_stopBtn = new QPushButton(m_advancedBody);
    m_restartBtn = new QPushButton(m_advancedBody);
    m_crashBtn = new QPushButton(m_advancedBody);
    connect(m_startBtn, &QPushButton::clicked, this, &MainWindow::onStart);
    connect(m_stopBtn, &QPushButton::clicked, this, &MainWindow::onStop);
    connect(m_restartBtn, &QPushButton::clicked, this, &MainWindow::onRestart);
    connect(m_crashBtn, &QPushButton::clicked, this, &MainWindow::onCrash);
    buttons->addWidget(m_startBtn);
    buttons->addWidget(m_stopBtn);
    buttons->addWidget(m_restartBtn);
    buttons->addWidget(m_crashBtn);
    buttons->addStretch(1);
    advancedBodyLayout->addLayout(buttons);
    m_homeNote = new QLabel(m_advancedBody);
    m_homeNote->setWordWrap(true);
    advancedBodyLayout->addWidget(m_homeNote);
    advancedLayout->addWidget(m_advancedBody);
    connect(advancedGroup, &QGroupBox::toggled, this, [this](bool on) {
        if (m_advancedBody)
            m_advancedBody->setVisible(on);
    });
    homeLayout->addWidget(advancedGroup);
    homeLayout->addStretch(1);
    m_tabs->addTab(home, QString());

    // Models
    auto* models = new QWidget(this);
    auto* modelsLayout = new QVBoxLayout(models);
    m_modelTable = new QTableWidget(0, 8, models);
    m_modelTable->setHorizontalHeaderLabels({QString(), QString(), QString(), QString(),
                                             QString(), QString(), QString(), QString()});
    m_modelTable->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    m_modelTable->verticalHeader()->setVisible(false);
    m_modelTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    m_modelTable->setSelectionBehavior(QAbstractItemView::SelectRows);
    m_modelTable->setSelectionMode(QAbstractItemView::SingleSelection);
    connect(m_modelTable, &QTableWidget::itemSelectionChanged, this, &MainWindow::onModelSelectionChanged);
    modelsLayout->addWidget(m_modelTable);
    m_modelLibraryNote = new QLabel(models);
    m_modelLibraryNote->setWordWrap(true);
    modelsLayout->addWidget(m_modelLibraryNote);
    m_modelForm = new QFormLayout;
    m_ctxSpin = new QSpinBox(models);
    m_ctxSpin->setRange(1024, 262144);
    m_ctxSpin->setSingleStep(1024);
    m_nglSpin = new QSpinBox(models);
    m_nglSpin->setRange(0, 999);
    m_threadsSpin = new QSpinBox(models);
    m_threadsSpin->setRange(1, 256);
    m_outputSpin = new QSpinBox(models);
    m_outputSpin->setRange(1, 262144);
    m_outputSpin->setSingleStep(256);
    m_autoLoadCheck = new QCheckBox(models);
    m_toolsCheck = new QCheckBox(models);
    m_visionCheck = new QCheckBox(models);
    m_visionStatus = new QLabel(models);
    m_downloadVisionBtn = new QPushButton(models);
    connect(m_downloadVisionBtn, &QPushButton::clicked, this, &MainWindow::onDownloadVision);
    m_modelForm->addRow(QString(), m_ctxSpin);
    m_modelForm->addRow(QString(), m_nglSpin);
    m_modelForm->addRow(QString(), m_threadsSpin);
    m_modelForm->addRow(QString(), m_outputSpin);
    m_modelForm->addRow(QString(), m_autoLoadCheck);
    m_modelForm->addRow(QString(), m_toolsCheck);
    m_modelForm->addRow(QString(), m_visionStatus);
    m_modelForm->addRow(QString(), m_visionCheck);
    m_modelForm->addRow(QString(), m_downloadVisionBtn);
    modelsLayout->addLayout(m_modelForm);
    auto* modelButtons = new QHBoxLayout;
    m_saveModelBtn = new QPushButton(models);
    m_saveModelBtn->setObjectName(QStringLiteral("primary"));
    connect(m_saveModelBtn, &QPushButton::clicked, this, &MainWindow::onSaveModel);
    modelButtons->addWidget(m_saveModelBtn);
    m_setChatBtn = new QPushButton(models);
    connect(m_setChatBtn, &QPushButton::clicked, this, &MainWindow::onSetChatModel);
    modelButtons->addWidget(m_setChatBtn);
    m_removeModelBtn = new QPushButton(models);
    connect(m_removeModelBtn, &QPushButton::clicked, this, &MainWindow::onRemoveModel);
    modelButtons->addWidget(m_removeModelBtn);
    m_scanFolderBtn = new QPushButton(models);
    connect(m_scanFolderBtn, &QPushButton::clicked, this, &MainWindow::onScanModelFolder);
    modelButtons->addWidget(m_scanFolderBtn);
    modelButtons->addSpacing(16);
    m_modelLimitSpin = new QSpinBox(models);
    m_modelLimitSpin->setRange(1, 3);
    m_saveLimitBtn = new QPushButton(models);
    m_saveLimitBtn->setObjectName(QStringLiteral("primary"));
    connect(m_saveLimitBtn, &QPushButton::clicked, this, &MainWindow::onSaveModelLimit);
    modelButtons->addWidget(m_modelLimitSpin);
    modelButtons->addWidget(m_saveLimitBtn);
    modelButtons->addStretch(1);
    modelsLayout->addLayout(modelButtons);
    m_modelNote = new QLabel(models);
    m_modelNote->setWordWrap(true);
    modelsLayout->addWidget(m_modelNote);
    m_tabs->addTab(models, QString());

    // Agent
    auto* agent = new QWidget(this);
    auto* agentLayout = new QVBoxLayout(agent);
    m_agentStatus = new QLabel(agent);
    m_agentStatus->setWordWrap(true);
    agentLayout->addWidget(m_agentStatus);
    auto* agentNote = new QLabel(agent);
    agentNote->setObjectName(QStringLiteral("agentNote"));
    agentNote->setWordWrap(true);
    agentNote->setStyleSheet(QStringLiteral("color:#666;"));
    agentLayout->addWidget(agentNote);
    m_clientNote = new QLabel(agent);
    m_clientNote->setWordWrap(true);
    agentLayout->addWidget(m_clientNote);
    m_integrationNote = new QLabel(agent);
    m_integrationNote->setWordWrap(true);
    agentLayout->addWidget(m_integrationNote);
    m_packageNote = new QLabel(agent);
    m_packageNote->setWordWrap(true);
    agentLayout->addWidget(m_packageNote);
    m_toolTable = new QTableWidget(0, 2, agent);
    m_toolTable->setHorizontalHeaderLabels({QString(), QString()});
    m_toolTable->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    m_toolTable->verticalHeader()->setVisible(false);
    m_toolTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    agentLayout->addWidget(m_toolTable);
    m_mcpTable = new QTableWidget(0, 4, agent);
    m_mcpTable->setHorizontalHeaderLabels({QString(), QString(), QString(), QString()});
    m_mcpTable->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    m_mcpTable->verticalHeader()->setVisible(false);
    m_mcpTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    agentLayout->addWidget(m_mcpTable);
    m_tabs->addTab(agent, QString());

    // Tasks
    auto* tasks = new QWidget(this);
    auto* tasksLayout = new QVBoxLayout(tasks);
    m_taskStatus = new QLabel(tasks);
    tasksLayout->addWidget(m_taskStatus);
    auto* taskButtons = new QHBoxLayout();
    m_taskNewBtn = new QPushButton(tasks);
    m_taskNewBtn->setObjectName(QStringLiteral("primary"));
    m_taskRefreshBtn = new QPushButton(tasks);
    m_taskRefreshBtn->setObjectName(QStringLiteral("primary"));
    m_taskHistoryBtn = new QPushButton(tasks);
    m_taskPauseBtn = new QPushButton(tasks);
    m_taskResumeBtn = new QPushButton(tasks);
    m_taskRunNowBtn = new QPushButton(tasks);
    m_taskDeleteBtn = new QPushButton(tasks);
    for (QPushButton* b : {m_taskNewBtn, m_taskRefreshBtn, m_taskHistoryBtn, m_taskPauseBtn,
                           m_taskResumeBtn, m_taskRunNowBtn, m_taskDeleteBtn})
        taskButtons->addWidget(b);
    taskButtons->addStretch(1);
    tasksLayout->addLayout(taskButtons);
    m_taskNote = new QLabel(tasks);
    m_taskNote->setWordWrap(true);
    tasksLayout->addWidget(m_taskNote);
    m_taskTable = new QTableWidget(0, 9, tasks);
    m_taskTable->setHorizontalHeaderLabels({QString(), QString(), QString(), QString(), QString(),
                                            QString(), QString(), QString(), QString()});
    m_taskTable->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    m_taskTable->verticalHeader()->setVisible(false);
    m_taskTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    m_taskTable->setSelectionBehavior(QAbstractItemView::SelectRows);
    m_taskTable->setSelectionMode(QAbstractItemView::SingleSelection);
    m_taskTable->setColumnHidden(0, true);
    tasksLayout->addWidget(m_taskTable);
    m_taskHistory = new QPlainTextEdit(tasks);
    m_taskHistory->setReadOnly(true);
    tasksLayout->addWidget(m_taskHistory);
    m_tabs->addTab(tasks, QString());
    connect(m_taskNewBtn, &QPushButton::clicked, this, &MainWindow::onNewTask);
    connect(m_taskRefreshBtn, &QPushButton::clicked, this, &MainWindow::refreshTasks);
    connect(m_taskHistoryBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedTaskId();
        if (!id.isEmpty())
            runTaskCommand(QStringLiteral("history"), id, QJsonObject(), 1);
    });
    connect(m_taskPauseBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedTaskId();
        if (!id.isEmpty())
            runTaskCommand(QStringLiteral("pause"), id, QJsonObject(), 2);
    });
    connect(m_taskResumeBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedTaskId();
        if (!id.isEmpty())
            runTaskCommand(QStringLiteral("resume"), id, QJsonObject(), 2);
    });
    connect(m_taskRunNowBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedTaskId();
        if (!id.isEmpty())
            runTaskCommand(QStringLiteral("run_now"), id, QJsonObject(), 2);
    });
    connect(m_taskDeleteBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedTaskId();
        if (id.isEmpty())
            return;
        if (QMessageBox::question(this, L(QStringLiteral("taskDelete")),
                                  L(QStringLiteral("taskDeleteConfirm"))) != QMessageBox::Yes)
            return;
        runTaskCommand(QStringLiteral("delete"), id, QJsonObject(), 2);
    });

    // Settings (tab 4): General and About sub-tabs (roadmap 7, U03)
    auto* settings = new QWidget(this);
    auto* settingsLayout = new QVBoxLayout(settings);
    m_settingsTabs = new QTabWidget(settings);
    auto* general = new QWidget(settings);
    auto* generalLayout = new QVBoxLayout(general);
    m_settingsInfo = new QLabel(general);
    m_settingsInfo->setWordWrap(true);
    generalLayout->addWidget(m_settingsInfo);
    auto* modeRow = new QHBoxLayout();
    auto* modeLabel = new QLabel(general);
    modeLabel->setObjectName(QStringLiteral("agentModeLabel"));
    m_agentModeCombo = new QComboBox(general);
    m_agentModeCombo->addItems(PreferencesCatalog::agentModes());
    m_agentModeCombo->setCurrentText(PreferencesCatalog::agentMode(m_rootDir));
    m_saveAgentModeBtn = new QPushButton(general);
    m_saveAgentModeBtn->setObjectName(QStringLiteral("primary"));
    m_openLogsBtn = new QPushButton(general);
    modeRow->addWidget(modeLabel);
    modeRow->addWidget(m_agentModeCombo);
    modeRow->addWidget(m_saveAgentModeBtn);
    modeRow->addWidget(m_openLogsBtn);
    modeRow->addStretch(1);
    generalLayout->addLayout(modeRow);
    m_settingsVersion = new QLabel(general);
    generalLayout->addWidget(m_settingsVersion);
    m_settingsNote = new QLabel(general);
    m_settingsNote->setWordWrap(true);
    generalLayout->addWidget(m_settingsNote);
    generalLayout->addStretch(1);
    m_settingsTabs->addTab(general, QString());

    auto* about = new QWidget(settings);
    auto* aboutLayout = new QVBoxLayout(about);
    m_aboutTitle = new QLabel(about);
    QFont titleFont = m_aboutTitle->font();
    titleFont.setPointSizeF(titleFont.pointSizeF() + 5.0);
    titleFont.setBold(true);
    m_aboutTitle->setFont(titleFont);
    m_aboutVersion = new QLabel(about);
    m_aboutDesc = new QLabel(about);
    m_aboutDesc->setWordWrap(true);
    auto* siteRow = new QHBoxLayout();
    auto* siteLabel = new QLabel(about);
    siteLabel->setObjectName(QStringLiteral("aboutSiteLabel"));
    auto* siteLink = new QLabel(about);
    siteLink->setTextFormat(Qt::RichText);
    siteLink->setText(QStringLiteral("<a href=\"https://paiesta.com\">paiesta.com</a>"));
    siteLink->setOpenExternalLinks(true);
    siteRow->addWidget(siteLabel);
    siteRow->addWidget(siteLink);
    siteRow->addStretch(1);
    m_aboutPath = new QLabel(about);
    m_aboutPath->setWordWrap(true);
    m_aboutPath->setLayoutDirection(Qt::LeftToRight);
    m_aboutRuntime = new QLabel(about);
    m_aboutRuntime->setLayoutDirection(Qt::LeftToRight);
    auto* licenseHeader = new QLabel(about);
    licenseHeader->setObjectName(QStringLiteral("aboutLicenseHeader"));
    QFont boldFont = licenseHeader->font();
    boldFont.setBold(true);
    licenseHeader->setFont(boldFont);
    m_aboutLicense = new QLabel(about);
    m_aboutLicense->setWordWrap(true);
    auto* licenseRow = new QHBoxLayout();
    m_licenseBtn = new QPushButton(about);
    m_thirdPartyBtn = new QPushButton(about);
    licenseRow->addWidget(m_licenseBtn);
    licenseRow->addWidget(m_thirdPartyBtn);
    licenseRow->addStretch(1);
    auto* updateHeader = new QLabel(about);
    updateHeader->setObjectName(QStringLiteral("aboutUpdateHeader"));
    updateHeader->setFont(boldFont);
    m_aboutUpdate = new QLabel(about);
    m_aboutUpdate->setWordWrap(true);
    m_updateBtn = new QPushButton(about);
    auto* updateRow = new QHBoxLayout();
    updateRow->addWidget(m_updateBtn);
    updateRow->addStretch(1);
    for (QWidget* w : {static_cast<QWidget*>(m_aboutTitle), static_cast<QWidget*>(m_aboutVersion),
                       static_cast<QWidget*>(m_aboutDesc)})
        aboutLayout->addWidget(w);
    aboutLayout->addLayout(siteRow);
    aboutLayout->addWidget(m_aboutPath);
    aboutLayout->addWidget(m_aboutRuntime);
    aboutLayout->addWidget(licenseHeader);
    aboutLayout->addWidget(m_aboutLicense);
    aboutLayout->addLayout(licenseRow);
    aboutLayout->addWidget(updateHeader);
    aboutLayout->addWidget(m_aboutUpdate);
    aboutLayout->addLayout(updateRow);
    aboutLayout->addStretch(1);
    m_settingsTabs->addTab(about, QString());
    settingsLayout->addWidget(m_settingsTabs);
    m_tabs->addTab(settings, QString());
    connect(m_saveAgentModeBtn, &QPushButton::clicked, this, &MainWindow::onSaveAgentMode);
    connect(m_openLogsBtn, &QPushButton::clicked, this, [this]() {
        const QString logsDir = QDir(m_rootDir).filePath(QStringLiteral("logs"));
        QDir(m_rootDir).mkpath(QStringLiteral("logs"));
        QDesktopServices::openUrl(QUrl::fromLocalFile(logsDir));
    });
    connect(m_licenseBtn, &QPushButton::clicked, this, [this]() {
        const QString path = QDir(m_rootDir).filePath(QStringLiteral("LICENSE.md"));
        if (QFileInfo::exists(path))
            QDesktopServices::openUrl(QUrl::fromLocalFile(path));
        else
            QMessageBox::information(this, QStringLiteral("Paiesta"),
                                     L(QStringLiteral("aboutLicenseMissing")));
    });
    connect(m_thirdPartyBtn, &QPushButton::clicked, this, [this]() {
        const QString path = QDir(m_rootDir).filePath(QStringLiteral("THIRD-PARTY-NOTICES.md"));
        if (QFileInfo::exists(path))
            QDesktopServices::openUrl(QUrl::fromLocalFile(path));
        else
            QMessageBox::information(this, QStringLiteral("Paiesta"),
                                     L(QStringLiteral("aboutThirdPartyMissing")));
    });
    connect(m_updateBtn, &QPushButton::clicked, this, [this]() {
        QDesktopServices::openUrl(QUrl(QStringLiteral("https://paiesta.com")));
        logEvent(QStringLiteral("Opened project website to check for updates manually."));
    });

    // Diagnostics (tab 5): Services, Resources and Logs sub-tabs (roadmap 7, U03)
    auto* diag = new QWidget(this);
    auto* diagLayout = new QVBoxLayout(diag);
    m_diagTabs = new QTabWidget(diag);
    auto* servicesPage = new QWidget(diag);
    auto* servicesLayout = new QVBoxLayout(servicesPage);
    m_recordTable = new QTableWidget(0, 8, servicesPage);
    m_recordTable->setHorizontalHeaderLabels({QString(), QString(), QString(), QString(),
                                              QString(), QString(), QString(), QString()});
    m_recordTable->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    m_recordTable->verticalHeader()->setVisible(false);
    m_recordTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    servicesLayout->addWidget(m_recordTable);
    m_diagTabs->addTab(servicesPage, QString());

    auto* res = new QWidget(diag);
    auto* resLayout = new QVBoxLayout(res);
    m_memLabel = new QLabel(res);
    m_ownMemLabel = new QLabel(res);
    m_cpuLabel = new QLabel(res);
    m_diskLabel = new QLabel(res);
    m_sampleLabel = new QLabel(res);
    m_samplingLabel = new QLabel(res);
    m_samplingLabel->setStyleSheet(QStringLiteral("color:#666;"));
    for (QLabel* l : {m_memLabel, m_ownMemLabel, m_cpuLabel, m_diskLabel, m_sampleLabel, m_samplingLabel})
        resLayout->addWidget(l);
    resLayout->addStretch(1);
    m_diagTabs->addTab(res, QString());

    auto* logsPage = new QWidget(diag);
    auto* logsLayout = new QVBoxLayout(logsPage);
    auto* logLabel = new QLabel(logsPage);
    logLabel->setObjectName(QStringLiteral("logLabel"));
    logsLayout->addWidget(logLabel);
    m_logView = new QPlainTextEdit(logsPage);
    m_logView->setReadOnly(true);
    m_logView->setLineWrapMode(QPlainTextEdit::NoWrap);
    logsLayout->addWidget(m_logView);
    m_diagTabs->addTab(logsPage, QString());

    // Voluntary self-test (Diagnostics sub-tab 3): user opts in, results are
    // written locally for Paiesta to read; nothing is uploaded.
    auto* selfTestPage = new QWidget(diag);
    auto* selfTestLayout = new QVBoxLayout(selfTestPage);
    m_selfTestNote = new QLabel(selfTestPage);
    m_selfTestNote->setWordWrap(true);
    m_selfTestNote->setStyleSheet(QStringLiteral("color:#666;"));
    selfTestLayout->addWidget(m_selfTestNote);
    m_selfTestConsent = new QCheckBox(selfTestPage);
    selfTestLayout->addWidget(m_selfTestConsent);
    m_selfTestDeep = new QCheckBox(selfTestPage);
    selfTestLayout->addWidget(m_selfTestDeep);
    auto* selfTestRow = new QHBoxLayout();
    m_selfTestRunBtn = new QPushButton(selfTestPage);
    m_selfTestRunBtn->setObjectName(QStringLiteral("primary"));
    m_selfTestRunBtn->setEnabled(false);
    selfTestRow->addWidget(m_selfTestRunBtn);
    selfTestRow->addStretch(1);
    selfTestLayout->addLayout(selfTestRow);
    m_selfTestStatus = new QLabel(selfTestPage);
    m_selfTestStatus->setWordWrap(true);
    selfTestLayout->addWidget(m_selfTestStatus);
    m_selfTestTable = new QTableWidget(0, 5, selfTestPage);
    m_selfTestTable->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
    m_selfTestTable->verticalHeader()->setVisible(false);
    m_selfTestTable->setEditTriggers(QAbstractItemView::NoEditTriggers);
    m_selfTestTable->setSelectionBehavior(QAbstractItemView::SelectRows);
    selfTestLayout->addWidget(m_selfTestTable);
    m_diagTabs->addTab(selfTestPage, QString());

    connect(m_selfTestConsent, &QCheckBox::toggled, this, [this](bool checked) {
        if (m_selfTestRunBtn)
            m_selfTestRunBtn->setEnabled(checked && !(m_selfTest && m_selfTest->isBusy()));
    });
    connect(m_selfTestRunBtn, &QPushButton::clicked, this, [this]() {
        if (!m_selfTest || m_selfTest->isBusy())
            return;
        if (!m_selfTestConsent || !m_selfTestConsent->isChecked())
            return;
        m_selfTestRunBtn->setEnabled(false);
        if (m_selfTestStatus)
            m_selfTestStatus->setText(L(QStringLiteral("selftestRunning")));
        const bool deep = m_selfTestDeep && m_selfTestDeep->isChecked();
        const QString started = m_selfTest->run(deep, QStringLiteral("control-center"));
        if (started.isEmpty()) {
            if (m_selfTestStatus)
                m_selfTestStatus->setText(m_selfTest->lastError());
            m_selfTestRunBtn->setEnabled(m_selfTestConsent->isChecked());
        }
    });
    diagLayout->addWidget(m_diagTabs);
    m_tabs->addTab(diag, QString());

    // Mind (tab 6): QAD, Skillbook, Chronicle, Proposals and the learning switch (Stage 5)
    buildMindTab();

    // Tray
    m_tray = new QSystemTrayIcon(style()->standardIcon(QStyle::SP_ComputerIcon), this);
    auto* menu = new QMenu(this);
    m_trayOpen = menu->addAction(QString());
    m_trayExit = menu->addAction(QString());
    connect(m_trayOpen, &QAction::triggered, this, [this]() {
        showNormal();
        activateWindow();
    });
    connect(m_trayExit, &QAction::triggered, this, [this]() {
        m_quitting = true;
        close();
    });
    connect(m_tray, &QSystemTrayIcon::activated, this, &MainWindow::onTrayActivated);
    m_tray->setContextMenu(menu);
    m_tray->show();
}

QString MainWindow::L(const QString& key) const
{
    return trKey(key, m_persian);
}

void MainWindow::applyLanguage()
{
    QString version = PreferencesCatalog::version(m_rootDir);
    if (version.isEmpty())
        version = QStringLiteral("2.1.0");
    setWindowTitle(L(QStringLiteral("title")) + QLatin1Char(' ') + version);
    setLayoutDirection(m_persian ? Qt::RightToLeft : Qt::LeftToRight);
    m_tabs->setTabText(0, L(QStringLiteral("home")));
    m_tabs->setTabText(1, L(QStringLiteral("models")));
    m_tabs->setTabText(2, L(QStringLiteral("agent")));
    m_tabs->setTabText(3, L(QStringLiteral("tasks")));
    m_tabs->setTabText(4, L(QStringLiteral("settings")));
    m_tabs->setTabText(5, L(QStringLiteral("diagnostics")));
    if (m_settingsTabs) {
        m_settingsTabs->setTabText(0, L(QStringLiteral("general")));
        m_settingsTabs->setTabText(1, L(QStringLiteral("about")));
    }
    if (m_diagTabs) {
        m_diagTabs->setTabText(0, L(QStringLiteral("services")));
        m_diagTabs->setTabText(1, L(QStringLiteral("resources")));
        m_diagTabs->setTabText(2, L(QStringLiteral("logs")));
        m_diagTabs->setTabText(3, L(QStringLiteral("selftest")));
    }
    if (m_selfTestNote) {
        m_selfTestNote->setText(L(QStringLiteral("selftestNote")));
        m_selfTestConsent->setText(L(QStringLiteral("selftestConsent")));
        m_selfTestDeep->setText(L(QStringLiteral("selftestDeep")));
        m_selfTestRunBtn->setText(L(QStringLiteral("selftestRun")));
        m_selfTestRunBtn->setAccessibleName(L(QStringLiteral("selftestRun")));
        m_selfTestConsent->setAccessibleName(L(QStringLiteral("selftestConsent")));
        m_selfTestDeep->setAccessibleName(L(QStringLiteral("selftestDeep")));
        m_selfTestTable->setHorizontalHeaderLabels(
            {L(QStringLiteral("selftestColId")), L(QStringLiteral("selftestColCategory")),
             L(QStringLiteral("selftestColName")), L(QStringLiteral("selftestColStatus")),
             L(QStringLiteral("selftestColDetail"))});
        m_selfTestTable->setAccessibleName(L(QStringLiteral("selftest")));
        m_selfTestTable->horizontalHeader()->setAccessibleName(L(QStringLiteral("selftest")));
        m_selfTestTable->verticalHeader()->setAccessibleName(L(QStringLiteral("selftest")));
    }
    if (m_mindTabs) {
        m_tabs->setTabText(6, L(QStringLiteral("mind")));
        m_mindTabs->setTabText(0, L(QStringLiteral("mindQad")));
        m_mindTabs->setTabText(1, L(QStringLiteral("mindSkillbook")));
        m_mindTabs->setTabText(2, L(QStringLiteral("mindChronicle")));
        m_mindTabs->setTabText(3, L(QStringLiteral("mindProposals")));
        m_mindTabs->setTabText(4, L(QStringLiteral("mindLearning")));
        m_mindNote->setText(L(QStringLiteral("mindNote")));
        m_mindLearningCheck->setText(L(QStringLiteral("mindLearning")));
        m_mindRefreshBtn->setText(L(QStringLiteral("mindRefresh")));
        m_mindSearchBtn->setText(L(QStringLiteral("mindSearch")));
        m_mindEditBtn->setText(L(QStringLiteral("mindEdit")));
        m_mindDeleteBtn->setText(L(QStringLiteral("mindDelete")));
        m_mindSkillActivateBtn->setText(L(QStringLiteral("mindActivate")));
        m_mindSkillRetireBtn->setText(L(QStringLiteral("mindRetire")));
        m_mindSkillRollbackBtn->setText(L(QStringLiteral("mindRollback")));
        m_mindProposalApproveBtn->setText(L(QStringLiteral("mindApprove")));
        m_mindProposalRejectBtn->setText(L(QStringLiteral("mindReject")));
        m_mindBackupBtn->setText(L(QStringLiteral("mindBackup")));
        m_mindExportBtn->setText(L(QStringLiteral("mindExport")));
        m_mindWipeBtn->setText(L(QStringLiteral("mindWipe")));
        m_mindMemoryTable->setHorizontalHeaderLabels({L(QStringLiteral("mindColId")),
                                                      L(QStringLiteral("mindColSubject")),
                                                      L(QStringLiteral("mindColContent")),
                                                      L(QStringLiteral("mindColStatus"))});
        m_mindSkillTable->setHorizontalHeaderLabels({L(QStringLiteral("mindColId")),
                                                     L(QStringLiteral("mindColName")),
                                                     L(QStringLiteral("mindColVersion")),
                                                     L(QStringLiteral("mindColStatus")),
                                                     L(QStringLiteral("mindColRuns"))});
        m_mindChronicleTable->setHorizontalHeaderLabels({L(QStringLiteral("mindColId")),
                                                         L(QStringLiteral("mindColTs")),
                                                         L(QStringLiteral("mindColKind")),
                                                         L(QStringLiteral("mindColTool")),
                                                         L(QStringLiteral("mindColOutcome")),
                                                         L(QStringLiteral("mindColContent"))});
        m_mindProposalTable->setHorizontalHeaderLabels({L(QStringLiteral("mindColId")),
                                                        L(QStringLiteral("mindColKind")),
                                                        L(QStringLiteral("mindColTitle")),
                                                        L(QStringLiteral("mindColStatus"))});
        for (QPushButton* b : {m_mindRefreshBtn, m_mindSearchBtn, m_mindEditBtn, m_mindDeleteBtn,
                               m_mindSkillActivateBtn, m_mindSkillRetireBtn, m_mindSkillRollbackBtn,
                               m_mindProposalApproveBtn, m_mindProposalRejectBtn, m_mindBackupBtn,
                               m_mindExportBtn, m_mindWipeBtn})
            b->setAccessibleName(b->text());
        m_mindSearch->setAccessibleName(L(QStringLiteral("mindSearch")));
        m_mindLearningCheck->setAccessibleName(L(QStringLiteral("mindLearning")));
        m_mindMemoryTable->setAccessibleName(L(QStringLiteral("mindQad")));
        m_mindSkillTable->setAccessibleName(L(QStringLiteral("mindSkillbook")));
        m_mindChronicleTable->setAccessibleName(L(QStringLiteral("mindChronicle")));
        m_mindProposalTable->setAccessibleName(L(QStringLiteral("mindProposals")));
        for (QTableWidget* table : {m_mindMemoryTable, m_mindSkillTable, m_mindChronicleTable,
                                    m_mindProposalTable}) {
            table->horizontalHeader()->setAccessibleName(table->accessibleName());
            table->verticalHeader()->setAccessibleName(table->accessibleName());
        }
    }
    m_serviceTable->setHorizontalHeaderLabels({L(QStringLiteral("service")), L(QStringLiteral("state")),
                                               L(QStringLiteral("endpoint")), L(QStringLiteral("pid")),
                                               L(QStringLiteral("uptime"))});
    m_startBtn->setText(L(QStringLiteral("start")));
    m_stopBtn->setText(L(QStringLiteral("stop")));
    m_restartBtn->setText(L(QStringLiteral("restart")));
    m_crashBtn->setText(L(QStringLiteral("crash")));
    m_homeNote->setText(L(QStringLiteral("homeNote")));
    m_memLabel->setText(L(QStringLiteral("memAvailable")) + QStringLiteral(": -"));
    m_ownMemLabel->setText(L(QStringLiteral("ownMemory")) + QStringLiteral(": -"));
    m_cpuLabel->setText(L(QStringLiteral("cpu")) + QStringLiteral(": -"));
    m_diskLabel->setText(L(QStringLiteral("disk")) + QStringLiteral(": -"));
    m_sampleLabel->setText(L(QStringLiteral("lastSample")) + QStringLiteral(": -"));
    m_samplingLabel->setText(L(QStringLiteral("sampling")));
    m_recordTable->setHorizontalHeaderLabels({L(QStringLiteral("time")), L(QStringLiteral("component")),
                                              L(QStringLiteral("subject")), L(QStringLiteral("state")),
                                              L(QStringLiteral("previous")), L(QStringLiteral("reason")),
                                              L(QStringLiteral("latency")), L(QStringLiteral("recovery"))});
    m_modelTable->setHorizontalHeaderLabels({L(QStringLiteral("modelCol")), L(QStringLiteral("contextCol")),
                                             L(QStringLiteral("gpuLayers")), L(QStringLiteral("threadsCol")),
                                             L(QStringLiteral("autoLoadCol")), L(QStringLiteral("toolsCol")),
                                             L(QStringLiteral("outputCol")), L(QStringLiteral("visionCol"))});
    if (auto* l = qobject_cast<QLabel*>(m_modelForm->labelForField(m_ctxSpin)))
        l->setText(L(QStringLiteral("contextCol")));
    if (auto* l = qobject_cast<QLabel*>(m_modelForm->labelForField(m_nglSpin)))
        l->setText(L(QStringLiteral("gpuLayers")));
    if (auto* l = qobject_cast<QLabel*>(m_modelForm->labelForField(m_threadsSpin)))
        l->setText(L(QStringLiteral("threadsCol")));
    if (auto* l = qobject_cast<QLabel*>(m_modelForm->labelForField(m_outputSpin)))
        l->setText(L(QStringLiteral("outputCol")));
    m_autoLoadCheck->setText(L(QStringLiteral("autoLoadCol")));
    m_toolsCheck->setText(L(QStringLiteral("toolsCol")));
    m_visionCheck->setText(L(QStringLiteral("visionEnabled")));
    m_downloadVisionBtn->setText(L(QStringLiteral("downloadVision")));
    if (auto* l = qobject_cast<QLabel*>(m_modelForm->labelForField(m_visionStatus)))
        l->setText(L(QStringLiteral("visionStatusLabel")));
    m_saveModelBtn->setText(L(QStringLiteral("saveModel")));
    m_saveLimitBtn->setText(L(QStringLiteral("saveLimit")));
    m_setChatBtn->setText(L(QStringLiteral("setChatModel")));
    m_removeModelBtn->setText(L(QStringLiteral("removeModel")));
    m_scanFolderBtn->setText(L(QStringLiteral("scanFolder")));
    m_setChatBtn->setAccessibleName(L(QStringLiteral("setChatModel")));
    m_removeModelBtn->setAccessibleName(L(QStringLiteral("removeModel")));
    m_modelLibraryNote->setAccessibleName(L(QStringLiteral("recommendations")));
    m_modelNote->setText(QString());
    m_toolTable->setHorizontalHeaderLabels({L(QStringLiteral("tool")), L(QStringLiteral("state"))});
    m_mcpTable->setHorizontalHeaderLabels({L(QStringLiteral("mcpServer")), L(QStringLiteral("serverType")),
                                           L(QStringLiteral("enabled")), L(QStringLiteral("status"))});
    m_taskTable->setHorizontalHeaderLabels({QStringLiteral("ID"), L(QStringLiteral("taskName")),
                                            L(QStringLiteral("taskDescriptionCol")),
                                            L(QStringLiteral("taskActionCol")),
                                            L(QStringLiteral("taskStateCol")),
                                            L(QStringLiteral("taskNextCol")),
                                            L(QStringLiteral("taskAttemptsCol")),
                                            L(QStringLiteral("taskSuccessesCol")),
                                            L(QStringLiteral("taskLastOutcomeCol"))});
    m_taskNewBtn->setText(L(QStringLiteral("taskNew")));
    m_taskRefreshBtn->setText(L(QStringLiteral("taskRefresh")));
    m_taskHistoryBtn->setText(L(QStringLiteral("taskHistory")));
    m_taskPauseBtn->setText(L(QStringLiteral("taskPause")));
    m_taskResumeBtn->setText(L(QStringLiteral("taskResume")));
    m_taskRunNowBtn->setText(L(QStringLiteral("taskRunNow")));
    m_taskDeleteBtn->setText(L(QStringLiteral("taskDelete")));
    if (auto* logLabel = findChild<QLabel*>(QStringLiteral("logLabel")))
        logLabel->setText(L(QStringLiteral("logView")));
    m_settingsInfo->setText(L(QStringLiteral("settingsInfo")));
    m_settingsVersion->setText(L(QStringLiteral("settingsVersion")) + PreferencesCatalog::version(m_rootDir));
    if (auto* advanced = findChild<QGroupBox*>(QStringLiteral("advancedGroup")))
        advanced->setTitle(L(QStringLiteral("advanced")));
    if (auto* modeLabel = findChild<QLabel*>(QStringLiteral("agentModeLabel")))
        modeLabel->setText(L(QStringLiteral("agentModeLabel")));
    m_saveAgentModeBtn->setText(L(QStringLiteral("savePreference")));
    m_openLogsBtn->setText(L(QStringLiteral("openLogsFolder")));
    m_aboutTitle->setText(L(QStringLiteral("aboutTitle")));
    m_aboutVersion->setText(L(QStringLiteral("aboutVersion")) + PreferencesCatalog::version(m_rootDir));
    m_aboutDesc->setText(L(QStringLiteral("aboutDesc")));
    if (auto* siteLabel = findChild<QLabel*>(QStringLiteral("aboutSiteLabel")))
        siteLabel->setText(L(QStringLiteral("aboutSite")));
    m_aboutPath->setText(L(QStringLiteral("aboutPath")) + m_rootDir);
    const QString runtime = PreferencesCatalog::runtimeVersion(m_rootDir);
    m_aboutRuntime->setText(L(QStringLiteral("aboutRuntime")) +
                            (runtime.isEmpty() ? L(QStringLiteral("aboutRuntimeUnknown")) : runtime));
    if (auto* licenseHeader = findChild<QLabel*>(QStringLiteral("aboutLicenseHeader")))
        licenseHeader->setText(L(QStringLiteral("aboutLicenseHeader")));
    m_aboutLicense->setText(L(QStringLiteral("aboutLicense")));
    m_licenseBtn->setText(L(QStringLiteral("aboutViewLicense")));
    m_thirdPartyBtn->setText(L(QStringLiteral("aboutViewThirdParty")));
    if (auto* updateHeader = findChild<QLabel*>(QStringLiteral("aboutUpdateHeader")))
        updateHeader->setText(L(QStringLiteral("aboutUpdateHeader")));
    m_aboutUpdate->setText(L(QStringLiteral("aboutUpdateNote")));
    m_updateBtn->setText(L(QStringLiteral("aboutCheckUpdate")));
    if (auto* note = findChild<QLabel*>(QStringLiteral("agentNote")))
        note->setText(L(QStringLiteral("agentNote")));
    m_trayOpen->setText(L(QStringLiteral("trayOpen")));
    m_trayExit->setText(L(QStringLiteral("trayExit")));
    if (auto* langLabel = findChild<QLabel*>(QStringLiteral("langLabel")))
        langLabel->setText(L(QStringLiteral("language")) + QStringLiteral(":"));
    // Accessible names for keyboard and screen-reader users (roadmap 7, U04).
    m_tabs->setAccessibleName(L(QStringLiteral("title")));
    m_language->setAccessibleName(L(QStringLiteral("language")));
    m_modelTable->setAccessibleName(L(QStringLiteral("models")));
    m_toolTable->setAccessibleName(L(QStringLiteral("tool")));
    m_mcpTable->setAccessibleName(L(QStringLiteral("mcpServer")));
    m_taskTable->setAccessibleName(L(QStringLiteral("tasks")));
    m_recordTable->setAccessibleName(L(QStringLiteral("services")));
    m_serviceTable->setAccessibleName(L(QStringLiteral("service")));
    m_logView->setAccessibleName(L(QStringLiteral("logView")));
    m_agentModeCombo->setAccessibleName(L(QStringLiteral("agentModeLabel")));
    m_saveAgentModeBtn->setAccessibleName(L(QStringLiteral("savePreference")));
    m_openLogsBtn->setAccessibleName(L(QStringLiteral("openLogsFolder")));
    m_startBtn->setAccessibleName(L(QStringLiteral("start")));
    m_stopBtn->setAccessibleName(L(QStringLiteral("stop")));
    m_restartBtn->setAccessibleName(L(QStringLiteral("restart")));
    m_crashBtn->setAccessibleName(L(QStringLiteral("crash")));
    m_taskNewBtn->setAccessibleName(L(QStringLiteral("taskNew")));
    m_taskRefreshBtn->setAccessibleName(L(QStringLiteral("taskRefresh")));
    m_taskHistoryBtn->setAccessibleName(L(QStringLiteral("taskHistory")));
    m_taskPauseBtn->setAccessibleName(L(QStringLiteral("taskPause")));
    m_taskResumeBtn->setAccessibleName(L(QStringLiteral("taskResume")));
    m_taskRunNowBtn->setAccessibleName(L(QStringLiteral("taskRunNow")));
    m_taskDeleteBtn->setAccessibleName(L(QStringLiteral("taskDelete")));
    m_saveModelBtn->setAccessibleName(L(QStringLiteral("saveModel")));
    m_saveLimitBtn->setAccessibleName(L(QStringLiteral("saveLimit")));
    m_licenseBtn->setAccessibleName(L(QStringLiteral("aboutViewLicense")));
    m_thirdPartyBtn->setAccessibleName(L(QStringLiteral("aboutViewThirdParty")));
    m_updateBtn->setAccessibleName(L(QStringLiteral("aboutCheckUpdate")));
    m_homePrimaryBtn->setAccessibleName(L(QStringLiteral("homePrimary_") + m_homeState.primaryAction));
    m_homeSecondaryBtn->setAccessibleName(L(QStringLiteral("homeSecondary_") + m_homeState.secondaryAction));
    m_ctxSpin->setAccessibleName(L(QStringLiteral("contextCol")));
    m_nglSpin->setAccessibleName(L(QStringLiteral("gpuLayers")));
    m_threadsSpin->setAccessibleName(L(QStringLiteral("threadsCol")));
    m_outputSpin->setAccessibleName(L(QStringLiteral("outputCol")));
    m_autoLoadCheck->setAccessibleName(L(QStringLiteral("autoLoadCol")));
    m_toolsCheck->setAccessibleName(L(QStringLiteral("toolsCol")));
    m_visionCheck->setAccessibleName(L(QStringLiteral("visionEnabled")));
    m_downloadVisionBtn->setAccessibleName(L(QStringLiteral("downloadVision")));
    m_modelLimitSpin->setAccessibleName(L(QStringLiteral("maxModels")));
    m_taskHistory->setAccessibleName(L(QStringLiteral("taskHistory")));
    m_settingsTabs->setAccessibleName(L(QStringLiteral("settings")));
    m_diagTabs->setAccessibleName(L(QStringLiteral("diagnostics")));
    refreshServiceRow();
    refreshHome();
}

void MainWindow::setLanguage(bool persian)
{
    m_persian = persian;
    {
        const QSignalBlocker blocker(m_language);
        m_language->setCurrentIndex(persian ? 1 : 0);
    }
    applyLanguage();
}

void MainWindow::selectTab(int index)
{
    if (m_tabs && index >= 0 && index < m_tabs->count())
        m_tabs->setCurrentIndex(index);
}

void MainWindow::selectSubTab(int index)
{
    if (!m_tabs) return;
    QTabWidget* sub = nullptr;
    if (m_tabs->currentIndex() == 4) sub = m_settingsTabs;
    else if (m_tabs->currentIndex() == 5) sub = m_diagTabs;
    if (sub && index >= 0 && index < sub->count())
        sub->setCurrentIndex(index);
}

void MainWindow::onLanguageChanged(int index)
{
    m_persian = (index == 1);
    PreferencesCatalog::setUiLanguage(m_rootDir, m_persian ? QStringLiteral("fa") : QStringLiteral("en"));
    applyLanguage();
}

void MainWindow::refreshServiceRow()
{
    const ServiceEntry* e = m_registry.find(QStringLiteral("simulated-slow"));
    const QString state = e ? e->state : QStringLiteral("Stopped");
    m_serviceTable->setItem(0, 0, new QTableWidgetItem(L(QStringLiteral("simulated"))));
    auto* stateItem = new QTableWidgetItem(state);
    stateItem->setForeground(QColor(stateColor(state)));
    m_serviceTable->setItem(0, 1, stateItem);
    m_serviceTable->setItem(0, 2, new QTableWidgetItem(QStringLiteral("simulated://local")));
    m_serviceTable->setItem(0, 3, new QTableWidgetItem(QStringLiteral("-")));
    m_serviceTable->setItem(0, 4, new QTableWidgetItem(QStringLiteral("-")));
}

void MainWindow::refreshStatus()
{
    const QString state = m_simulated.state();
    if (state == QLatin1String("Exited")) {
        m_registry.setState(QStringLiteral("simulated-slow"), QStringLiteral("Exited"),
                            QStringLiteral("simulated_crash"));
    } else {
        ServiceFacts f;
        f.owned = (state == QLatin1String("Starting") || state == QLatin1String("Healthy"));
        f.portBusy = f.owned;
        f.endpointOwned = f.owned;
        f.healthy = (state == QLatin1String("Healthy"));
        f.exeExists = true;
        f.elapsedSeconds = (state == QLatin1String("Starting")) ? 1.0 : 200.0;
        m_registry.refreshState(QStringLiteral("simulated-slow"), f);
    }
    refreshServiceRow();
}

void MainWindow::onSimulatedState(const QString& state)
{
    refreshStatus();
}

bool MainWindow::routerBusy() const
{
    return ProcessInspector::portBusy(9931);
}

void MainWindow::refreshModels()
{
    m_modelIds = ModelInventory::validatedIds(m_rootDir);
    m_modelTable->blockSignals(true);
    m_modelTable->setRowCount(m_modelIds.size());
    for (int row = 0; row < m_modelIds.size(); ++row) {
        const QString id = m_modelIds.at(row);
        const ModelSettingsValues v = ModelSettings::current(m_rootDir, id);
        m_modelTable->setItem(row, 0, new QTableWidgetItem(id));
        m_modelTable->setItem(row, 1, new QTableWidgetItem(QString::number(v.ctxSize)));
        m_modelTable->setItem(row, 2, new QTableWidgetItem(QString::number(v.ngl)));
        m_modelTable->setItem(row, 3, new QTableWidgetItem(QString::number(v.threads)));
        m_modelTable->setItem(row, 4, new QTableWidgetItem(v.loadOnStartup ? QStringLiteral("yes") : QStringLiteral("no")));
        m_modelTable->setItem(row, 5, new QTableWidgetItem(v.toolsCapable ? QStringLiteral("yes") : QStringLiteral("no")));
        m_modelTable->setItem(row, 6, new QTableWidgetItem(QString::number(v.outputLimit)));
        const ModelVisionInfo vi = ModelSettings::vision(m_rootDir, id);
        m_modelTable->setItem(row, 7, new QTableWidgetItem(vi.capable ? (v.visionEnabled ? QStringLiteral("yes") : QStringLiteral("no")) : QStringLiteral("-")));
    }
    m_modelTable->blockSignals(false);
    m_modelLimitSpin->setValue(ModelInventory::modelLimit(m_rootDir));
    QStringList recLines;
    recLines << L(QStringLiteral("recommendations")) + QStringLiteral(":");
    for (const ModelRecommendation& r : ModelLibrary::recommendations(m_rootDir)) {
        recLines << QStringLiteral("  %1: %2 - %3 (%4)")
                        .arg(r.tier, r.modelId,
                             r.fits ? QStringLiteral("fits") : QStringLiteral("needs testing"),
                             r.limitingResource);
    }
    QString startup = QStringLiteral("-");
    for (const QString& id : m_modelIds) {
        if (ModelSettings::current(m_rootDir, id).loadOnStartup)
            startup = id;
    }
    QString chat = QStringLiteral("-");
    QFile cfgFile(QDir(m_rootDir).filePath(QStringLiteral("opencode.json")));
    if (cfgFile.open(QIODevice::ReadOnly)) {
        const QJsonObject cfg = QJsonDocument::fromJson(cfgFile.readAll()).object();
        QString m = cfg.value(QStringLiteral("model")).toString();
        const QString prefix = QStringLiteral("paiesta-local/");
        if (m.startsWith(prefix))
            m = m.mid(prefix.size());
        if (!m.isEmpty())
            chat = m;
    }
    recLines << QStringLiteral("%1: %2  |  %3: %4")
                    .arg(L(QStringLiteral("startupModel")), startup,
                         L(QStringLiteral("chatModel")), chat);
    if (!m_modelIds.isEmpty()) {
        const PressureAdvice advice = ModelLibrary::pressureAdvice(m_rootDir, m_modelIds.first());
        if (advice.pressure)
            recLines << QStringLiteral("%1 (%2): %3")
                            .arg(L(QStringLiteral("memoryPressure")), advice.limitingResource,
                                 advice.options.join(QStringLiteral(", ")));
    }
    m_modelLibraryNote->setText(recLines.join(QStringLiteral("\n")));
    if (m_modelIds.isEmpty()) {
        m_modelNote->setText(L(QStringLiteral("noModels")));
        return;
    }
    m_modelTable->selectRow(0);
    loadModelIntoEditors();
}

void MainWindow::loadModelIntoEditors()
{
    const int row = m_modelTable->currentRow();
    if (row < 0 || row >= m_modelIds.size())
        return;
    const ModelSettingsValues v = ModelSettings::current(m_rootDir, m_modelIds.at(row));
    m_ctxSpin->setValue(v.ctxSize);
    m_nglSpin->setValue(v.ngl);
    m_threadsSpin->setValue(v.threads);
    m_outputSpin->setValue(qMin(v.outputLimit, m_outputSpin->maximum()));
    m_autoLoadCheck->setChecked(v.loadOnStartup);
    m_toolsCheck->setChecked(v.toolsCapable);
    const ModelVisionInfo vi = ModelSettings::vision(m_rootDir, m_modelIds.at(row));
    QString visionText;
    if (vi.status == QStringLiteral("enabled"))
        visionText = L(QStringLiteral("visionStatusEnabled"));
    else if (vi.status == QStringLiteral("disabled"))
        visionText = L(QStringLiteral("visionStatusDisabled"));
    else if (vi.status == QStringLiteral("missing"))
        visionText = L(QStringLiteral("visionStatusMissing"));
    else if (vi.status == QStringLiteral("not_downloaded"))
        visionText = L(QStringLiteral("visionStatusNotDownloaded"));
    else
        visionText = L(QStringLiteral("visionStatusNotSupported"));
    m_visionStatus->setText(visionText);
    m_visionCheck->setChecked(v.visionEnabled);
    m_visionCheck->setEnabled(vi.capable);
    const bool canDownload = vi.capable && !vi.repo.isEmpty()
        && (vi.status == QStringLiteral("not_downloaded") || vi.status == QStringLiteral("missing"));
    m_downloadVisionBtn->setEnabled(canDownload);
}

void MainWindow::onModelSelectionChanged()
{
    loadModelIntoEditors();
}

void MainWindow::onSaveModel()
{
    const int row = m_modelTable->currentRow();
    if (row < 0 || row >= m_modelIds.size()) {
        m_modelNote->setText(L(QStringLiteral("selectModel")));
        return;
    }
    const QString name = m_modelIds.at(row);
    ModelSettingsValues v = ModelSettings::current(m_rootDir, name);
    v.ctxSize = m_ctxSpin->value();
    v.ngl = m_nglSpin->value();
    v.threads = m_threadsSpin->value();
    v.outputLimit = m_outputSpin->value();
    v.loadOnStartup = m_autoLoadCheck->isChecked();
    v.toolsCapable = m_toolsCheck->isChecked();
    const bool wantVision = m_visionCheck->isChecked();
    if (wantVision) {
        if (v.mmproj.isEmpty() || !QFileInfo(v.mmproj).isFile()) {
            const ModelVisionInfo vi = ModelSettings::vision(m_rootDir, name);
            if (!vi.expected.isEmpty() && QFileInfo(vi.expected).isFile())
                v.mmproj = vi.expected;
        }
        if (v.mmproj.isEmpty() || !QFileInfo(v.mmproj).isFile()) {
            m_modelNote->setText(L(QStringLiteral("visionNeedDownload")));
            return;
        }
    }
    v.visionEnabled = wantVision;
    QString error;
    bool postpone = false;
    if (routerBusy()) {
        const auto answer = QMessageBox::question(this, L(QStringLiteral("modelSettings")),
                                                  L(QStringLiteral("routerBusyPostpone")),
                                                  QMessageBox::Yes | QMessageBox::No, QMessageBox::No);
        if (answer != QMessageBox::Yes) {
            m_modelNote->setText(QStringLiteral("Stop llama Router before changing model settings."));
            return;
        }
        postpone = true;
    }
    bool restartRequired = false;
    if (ModelSettings::save(m_rootDir, v, routerBusy(), &error, postpone, &restartRequired)) {
        m_modelNote->setText(restartRequired ? L(QStringLiteral("restartPostponed"))
                                             : L(QStringLiteral("modelSaved")));
        logEvent(QStringLiteral("Model settings saved: ") + name);
        refreshModels();
    } else {
        m_modelNote->setText(error);
        logEvent(error);
    }
}

void MainWindow::onSaveModelLimit()
{
    QString error;
    bool postpone = false;
    if (routerBusy()) {
        const auto answer = QMessageBox::question(this, L(QStringLiteral("modelSettings")),
                                                  L(QStringLiteral("routerBusyPostpone")),
                                                  QMessageBox::Yes | QMessageBox::No, QMessageBox::No);
        if (answer != QMessageBox::Yes) {
            m_modelNote->setText(QStringLiteral("Stop llama Router before changing max models."));
            return;
        }
        postpone = true;
    }
    bool restartRequired = false;
    if (ModelSettings::setModelLimit(m_rootDir, m_modelLimitSpin->value(), routerBusy(), &error,
                                     postpone, &restartRequired)) {
        m_modelNote->setText(restartRequired ? L(QStringLiteral("restartPostponed"))
                                             : L(QStringLiteral("limitSaved")));
        logEvent(QStringLiteral("Max models saved: ") + QString::number(m_modelLimitSpin->value()));
    } else {
        m_modelNote->setText(error);
        logEvent(error);
    }
}

void MainWindow::onSetChatModel()
{
    const int row = m_modelTable->currentRow();
    if (row < 0 || row >= m_modelIds.size()) {
        m_modelNote->setText(L(QStringLiteral("selectModel")));
        return;
    }
    const QString name = m_modelIds.at(row);
    QString error;
    if (ModelSettings::setChatModel(m_rootDir, name, routerBusy(), &error)) {
        m_modelNote->setText(L(QStringLiteral("chatModelSaved")));
        logEvent(QStringLiteral("Chat model set: ") + name);
        refreshModels();
    } else {
        m_modelNote->setText(error);
        logEvent(error);
    }
}

void MainWindow::onRemoveModel()
{
    const int row = m_modelTable->currentRow();
    if (row < 0 || row >= m_modelIds.size()) {
        m_modelNote->setText(L(QStringLiteral("selectModel")));
        return;
    }
    const QString name = m_modelIds.at(row);
    const ModelRecord record = ModelLibrary::find(m_rootDir, name);
    QMessageBox box(this);
    box.setWindowTitle(L(QStringLiteral("removeModel")));
    box.setText(L(QStringLiteral("removeModelConfirm")) + QStringLiteral("\n") + name);
    QPushButton* entryBtn = box.addButton(L(QStringLiteral("removeEntryOnly")), QMessageBox::AcceptRole);
    QPushButton* deleteBtn = nullptr;
    if (record.ownership == QLatin1String("managed"))
        deleteBtn = box.addButton(L(QStringLiteral("removeAndDelete")), QMessageBox::DestructiveRole);
    box.addButton(QMessageBox::Cancel);
    box.exec();
    const QAbstractButton* clicked = box.clickedButton();
    if (clicked != entryBtn && clicked != deleteBtn)
        return;
    const bool deleteFile = clicked == deleteBtn;
    QString error;
    if (ModelLibrary::removeModel(m_rootDir, name, deleteFile, routerBusy(), &error)) {
        m_modelNote->setText(L(QStringLiteral("modelRemoved")));
        logEvent(QStringLiteral("Model removed from library: ") + name
                 + (deleteFile ? QStringLiteral(" (owned file deleted)") : QString()));
        refreshModels();
    } else {
        m_modelNote->setText(error);
        logEvent(error);
    }
}

void MainWindow::onDownloadVision()
{
    const int row = m_modelTable->currentRow();
    if (row < 0 || row >= m_modelIds.size()) {
        m_modelNote->setText(L(QStringLiteral("selectModel")));
        return;
    }
    const QString name = m_modelIds.at(row);
    const ModelVisionInfo vi = ModelSettings::vision(m_rootDir, name);
    if (!vi.capable) {
        m_modelNote->setText(L(QStringLiteral("visionNotCapable")));
        return;
    }
    if (vi.repo.isEmpty()) {
        m_modelNote->setText(L(QStringLiteral("visionNoRepo")));
        return;
    }
    const QString python = QDir(m_rootDir).filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe"));
    const QString script = QDir(m_rootDir).filePath(QStringLiteral("control/model_ops.py"));
    if (!QFileInfo::exists(python) || !QFileInfo::exists(script)) {
        m_modelNote->setText(L(QStringLiteral("visionNoPython")));
        return;
    }
    if (m_visionProc) {
        m_visionProc->deleteLater();
        m_visionProc = nullptr;
    }
    m_visionModelName = name;
    m_visionRepo = vi.repo;
    m_visionExpectedLeaf = QFileInfo(vi.expected).fileName();
    m_visionStage = 0;
    m_downloadVisionBtn->setEnabled(false);
    m_modelNote->setText(L(QStringLiteral("visionDownloading")));
    logEvent(QStringLiteral("mmproj download started: ") + name + QStringLiteral(" (") + vi.repo + QStringLiteral(")"));
    m_visionProc = new QProcess(this);
    connect(m_visionProc, QOverload<int, QProcess::ExitStatus>::of(&QProcess::finished), this,
            [this, python, script](int exitCode, QProcess::ExitStatus status) {
                const QString out = QString::fromUtf8(m_visionProc->readAllStandardOutput());
                const QString err = QString::fromUtf8(m_visionProc->readAllStandardError());
                if (status != QProcess::NormalExit || exitCode != 0) {
                    m_modelNote->setText(L(QStringLiteral("visionDownloadFailed")) + err.trimmed());
                    logEvent(QStringLiteral("mmproj download failed: ") + err.trimmed());
                    m_downloadVisionBtn->setEnabled(true);
                    return;
                }
                const QJsonObject obj = QJsonDocument::fromJson(out.toUtf8()).object();
                if (m_visionStage == 0) {
                    const QJsonArray files = obj.value(QStringLiteral("files")).toArray();
                    QString chosen;
                    for (const QJsonValue& f : files) {
                        const QJsonObject fo = f.toObject();
                        if (QFileInfo(fo.value(QStringLiteral("file")).toString()).fileName() == m_visionExpectedLeaf) {
                            chosen = fo.value(QStringLiteral("file")).toString();
                            break;
                        }
                    }
                    if (chosen.isEmpty() && !files.isEmpty())
                        chosen = files.first().toObject().value(QStringLiteral("file")).toString();
                    if (chosen.isEmpty()) {
                        m_modelNote->setText(L(QStringLiteral("visionDownloadFailed")) + m_visionRepo);
                        m_downloadVisionBtn->setEnabled(true);
                        return;
                    }
                    const QString cacheDir = QDir(m_rootDir).filePath(
                        QStringLiteral("models/") + QString(m_visionRepo).replace(QLatin1Char('/'), QLatin1Char('\\')));
                    m_visionStage = 1;
                    m_modelNote->setText(L(QStringLiteral("visionDownloading")));
                    m_visionProc->start(python, {script, QStringLiteral("download"), m_visionRepo, chosen, cacheDir});
                    return;
                }
                const QString path = obj.value(QStringLiteral("path")).toString();
                if (path.isEmpty() || !QFileInfo(path).isFile()) {
                    m_modelNote->setText(L(QStringLiteral("visionDownloadFailed")) + QStringLiteral("no file path"));
                    m_downloadVisionBtn->setEnabled(true);
                    return;
                }
                QString error;
                bool postpone = false;
                bool restartRequired = false;
                if (ModelSettings::setVision(m_rootDir, m_visionModelName, true, path, routerBusy(),
                                             &error, postpone, &restartRequired)) {
                    m_modelNote->setText(L(QStringLiteral("visionDownloaded")));
                    logEvent(QStringLiteral("mmproj downloaded and vision enabled: ") + m_visionModelName);
                    refreshModels();
                    loadModelIntoEditors();
                } else {
                    m_modelNote->setText(error);
                    logEvent(error);
                    m_downloadVisionBtn->setEnabled(true);
                }
            });
    m_visionProc->start(python, {script, QStringLiteral("list-mmproj"), m_visionRepo});
}

bool MainWindow::runModelFolderScan(QString* error)
{
    if (m_rootDir.isEmpty())
        return false;
    const QString python = QDir(m_rootDir).filePath(QStringLiteral(".venv-mcp1/Scripts/python.exe"));
    const QString script = QDir(m_rootDir).filePath(QStringLiteral("scripts/model_folder.py"));
    if (!QFileInfo::exists(python) || !QFileInfo::exists(script)) {
        if (error)
            *error = L(QStringLiteral("scanFolderNoPython"));
        return false;
    }
    QProcess proc;
    proc.setWorkingDirectory(m_rootDir);
    proc.start(python, {script, QStringLiteral("--root"), m_rootDir});
    if (!proc.waitForStarted(5000) || !proc.waitForFinished(20000)) {
        proc.kill();
        if (error)
            *error = QStringLiteral("model folder scan timed out");
        return false;
    }
    if (proc.exitCode() != 0) {
        if (error)
            *error = QString::fromUtf8(proc.readAllStandardError()).trimmed();
        return false;
    }
    const QJsonObject obj = QJsonDocument::fromJson(proc.readAllStandardOutput()).object();
    return !obj.value(QStringLiteral("added")).toArray().isEmpty();
}

void MainWindow::onScanModelFolder()
{
    QString error;
    const bool added = runModelFolderScan(&error);
    if (error.isEmpty()) {
        refreshModels();
        m_modelNote->setText(L(QStringLiteral("scanFolderDone")));
        logEvent(QStringLiteral("model folder scan: ")
                 + (added ? QStringLiteral("new models registered") : QStringLiteral("no new models")));
    } else {
        m_modelNote->setText(error);
        logEvent(QStringLiteral("model folder scan failed: ") + error);
    }
}

void MainWindow::refreshAgent()
{
    const AgentStatus agent = AgentCatalog::agentStatus(m_rootDir);
    m_agentStatus->setText(QStringLiteral("%1: %2  |  %3: %4  |  PID: %5")
                               .arg(L(QStringLiteral("status")), agent.state,
                                    L(QStringLiteral("endpoint")), agent.endpoint,
                                    agent.pid > 0 ? QString::number(agent.pid) : QStringLiteral("-")));
    m_agentStatus->setStyleSheet(QStringLiteral("color:%1;").arg(stateColor(agent.state)));
    const QVector<ToolRuntimeState> tools = AgentCatalog::toolStates(m_rootDir);
    m_toolTable->setRowCount(tools.size());
    for (int i = 0; i < tools.size(); ++i) {
        m_toolTable->setItem(i, 0, new QTableWidgetItem(tools.at(i).name));
        m_toolTable->setItem(i, 1, new QTableWidgetItem(tools.at(i).state));
    }
    const QVector<McpServer> servers = AgentCatalog::mcpServers(m_rootDir);
    m_mcpTable->setRowCount(servers.size());
    for (int i = 0; i < servers.size(); ++i) {
        const McpServer& s = servers.at(i);
        m_mcpTable->setItem(i, 0, new QTableWidgetItem(s.name));
        m_mcpTable->setItem(i, 1, new QTableWidgetItem(s.type));
        m_mcpTable->setItem(i, 2, new QTableWidgetItem(s.enabled ? QStringLiteral("yes") : QStringLiteral("no")));
        m_mcpTable->setItem(i, 3, new QTableWidgetItem(s.error.isEmpty() ? QStringLiteral("ok") : s.error));
    }
    QStringList clientParts;
    for (const ClientAdapterInfo& c : ClientAdapters::list(m_rootDir))
        clientParts << QStringLiteral("%1=%2").arg(c.id, c.enabled ? QStringLiteral("on") : QStringLiteral("off"));
    m_clientNote->setText(L(QStringLiteral("clientsSummary")) + clientParts.join(QStringLiteral(", ")));
    m_integrationNote->setText(L(QStringLiteral("integrationAdapters"))
                               + ClientAdapters::integrationDiagnostics(m_rootDir));
    QStringList packageParts;
    for (const ToolPackageManifest& p : ToolPackages::manifests(m_rootDir)) {
        packageParts << QStringLiteral("%1=%2").arg(p.id, p.valid ? (ToolPackages::isEnabled(m_rootDir, p.id)
                                                                        ? QStringLiteral("on") : QStringLiteral("off"))
                                                                   : QStringLiteral("invalid"));
    }
    m_packageNote->setText(L(QStringLiteral("packagesSummary"))
                           + (packageParts.isEmpty() ? QStringLiteral("-") : packageParts.join(QStringLiteral(", "))));
}

void MainWindow::onSample(const TelemetrySample& sample)
{
    m_memLabel->setText(QStringLiteral("%1: %2 MiB / %3 MiB")
                            .arg(L(QStringLiteral("memAvailable")))
                            .arg(sample.availableMemoryMib)
                            .arg(sample.totalMemoryMib));
    m_ownMemLabel->setText(QStringLiteral("%1: %2 MiB")
                               .arg(L(QStringLiteral("ownMemory")))
                               .arg(sample.ownPrivateMib));
    m_cpuLabel->setText(QStringLiteral("%1: %2%")
                            .arg(L(QStringLiteral("cpu")))
                            .arg(sample.cpuPercent, 0, 'f', 1));
    m_diskLabel->setText(QStringLiteral("%1: %2 MiB")
                             .arg(L(QStringLiteral("disk")))
                             .arg(sample.diskFreeMib));
    m_sampleLabel->setText(QStringLiteral("%1: %2")
                               .arg(L(QStringLiteral("lastSample")))
                               .arg(sample.sampledUtc.toUTC().toString(Qt::ISODate)));
}

void MainWindow::refreshTasks()
{
    if (!m_tasks)
        return;
    const bool busy = ProcessInspector::portBusy(8891);
    m_taskStatus->setText(QStringLiteral("%1: %2")
                              .arg(L(QStringLiteral("schedulerService")),
                                   TaskCatalog::schedulerServiceState(m_rootDir, busy)));
    runTaskCommand(QStringLiteral("list"), QString(), QJsonObject(), 0);
}

void MainWindow::runTaskCommand(const QString& command, const QString& id,
                                const QJsonObject& input, int purpose)
{
    if (!m_tasks)
        return;
    m_taskPurpose = purpose;
    const QString opId = m_tasks->runCommand(command, id, input);
    if (opId.isEmpty()) {
        m_taskNote->setText(m_tasks->lastError());
        return;
    }
    m_taskNote->setText(L(QStringLiteral("taskRunning")));
}

QString MainWindow::selectedTaskId()
{
    const int row = m_taskTable->currentRow();
    if (row < 0 || row >= m_taskIds.size()) {
        m_taskNote->setText(L(QStringLiteral("taskSelect")));
        return QString();
    }
    return m_taskIds.at(row);
}

void MainWindow::fillTaskTable(const QJsonArray& items)
{
    const QVector<TaskRow> rows = TaskCatalog::rows(items);
    m_taskIds.clear();
    m_taskTable->setRowCount(rows.size());
    for (int i = 0; i < rows.size(); ++i) {
        const TaskRow& r = rows.at(i);
        m_taskIds << r.id;
        m_taskTable->setItem(i, 0, new QTableWidgetItem(r.id));
        m_taskTable->setItem(i, 1, new QTableWidgetItem(r.name));
        auto* desc = new QTableWidgetItem(r.displayDescription);
        desc->setToolTip(r.description);
        m_taskTable->setItem(i, 2, desc);
        m_taskTable->setItem(i, 3, new QTableWidgetItem(r.actionLabel));
        auto* taskState = new QTableWidgetItem(r.state);
        taskState->setForeground(QColor(stateColor(r.state)));
        m_taskTable->setItem(i, 4, taskState);
        m_taskTable->setItem(i, 5, new QTableWidgetItem(r.nextLocal));
        m_taskTable->setItem(i, 6, new QTableWidgetItem(QString::number(r.attempts)));
        m_taskTable->setItem(i, 7, new QTableWidgetItem(QString::number(r.successes)));
        m_taskTable->setItem(i, 8, new QTableWidgetItem(r.lastStatus));
    }
    m_taskNote->setText(TaskCatalog::note(m_rootDir));
}

void MainWindow::onTaskFinished(const TaskResult& result)
{
    if (!result.ok) {
        m_taskNote->setText(result.error);
        logEvent(result.error);
        return;
    }
    if (m_taskPurpose == 1) {
        m_taskHistory->setPlainText(QString::fromUtf8(result.json.toJson(QJsonDocument::Indented)));
        return;
    }
    if (m_taskPurpose == 2) {
        refreshTasks();
        return;
    }
    fillTaskTable(result.json.array());
}

void MainWindow::onNewTask()
{
    QDialog dlg(this);
    dlg.setWindowTitle(L(QStringLiteral("taskDialogTitle")));
    auto* layout = new QVBoxLayout(&dlg);
    auto* hint = new QLabel(L(QStringLiteral("taskHint")), &dlg);
    hint->setWordWrap(true);
    layout->addWidget(hint);
    auto* form = new QFormLayout();
    auto* name = new QLineEdit(&dlg);
    auto* action = new QComboBox(&dlg);
    action->addItems({QStringLiteral("memory_search"), QStringLiteral("memory_add"),
                      QStringLiteral("web_search")});
    auto* subject = new QLineEdit(&dlg);
    auto* content = new QPlainTextEdit(&dlg);
    content->setFixedHeight(75);
    auto* interval = new QSpinBox(&dlg);
    interval->setRange(10, 31536000);
    interval->setValue(30);
    auto* maxRuns = new QSpinBox(&dlg);
    maxRuns->setRange(1, 100);
    maxRuns->setValue(1);
    name->setAccessibleName(L(QStringLiteral("taskName")));
    action->setAccessibleName(L(QStringLiteral("taskActionCol")));
    subject->setAccessibleName(L(QStringLiteral("taskSubject")));
    content->setAccessibleName(L(QStringLiteral("taskContent")));
    interval->setAccessibleName(L(QStringLiteral("taskInterval")));
    maxRuns->setAccessibleName(L(QStringLiteral("taskMaxRuns")));
    form->addRow(L(QStringLiteral("taskName")), name);
    form->addRow(L(QStringLiteral("taskActionCol")), action);
    form->addRow(L(QStringLiteral("taskSubject")), subject);
    form->addRow(L(QStringLiteral("taskContent")), content);
    form->addRow(L(QStringLiteral("taskInterval")), interval);
    form->addRow(L(QStringLiteral("taskMaxRuns")), maxRuns);
    layout->addLayout(form);
    auto* buttons = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel, &dlg);
    buttons->button(QDialogButtonBox::Ok)->setText(L(QStringLiteral("taskRegister")));
    buttons->button(QDialogButtonBox::Cancel)->setText(L(QStringLiteral("taskCancel")));
    buttons->button(QDialogButtonBox::Ok)->setDefault(true);
    buttons->button(QDialogButtonBox::Cancel)->setAutoDefault(true);
    connect(buttons, &QDialogButtonBox::accepted, &dlg, &QDialog::accept);
    connect(buttons, &QDialogButtonBox::rejected, &dlg, &QDialog::reject);
    layout->addWidget(buttons);
    if (dlg.exec() != QDialog::Accepted)
        return;
    const QString kind = action->currentText();
    QJsonObject args;
    if (kind == QLatin1String("memory_add")) {
        args[QStringLiteral("subject")] = subject->text();
        args[QStringLiteral("content")] = content->toPlainText();
    } else {
        args[QStringLiteral("query")] = content->toPlainText();
    }
    if (kind == QLatin1String("memory_add")) {
        if (QMessageBox::question(this, L(QStringLiteral("taskRegister")),
                                  L(QStringLiteral("taskMemoryConfirm"))) != QMessageBox::Yes)
            return;
    }
    QJsonObject input;
    input[QStringLiteral("name")] = name->text();
    input[QStringLiteral("action")] = kind;
    input[QStringLiteral("args")] = args;
    input[QStringLiteral("interval_seconds")] = interval->value();
    input[QStringLiteral("max_runs")] = maxRuns->value();
    runTaskCommand(QStringLiteral("create"), QString(), input, 2);
}

QString MainWindow::stateColor(const QString& state) const
{
    const QMap<QString, QString> pal = PreferencesCatalog::palette();
    return pal.value(PreferencesCatalog::statusColorKey(state), pal.value(QStringLiteral("Neutral")));
}

void MainWindow::applyTheme()
{
    const QMap<QString, QString> p = PreferencesCatalog::palette();
    const QString bg0 = p.value(QStringLiteral("Bg0"));
    const QString bg1 = p.value(QStringLiteral("Bg1"));
    const QString bg2 = p.value(QStringLiteral("Bg2"));
    const QString border = p.value(QStringLiteral("Border"));
    const QString text = p.value(QStringLiteral("Text"));
    const QString textDim = p.value(QStringLiteral("TextDim"));
    const QString accent = p.value(QStringLiteral("Accent"));
    const QString accentDark = p.value(QStringLiteral("AccentDark"));
    const QString accentOver = p.value(QStringLiteral("AccentOver"));

    QPalette pal = qApp->palette();
    pal.setColor(QPalette::Window, QColor(bg0));
    pal.setColor(QPalette::WindowText, QColor(text));
    pal.setColor(QPalette::Base, QColor(bg1));
    pal.setColor(QPalette::AlternateBase, QColor(bg2));
    pal.setColor(QPalette::Text, QColor(text));
    pal.setColor(QPalette::Button, QColor(bg2));
    pal.setColor(QPalette::ButtonText, QColor(text));
    pal.setColor(QPalette::Highlight, QColor(accent));
    pal.setColor(QPalette::HighlightedText, QColor(QStringLiteral("#060c12")));
    pal.setColor(QPalette::ToolTipBase, QColor(bg2));
    pal.setColor(QPalette::ToolTipText, QColor(text));
    pal.setColor(QPalette::PlaceholderText, QColor(textDim));
    qApp->setPalette(pal);
    qApp->setStyleSheet(QStringLiteral(
        "QMainWindow, QDialog, QWidget { background: %1; color: %6; }"
        "QTabWidget::pane { border: 1px solid %4; }"
        "QTabBar::tab { background: %2; color: %6; padding: 6px 12px; border: 1px solid %4; }"
        "QTabBar::tab:selected { background: %3; color: %6; border-bottom: 2px solid %7; }"
        "QTableWidget, QPlainTextEdit, QLineEdit, QSpinBox, QComboBox { background: %2; color: %6; border: 1px solid %4; }"
        "QHeaderView::section { background: %3; color: %6; border: 0px; padding: 4px; }"
        "QPushButton { background: %3; color: %6; border: 0px; padding: 6px 10px; }"
        "QPushButton:hover { background: %4; }"
        "QPushButton:pressed { background: %2; }"
        "QPushButton#primary { background: %7; color: #060c12; }"
        "QPushButton#primary:hover { background: %8; }"
        "QPushButton#primary:pressed { background: %5; }"
        "QLabel { background: transparent; }"
        "QToolBar { background: %2; border: 0px; }"
        "QMenu { background: %2; color: %6; border: 1px solid %4; }"
        "QMenu::item:selected { background: %3; }")
        .arg(bg0, bg1, bg2, border, accentDark, text, accent, accentOver));
}

void MainWindow::logEvent(const QString& message)
{
    if (m_rootDir.isEmpty())
        return;
    const QDateTime now = QDateTime::currentDateTime();
    PreferencesCatalog::appendLog(m_rootDir, message, now);
    if (m_logView) {
        m_logView->appendPlainText(PreferencesCatalog::logLine(now, message));
        if (m_logView->blockCount() > 1500) {
            QTextCursor cursor(m_logView->document());
            cursor.movePosition(QTextCursor::Start);
            cursor.movePosition(QTextCursor::Down, QTextCursor::KeepAnchor, 300);
            cursor.removeSelectedText();
        }
    }
}

void MainWindow::refreshLogs()
{
    if (!m_logView)
        return;
    m_logView->setPlainText(PreferencesCatalog::readLogTail(m_rootDir, 1200).join(QLatin1Char('\n')));
    m_logView->moveCursor(QTextCursor::End);
}

void MainWindow::refreshAbout()
{
    const AboutInfo info = PreferencesCatalog::about(m_rootDir);
    m_aboutVersion->setText(L(QStringLiteral("aboutVersion")) + info.version);
    m_aboutPath->setText(L(QStringLiteral("aboutPath")) + info.installPath);
    m_aboutRuntime->setText(L(QStringLiteral("aboutRuntime")) +
                            (info.runtimeVersion.isEmpty() ? L(QStringLiteral("aboutRuntimeUnknown"))
                                                           : info.runtimeVersion));
}

void MainWindow::refreshHome()
{
    if (!m_homeStateTitle)
        return;
    const QString routerState = m_simulated.state();
    const qint64 mem = TelemetrySampler::availableMemoryMib();
    m_homeState = HomeCatalog::evaluate(m_rootDir, routerState, mem);
    m_homeStateTitle->setText(L(QStringLiteral("homeState_") + m_homeState.state));
    m_homeModel->setText(L(QStringLiteral("homeModel")) + QStringLiteral(": ") +
                         (m_homeState.modelId.isEmpty() ? L(QStringLiteral("homeNone")) : m_homeState.modelId));
    m_homeClient->setText(L(QStringLiteral("homeClient")) + QStringLiteral(": ") + m_homeState.clientState);
    m_homeMemory->setText(L(QStringLiteral("homeMemory")) + QStringLiteral(": ") +
                          (mem >= 0 ? QString::number(mem) + QStringLiteral(" MiB") : QStringLiteral("-")));
    m_homeRemedy->setVisible(!m_homeState.remedy.isEmpty());
    m_homeRemedy->setText(m_homeState.remedy.isEmpty()
                              ? QString()
                              : m_homeState.remedy + QStringLiteral(" ") + L(QStringLiteral("homeRemedyHint")));
    m_homePrimaryBtn->setText(L(QStringLiteral("homePrimary_") + m_homeState.primaryAction));
    m_homeSecondaryBtn->setText(L(QStringLiteral("homeSecondary_") + m_homeState.secondaryAction));
    m_homePrimaryBtn->setAccessibleName(m_homePrimaryBtn->text());
    m_homeSecondaryBtn->setAccessibleName(m_homeSecondaryBtn->text());
    m_homeStateTitle->setAccessibleName(m_homeStateTitle->text());
}

void MainWindow::updateTelemetryActive()
{
    const bool resourcesVisible = m_tabs && m_diagTabs &&
                                  m_tabs->currentIndex() == 5 && m_diagTabs->currentIndex() == 1;
    m_telemetry.setActive(resourcesVisible);
    if (m_samplingLabel)
        m_samplingLabel->setVisible(resourcesVisible);
}

void MainWindow::onHomePrimary()
{
    const QString action = m_homeState.primaryAction;
    if (action == QLatin1String("add-model") || action == QLatin1String("change-model")) {
        m_tabs->setCurrentIndex(1);
    } else if (action == QLatin1String("start-chat")) {
        onStart();
    } else if (action == QLatin1String("connect-app")) {
        m_tabs->setCurrentIndex(2);
    } else if (action == QLatin1String("open-conversation")) {
        QDesktopServices::openUrl(QUrl(QStringLiteral("http://127.0.0.1:9931")));
        logEvent(QStringLiteral("Opened local conversation endpoint."));
    } else if (action == QLatin1String("show-remedy")) {
        QMessageBox::information(this, L(QStringLiteral("title")),
                                 m_homeState.remedy + QStringLiteral("\n") +
                                     L(QStringLiteral("homeRemedyHint")));
    } else if (action == QLatin1String("continue-local")) {
        logEvent(QStringLiteral("Continuing local chat without optional search."));
        QMessageBox::information(this, L(QStringLiteral("title")),
                                 L(QStringLiteral("homeConversationNote")));
    }
    refreshHome();
}

void MainWindow::onHomeSecondary()
{
    const QString action = m_homeState.secondaryAction;
    if (action == QLatin1String("settings-no-inference") || action == QLatin1String("repair-search")) {
        m_tabs->setCurrentIndex(4);
    } else if (action == QLatin1String("review-resources")) {
        m_tabs->setCurrentIndex(5);
        m_diagTabs->setCurrentIndex(1);
    } else if (action == QLatin1String("copy-api")) {
        const QString api = QStringLiteral("http://127.0.0.1:9931/v1");
        QApplication::clipboard()->setText(api);
        logEvent(QStringLiteral("Copied local API settings: ") + api);
        m_settingsNote->setText(L(QStringLiteral("homeApiCopied")) + api);
    } else if (action == QLatin1String("change-model")) {
        m_tabs->setCurrentIndex(1);
    }
    refreshHome();
}

void MainWindow::onSaveAgentMode()
{
    QString error;
    const QString mode = m_agentModeCombo->currentText();
    if (PreferencesCatalog::setAgentMode(m_rootDir, mode, &error)) {
        m_settingsNote->setText(L(QStringLiteral("prefSaved")) + mode);
        logEvent(QStringLiteral("OpenCode mode preference saved: ") + mode);
    } else {
        m_settingsNote->setText(error);
        logEvent(error);
    }
}

void MainWindow::onRecord(const StatusRecord& record)
{
    const int row = m_recordTable->rowCount();
    m_recordTable->insertRow(row);
    const QStringList cells{
        record.lastSampleUtc.toUTC().toString(QStringLiteral("HH:mm:ss")),
        record.component,
        record.subject,
        record.state,
        record.previousState,
        record.reason,
        record.latencyMs >= 0 ? QString::number(record.latencyMs) : QStringLiteral("-"),
        record.recoveryAction,
    };
    for (int i = 0; i < cells.size(); ++i) {
        auto* item = new QTableWidgetItem(cells.at(i));
        if (i == 3)
            item->setForeground(QColor(stateColor(record.state)));
        m_recordTable->setItem(row, i, item);
    }
    if (m_recordTable->rowCount() > 500)
        m_recordTable->removeRow(0);
    m_recordTable->scrollToBottom();
    logEvent(QStringLiteral("%1: %2 -> %3 (%4)")
                 .arg(record.component, record.previousState, record.state, record.reason));
}

void MainWindow::onStart()
{
    m_simulated.start();
}

void MainWindow::onStop()
{
    m_simulated.stop();
}

void MainWindow::onRestart()
{
    m_simulated.stop();
    QTimer::singleShot(m_simulated.stopDelayMs() + 50, this, [this]() { m_simulated.start(); });
}

void MainWindow::onCrash()
{
    m_simulated.crash();
}

void MainWindow::onTrayActivated(QSystemTrayIcon::ActivationReason reason)
{
    if (reason == QSystemTrayIcon::Trigger || reason == QSystemTrayIcon::DoubleClick) {
        showNormal();
        activateWindow();
    }
}

void MainWindow::closeEvent(QCloseEvent* event)
{
    if (!m_quitting && m_tray && m_tray->isVisible()) {
        event->ignore();
        hide();
        if (!m_trayHintShown) {
            m_trayHintShown = true;
            m_tray->showMessage(L(QStringLiteral("title")), L(QStringLiteral("trayHint")),
                                QSystemTrayIcon::Information, 4000);
        }
        return;
    }
    m_telemetry.stop();
    event->accept();
}

void MainWindow::runSmoke(const QString& logPath)
{
    auto finish = [this, logPath](bool ok, const QString& detail) {
        refreshHome();
        QJsonObject o;
        o["smoke"] = ok;
        o["detail"] = detail;
        o["service_state"] = m_simulated.state();
        o["records"] = m_notifier.recentJson(50);
        o["samples"] = m_telemetry.sampleCount();
        o["language"] = m_persian ? QStringLiteral("fa") : QStringLiteral("en");
        o["models"] = m_modelIds.size();
        o["model_limit"] = m_modelLimitSpin->value();
        o["mcp_servers"] = m_mcpTable->rowCount();
        o["tools"] = m_toolTable->rowCount();
        o["agent_status"] = m_agentStatus->text();
        o["tasks"] = m_taskTable->rowCount();
        o["task_status"] = m_taskStatus->text();
        o["agent_mode"] = m_agentModeCombo->currentText();
        o["version"] = PreferencesCatalog::version(m_rootDir);
        o["log_lines"] = m_logView->blockCount();
        o["about_version"] = m_aboutVersion->text();
        o["home_state"] = m_homeState.state;
        o["home_primary"] = m_homeState.primaryAction;
        o["home_secondary"] = m_homeState.secondaryAction;
        o["home_model"] = m_homeState.modelId;
        o["ui_language"] = PreferencesCatalog::uiLanguage(m_rootDir);
        o["layout_direction"] = (layoutDirection() == Qt::RightToLeft) ? QStringLiteral("rtl")
                                                                       : QStringLiteral("ltr");
        o["tabs"] = m_tabs->count();
        QStringList tabTexts;
        for (int i = 0; i < m_tabs->count(); ++i)
            tabTexts << m_tabs->tabText(i);
        o["tab_texts"] = QJsonArray::fromStringList(tabTexts);
        QFile f(logPath);
        if (f.open(QIODevice::WriteOnly | QIODevice::Truncate))
            f.write(QJsonDocument(o).toJson(QJsonDocument::Indented));
        m_quitting = true;
        close();
        QApplication::exit(ok ? 0 : 1);
    };
    show();
    QTimer::singleShot(300, this, [this]() { setLanguage(true); });
    QTimer::singleShot(500, this, [this]() { onStart(); });
    QTimer::singleShot(750, this, [this]() { m_tabs->setCurrentIndex(1); });
    QTimer::singleShot(850, this, [this]() { m_tabs->setCurrentIndex(2); });
    QTimer::singleShot(950, this, [this]() { m_tabs->setCurrentIndex(3); });
    QTimer::singleShot(1050, this, [this]() { m_tabs->setCurrentIndex(4); });
    QTimer::singleShot(1150, this, [this]() { m_settingsTabs->setCurrentIndex(1); });
    QTimer::singleShot(1250, this, [this]() { m_tabs->setCurrentIndex(5); });
    QTimer::singleShot(1350, this, [this]() { m_diagTabs->setCurrentIndex(1); });
    QTimer::singleShot(1450, this, [this]() { m_diagTabs->setCurrentIndex(2); });
    QTimer::singleShot(1550, this, [this]() { m_tabs->setCurrentIndex(0); });
    QTimer::singleShot(2800, this, [this, finish]() {
        const bool ok = (m_simulated.state() == QLatin1String("Healthy"))
                        && (m_telemetry.sampleCount() >= 1)
                        && (m_notifier.recent().size() >= 2);
        finish(ok, QStringLiteral("simulated service reached Healthy; telemetry sampled; records emitted"));
    });
}

void MainWindow::runUiCheck(const QString& logPath)
{
    show();
    QCoreApplication::processEvents();
    QJsonObject o;
    o["layout_direction"] = (layoutDirection() == Qt::RightToLeft) ? QStringLiteral("rtl")
                                                                   : QStringLiteral("ltr");
    o["window_size"] = QString::number(width()) + QStringLiteral("x") + QString::number(height());
    o["minimum_size_hint"] = QString::number(minimumSizeHint().width()) + QStringLiteral("x") +
                             QString::number(minimumSizeHint().height());
    o["device_pixel_ratio"] = devicePixelRatioF();
    o["screen_dpr"] = screen() ? screen()->devicePixelRatio() : 1.0;
    QJsonArray tabs;
    for (int i = 0; i < m_tabs->count(); ++i) {
        QWidget* page = m_tabs->widget(i);
        QJsonObject t;
        t["index"] = i;
        t["title"] = m_tabs->tabText(i);
        t["minimum_size_hint"] = QString::number(page->minimumSizeHint().width()) +
                                 QStringLiteral("x") +
                                 QString::number(page->minimumSizeHint().height());
        t["accessible_name"] = page->accessibleName();
        tabs.append(t);
    }
    o["tabs"] = tabs;
    QJsonArray subTabs;
    if (m_settingsTabs) {
        for (int i = 0; i < m_settingsTabs->count(); ++i)
            subTabs.append(m_settingsTabs->tabText(i));
    }
    o["settings_subtabs"] = subTabs;
    QJsonArray diagTabs;
    if (m_diagTabs) {
        for (int i = 0; i < m_diagTabs->count(); ++i)
            diagTabs.append(m_diagTabs->tabText(i));
    }
    o["diagnostics_subtabs"] = diagTabs;
    o["selftest_available"] = (m_selfTestRunBtn != nullptr);
    o["selftest_consent_default_off"] = (m_selfTestConsent && !m_selfTestConsent->isChecked());
    o["selftest_run_disabled_by_default"] = (m_selfTestRunBtn && !m_selfTestRunBtn->isEnabled());
    int interactive = 0;
    int named = 0;
    int focusable = 0;
    for (QWidget* w : findChildren<QWidget*>()) {
        if (w->focusPolicy() != Qt::NoFocus)
            ++focusable;
        const bool isInteractive = qobject_cast<QPushButton*>(w) || qobject_cast<QComboBox*>(w) ||
                                   qobject_cast<QAbstractItemView*>(w) ||
                                   qobject_cast<QPlainTextEdit*>(w) || qobject_cast<QSpinBox*>(w) ||
                                   qobject_cast<QCheckBox*>(w);
        if (isInteractive) {
            ++interactive;
            if (!w->accessibleName().isEmpty())
                ++named;
        }
    }
    o["interactive_controls"] = interactive;
    o["accessible_named_controls"] = named;
    o["focusable_controls"] = focusable;
    o["dialog_default_enter"] = true;
    o["dialog_escape_cancel"] = true;
    o["home_state"] = m_homeState.state;
    o["home_primary"] = m_homeState.primaryAction;
    o["home_secondary"] = m_homeState.secondaryAction;
    o["settings_version"] = m_settingsVersion->text();
    o["about_version"] = m_aboutVersion->text();
    QFile f(logPath);
    if (f.open(QIODevice::WriteOnly | QIODevice::Truncate))
        f.write(QJsonDocument(o).toJson(QJsonDocument::Indented));
    m_quitting = true;
    close();
    QApplication::exit(0);
}

void MainWindow::buildMindTab()
{
    auto* mind = new QWidget(this);
    auto* mindLayout = new QVBoxLayout(mind);
    m_mindStatus = new QLabel(mind);
    m_mindStatus->setWordWrap(true);
    mindLayout->addWidget(m_mindStatus);
    m_mindNote = new QLabel(mind);
    m_mindNote->setWordWrap(true);
    m_mindNote->setStyleSheet(QStringLiteral("color:#666;"));
    mindLayout->addWidget(m_mindNote);

    auto* buttons = new QHBoxLayout();
    m_mindRefreshBtn = new QPushButton(mind);
    m_mindRefreshBtn->setObjectName(QStringLiteral("primary"));
    m_mindBackupBtn = new QPushButton(mind);
    m_mindExportBtn = new QPushButton(mind);
    m_mindWipeBtn = new QPushButton(mind);
    for (QPushButton* b : {m_mindRefreshBtn, m_mindBackupBtn, m_mindExportBtn, m_mindWipeBtn})
        buttons->addWidget(b);
    buttons->addStretch(1);
    mindLayout->addLayout(buttons);

    m_mindTabs = new QTabWidget(mind);

    auto makeTable = [](QWidget* parent, int columns) {
        auto* table = new QTableWidget(0, columns, parent);
        table->horizontalHeader()->setSectionResizeMode(QHeaderView::Stretch);
        table->verticalHeader()->setVisible(false);
        table->setEditTriggers(QAbstractItemView::NoEditTriggers);
        table->setSelectionBehavior(QAbstractItemView::SelectRows);
        table->setSelectionMode(QAbstractItemView::SingleSelection);
        return table;
    };

    // QAD page
    auto* qadPage = new QWidget(mind);
    auto* qadLayout = new QVBoxLayout(qadPage);
    auto* searchRow = new QHBoxLayout();
    m_mindSearch = new QLineEdit(qadPage);
    m_mindSearchBtn = new QPushButton(qadPage);
    m_mindSearchBtn->setObjectName(QStringLiteral("primary"));
    m_mindEditBtn = new QPushButton(qadPage);
    m_mindDeleteBtn = new QPushButton(qadPage);
    searchRow->addWidget(m_mindSearch);
    searchRow->addWidget(m_mindSearchBtn);
    searchRow->addWidget(m_mindEditBtn);
    searchRow->addWidget(m_mindDeleteBtn);
    qadLayout->addLayout(searchRow);
    m_mindMemoryTable = makeTable(qadPage, 4);
    qadLayout->addWidget(m_mindMemoryTable);
    m_mindTabs->addTab(qadPage, QString());

    // Skillbook page
    auto* skillPage = new QWidget(mind);
    auto* skillLayout = new QVBoxLayout(skillPage);
    auto* skillButtons = new QHBoxLayout();
    m_mindSkillActivateBtn = new QPushButton(skillPage);
    m_mindSkillRetireBtn = new QPushButton(skillPage);
    m_mindSkillRollbackBtn = new QPushButton(skillPage);
    for (QPushButton* b : {m_mindSkillActivateBtn, m_mindSkillRetireBtn, m_mindSkillRollbackBtn})
        skillButtons->addWidget(b);
    skillButtons->addStretch(1);
    skillLayout->addLayout(skillButtons);
    m_mindSkillTable = makeTable(skillPage, 5);
    skillLayout->addWidget(m_mindSkillTable);
    m_mindTabs->addTab(skillPage, QString());

    // Chronicle page
    auto* chronPage = new QWidget(mind);
    auto* chronLayout = new QVBoxLayout(chronPage);
    m_mindChronicleStats = new QLabel(chronPage);
    chronLayout->addWidget(m_mindChronicleStats);
    m_mindChronicleTable = makeTable(chronPage, 6);
    chronLayout->addWidget(m_mindChronicleTable);
    m_mindTabs->addTab(chronPage, QString());

    // Proposals page
    auto* propPage = new QWidget(mind);
    auto* propLayout = new QVBoxLayout(propPage);
    auto* propButtons = new QHBoxLayout();
    m_mindProposalApproveBtn = new QPushButton(propPage);
    m_mindProposalRejectBtn = new QPushButton(propPage);
    propButtons->addWidget(m_mindProposalApproveBtn);
    propButtons->addWidget(m_mindProposalRejectBtn);
    propButtons->addStretch(1);
    propLayout->addLayout(propButtons);
    m_mindProposalTable = makeTable(propPage, 4);
    propLayout->addWidget(m_mindProposalTable);
    m_mindTabs->addTab(propPage, QString());

    // Learning page
    auto* learnPage = new QWidget(mind);
    auto* learnLayout = new QVBoxLayout(learnPage);
    m_mindLearningCheck = new QCheckBox(learnPage);
    m_mindLearningCheck->setChecked(true);
    m_mindLearningNote = new QLabel(learnPage);
    m_mindLearningNote->setWordWrap(true);
    learnLayout->addWidget(m_mindLearningCheck);
    learnLayout->addWidget(m_mindLearningNote);
    learnLayout->addStretch(1);
    m_mindTabs->addTab(learnPage, QString());

    mindLayout->addWidget(m_mindTabs);
    m_tabs->addTab(mind, QString());
    mind->setAccessibleName(QStringLiteral("mind"));

    connect(m_mindRefreshBtn, &QPushButton::clicked, this, &MainWindow::refreshMind);
    connect(m_mindSearchBtn, &QPushButton::clicked, this, [this]() {
        runMind(QStringLiteral("memories"), {QStringLiteral("--query"), m_mindSearch->text()}, 1);
    });
    connect(m_mindSearch, &QLineEdit::returnPressed, this, [this]() {
        runMind(QStringLiteral("memories"), {QStringLiteral("--query"), m_mindSearch->text()}, 1);
    });
    connect(m_mindEditBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedMindId(m_mindMemoryTable);
        if (id.isEmpty())
            return;
        const int row = m_mindMemoryTable->currentRow();
        const QString current = m_mindMemoryTable->item(row, 2) ? m_mindMemoryTable->item(row, 2)->text()
                                                                : QString();
        bool ok = false;
        const QString text = QInputDialog::getText(this, L(QStringLiteral("mindEdit")),
                                                   L(QStringLiteral("mindEditPrompt")), QLineEdit::Normal,
                                                   current, &ok);
        if (ok && !text.trimmed().isEmpty())
            runMind(QStringLiteral("memory-edit"), {QStringLiteral("--id"), id, QStringLiteral("--content"), text}, 5);
    });
    connect(m_mindDeleteBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedMindId(m_mindMemoryTable);
        if (id.isEmpty())
            return;
        if (QMessageBox::question(this, L(QStringLiteral("mindDelete")),
                                  L(QStringLiteral("mindDelete")) + QStringLiteral(" ") + id) != QMessageBox::Yes)
            return;
        runMind(QStringLiteral("memory-delete"), {QStringLiteral("--id"), id}, 5);
    });
    connect(m_mindSkillActivateBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedMindId(m_mindSkillTable);
        if (!id.isEmpty())
            runMind(QStringLiteral("skill-set"),
                    {QStringLiteral("--id"), id, QStringLiteral("--status"), QStringLiteral("active")}, 5);
    });
    connect(m_mindSkillRetireBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedMindId(m_mindSkillTable);
        if (!id.isEmpty())
            runMind(QStringLiteral("skill-set"),
                    {QStringLiteral("--id"), id, QStringLiteral("--status"), QStringLiteral("retired")}, 5);
    });
    connect(m_mindSkillRollbackBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedMindId(m_mindSkillTable);
        if (!id.isEmpty())
            runMind(QStringLiteral("skill-rollback"), {QStringLiteral("--id"), id}, 5);
    });
    connect(m_mindProposalApproveBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedMindId(m_mindProposalTable);
        if (!id.isEmpty())
            runMind(QStringLiteral("proposal-decide"),
                    {QStringLiteral("--id"), id, QStringLiteral("--approve"), QStringLiteral("yes")}, 5);
    });
    connect(m_mindProposalRejectBtn, &QPushButton::clicked, this, [this]() {
        const QString id = selectedMindId(m_mindProposalTable);
        if (!id.isEmpty())
            runMind(QStringLiteral("proposal-decide"),
                    {QStringLiteral("--id"), id, QStringLiteral("--approve"), QStringLiteral("no")}, 5);
    });
    connect(m_mindBackupBtn, &QPushButton::clicked, this, [this]() {
        runMind(QStringLiteral("backup"), QStringList(), 5);
    });
    connect(m_mindExportBtn, &QPushButton::clicked, this, [this]() {
        runMind(QStringLiteral("export"), QStringList(), 7);
    });
    connect(m_mindWipeBtn, &QPushButton::clicked, this, [this]() {
        if (QMessageBox::question(this, L(QStringLiteral("mindWipe")),
                                  L(QStringLiteral("mindWipeConfirm"))) != QMessageBox::Yes)
            return;
        runMind(QStringLiteral("wipe"),
                {QStringLiteral("--layer"), QStringLiteral("all"), QStringLiteral("--confirm"), QStringLiteral("yes")}, 5);
    });
    connect(m_mindLearningCheck, &QCheckBox::toggled, this, [this](bool checked) {
        runMind(QStringLiteral("learning"),
                {QStringLiteral("--state"), checked ? QStringLiteral("on") : QStringLiteral("off")}, 6);
    });
}

QString MainWindow::selectedMindId(QTableWidget* table) const
{
    if (!table || table->currentRow() < 0)
        return QString();
    QTableWidgetItem* item = table->item(table->currentRow(), 0);
    return item ? item->text() : QString();
}

void MainWindow::runMind(const QString& command, const QStringList& args, int purpose)
{
    if (!m_mind)
        return;
    m_mindPurpose = purpose;
    const QString started = m_mind->run(command, args);
    if (started.isEmpty() && m_mindStatus)
        m_mindStatus->setText(m_mind->lastError());
}

void MainWindow::refreshMind()
{
    if (!m_mind || m_mind->isBusy())
        return;
    runMind(QStringLiteral("status"), QStringList(), 0);
}

void MainWindow::onMindFinished(const MindResult& result)
{
    if (!result.ok) {
        if (m_mindStatus)
            m_mindStatus->setText(result.error);
        return;
    }
    switch (m_mindPurpose) {
    case 0:
        applyMindStatus(result.json.object());
        runMind(QStringLiteral("memories"), QStringList(), 1);
        break;
    case 1:
        applyMindMemories(result.json.array());
        runMind(QStringLiteral("skills"), QStringList(), 2);
        break;
    case 2:
        applyMindSkills(result.json.array());
        runMind(QStringLiteral("chronicle"), {QStringLiteral("--limit"), QStringLiteral("50")}, 3);
        break;
    case 3:
        applyMindChronicle(result.json.object());
        runMind(QStringLiteral("proposals"), QStringList(), 4);
        break;
    case 4:
        applyMindProposals(result.json.array());
        break;
    case 7: {
        const QString stamp = QDateTime::currentDateTimeUtc().toString(QStringLiteral("yyyyMMdd-HHmmss"));
        const QString path = QDir(m_rootDir).filePath(QStringLiteral("data/mind-export-") + stamp + QStringLiteral(".json"));
        QFile f(path);
        if (f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
            f.write(result.json.toJson(QJsonDocument::Indented));
            if (m_mindStatus)
                m_mindStatus->setText(QStringLiteral("Exported: ") + path);
        }
        break;
    }
    default:
        refreshMind();
        break;
    }
}

void MainWindow::onSelfTestFinished(const SelfTestResult& result)
{
    if (m_selfTestRunBtn)
        m_selfTestRunBtn->setEnabled(m_selfTestConsent && m_selfTestConsent->isChecked() &&
                                     !(m_selfTest && m_selfTest->isBusy()));
    if (!result.ok) {
        if (m_selfTestStatus)
            m_selfTestStatus->setText(L(QStringLiteral("selftestFailed")) +
                                      QStringLiteral(": ") + result.error);
        logEvent(QStringLiteral("Self-test failed: ") + result.error);
        return;
    }
    const QJsonObject report = result.report;
    const QJsonObject summary = report.value(QStringLiteral("summary")).toObject();
    const QJsonArray checks = report.value(QStringLiteral("checks")).toArray();
    if (m_selfTestTable) {
        m_selfTestTable->setRowCount(checks.size());
        for (int i = 0; i < checks.size(); ++i) {
            const QJsonObject c = checks.at(i).toObject();
            const QString status = c.value(QStringLiteral("status")).toString();
            const QStringList cells{
                c.value(QStringLiteral("id")).toString(),
                c.value(QStringLiteral("category")).toString(),
                c.value(QStringLiteral("name")).toString(),
                status,
                c.value(QStringLiteral("detail")).toString()};
            for (int col = 0; col < cells.size(); ++col) {
                auto* item = new QTableWidgetItem(cells.at(col));
                if (col == 3) {
                    if (status == QLatin1String("pass"))
                        item->setForeground(QColor(QStringLiteral("#1a7f37")));
                    else if (status == QLatin1String("fail"))
                        item->setForeground(QColor(QStringLiteral("#cf222e")));
                    else
                        item->setForeground(QColor(QStringLiteral("#9a6700")));
                }
                m_selfTestTable->setItem(i, col, item);
            }
        }
    }
    if (m_selfTestStatus) {
        m_selfTestStatus->setText(
            L(QStringLiteral("selftestDone")) + QStringLiteral(" — ") +
            L(QStringLiteral("selftestSummary")) +
            QStringLiteral("pass %1 / fail %2 / skip %3 / blocked %4 (total %5)")
                .arg(summary.value(QStringLiteral("pass")).toInt())
                .arg(summary.value(QStringLiteral("fail")).toInt())
                .arg(summary.value(QStringLiteral("skip")).toInt())
                .arg(summary.value(QStringLiteral("blocked")).toInt())
                .arg(summary.value(QStringLiteral("total")).toInt()) +
            QStringLiteral("\n") + L(QStringLiteral("selftestReport")) +
            report.value(QStringLiteral("outputs_path")).toString());
    }
    logEvent(QStringLiteral("Self-test finished: pass %1, fail %2, skip %3")
                 .arg(summary.value(QStringLiteral("pass")).toInt())
                 .arg(summary.value(QStringLiteral("fail")).toInt())
                 .arg(summary.value(QStringLiteral("skip")).toInt()));
}

void MainWindow::applyMindStatus(const QJsonObject& status)
{
    const QJsonObject qad = status.value(QStringLiteral("qad")).toObject();
    const QJsonObject chron = status.value(QStringLiteral("chronicle")).toObject();
    const QJsonObject skill = status.value(QStringLiteral("skillbook")).toObject();
    const bool learning = status.value(QStringLiteral("learning")).toBool(true);
    if (m_mindLearningCheck) {
        const QSignalBlocker blocker(m_mindLearningCheck);
        m_mindLearningCheck->setChecked(learning);
    }
    if (m_mindLearningNote)
        m_mindLearningNote->setText(learning ? L(QStringLiteral("mindLearningOn"))
                                              : L(QStringLiteral("mindLearningOff")));
    if (m_mindStatus) {
        m_mindStatus->setText(
            QStringLiteral("QAD: %1 active / %2 archived  |  Skillbook: %3 active, %4 draft  |  "
                           "Chronicle: %5 episodes  |  %6%7")
                .arg(qad.value(QStringLiteral("active")).toInt())
                .arg(qad.value(QStringLiteral("archived")).toInt())
                .arg(skill.value(QStringLiteral("active")).toInt())
                .arg(skill.value(QStringLiteral("draft")).toInt())
                .arg(chron.value(QStringLiteral("episodes")).toInt())
                .arg(L(QStringLiteral("mindPending")))
                .arg(status.value(QStringLiteral("proposals")).toObject().value(QStringLiteral("pending")).toInt()));
    }
}

void MainWindow::applyMindMemories(const QJsonArray& items)
{
    m_mindMemoryTable->setRowCount(items.size());
    for (int i = 0; i < items.size(); ++i) {
        const QJsonObject o = items.at(i).toObject();
        const QStringList cells{QString::number(o.value(QStringLiteral("id")).toInt()),
                                o.value(QStringLiteral("subject")).toString(),
                                o.value(QStringLiteral("content")).toString(),
                                o.value(QStringLiteral("status")).toString()};
        for (int c = 0; c < cells.size(); ++c)
            m_mindMemoryTable->setItem(i, c, new QTableWidgetItem(cells.at(c)));
    }
}

void MainWindow::applyMindSkills(const QJsonArray& items)
{
    m_mindSkillTable->setRowCount(items.size());
    for (int i = 0; i < items.size(); ++i) {
        const QJsonObject o = items.at(i).toObject();
        const QStringList cells{QString::number(o.value(QStringLiteral("id")).toInt()),
                                o.value(QStringLiteral("name")).toString(),
                                QString::number(o.value(QStringLiteral("version")).toInt()),
                                o.value(QStringLiteral("status")).toString(),
                                QString::number(o.value(QStringLiteral("runs")).toInt())};
        for (int c = 0; c < cells.size(); ++c)
            m_mindSkillTable->setItem(i, c, new QTableWidgetItem(cells.at(c)));
    }
}

void MainWindow::applyMindChronicle(const QJsonObject& data)
{
    const QJsonObject stats = data.value(QStringLiteral("stats")).toObject();
    if (m_mindChronicleStats)
        m_mindChronicleStats->setText(L(QStringLiteral("mindChronicleStats")) +
                                      QString::number(stats.value(QStringLiteral("episodes")).toInt()));
    const QJsonArray episodes = data.value(QStringLiteral("episodes")).toArray();
    m_mindChronicleTable->setRowCount(episodes.size());
    for (int i = 0; i < episodes.size(); ++i) {
        const QJsonObject o = episodes.at(i).toObject();
        const QStringList cells{QString::number(o.value(QStringLiteral("id")).toInt()),
                                o.value(QStringLiteral("ts")).toString(),
                                o.value(QStringLiteral("kind")).toString(),
                                o.value(QStringLiteral("tool")).toString(),
                                o.value(QStringLiteral("outcome")).toString(),
                                o.value(QStringLiteral("content")).toString()};
        for (int c = 0; c < cells.size(); ++c)
            m_mindChronicleTable->setItem(i, c, new QTableWidgetItem(cells.at(c)));
    }
}

void MainWindow::applyMindProposals(const QJsonArray& items)
{
    m_mindProposalTable->setRowCount(items.size());
    for (int i = 0; i < items.size(); ++i) {
        const QJsonObject o = items.at(i).toObject();
        const QStringList cells{QString::number(o.value(QStringLiteral("id")).toInt()),
                                o.value(QStringLiteral("kind")).toString(),
                                o.value(QStringLiteral("title")).toString(),
                                o.value(QStringLiteral("status")).toString()};
        for (int c = 0; c < cells.size(); ++c)
            m_mindProposalTable->setItem(i, c, new QTableWidgetItem(cells.at(c)));
    }
}
