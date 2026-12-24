import WebKit

/// Serves the website's files from inside the app.
final class BundledFiles: NSObject, WKURLSchemeHandler {
    static let scheme = "crosscheck-app"
    static let home = URL(string: scheme + "://localhost/")!

    private static let types = [
        "html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8",
        "json": "application/json", "txt": "text/plain; charset=utf-8", "wasm": "application/wasm",
        "svg": "image/svg+xml", "png": "image/png", "ico": "image/x-icon",
    ]
    private let folder = Bundle.main.resourceURL!.appendingPathComponent("www", isDirectory: true)

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        let url = task.request.url!
        let path = url.path.isEmpty || url.path == "/" ? "/index.html" : url.path
        let file = folder.appendingPathComponent(path).standardizedFileURL
        let data = file.path.hasPrefix(folder.standardizedFileURL.path) ? try? Data(contentsOf: file, options: .mappedIfSafe) : nil
        let headers = [
            "Content-Type": data == nil ? "text/plain" : Self.types[file.pathExtension] ?? "application/octet-stream",
            "Content-Length": String(data?.count ?? 0),
            "Cache-Control": "no-cache",
        ]
        task.didReceive(HTTPURLResponse(url: url, statusCode: data == nil ? 404 : 200, httpVersion: "HTTP/1.1", headerFields: headers)!)
        task.didReceive(data ?? Data())
        task.didFinish()
    }

    // Every answer above is sent before start returns, so there is never anything left to stop.
    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}
