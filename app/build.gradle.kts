plugins {
    id("com.android.application")
}

// The browser and CSS builder keep the original sources. Android packages
// only the synchronized runtime files, never the source stylesheets.
// Opt-in only: separate app identity and build directory for disposable tests.
val encryptedStorageTest = providers.gradleProperty("astraEncryptedStorageTest").orNull == "true"
val cloudDeviceTest = providers.gradleProperty("astraCloudDeviceTest").orNull == "true"
// Cloud must never run under ordinary Preview or release.
require(!cloudDeviceTest || encryptedStorageTest) { "Cloud tests require isolated encrypted storage test identity" }
if (cloudDeviceTest) layout.buildDirectory.set(layout.projectDirectory.dir("build/cloud-test"))
else if (encryptedStorageTest) layout.buildDirectory.set(layout.projectDirectory.dir("build/storage-test"))
val runtimeAssetManifest = layout.projectDirectory.file("runtime-assets.txt")
val runtimeAssetNames = runtimeAssetManifest.asFile.readLines()
require(runtimeAssetNames.isNotEmpty() &&
    runtimeAssetNames.distinct().size == runtimeAssetNames.size &&
    runtimeAssetNames.all { it.matches(Regex("[A-Za-z0-9][A-Za-z0-9._-]*")) }) {
    "Invalid runtime asset manifest"
}
val webAssetDirectory = layout.projectDirectory.dir("src/main/assets")
val runtimeAssetDirectory = layout.buildDirectory.dir("generated/astra/runtime-assets")
val prepareRuntimeAssets by tasks.registering(Sync::class) {
    inputs.file(runtimeAssetManifest)
    from(webAssetDirectory) {
        include(runtimeAssetNames)
    }
    into(runtimeAssetDirectory)
    doFirst {
        runtimeAssetNames.forEach { name ->
            val source = webAssetDirectory.file(name).asFile
            check(source.isFile && source.length() > 0) { "Missing or empty runtime asset: $name" }
        }
    }
}

android {
    sourceSets.getByName("main").assets.setSrcDirs(listOf(runtimeAssetDirectory))
    // Fault probe implementation exists only in the explicitly isolated debug APK.
    sourceSets.getByName("debug").java.srcDir(if (encryptedStorageTest) "src/storageProbe/java" else "src/storageNormal/java")
    sourceSets.getByName("release").java.srcDir("src/storageNormal/java")
    // Device Run discovers JUnit tests; the existing crash-probe instrumenter is unchanged.
    if (cloudDeviceTest) sourceSets.getByName("androidTest").java.srcDir("src/cloudTest/java")
    namespace = "org.astra.publicapp"
    compileSdk = 37

    defaultConfig {
        // Paquet distinct de l'ancien org.astra.mobile : sa clé privée est introuvable.
        applicationId = "org.astra.publicapp"
        minSdk = 26
        targetSdk = 37
        versionCode = 817
        versionName = "0.8.17"
        manifestPlaceholders["appDisplayName"] = "ASTRA"
        buildConfigField("boolean", "ENCRYPTED_STORAGE_TEST", "false")
        testInstrumentationRunner = if (cloudDeviceTest) "androidx.test.runner.AndroidJUnitRunner"
            else "org.astra.publicapp.StorageDeviceInstrumentation"
    }

    val keystorePath = System.getenv("ASTRA_RELEASE_KEYSTORE")
    signingConfigs {
        getByName("debug") {
            // Publicly known test credential; never use for release distribution.
            storeFile = file("../ci/astra-preview-test-signing.p12")
            storePassword = "astra-preview-TEST-only-2026"
            keyAlias = "astra_preview"
            keyPassword = "astra-preview-TEST-only-2026"
            enableV1Signing = false
            enableV2Signing = true
            enableV3Signing = true
        }
        if (!keystorePath.isNullOrBlank()) {
            create("astraRelease") {
                storeFile = file(keystorePath)
                storePassword = System.getenv("ASTRA_STORE_PASSWORD")
                keyAlias = System.getenv("ASTRA_KEY_ALIAS")
                keyPassword = System.getenv("ASTRA_KEY_PASSWORD")
                enableV1Signing = false // minSdk 26 : tous les appareils acceptent v2+
                enableV2Signing = true
                enableV3Signing = true
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            isShrinkResources = false
            if (!keystorePath.isNullOrBlank()) {
                signingConfig = signingConfigs.getByName("astraRelease")
            }
        }
        debug {
            isDebuggable = true
            applicationIdSuffix = if (encryptedStorageTest) ".preview.storagetest" else ".preview"
            buildConfigField("boolean", "ENCRYPTED_STORAGE_TEST", encryptedStorageTest.toString())
            versionNameSuffix = "-preview"
            manifestPlaceholders["appDisplayName"] = if (encryptedStorageTest) "ASTRA Storage Test" else "ASTRA Preview"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        buildConfig = true
    }
    lint {
        abortOnError = true
    }
}

// All Android variants use the same staged asset directory.
tasks.named("preBuild") {
    dependsOn(prepareRuntimeAssets)
}

dependencies {
    // WebViewAssetLoader pour remplacer file:// par un domaine HTTPS virtuel.
    implementation("androidx.webkit:webkit:1.18.0")
    // JVM-only tests for platform-independent Android shell calculations.
    testImplementation("junit:junit:4.13.2")
    // Only the explicit cloud test APK adds runner dependencies, never the shipped app.
    if (cloudDeviceTest) {
        androidTestImplementation("androidx.test:runner:1.6.2")
        androidTestImplementation("junit:junit:4.13.2")
    }
}

// Resolve all modules in the actual Android release classpath.
tasks.register("exportReleaseDependencies") {
    val report = layout.buildDirectory.file("reports/security/maven-release.tsv")
    doLast {
        val runtime = configurations.getByName("releaseRuntimeClasspath")
        val resolution = runtime.incoming.resolutionResult
        check(resolution.allDependencies.none {
            it is org.gradle.api.artifacts.result.UnresolvedDependencyResult
        }) { "Unresolved release dependency" }
        runtime.incoming.artifacts.artifacts
        val modules = resolution.allComponents.mapNotNull {
            val id = it.id as? org.gradle.api.artifacts.component.ModuleComponentIdentifier
            id?.let { module -> "${module.group}:${module.module}\t${module.version}" }
        }.distinct().sorted()
        check(modules.isNotEmpty()) { "Empty release dependency graph" }
        report.get().asFile.apply {
            parentFile.mkdirs()
            writeText(modules.joinToString("\n", postfix = "\n"))
        }
    }
}
