package org.astra.publicapp;

import org.junit.Test;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public final class NativeUiMessagePolicyTest {
    private static final String HOST = "appassets.androidplatform.net";
    private static final String PAGE = "https://" + HOST + "/assets/index.html";

    private boolean accepts(boolean main, String scheme, String host, int port,
                            String userInfo, String page, String data) {
        return NativeUiMessagePolicy.accepts(main, scheme, host, port, userInfo,
                page, data, HOST, PAGE);
    }

    @Test public void acceptsOnlyRecognizedStylingMessagesFromMainPage() {
        assertTrue(accepts(true, "https", HOST, -1, null, PAGE, "dark"));
        assertTrue(accepts(true, "https", HOST, 443, null, PAGE, "light"));
        assertFalse(accepts(true, "https", HOST, -1, null, PAGE, "read"));
        assertFalse(accepts(true, "https", HOST, -1, null, PAGE, null));
    }

    @Test public void rejectsUntrustedFrameOriginPortOrPage() {
        assertFalse(accepts(false, "https", HOST, -1, null, PAGE, "dark"));
        assertFalse(accepts(true, "http", HOST, -1, null, PAGE, "dark"));
        assertFalse(accepts(true, "https", "example.invalid", -1, null, PAGE, "dark"));
        assertFalse(accepts(true, "https", HOST, 8443, null, PAGE, "dark"));
        assertFalse(accepts(true, "https", HOST, -1, "user", PAGE, "dark"));
        assertFalse(accepts(true, "https", HOST, -1, null, PAGE + "#other", "dark"));
    }
}
