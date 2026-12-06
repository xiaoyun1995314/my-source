import SwiftUI
import UIKit
import WebKit

private enum XinyunPage: String, CaseIterable {
    case home = "软件首页"
    case admin = "管理后台"

    var url: URL {
        switch self {
        case .home:
            return URL(string: "https://xiaoyun1995314.github.io/my-source/index.html")!
        case .admin:
            return URL(string: "https://xiaoyun1995314.github.io/my-source/admin.html")!
        }
    }

    var symbol: String {
        switch self {
        case .home: return "square.grid.2x2"
        case .admin: return "slider.horizontal.3"
        }
    }
}

struct ContentView: View {
    var body: some View {
        ZStack {
            Color(red: 7.0/255.0, green: 11.0/255.0, blue: 24.0/255.0)
                .ignoresSafeArea()

            WebsiteView(url: URL(string: "https://xiaoyun1995314.github.io/my-source/index.html")!)
                .ignoresSafeArea(.all)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .ignoresSafeArea(.all)
        .preferredColorScheme(.dark)
    }
}

private struct WebsiteView: UIViewRepresentable {
    let url: URL
    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = context.coordinator
        webView.allowsBackForwardNavigationGestures = true
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        webView.scrollView.contentInset = .zero
        webView.scrollView.scrollIndicatorInsets = .zero
        webView.scrollView.alwaysBounceVertical = true

        let refreshControl = UIRefreshControl()
        refreshControl.tintColor = .white
        refreshControl.addTarget(context.coordinator, action: #selector(Coordinator.refresh(_:)), for: .valueChanged)
        webView.scrollView.refreshControl = refreshControl
        context.coordinator.webView = webView
        webView.backgroundColor = UIColor(red: 7.0/255.0, green: 11.0/255.0, blue: 24.0/255.0, alpha: 1)
        webView.scrollView.backgroundColor = UIColor(red: 7.0/255.0, green: 11.0/255.0, blue: 24.0/255.0, alpha: 1)
        webView.load(URLRequest(url: url, cachePolicy: .useProtocolCachePolicy, timeoutInterval: 30))
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        context.coordinator.homeHost = url.host
    }

    func makeCoordinator() -> Coordinator {
        Coordinator(homeHost: url.host)
    }

    final class Coordinator: NSObject, WKNavigationDelegate {
        var homeHost: String?
        weak var webView: WKWebView?

        init(homeHost: String?) {
            self.homeHost = homeHost
        }

        @objc func refresh(_ sender: UIRefreshControl) {
            guard let webView else {
                sender.endRefreshing()
                return
            }
            webView.reload()
        }

        func webView(_ webView: WKWebView,
                     decidePolicyFor navigationAction: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let target = navigationAction.request.url else {
                decisionHandler(.allow)
                return
            }

            let scheme = target.scheme?.lowercased() ?? ""
            guard scheme == "http" || scheme == "https" else {
                decisionHandler(.cancel)
                UIApplication.shared.open(target)
                return
            }

            let isExternal = target.host?.lowercased() != homeHost?.lowercased()
            let ext = target.pathExtension.lowercased()
            let isDownload = ["ipa", "zip", "deb", "mobileconfig"].contains(ext)

            if navigationAction.navigationType == .linkActivated && (isExternal || isDownload || navigationAction.targetFrame == nil) {
                decisionHandler(.cancel)
                UIApplication.shared.open(target)
            } else {
                decisionHandler(.allow)
            }
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            webView.scrollView.refreshControl?.endRefreshing()
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            webView.scrollView.refreshControl?.endRefreshing()
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            webView.scrollView.refreshControl?.endRefreshing()
        }

        func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                     for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let url = navigationAction.request.url {
                UIApplication.shared.open(url)
            }
            return nil
        }
    }
}
