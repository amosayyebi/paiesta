#pragma once

#include <QString>
#include <QStringList>

struct HomeState {
    QString state;
    QString primaryAction;
    QString secondaryAction;
    QString modelId;
    QString modelPath;
    QString remedy;
    QString routerState;
    QString clientState;
    bool modelRegistered = false;
    bool modelLoadable = false;
    bool routerReady = false;
    bool clientReady = false;
    bool searchAvailable = true;
    qint64 availableMemoryMib = -1;
};

// Home state machine (roadmap 7, U02): one primary action and one recovery or
// secondary action for each of the six documented Home states. Headless so the
// decision can be tested without a window; the UI only renders the result.
class HomeCatalog {
public:
    static QStringList states();
    static QString primaryActionFor(const QString& state);
    static QString secondaryActionFor(const QString& state);
    static bool searchAvailable(const QString& rootDir);
    static HomeState evaluate(const QString& rootDir, const QString& routerState,
                              qint64 availableMemoryMib = -1);
};
