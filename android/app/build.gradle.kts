import java.net.URI

plugins {
    id("com.android.application")
}

val debugApiUrl = providers.gradleProperty("helpflareDebugApiUrl")
    .orElse("https://helpflare.onrender.com")
    .get()
    .trimEnd('/')
val releaseApiUrl = providers.gradleProperty("helpflareReleaseApiUrl")
    .orElse("https://helpflare.onrender.com")
    .get()
    .trimEnd('/')

fun quotedBuildConfig(value: String) = "\"${value.replace("\\", "\\\\").replace("\"", "\\\"")}\""

val verifyReleaseApiUrl = tasks.register("verifyReleaseApiUrl") {
    doLast {
        val uri = runCatching { URI(releaseApiUrl) }.getOrNull()
        if (releaseApiUrl.isBlank() || uri?.scheme != "https" || uri.host.isNullOrBlank()) {
            throw GradleException("Set -PhelpflareReleaseApiUrl to the deployed HTTPS HelpFlare API before building a release.")
        }
    }
}

tasks.matching { it.name == "preReleaseBuild" }.configureEach {
    dependsOn(verifyReleaseApiUrl)
}

android {
    namespace = "com.helpflare.app"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.helpflare.app"
        minSdk = 24
        targetSdk = 35
        versionCode = 2
        versionName = "0.1.1"
        buildConfigField("String", "API_BASE_URL", quotedBuildConfig(debugApiUrl))
    }

    buildFeatures {
        buildConfig = true
    }

    buildTypes {
        getByName("debug") {
            buildConfigField("String", "API_BASE_URL", quotedBuildConfig(debugApiUrl))
            manifestPlaceholders["cleartextTraffic"] = "false"
        }
        getByName("release") {
            buildConfigField("String", "API_BASE_URL", quotedBuildConfig(releaseApiUrl))
            manifestPlaceholders["cleartextTraffic"] = "false"
        }
    }
}
