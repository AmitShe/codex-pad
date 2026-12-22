import AppKit
import CoreGraphics
import WebKit

/// A question may be answered from the hardware while another application is active.
/// This panel also supports text entry when the user explicitly clicks it.
final class QuestionPanel: NSPanel {
  override var canBecomeKey: Bool { true }
  override var canBecomeMain: Bool { false }

  init() {
    super.init(
      contentRect: NSRect(x: 0, y: 0, width: 590, height: 390),
      styleMask: [.titled, .closable, .utilityWindow, .nonactivatingPanel, .resizable],
      backing: .buffered, defer: true)
    title = "Codex Pad"
    isReleasedWhenClosed = false
    isFloatingPanel = true
    hidesOnDeactivate = false
    becomesKeyOnlyIfNeeded = false
    level = .statusBar
    minSize = NSSize(width: 440, height: 260)
    var behavior: NSWindow.CollectionBehavior = [
      .canJoinAllSpaces, .fullScreenAuxiliary, .fullScreenDisallowsTiling, .ignoresCycle,
    ]
    if #available(macOS 13.0, *) {
      behavior.insert(.canJoinAllApplications)
    }
    collectionBehavior = behavior
  }
}

final class Delegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate,
  WKUIDelegate, NSMenuDelegate
{
  private var window: NSWindow!
  private var questionPanel: QuestionPanel!
  private var web: WKWebView!
  private var displayMenu: NSMenu!
  private var questionDisplayID: CGDirectDisplayID?
  private var placementDiagnostics: [String: Any] = [:]
  private var process: Process?
  private var pendingOutput = ""
  private var endpoint: URL?
  private var token = ""
  private var timer: Timer?
  private var attention: String?
  private var dashboardWasVisible = true
  private var spaceObserver: NSObjectProtocol?
  private var requestedQuestionHeight: CGFloat = 390
  private var quitting = false
  private var polling = false
  private var language = "he"

  private func localize(_ he: String, _ en: String) -> String {
    language == "en" ? en : he
  }

  private func installMenu() {
    let menu = NSMenu()
    let item = NSMenuItem()
    menu.addItem(item)
    let commands = NSMenu()
    commands.addItem(
      withTitle: localize("סגור את Codex Pad", "Quit Codex Pad"),
      action: #selector(NSApplication.terminate(_:)),
      keyEquivalent: "q")
    item.submenu = commands
    let edit = NSMenuItem()
    menu.addItem(edit)
    let em = NSMenu(title: localize("עריכה", "Edit"))
    em.addItem(
      withTitle: localize("גזור", "Cut"), action: #selector(NSText.cut(_:)), keyEquivalent: "x")
    em.addItem(
      withTitle: localize("העתק", "Copy"), action: #selector(NSText.copy(_:)), keyEquivalent: "c")
    em.addItem(
      withTitle: localize("הדבק", "Paste"), action: #selector(NSText.paste(_:)), keyEquivalent: "v")
    em.addItem(
      withTitle: localize("בחר הכל", "Select All"), action: #selector(NSText.selectAll(_:)),
      keyEquivalent: "a")
    edit.submenu = em
    let displays = NSMenuItem()
    menu.addItem(displays)
    displayMenu = NSMenu(title: localize("מסך השאלות", "Question Display"))
    displayMenu.delegate = self
    displays.submenu = displayMenu
    refreshDisplayMenu()
    NSApp.mainMenu = menu
  }

  func applicationDidFinishLaunching(_ notification: Notification) {
    let settingsPath = FileManager.default.homeDirectoryForCurrentUser
      .appendingPathComponent("Library/Application Support/CodexPad/settings.json")
    if let data = try? Data(contentsOf: settingsPath),
      let settings = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
      settings["language"] as? String == "en"
    {
      language = "en"
    }
    installMenu()
    let config = WKWebViewConfiguration()
    config.userContentController.add(self, name: "pad")
    web = WKWebView(frame: .zero, configuration: config)
    web.navigationDelegate = self
    web.uiDelegate = self
    window = NSWindow(
      contentRect: NSRect(x: 0, y: 0, width: 670, height: 480),
      styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false
    )
    window.title = "Codex Pad"
    window.isReleasedWhenClosed = false
    window.minSize = NSSize(width: 480, height: 340)
    window.contentView = web
    questionPanel = QuestionPanel()
    spaceObserver = NSWorkspace.shared.notificationCenter.addObserver(
      forName: NSWorkspace.activeSpaceDidChangeNotification, object: nil, queue: .main
    ) { [weak self] _ in
      guard let self = self, self.attention != nil, self.questionPanel.isVisible else { return }
      self.resizeQuestion(to: self.requestedQuestionHeight, center: true)
      self.questionPanel.orderFrontRegardless()
    }
    window.center()
    window.makeKeyAndOrderFront(nil)
    NSApp.activate(ignoringOtherApps: true)
    web.loadHTMLString(
      "<body style='font: -apple-system-body; padding:30px'>\(localize("מתחבר ל־Codex Pad…", "Connecting to Codex Pad…"))</body>",
      baseURL: nil)
    start()
  }

  private func start() {
    guard let resources = Bundle.main.resourceURL else { return }
    let child = Process()
    let pipe = Pipe()
    child.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
    child.arguments = [resources.appendingPathComponent("server.py").path]
    child.currentDirectoryURL = resources
    var env = ProcessInfo.processInfo.environment
    env["PYTHONPATH"] = resources.appendingPathComponent("python-packages").path
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    child.environment = env
    child.standardOutput = pipe
    child.standardError = pipe
    pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
      let data = handle.availableData
      if data.isEmpty {
        handle.readabilityHandler = nil
        return
      }
      let text = String(decoding: data, as: UTF8.self)
      DispatchQueue.main.async { self?.output(text) }
    }
    child.terminationHandler = { [weak self] _ in
      DispatchQueue.main.async {
        if let self = self, !self.quitting {
          self.showError(
            self.localize(
              "הבקר המקומי נעצר. סגור ופתח מחדש את Codex Pad.",
              "The local controller stopped. Quit and reopen Codex Pad."))
        }
      }
    }
    do {
      try child.run()
      process = child
    } catch { showError(error.localizedDescription) }
  }

  private func output(_ data: String) {
    pendingOutput = String((pendingOutput + data).suffix(8192))
    guard endpoint == nil,
      let line = pendingOutput.split(separator: "\n").first(where: { $0.hasPrefix("READY ") }),
      let url = URL(string: String(line.dropFirst(6))), let secret = url.fragment,
      url.host == "127.0.0.1", url.port == 8767
    else { return }
    token = secret
    endpoint = URL(string: "http://127.0.0.1:8767/api/state")
    web.load(URLRequest(url: url))
    pendingOutput = ""
    timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in
      self?.poll()
    }
  }

  private func poll() {
    guard !polling, let endpoint = endpoint else { return }
    polling = true
    var request = URLRequest(url: endpoint)
    request.setValue(token, forHTTPHeaderField: "X-Pad-Token")
    request.timeoutInterval = 2
    URLSession.shared.dataTask(with: request) { [weak self] data, _, _ in
      let state = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
      DispatchQueue.main.async {
        guard let self = self else { return }
        self.polling = false
        if let state = state {
          if let settings = state["settings"] as? [String: Any],
            let language = settings["language"] as? String, language != self.language
          {
            self.language = language
            self.installMenu()
          }
          let question = state["question"] as? [String: Any]
          let observed = (state["observed_questions"] as? [[String: Any]])?.first
          self.applyAttention(question?["id"] as? String ?? observed?["id"] as? String)
        }
      }
    }.resume()
  }

  private func applyAttention(_ id: String?) {
    guard id != attention else { return }
    let wasQuestion = attention != nil
    attention = id
    if id != nil {
      let targetScreen = preferredQuestionScreen()
      if !wasQuestion {
        dashboardWasVisible = window.isVisible && !window.isMiniaturized
        // Leave the dashboard in its own Space. Reuse its web view for the one visible question.
        window.orderOut(nil)
        window.contentView = nil
        questionPanel.contentView = web
      }
      resizeQuestion(to: requestedQuestionHeight, center: true, targetScreen: targetScreen)
      // Do not activate Codex Pad or switch the user away from a full-screen Space.
      questionPanel.orderFrontRegardless()
      recordPlacement()
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { [weak self] in
        guard let self = self, self.attention == id else { return }
        self.recordPlacement()
      }
    } else {
      questionPanel.orderOut(nil)
      questionPanel.contentView = nil
      window.contentView = web
      requestedQuestionHeight = 390
      questionDisplayID = nil
      if dashboardWasVisible {
        // Ordering a normal window without activating its app does not take over the active Space.
        window.orderFront(nil)
      }
    }
  }

  private func displayID(_ screen: NSScreen?) -> CGDirectDisplayID? {
    (screen?.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value
  }

  private func screenWithID(_ id: CGDirectDisplayID?) -> NSScreen? {
    guard let id = id else { return nil }
    return NSScreen.screens.first { displayID($0) == id }
  }

  private var pinnedDisplayID: CGDirectDisplayID? {
    (UserDefaults.standard.object(forKey: "questionDisplayID") as? NSNumber)?.uint32Value
  }

  func menuNeedsUpdate(_ menu: NSMenu) {
    if menu === displayMenu { refreshDisplayMenu() }
  }

  private func refreshDisplayMenu() {
    displayMenu.removeAllItems()
    let pinned = screenWithID(pinnedDisplayID)
    let automatic = NSMenuItem(
      title: localize("אוטומטי — המסך הפעיל", "Automatic — active display"),
      action: #selector(selectDisplay(_:)), keyEquivalent: "")
    automatic.target = self
    automatic.state = pinned == nil ? .on : .off
    displayMenu.addItem(automatic)
    displayMenu.addItem(.separator())
    for (index, screen) in NSScreen.screens.enumerated() {
      guard let id = displayID(screen) else { continue }
      let item = NSMenuItem(
        title: "\(index + 1) · \(screen.localizedName)", action: #selector(selectDisplay(_:)),
        keyEquivalent: "")
      item.target = self
      item.representedObject = NSNumber(value: id)
      item.state = displayID(pinned) == id ? .on : .off
      displayMenu.addItem(item)
    }
  }

  @objc private func selectDisplay(_ sender: NSMenuItem) {
    if let value = sender.representedObject as? NSNumber {
      UserDefaults.standard.set(value, forKey: "questionDisplayID")
    } else {
      UserDefaults.standard.removeObject(forKey: "questionDisplayID")
    }
    refreshDisplayMenu()
    if attention != nil {
      resizeQuestion(to: requestedQuestionHeight, center: true)
      questionPanel.orderFrontRegardless()
      recordPlacement()
    }
  }

  /// Match the frontmost application's windows to displays and prefer the screen
  /// with keyboard focus when the application has windows on multiple monitors.
  /// Window geometry and process IDs alone are used, never screen contents.
  private func preferredQuestionScreen() -> NSScreen? {
    let focused = NSScreen.main
    let pointer = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) }
    var candidates: [NSScreen] = []
    if let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier,
      let windows = CGWindowListCopyWindowInfo(
        [.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
        as? [[String: Any]]
    {
      for entry in windows {
        guard (entry[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid,
          (entry[kCGWindowLayer as String] as? NSNumber)?.intValue == 0,
          let bounds = entry[kCGWindowBounds as String] as? [String: Any],
          let rectangle = CGRect(dictionaryRepresentation: bounds as CFDictionary),
          rectangle.width >= 100, rectangle.height >= 80
        else { continue }
        let displays = NSScreen.screens.compactMap { screen -> (NSScreen, CGFloat)? in
          guard
            let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")]
              as? NSNumber
          else { return nil }
          let overlap = CGDisplayBounds(number.uint32Value).intersection(rectangle)
          guard !overlap.isNull, overlap.width > 0, overlap.height > 0 else { return nil }
          return (screen, overlap.width * overlap.height)
        }
        if let screen = displays.max(by: { $0.1 < $1.1 })?.0,
          !candidates.contains(where: { displayID($0) == displayID(screen) })
        {
          candidates.append(screen)
        }
      }
    }
    let matchingFocus = candidates.first { displayID($0) == displayID(focused) }
    let selected =
      screenWithID(pinnedDisplayID) ?? matchingFocus ?? candidates.first ?? focused ?? pointer
    placementDiagnostics = [
      "frontmostApplication": NSWorkspace.shared.frontmostApplication?.bundleIdentifier
        ?? "unknown",
      "focusedDisplay": focused?.localizedName ?? "unknown",
      "pointerDisplay": pointer?.localizedName ?? "unknown",
      "candidateDisplays": candidates.map { $0.localizedName },
      "selectedDisplay": selected?.localizedName ?? "unknown",
      "selectedDisplayID": displayID(selected) ?? 0,
      "displays": NSScreen.screens.map {
        ["name": $0.localizedName, "bounds": NSStringFromRect($0.frame)]
      },
    ]
    return selected
  }

  private func recordPlacement() {
    var report = placementDiagnostics
    report["actualDisplay"] = questionPanel.screen?.localizedName ?? "unknown"
    report["actualWindowBounds"] = NSStringFromRect(questionPanel.frame)
    report["visible"] = questionPanel.isVisible
    report["onActiveSpace"] = questionPanel.isOnActiveSpace
    guard let data = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted])
    else { return }
    let path = FileManager.default.homeDirectoryForCurrentUser
      .appendingPathComponent("Library/Application Support/CodexPad/fullscreen-placement.json")
    try? data.write(to: path, options: .atomic)
  }

  private func resizeQuestion(
    to contentHeight: CGFloat, center: Bool = false, targetScreen: NSScreen? = nil
  ) {
    guard contentHeight.isFinite && contentHeight > 0 else { return }
    requestedQuestionHeight = contentHeight
    guard attention != nil else { return }
    let preferredScreen =
      center ? targetScreen ?? preferredQuestionScreen() : screenWithID(questionDisplayID)
    guard let screen = preferredScreen ?? NSScreen.main else { return }
    questionDisplayID = displayID(screen)
    let visible = screen.visibleFrame
    let width = min(CGFloat(590), visible.width - 48)
    let height = min(max(contentHeight + 2, 260), visible.height - 80)
    let old = questionPanel.frame
    let rectangle = questionPanel.frameRect(
      forContentRect: NSRect(x: 0, y: 0, width: width, height: height))
    let midX = center ? visible.midX : old.midX
    let top = center ? visible.midY + rectangle.height / 2 : old.maxY
    let x = max(visible.minX, min(midX - rectangle.width / 2, visible.maxX - rectangle.width))
    let y = max(visible.minY, min(top - rectangle.height, visible.maxY - rectangle.height))
    questionPanel.setFrame(
      NSRect(x: x, y: y, width: rectangle.width, height: rectangle.height), display: true)
  }

  private func showError(_ message: String) {
    let safe = message.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(
      of: "<", with: "&lt;"
    ).replacingOccurrences(of: ">", with: "&gt;")
    web.loadHTMLString(
      "<body style='font: -apple-system-body; padding:30px'><h2>Codex Pad</h2><p>\(safe)</p></body>",
      baseURL: nil)
  }

  func userContentController(
    _ userContentController: WKUserContentController, didReceive message: WKScriptMessage
  ) {
    guard let m = message.body as? [String: Any], let kind = m["kind"] as? String,
      let value = m["value"] as? String
    else { return }
    if kind == "openThread", UUID(uuidString: value) != nil,
      let url = URL(string: "codex://threads/\(value)")
    {
      NSWorkspace.shared.open(url)
    }
    if kind == "attention" { applyAttention(value.isEmpty ? nil : value) }
    if kind == "resizeQuestion", let height = Double(value) {
      resizeQuestion(to: CGFloat(height))
    }
  }

  func webView(
    _ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
    decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
  ) {
    let url = navigationAction.request.url
    decisionHandler(
      url?.scheme == "about" || (url?.host == "127.0.0.1" && url?.port == 8767) ? .allow : .cancel)
  }
  func webView(
    _ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
    initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void
  ) {
    let alert = NSAlert()
    alert.messageText = message
    alert.addButton(withTitle: localize("אישור", "Confirm"))
    alert.addButton(withTitle: localize("ביטול", "Cancel"))
    completionHandler(alert.runModal() == .alertFirstButtonReturn)
  }
  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool
  {
    if attention != nil {
      resizeQuestion(to: requestedQuestionHeight, center: true)
      questionPanel.makeKeyAndOrderFront(nil)
    } else {
      window.makeKeyAndOrderFront(nil)
    }
    return true
  }
  func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
  func applicationWillTerminate(_ notification: Notification) {
    quitting = true
    timer?.invalidate()
    if let spaceObserver = spaceObserver {
      NSWorkspace.shared.notificationCenter.removeObserver(spaceObserver)
    }
    if let child = process, child.isRunning { child.terminate() }
  }
}
let app = NSApplication.shared
let delegate = Delegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
