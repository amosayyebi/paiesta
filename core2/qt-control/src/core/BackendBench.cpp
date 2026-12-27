#include "BackendBench.h"

#include "ModelLibrary.h"

#include <QDir>
#include <QElapsedTimer>
#include <QEventLoop>
#include <QFileInfo>
#include <QHostAddress>
#include <QJsonDocument>
#include <QJsonObject>
#include <QNetworkAccessManager>
#include <QNetworkReply>
#include <QNetworkRequest>
#include <QProcess>
#include <QTcpServer>
#include <QTimer>
#include <QUrl>

#ifdef Q_OS_WIN
#include <windows.h>
#include <psapi.h>
#endif

namespace {

quint16 freePort()
{
    QTcpServer server;
    if (!server.listen(QHostAddress::LocalHost, 0))
        return 0;
    const quint16 port = server.serverPort();
    server.close();
    return port;
}

qint64 peakWorkingSet(qint64 pid)
{
#ifdef Q_OS_WIN
    HANDLE handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, static_cast<DWORD>(pid));
    if (!handle)
        return -1;
    PROCESS_MEMORY_COUNTERS counters{};
    counters.cb = sizeof(counters);
    qint64 peak = -1;
    if (GetProcessMemoryInfo(handle, &counters, sizeof(counters)))
        peak = static_cast<qint64>(counters.PeakWorkingSetSize);
    CloseHandle(handle);
    return peak;
#else
    Q_UNUSED(pid);
    return -1;
#endif
}

QNetworkReply* getRequest(QNetworkAccessManager& nam, const QUrl& url, int timeoutMs)
{
    QNetworkRequest request(url);
    request.setTransferTimeout(timeoutMs);
    return nam.get(request);
}

bool waitHealthy(QNetworkAccessManager& nam, const QUrl& base, QProcess& proc, int timeoutMs)
{
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeoutMs) {
        if (proc.state() == QProcess::NotRunning)
            return false;
        QNetworkReply* reply = getRequest(nam, base.resolved(QUrl(QStringLiteral("/health"))), 2000);
        QEventLoop loop;
        QObject::connect(reply, &QNetworkReply::finished, &loop, &QEventLoop::quit);
        QTimer::singleShot(2500, &loop, &QEventLoop::quit);
        loop.exec();
        const int status = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        reply->deleteLater();
        if (status == 200)
            return true;
        QEventLoop pause;
        QTimer::singleShot(300, &pause, &QEventLoop::quit);
        pause.exec();
    }
    return false;
}

QJsonObject postCompletion(QNetworkAccessManager& nam, const QUrl& base, const QString& prompt,
                           int nPredict, int timeoutMs, QString* error)
{
    QNetworkRequest request(base.resolved(QUrl(QStringLiteral("/completion"))));
    request.setHeader(QNetworkRequest::ContentTypeHeader, QStringLiteral("application/json"));
    request.setTransferTimeout(timeoutMs);
    QJsonObject body;
    body[QStringLiteral("prompt")] = prompt;
    body[QStringLiteral("n_predict")] = nPredict;
    body[QStringLiteral("temperature")] = 0;
    body[QStringLiteral("stream")] = false;
    QNetworkReply* reply = nam.post(request, QJsonDocument(body).toJson(QJsonDocument::Compact));
    QEventLoop loop;
    QObject::connect(reply, &QNetworkReply::finished, &loop, &QEventLoop::quit);
    QTimer::singleShot(timeoutMs, &loop, &QEventLoop::quit);
    loop.exec();
    const QByteArray payload = reply->readAll();
    const int status = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
    const QString netError = reply->error() == QNetworkReply::NoError ? QString() : reply->errorString();
    reply->deleteLater();
    if (status != 200 || !netError.isEmpty()) {
        if (error)
            *error = netError.isEmpty() ? QStringLiteral("HTTP %1").arg(status) : netError;
        return {};
    }
    const QJsonDocument doc = QJsonDocument::fromJson(payload);
    if (!doc.isObject()) {
        if (error)
            *error = QStringLiteral("Invalid completion response");
        return {};
    }
    return doc.object();
}

} // namespace

QVector<BackendResult> BackendBench::compare(const QString& rootDir, const QString& modelId,
                                             const QStringList& backends, const QString& prompt,
                                             int nPredict, int timeoutMs)
{
    QVector<BackendResult> results;
    const ModelRecord record = ModelLibrary::find(rootDir, modelId);
    const QString server = QDir(rootDir).filePath(QStringLiteral("llama-server.exe"));
    for (const QString& backend : backends) {
        BackendResult r;
        r.backend = backend;
        if (!record.available) {
            r.error = QStringLiteral("Model unavailable: ") + (record.availabilityReason.isEmpty()
                                                               ? modelId
                                                               : record.availabilityReason);
            results.append(r);
            continue;
        }
        if (!QFileInfo::exists(server)) {
            r.error = QStringLiteral("llama-server.exe not found in ") + rootDir;
            results.append(r);
            continue;
        }
        const quint16 port = freePort();
        if (port == 0) {
            r.error = QStringLiteral("No free loopback port");
            results.append(r);
            continue;
        }
        const int ngl = backend == QLatin1String("cpu") ? 0 : 999;
        QStringList args = {
            QStringLiteral("--model"), record.path,
            QStringLiteral("--host"), QStringLiteral("127.0.0.1"),
            QStringLiteral("--port"), QString::number(port),
            QStringLiteral("--ctx-size"), QString::number(record.contextSize > 0 ? record.contextSize : 8192),
            QStringLiteral("--gpu-layers"), QString::number(ngl),
            QStringLiteral("--threads"), QString::number(record.threads > 0 ? record.threads : 4),
            QStringLiteral("--no-webui"),
        };
        QProcess proc;
        proc.setProgram(server);
        proc.setArguments(args);
        proc.setWorkingDirectory(rootDir);
        proc.setStandardOutputFile(QProcess::nullDevice());
        proc.setStandardErrorFile(QProcess::nullDevice());
        proc.start();
        if (!proc.waitForStarted(10000)) {
            r.error = QStringLiteral("Cannot start llama-server");
            results.append(r);
            continue;
        }
        QNetworkAccessManager nam;
        const QUrl base(QStringLiteral("http://127.0.0.1:%1").arg(port));
        const bool healthy = waitHealthy(nam, base, proc, timeoutMs);
        if (!healthy) {
            r.error = proc.state() == QProcess::NotRunning
                ? QStringLiteral("llama-server exited before becoming ready")
                : QStringLiteral("llama-server did not become ready");
            if (backend != QLatin1String("cpu"))
                r.error += QStringLiteral("; CPU recovery path available");
            proc.kill();
            proc.waitForFinished(5000);
            results.append(r);
            continue;
        }
        QString error;
        const QJsonObject response = postCompletion(nam, base, prompt, nPredict, timeoutMs, &error);
        r.peakMemoryBytes = peakWorkingSet(proc.processId());
        proc.kill();
        proc.waitForFinished(5000);
        if (!error.isEmpty()) {
            r.error = error;
            results.append(r);
            continue;
        }
        const QJsonObject timings = response.value(QStringLiteral("timings")).toObject();
        if (timings.contains(QStringLiteral("prompt_ms")))
            r.firstTokenMs = timings.value(QStringLiteral("prompt_ms")).toDouble();
        if (timings.contains(QStringLiteral("predicted_per_second")))
            r.tokensPerSecond = timings.value(QStringLiteral("predicted_per_second")).toDouble();
        r.telemetryKnown = r.firstTokenMs >= 0.0 || r.tokensPerSecond >= 0.0 || r.peakMemoryBytes >= 0;
        r.ok = true;
        results.append(r);
    }
    return results;
}
