package org.astra.publicapp;

/** Pure decision policy for the restricted Android WebView styling message. */
final class NativeUiMessagePolicy {
    private NativeUiMessagePolicy() {}

    static boolean accepts(boolean mainFrame, String scheme, String host, int port,
                           String userInfo, String currentUrl, String data,
                           String expectedHost, String expectedPage) {
        return mainFrame && "https".equals(scheme) && expectedHost.equals(host)
                && (port == -1 || port == 443) && userInfo == null
                && expectedPage.equals(currentUrl)
                && ("dark".equals(data) || "light".equals(data));
    }
}
