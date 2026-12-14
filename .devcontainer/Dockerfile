FROM mcr.microsoft.com/devcontainers/base:noble
USER root
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates curl git unzip xz-utils build-essential pkg-config libssl-dev \
    openjdk-17-jdk-headless python3.12 python3.12-venv locales && \
    locale-gen en_US.UTF-8 && rm -rf /var/lib/apt/lists/*
ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
ENV PATH=/opt/node/bin:/opt/gradle/gradle-9.3.1/bin:$JAVA_HOME/bin:$PATH
ENV TZ=UTC LANG=en_US.UTF-8
# The upstream checksum files are fetched over HTTPS and checked before extraction.
RUN test "$(uname -m)" = x86_64 && cd /tmp && \
    curl -fsSLO --retry 3 https://nodejs.org/dist/v24.15.0/node-v24.15.0-linux-x64.tar.xz && \
    curl -fsSLO --retry 3 https://nodejs.org/dist/v24.15.0/SHASUMS256.txt && \
    grep '  node-v24.15.0-linux-x64.tar.xz$' SHASUMS256.txt | sha256sum --check --strict && \
    mkdir -p /opt/node && tar -xJf node-v24.15.0-linux-x64.tar.xz -C /opt/node --strip-components=1 && \
    rm node-v24.15.0-linux-x64.tar.xz SHASUMS256.txt
RUN cd /tmp && curl -fsSLO --retry 3 https://services.gradle.org/distributions/gradle-9.3.1-bin.zip && \
    curl -fsSL --retry 3 https://services.gradle.org/distributions/gradle-9.3.1-bin.zip.sha256 -o gradle.sha256 && \
    printf '%s  gradle-9.3.1-bin.zip\n' "$(cat gradle.sha256)" | sha256sum --check --strict && \
    mkdir -p /opt/gradle && unzip -q gradle-9.3.1-bin.zip -d /opt/gradle && rm gradle-9.3.1-bin.zip gradle.sha256
RUN cd /tmp && curl -fsSL --retry 3 https://dl.google.com/android/repository/commandlinetools-linux-15859902_latest.zip -o android-tools.zip && \
    echo '4e4c464f145a7512b57d088ac6c278c03c9eea610886b35a5e0804e74eedf583  android-tools.zip' | sha256sum --check --strict && \
    unzip -q android-tools.zip -d android-tools && mkdir -p /opt/android-cli && \
    mv android-tools/cmdline-tools /opt/android-cli/latest && rm -rf android-tools.zip android-tools
USER vscode
