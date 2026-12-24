import XCTest
@testable import Crosscheck

final class AppTests: XCTestCase {
    @MainActor
    func testStorageEngineAndSecureSignInWorkInTheApp() async throws {
        let window = try XCTUnwrap((UIApplication.shared.delegate as? AppDelegate)?.window)
        let main = try XCTUnwrap(window.rootViewController as? MainViewController)
        let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        let script = try String(contentsOf: folder.appendingPathComponent("shared/check-app.js"), encoding: .utf8)
        try await Task.sleep(nanoseconds: 3_000_000_000)
        // Plain evaluateJavaScript also works on the oldest supported iOS, so the script leaves its answer on the page.
        _ = try await main.web.evaluateJavaScript("""
        window.appCheck = null;
        (async () => { \(script) })().then(value => { window.appCheck = value; }, error => { window.appCheck = 'FAILED ' + error; });
        0
        """)
        var result: String?
        for _ in 0..<90 where result == nil {
            try await Task.sleep(nanoseconds: 1_000_000_000)
            result = try await main.web.evaluateJavaScript("window.appCheck || ''") as? String
            if result == "" { result = nil }
        }
        print("APP CHECK iOS \(UIDevice.current.systemVersion): \(result ?? "no answer")")
        XCTAssertTrue(result?.contains("firstMoveMs") == true, result ?? "no answer")
    }
}
