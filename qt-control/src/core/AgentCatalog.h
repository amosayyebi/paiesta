#pragma once

#include <QString>
#include <QStringList>
#include <QVector>

struct McpServer {
    QString name;
    QString type;
    bool enabled = true;
    QStringList command;
    bool commandInsideRoot = false;
    QString error;
};

struct ToolRuntimeState {
    QString name;
    QString state;
    bool present = false;
};

struct AgentStatus {
    QString state;
    QString endpoint = QStringLiteral("-");
    qint64 pid = -1;
    QString mode;
    bool owned = false;
};

// Agent layer (roadmap 5.1 step 4): the outermost layer of the shell, covering
// the harness (OpenCode/OpenClaw), the tools it can use, and its state. Parity
// with the corrected WinForms candidate's Open-Agent.ps1 startup validation,
// the Services grid tool rows (QAD SQLite, MCP 1.x, MCP 2.x, Mizito connector),
// the opencode.json mcp.servers catalog, and the agent-owner.json state
// classification.
class AgentCatalog {
public:
    // Empty string means the configuration is valid (Open-Agent.ps1 checks).
    static QString validateAgentConfig(const QString& rootDir);
    static QVector<McpServer> mcpServers(const QString& rootDir);
    static QVector<ToolRuntimeState> toolStates(const QString& rootDir);
    static QString classifyAgentState(bool hasRecord, bool rootAlive, const QString& mode);
    static AgentStatus agentStatus(const QString& rootDir);
};
