package org.astra.publicapp;

/** Platform-independent conversion used by the native safe-area bridge. */
final class SafeAreaPixels {
    private SafeAreaPixels() {}

    static int toCssPixels(int physicalPixels, float density) {
        return (int) Math.ceil(physicalPixels / density);
    }
}
