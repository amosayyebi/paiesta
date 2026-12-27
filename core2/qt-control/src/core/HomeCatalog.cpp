#include "HomeCatalog.h"

#include "AgentCatalog.h"
#include "ModelInventory.h"

#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>

QStringList HomeCatalog::states()
{
    return {QStringLiteral("NoModel"), QStringLiteral("ModelCannotLoad"),
            QStringLiteral("RouterStopped"), QStringLiteral("RouterReadyClientMissing"),
            QStringLiteral("ClientReady"), QStringLiteral("SearchUnavailable")};
}

QString HomeCatalog::primaryActionFor(const QString& state)
{
    if (state == QLatin1String("NoModel"))
        return QStringLiteral("add-model");
    if (state == QLatin1String("ModelCannotLoad"))
        return QStringLiteral("show-remedy");
    if (state == QLatin1String("RouterStopped"))
        return QStringLiteral("start-chat");
    if (state == QLatin1String("RouterReadyClientMissing"))
        return QStringLiteral("connect-app");
    if (state == QLatin1String("SearchUnavailable"))
        return QStringLiteral("continue-local");
    return QStringLiteral("open-conversation");
}

QString HomeCatalog::secondaryActionFor(const QString& state)
{
    if (state == QLatin1String("NoModel"))
        return QStringLiteral("settings-no-inference");
    if (state == QLatin1String("ModelCannotLoad"))
        return QStringLiteral("change-model");
    if (state == QLatin1String("RouterStopped"))
        return QStringLiteral("review-resources");
    if (state == QLatin1String("RouterReadyClientMissing"))
        return QStringLiteral("copy-api");
    if (state == QLatin1String("SearchUnavailable"))
        return QStringLiteral("repair-search");
    return QStringLiteral("change-model");
}

bool HomeCatalog::searchAvailable(const QString& rootDir)
{
    QFile f(QDir(rootDir).filePath(QStringLiteral("opencode.json")));
    if (!f.open(QIODevice::ReadOnly))
        return false;
    const QJsonObject cfg = QJsonDocument::fromJson(f.readAll()).object();
    f.close();
    const QJsonObject servers = cfg.value(QStringLiteral("mcp")).toObject()
                                    .value(QStringLiteral("servers")).toObject();
    if (!servers.contains(QStringLiteral("searxng-search")))
        return false;
    return !servers.value(QStringLiteral("searxng-search")).toObject()
                .value(QStringLiteral("disabled")).toBool(false);
}

HomeState HomeCatalog::evaluate(const QString& rootDir, const QString& routerState,
                                qint64 availableMemoryMib)
{
    HomeState st;
    st.routerState = routerState;
    st.availableMemoryMib = availableMemoryMib;

    const QVector<ModelEntry> inventory = ModelInventory::scan(rootDir);
    st.modelRegistered = !inventory.isEmpty();
    const ModelEntry* selected = nullptr;
    for (const ModelEntry& e : inventory) {
        if (e.loadOnStartup) {
            selected = &e;
            break;
        }
    }
    if (!selected && !inventory.isEmpty())
        selected = &inventory.first();
    if (selected) {
        st.modelId = selected->id;
        st.modelPath = selected->path;
        st.modelLoadable = selected->exists;
    }

    st.routerReady = routerState.compare(QLatin1String("Healthy"), Qt::CaseInsensitive) == 0;
    const AgentStatus agent = AgentCatalog::agentStatus(rootDir);
    st.clientState = agent.state;
    st.clientReady = agent.owned;
    st.searchAvailable = searchAvailable(rootDir);

    if (!st.modelRegistered) {
        st.state = QStringLiteral("NoModel");
    } else if (!st.modelLoadable) {
        st.state = QStringLiteral("ModelCannotLoad");
        st.remedy = st.modelPath.isEmpty()
                        ? QStringLiteral("The selected model has no file path in models.ini.")
                        : QStringLiteral("Model file not found: ") + st.modelPath;
    } else if (!st.routerReady) {
        st.state = QStringLiteral("RouterStopped");
    } else if (!st.clientReady) {
        st.state = QStringLiteral("RouterReadyClientMissing");
    } else if (!st.searchAvailable) {
        st.state = QStringLiteral("SearchUnavailable");
    } else {
        st.state = QStringLiteral("ClientReady");
    }
    st.primaryAction = primaryActionFor(st.state);
    st.secondaryAction = secondaryActionFor(st.state);
    return st;
}
