import XCTest
@testable import Crosscheck

final class AppTests: XCTestCase {
    @MainActor
    func testStorageEngineAndSecureSignInWorkInTheApp() async throws {
        let window = try XCTUnwrap((UIApplication.shared.delegate as? AppDelegate)?.window)
        let main = try XCTUnwrap(window.rootViewController as? MainViewController)
        let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        let script = try String(contentsOf: folder.appendingPathComponent("shared/check-app.js"), encoding: .utf8)
        // A virtual iPhone's first page load can take a while. A script sent earlier would be lost with the empty page.
        var state = ""
        for _ in 0..<120 where !state.hasSuffix("complete") {
            try await Task.sleep(nanoseconds: 1_000_000_000)
            let page = "typeof CrosscheckBridge + ' ' + location.href + ' ' + document.readyState"
            state = (try? await main.web.evaluateJavaScript(page) as? String) ?? "the page did not answer"
            if state.contains("about:blank") { state = "about:blank" }
        }
        print("APP PAGE \(state)")
        // Plain evaluateJavaScript also works on the oldest supported iOS, so the script leaves its answer on the page.
        _ = try await main.web.evaluateJavaScript("""
        window.appCheck = null;
        (async () => { \(script) })().then(value => { window.appCheck = value; }, error => { window.appCheck = 'FAILED ' + error; });
        0
        """)
        var result: String?
        for _ in 0..<180 where result == nil {
            try await Task.sleep(nanoseconds: 1_000_000_000)
            result = try await main.web.evaluateJavaScript("window.appCheck || ''") as? String
            if result == "" { result = nil }
        }
        print("APP CHECK iOS \(UIDevice.current.systemVersion): \(result ?? "no answer")")
        XCTAssertTrue(result?.contains("passed") == true, result ?? "no answer")
    }
}
