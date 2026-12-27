#include "AgentCatalog.h"

#include "ProcessInspector.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>

#include <algorithm>

namespace {

QString cleanRoot(const QString& rootDir)
{
    return QDir::cleanPath(QFileInfo(rootDir).absoluteFilePath());
}

QStringList commandParts(const QJsonValue& command)
{
    QStringList parts;
    if (command.isArray()) {
        for (const QJsonValue& v : command.toArray())
            parts.append(v.toString());
    } else if (command.isString()) {
        parts.append(command.toString());
    }
    return parts;
}

bool insideRoot(const QString& root, const QString& part)
{
    if (part.isEmpty())
        return false;
    const QString full = QDir::cleanPath(QFileInfo(part).absoluteFilePath());
    return full.startsWith(root + QLatin1Char('/'), Qt::CaseInsensitive);
}

QJsonObject loadServers(const QString& rootDir)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("opencode.json")));
    if (!f.open(QIODevice::ReadOnly))
        return {};
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
    f.close();
    return doc.object().value(QStringLiteral("mcp")).toObject()
        .value(QStringLiteral("servers")).toObject();
}

} // namespace

QString AgentCatalog::validateAgentConfig(const QString& rootDir)
{
    const QString root = cleanRoot(rootDir);
    if (QFileInfo::exists(QDir(root).filePath(QStringLiteral("INSTALL-INCOMPLETE"))))
        return QStringLiteral("Installation incomplete.");
    const QString configPath = QDir(root).filePath(QStringLiteral("opencode.json"));
    if (!QFileInfo::exists(configPath))
        return QStringLiteral("Paiesta opencode.json not found.");
    QFile f(configPath);
    if (!f.open(QIODevice::ReadOnly))
        return QStringLiteral("Paiesta opencode.json not found.");
    QJsonParseError parse{};
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll(), &parse);
    f.close();
    if (parse.error != QJsonParseError::NoError || !doc.isObject())
        return QStringLiteral("Missing Paiesta project configuration.");
    const QJsonObject cfg = doc.object();
    const QJsonValue serversVal = cfg.value(QStringLiteral("mcp")).toObject()
                                      .value(QStringLiteral("servers"));
    const QJsonValue localVal = cfg.value(QStringLiteral("providers")).toObject()
                                    .value(QStringLiteral("paiesta-local"));
    if (!serversVal.isObject() || localVal.isUndefined() || localVal.isNull())
        return QStringLiteral("Missing Paiesta project configuration.");
    const QJsonObject servers = serversVal.toObject();
    for (auto it = servers.begin(); it != servers.end(); ++it) {
        const QJsonObject s = it.value().toObject();
        if (s.value(QStringLiteral("type")).toString() != QLatin1String("local"))
            continue;
        const QStringList parts = commandParts(s.value(QStringLiteral("command")));
        if (parts.size() < 2)
            return QStringLiteral("Invalid local MCP command: ") + it.key();
        for (int i = 0; i < 2; ++i) {
            if (!insideRoot(root, parts.at(i)))
                return QStringLiteral("Local MCP outside Paiesta: ") + it.key();
        }
    }
    return QString();
}

QVector<McpServer> AgentCatalog::mcpServers(const QString& rootDir)
{
    QVector<McpServer> out;
    const QString root = cleanRoot(rootDir);
    const QJsonObject servers = loadServers(rootDir);
    for (auto it = servers.begin(); it != servers.end(); ++it) {
        const QJsonObject s = it.value().toObject();
        McpServer m;
        m.name = it.key();
        m.type = s.value(QStringLiteral("type")).toString();
        m.enabled = !s.value(QStringLiteral("disabled")).toBool(false);
        m.command = commandParts(s.value(QStringLiteral("command")));
        if (m.type == QLatin1String("local")) {
            if (m.command.size() < 2) {
                m.error = QStringLiteral("Invalid local MCP command: ") + m.name;
            } else {
                for (int i = 0; i < 2 && m.error.isEmpty(); ++i) {
                    if (!insideRoot(root, m.command.at(i)))
                        m.error = QStringLiteral("Local MCP outside Paiesta: ") + m.name;
                }
            }
            m.commandInsideRoot = m.error.isEmpty();
        }
        out.append(m);
    }
    std::sort(out.begin(), out.end(), [](const McpServer& a, const McpServer& b) {
        return a.name.compare(b.name, Qt::CaseInsensitive) < 0;
    });
    return out;
}

QVector<ToolRuntimeState> AgentCatalog::toolStates(const QString& rootDir)
{
    const QDir root(rootDir);
    auto make = [&root](const QString& name, const QString& rel, const QString& present,
                        const QString& missing) {
        ToolRuntimeState t;
        t.name = name;
        t.present = QFileInfo::exists(root.filePath(rel));
        t.state = t.present ? present : missing;
        return t;
    };
    return {
        make(QStringLiteral("QAD SQLite"), QStringLiteral("data/qad.sqlite"),
             QStringLiteral("Local DB present; not probed"), QStringLiteral("Missing")),
        make(QStringLiteral("MCP 1.x"), QStringLiteral(".venv-mcp1/Scripts/python.exe"),
             QStringLiteral("Installed; on demand"), QStringLiteral("Missing")),
        make(QStringLiteral("MCP 2.x"), QStringLiteral(".venv/Scripts/python.exe"),
             QStringLiteral("Installed; on demand"), QStringLiteral("Missing")),
        make(QStringLiteral("Mizito connector"),
             QStringLiteral("mcp/mizito-connector/.venv/Scripts/python.exe"),
             QStringLiteral("Installed; not probed"), QStringLiteral("Not installed")),
    };
}

QString AgentCatalog::classifyAgentState(bool hasRecord, bool rootAlive, const QString& mode)
{
    if (!hasRecord)
        return QStringLiteral("Stopped / not owned");
    if (!rootAlive)
        return QStringLiteral("Root exited / check backend");
    if (mode == QLatin1String("Web"))
        return QStringLiteral("Web process running");
    return QStringLiteral("Desktop running");
}

AgentStatus AgentCatalog::agentStatus(const QString& rootDir)
{
    AgentStatus st;
    st.state = classifyAgentState(false, false, QString());
    QFile f(QDir(rootDir).filePath(QStringLiteral("logs/agent-owner.json")));
    if (!f.open(QIODevice::ReadOnly))
        return st;
    const QJsonObject rec = QJsonDocument::fromJson(f.readAll()).object();
    f.close();
    if (rec.isEmpty())
        return st;

    const qint64 pid = static_cast<qint64>(rec.value(QStringLiteral("pid")).toDouble());
    st.mode = rec.value(QStringLiteral("mode")).toString();
    st.endpoint = st.mode == QLatin1String("Web") ? rec.value(QStringLiteral("url")).toString()
                                                  : QStringLiteral("-");
    st.pid = pid;

    bool alive = false;
    if (pid > 0) {
        const ProcessIdentity id = ProcessInspector::inspect(pid);
        alive = id.valid();
        if (alive) {
            const QString recExe = rec.value(QStringLiteral("exe")).toString();
            const QString recCreated = rec.value(QStringLiteral("created")).toString();
            if (!recExe.isEmpty() && id.exePath.compare(recExe, Qt::CaseInsensitive) != 0)
                alive = false;
            if (!recCreated.isEmpty() && recCreated != QString::number(id.creationTime100ns))
                alive = false;
        }
    }
    st.owned = alive;
    st.state = classifyAgentState(true, alive, st.mode);
    if (!alive) {
        st.endpoint = QStringLiteral("-");
        st.pid = -1;
    }
    return st;
}
