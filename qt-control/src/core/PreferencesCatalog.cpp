#include "PreferencesCatalog.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QRegularExpression>

namespace {

const QMap<QString, QString>& statusTable()
{
    static const QMap<QString, QString> table = {
        {QStringLiteral("healthy"), QStringLiteral("Good")},
        {QStringLiteral("loaded"), QStringLiteral("Good")},
        {QStringLiteral("active"), QStringLiteral("Good")},
        {QStringLiteral("success"), QStringLiteral("Good")},
        {QStringLiteral("web ready"), QStringLiteral("Good")},
        {QStringLiteral("desktop running"), QStringLiteral("Good")},
        {QStringLiteral("starting"), QStringLiteral("Warn")},
        {QStringLiteral("restarting"), QStringLiteral("Warn")},
        {QStringLiteral("loading"), QStringLiteral("Warn")},
        {QStringLiteral("model loading"), QStringLiteral("Warn")},
        {QStringLiteral("checking"), QStringLiteral("Warn")},
        {QStringLiteral("pending"), QStringLiteral("Warn")},
        {QStringLiteral("running"), QStringLiteral("Warn")},
        {QStringLiteral("uncertain"), QStringLiteral("Warn")},
        {QStringLiteral("port ownership unverified"), QStringLiteral("Warn")},
        {QStringLiteral("port busy / unverified owner"), QStringLiteral("Warn")},
        {QStringLiteral("router ready / model unverified"), QStringLiteral("Warn")},
        {QStringLiteral("web process running"), QStringLiteral("Warn")},
        {QStringLiteral("web process running / api not verified"), QStringLiteral("Warn")},
        {QStringLiteral("unhealthy"), QStringLiteral("Bad")},
        {QStringLiteral("exited"), QStringLiteral("Bad")},
        {QStringLiteral("failed"), QStringLiteral("Bad")},
        {QStringLiteral("missing"), QStringLiteral("Bad")},
        {QStringLiteral("unavailable / router offline"), QStringLiteral("Bad")},
        {QStringLiteral("root exited / check backend"), QStringLiteral("Bad")},
        {QStringLiteral("policy_blocked"), QStringLiteral("Bad")},
        {QStringLiteral("stopped"), QStringLiteral("Neutral")},
        {QStringLiteral("stopped / not owned"), QStringLiteral("Neutral")},
        {QStringLiteral("disabled"), QStringLiteral("Neutral")},
        {QStringLiteral("not installed"), QStringLiteral("Neutral")},
        {QStringLiteral("not checked"), QStringLiteral("Neutral")},
        {QStringLiteral("not loaded"), QStringLiteral("Neutral")},
        {QStringLiteral("unloaded"), QStringLiteral("Neutral")},
        {QStringLiteral("sleeping"), QStringLiteral("Neutral")},
        {QStringLiteral("on demand"), QStringLiteral("Neutral")},
        {QStringLiteral("paused"), QStringLiteral("Neutral")},
        {QStringLiteral("deleted"), QStringLiteral("Neutral")},
        {QStringLiteral("local db present; not probed"), QStringLiteral("Neutral")},
        {QStringLiteral("installed; on demand"), QStringLiteral("Neutral")},
        {QStringLiteral("installed; not probed"), QStringLiteral("Neutral")},
        {QStringLiteral("external / not running"), QStringLiteral("Neutral")},
        {QStringLiteral("absent"), QStringLiteral("Neutral")},
        {QStringLiteral("external / verified"), QStringLiteral("Info")},
        {QStringLiteral("router ready / no model loaded"), QStringLiteral("Info")},
        {QStringLiteral("completed"), QStringLiteral("Info")},
        {QStringLiteral("unknown"), QStringLiteral("Info")},
        {QStringLiteral("unverified"), QStringLiteral("Info")},
    };
    return table;
}

} // namespace

QStringList PreferencesCatalog::agentModes()
{
    return {QStringLiteral("Auto"), QStringLiteral("Desktop"), QStringLiteral("Web")};
}

QString PreferencesCatalog::agentMode(const QString& rootDir)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("control/agent-mode.txt")));
    if (!f.open(QIODevice::ReadOnly))
        return QStringLiteral("Auto");
    const QString candidate = QString::fromUtf8(f.readAll()).trimmed();
    f.close();
    if (agentModes().contains(candidate))
        return candidate;
    return QStringLiteral("Auto");
}

bool PreferencesCatalog::setAgentMode(const QString& rootDir, const QString& mode, QString* error)
{
    if (!agentModes().contains(mode)) {
        if (error)
            *error = QStringLiteral("Invalid agent mode: ") + mode;
        return false;
    }
    const QDir root(rootDir);
    if (!root.exists(QStringLiteral("control")) && !root.mkpath(QStringLiteral("control"))) {
        if (error)
            *error = QStringLiteral("Cannot create control directory");
        return false;
    }
    QFile f(root.filePath(QStringLiteral("control/agent-mode.txt")));
    if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        if (error)
            *error = QStringLiteral("Cannot write agent-mode.txt");
        return false;
    }
    f.write((mode + QStringLiteral("\r\n")).toLatin1());
    f.close();
    return true;
}

QStringList PreferencesCatalog::uiLanguages()
{
    return {QStringLiteral("en"), QStringLiteral("fa")};
}

QString PreferencesCatalog::uiLanguage(const QString& rootDir)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("control/ui-language.txt")));
    if (!f.open(QIODevice::ReadOnly))
        return QStringLiteral("en");
    const QString candidate = QString::fromUtf8(f.readAll()).trimmed().toLower();
    f.close();
    if (uiLanguages().contains(candidate))
        return candidate;
    return QStringLiteral("en");
}

bool PreferencesCatalog::setUiLanguage(const QString& rootDir, const QString& language, QString* error)
{
    const QString normalized = language.trimmed().toLower();
    if (!uiLanguages().contains(normalized)) {
        if (error)
            *error = QStringLiteral("Invalid UI language: ") + language;
        return false;
    }
    const QDir root(rootDir);
    if (!root.exists(QStringLiteral("control")) && !root.mkpath(QStringLiteral("control"))) {
        if (error) {
            *error = QStringLiteral("Cannot create control directory");
            return false;
        }
    }
    QFile f(root.filePath(QStringLiteral("control/ui-language.txt")));
    if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        if (error)
            *error = QStringLiteral("Cannot write ui-language.txt");
        return false;
    }
    f.write((normalized + QStringLiteral("\r\n")).toLatin1());
    f.close();
    return true;
}

QString PreferencesCatalog::version(const QString& rootDir)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("VERSION")));
    if (!f.open(QIODevice::ReadOnly))
        return QStringLiteral("\u0646\u0627\u0645\u0634\u062e\u0635");
    const QString v = QString::fromUtf8(f.readAll()).trimmed();
    f.close();
    return v;
}

QString PreferencesCatalog::runtimeVersion(const QString& rootDir)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("logs/runtime-version.txt")));
    if (!f.open(QIODevice::ReadOnly))
        return QString();
    const QString first = QString::fromUtf8(f.readLine()).trimmed();
    f.close();
    return first;
}

AboutInfo PreferencesCatalog::about(const QString& rootDir)
{
    const QDir root(rootDir);
    AboutInfo info;
    info.version = version(rootDir);
    info.runtimeVersion = runtimeVersion(rootDir);
    info.installPath = rootDir;
    info.website = QStringLiteral("https://paiesta.com");
    info.hasLicense = QFileInfo::exists(root.filePath(QStringLiteral("LICENSE.md")));
    info.hasThirdParty = QFileInfo::exists(root.filePath(QStringLiteral("THIRD-PARTY-NOTICES.md")));
    info.hasRuntimeVersionFile =
        QFileInfo::exists(root.filePath(QStringLiteral("logs/runtime-version.txt")));
    return info;
}

QString PreferencesCatalog::logLine(const QDateTime& localTime, const QString& message)
{
    return localTime.toString(QStringLiteral("HH:mm:ss")) + QStringLiteral("  ") + message;
}

bool PreferencesCatalog::appendLog(const QString& rootDir, const QString& message,
                                   const QDateTime& localTime)
{
    const QDir root(rootDir);
    if (!root.exists(QStringLiteral("logs")) && !root.mkpath(QStringLiteral("logs")))
        return false;
    const QString path = root.filePath(QStringLiteral("logs/control.log"));
    const bool fresh = !QFileInfo::exists(path) || QFileInfo(path).size() == 0;
    QFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Append))
        return false;
    if (fresh)
        f.write("\xEF\xBB\xBF");
    f.write((logLine(localTime, message) + QStringLiteral("\r\n")).toUtf8());
    f.close();
    return true;
}

QStringList PreferencesCatalog::readLogTail(const QString& rootDir, int maxLines)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("logs/control.log")));
    if (!f.open(QIODevice::ReadOnly))
        return {};
    QString text = QString::fromUtf8(f.readAll());
    f.close();
    if (text.startsWith(QChar(0xFEFF)))
        text.remove(0, 1);
    QStringList lines = text.split(QRegularExpression(QStringLiteral("\\r?\\n")));
    while (!lines.isEmpty() && lines.last().isEmpty())
        lines.removeLast();
    if (maxLines > 0 && lines.size() > maxLines)
        lines = lines.mid(lines.size() - maxLines);
    return lines;
}

QString PreferencesCatalog::statusColorKey(const QString& state)
{
    if (state.trimmed().isEmpty())
        return QStringLiteral("TextDim");
    const QString key = state.trimmed().toLower();
    return statusTable().value(key, QStringLiteral("Neutral"));
}

QMap<QString, QString> PreferencesCatalog::palette()
{
    return {
        {QStringLiteral("Bg0"), QStringLiteral("#0a0e14")},
        {QStringLiteral("Bg1"), QStringLiteral("#11161d")},
        {QStringLiteral("Bg2"), QStringLiteral("#181e27")},
        {QStringLiteral("Border"), QStringLiteral("#242c36")},
        {QStringLiteral("Text"), QStringLiteral("#e7ecf2")},
        {QStringLiteral("TextDim"), QStringLiteral("#8c97a6")},
        {QStringLiteral("Accent"), QStringLiteral("#38bdf8")},
        {QStringLiteral("AccentDark"), QStringLiteral("#0e7490")},
        {QStringLiteral("AccentOver"), QStringLiteral("#63d2ff")},
        {QStringLiteral("Good"), QStringLiteral("#22c55e")},
        {QStringLiteral("Warn"), QStringLiteral("#f59e0b")},
        {QStringLiteral("Bad"), QStringLiteral("#ef4444")},
        {QStringLiteral("Info"), QStringLiteral("#a78bfa")},
        {QStringLiteral("Neutral"), QStringLiteral("#6b7280")},
    };
}
