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
        let result = try await main.web.callAsyncJavaScript(script, arguments: [:], in: nil, contentWorld: .page)
        print("APP CHECK \(result ?? "nothing")")
        XCTAssertTrue((result as? String)?.contains("firstMoveMs") == true)
    }
}
