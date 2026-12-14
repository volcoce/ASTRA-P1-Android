package org.astra.publicapp;

import org.junit.Test;
import static org.junit.Assert.assertEquals;

public class SafeAreaPixelsTest {
    @Test
    public void preservesZeroInsets() {
        assertEquals(0, SafeAreaPixels.toCssPixels(0, 3f));
    }

    @Test
    public void preservesExactCssPixels() {
        assertEquals(24, SafeAreaPixels.toCssPixels(72, 3f));
        assertEquals(24, SafeAreaPixels.toCssPixels(24, 1f));
    }

    @Test
    public void roundsFractionalInsetsOutward() {
        assertEquals(25, SafeAreaPixels.toCssPixels(73, 3f));
        assertEquals(1, SafeAreaPixels.toCssPixels(1, 2.75f));
        assertEquals(10, SafeAreaPixels.toCssPixels(24, 2.5f));
    }
}
