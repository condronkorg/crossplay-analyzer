import AuthenticationServices
import WebKit

/// Shows the bundled web files and answers the calls that apps/shared/app.js makes.
final class MainViewController: UIViewController {
    private struct Failure: Error {
        let code: String
        let message: String
    }

    private(set) var web: WKWebView!
    private var googleSignIn: ASWebAuthenticationSession?

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(named: "Paper")
        let configuration = WKWebViewConfiguration()
        configuration.setURLSchemeHandler(BundledFiles(), forURLScheme: BundledFiles.scheme)
        configuration.userContentController.add(MessageReceiver(self), name: "crosscheck")
        web = WKWebView(frame: .zero, configuration: configuration)
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.navigationDelegate = self
        web.uiDelegate = self
        web.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(web)
        NSLayoutConstraint.activate([
            web.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            web.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor),
            web.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor),
            web.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor),
        ])
        web.load(URLRequest(url: BundledFiles.home))
    }

    private var barStyle = UIStatusBarStyle.darkContent
    override var preferredStatusBarStyle: UIStatusBarStyle { barStyle }

    fileprivate func receive(_ text: String) {
        guard let message = try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any],
              let id = message["id"] as? Int, let name = message["name"] as? String,
              let args = message["args"] as? [String: Any] else { return }
        Task {
            do { settle(id, true, try await run(name, args)) }
            catch let failure as Failure { settle(id, false, ["code": failure.code, "message": failure.message]) }
            catch { settle(id, false, ["code": "offline", "message": "Could not connect. Check your internet connection."]) }
        }
    }

    private func settle(_ id: Int, _ ok: Bool, _ value: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: value) else { return }
        web.evaluateJavaScript("window.CrosscheckBridge && CrosscheckBridge.settle(\(id), \(ok), \(String(decoding: data, as: UTF8.self)))")
    }

    private func run(_ name: String, _ args: [String: Any]) async throws -> [String: Any] {
        switch name {
        case "nyt.status":
            return ["connected": await Nyt.connected()]
        case "nyt.signIn":
            return ["connected": await signInToNyt(args["url"] as? String ?? "")]
        case "nyt.signOut":
            await Nyt.forget()
        case "nyt.get":
            let response = try await Nyt.get(args["path"] as? String ?? "")
            return ["status": response.status, "body": response.body]
        case "web.request":
            let response = try await websiteRequest(args)
            return ["status": response.status, "body": response.body]
        case "auth.open":
            return ["url": try await signInWithGoogle(args["url"] as? String ?? "")]
        case "app.copy":
            UIPasteboard.general.string = args["text"] as? String
        case "app.background":
            setBackground(args["color"] as? String ?? "")
        case "app.keepAwake":
            UIDevice.current.isBatteryMonitoringEnabled = true
            let charging = [.charging, .full].contains(UIDevice.current.batteryState)
            UIApplication.shared.isIdleTimerDisabled = charging && args["on"] as? Bool == true
        default:
            throw Failure(code: "unknown", message: "This app version cannot do that. Update the app.")
        }
        return [:]
    }

    private func signInToNyt(_ address: String) async -> Bool {
        guard presentedViewController == nil, let url = URL(string: address) else { return await Nyt.connected() }
        return await withCheckedContinuation { continuation in
            let page = NytSignInViewController(address: url) { [weak self] connected in
                self?.dismiss(animated: true)
                continuation.resume(returning: connected)
            }
            present(UINavigationController(rootViewController: page), animated: true)
        }
    }

    private func websiteRequest(_ args: [String: Any]) async throws -> Nyt.Response {
        guard let origin = args["origin"] as? String, origin.hasPrefix("https://"),
              let path = args["path"] as? String, path.hasPrefix("/api/crossplay/"),
              let method = args["method"] as? String, var headers = args["headers"] as? [String: String] else {
            throw Failure(code: "invalid", message: "The app sent an invalid request.")
        }
        headers["Origin"] = origin
        var body = args["body"] as? String
        if args["nytSession"] as? Bool == true, let text = body,
           var values = try JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any] {
            values["nyt_s"] = await Nyt.session()
            body = String(decoding: try JSONSerialization.data(withJSONObject: values), as: UTF8.self)
        }
        return try await Nyt.send(method, origin + path, headers: headers, body: body)
    }

    private func signInWithGoogle(_ address: String) async throws -> String {
        let closed = Failure(code: "cancelled", message: "Google sign-in was closed before it finished.")
        guard let url = URL(string: address) else { throw closed }
        return try await withCheckedThrowingContinuation { continuation in
            let session = ASWebAuthenticationSession(url: url, callbackURLScheme: "crosscheck") { result, _ in
                if let result { continuation.resume(returning: result.absoluteString) }
                else { continuation.resume(throwing: closed) }
            }
            session.presentationContextProvider = self
            googleSignIn = session
            session.start()
        }
    }

    private func setBackground(_ color: String) {
        let parts = color.split { !$0.isNumber }.compactMap { Double($0) }
        guard parts.count == 3 else { return }
        view.backgroundColor = UIColor(red: parts[0] / 255, green: parts[1] / 255, blue: parts[2] / 255, alpha: 1)
        let light = (0.299 * parts[0] + 0.587 * parts[1] + 0.114 * parts[2]) / 255 > 0.5
        barStyle = light ? .darkContent : .lightContent
        setNeedsStatusBarAppearanceUpdate()
    }
}

extension MainViewController: WKNavigationDelegate, WKUIDelegate, ASWebAuthenticationPresentationContextProviding {
    // The bridge is only for the bundled files: every other page opens in the browser.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let url = action.request.url, url.scheme != BundledFiles.scheme, url.scheme != "about" else { return .allow }
        await UIApplication.shared.open(url)
        return .cancel
    }

    // iOS can stop the page's process to free memory. Start the page again instead of showing an empty screen.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.load(URLRequest(url: BundledFiles.home)) }

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor { view.window! }
}

/// WebKit keeps its message handler forever, so this one holds the view controller weakly.
private final class MessageReceiver: NSObject, WKScriptMessageHandler {
    private weak var owner: MainViewController?

    init(_ owner: MainViewController) { self.owner = owner }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let text = message.body as? String else { return }
        owner?.receive(text)
    }
}
