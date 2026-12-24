import WebKit

/// Requests that use the NYT session. The session lives in the app's cookie store and never reaches a script.
@MainActor
enum Nyt {
    struct Response {
        let status: Int
        let body: String
    }

    static let site = "https://www.nytimes.com"
    // The same client name that the website's server sends.
    private static let userAgent = "Crossplay/7955 CFNetwork Darwin"
    private static let network: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.httpCookieAcceptPolicy = .never
        configuration.timeoutIntervalForRequest = 60
        return URLSession(configuration: configuration, delegate: NoRedirects(), delegateQueue: nil)
    }()

    static var cookies: WKHTTPCookieStore { WKWebsiteDataStore.default().httpCookieStore }

    static func session() async -> String? {
        await cookies.allCookies().first {
            $0.name == "NYT-S" && $0.domain.hasSuffix("nytimes.com") && !$0.value.isEmpty
                && ($0.expiresDate ?? .distantFuture) > Date()
        }?.value.replacingOccurrences(of: "\"", with: "")
    }

    // NYT also gives signed-out visitors a session, so remember whether a player was found behind it.
    static var foundPlayer: Bool {
        get { UserDefaults.standard.bool(forKey: "nytConnected") }
        set { UserDefaults.standard.set(newValue, forKey: "nytConnected") }
    }

    static func connected() async -> Bool {
        guard foundPlayer else { return false }
        return await session() != nil
    }

    static func forget() async {
        foundPlayer = false
        for cookie in await cookies.allCookies() where cookie.domain.hasSuffix("nytimes.com") {
            await cookies.deleteCookie(cookie)
        }
    }

    static func get(_ path: String) async throws -> Response {
        guard path.hasPrefix("/svc/games/") else { throw URLError(.badURL) }
        guard let session = await session() else { return Response(status: 401, body: "") }
        return try await send("GET", site + path, headers: ["Cookie": "NYT-S=" + session, "User-Agent": userAgent])
    }

    /// True when the current session belongs to a signed-in Crossplay player.
    static func hasPlayer() async throws -> Bool {
        let response = try await get("/svc/games/player")
        guard response.status == 200,
              let data = try? JSONSerialization.jsonObject(with: Data(response.body.utf8)) as? [String: Any],
              let player = data["player"] as? [String: Any], let id = player["user_id"], !(id is NSNull) else { return false }
        return !["", "0"].contains("\(id)")
    }

    static func send(_ method: String, _ address: String, headers: [String: String], body: String? = nil) async throws -> Response {
        guard let url = URL(string: address) else { throw URLError(.badURL) }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        for (name, value) in headers { request.setValue(value, forHTTPHeaderField: name) }
        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = Data(body.utf8)
        }
        let (data, response) = try await network.data(for: request)
        return Response(status: (response as? HTTPURLResponse)?.statusCode ?? 0, body: String(decoding: data, as: UTF8.self))
    }
}

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest) async -> URLRequest? { nil }
}
