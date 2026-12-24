import WebKit

/// NYT's own sign-in page. It closes by itself as soon as NYT recognizes the player.
final class NytSignInViewController: UIViewController {
    private let address: URL
    private var finish: ((Bool) -> Void)?
    private var checking: Task<Void, Never>?
    private let web = WKWebView()

    init(address: URL, finish: @escaping (Bool) -> Void) {
        self.address = address
        self.finish = finish
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) { fatalError("Not used") }

    override func viewDidLoad() {
        super.viewDidLoad()
        title = "Sign in to NYT"
        view.backgroundColor = .systemBackground
        navigationItem.leftBarButtonItem = UIBarButtonItem(systemItem: .cancel, primaryAction: UIAction { [weak self] _ in self?.end(false) })
        let hint = UILabel()
        hint.text = "Use your email here. Google's button does not work inside apps, but the same email address does."
        hint.font = .preferredFont(forTextStyle: .footnote)
        hint.textColor = .secondaryLabel
        hint.numberOfLines = 0
        let stack = UIStackView(arrangedSubviews: [hint, web])
        stack.axis = .vertical
        stack.spacing = 8
        stack.translatesAutoresizingMaskIntoConstraints = false
        hint.setContentHuggingPriority(.required, for: .vertical)
        view.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 8),
            stack.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor),
            stack.bottomAnchor.constraint(equalTo: view.bottomAnchor),
        ])
        checking = Task { [weak self] in await self?.waitForPlayer() }
    }

    private func waitForPlayer() async {
        if (try? await Nyt.hasPlayer()) == true { return end(true) }
        // Drop an ended session first, or NYT can skip its sign-in form.
        await Nyt.forget()
        web.load(URLRequest(url: address))
        // Ask NYT about each new session cookie once. Signing in replaces the cookie.
        var checked: String?
        while !Task.isCancelled {
            try? await Task.sleep(nanoseconds: 1_000_000_000)
            guard let session = await Nyt.session(), session != checked else { continue }
            guard let found = try? await Nyt.hasPlayer() else { continue }
            if found { return end(true) }
            checked = session
        }
    }

    override func viewDidDisappear(_ animated: Bool) {
        super.viewDidDisappear(animated)
        end(false)
    }

    private func end(_ connected: Bool) {
        guard let finish else { return }
        self.finish = nil
        checking?.cancel()
        if connected { Nyt.foundPlayer = true }
        finish(connected)
    }
}
