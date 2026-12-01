# syntax=docker/dockerfile:1
FROM ubuntu:24.04 AS rover
ARG DEBIAN_FRONTEND=noninteractive
ARG L4T_RELEASE=r39.2
ARG CUDA_TOOLKIT_PKG=cuda-toolkit-13-2
ARG ZED_SDK_MAJOR=5
ARG ZED_SDK_MINOR=5
ARG ZED_SDK_PATCH=0
ARG L4T_MAJOR=39
ARG L4T_MINOR=2
ARG ROS_APT_SOURCE_VERSION=1.3.0

ENV LANG=en_US.UTF-8 \
    TZ=UTC \
    PATH=/usr/local/cuda/bin:${PATH} \
    LD_LIBRARY_PATH=/usr/local/cuda/lib64 \
    NVIDIA_VISIBLE_DEVICES=all \
    NVIDIA_DRIVER_CAPABILITIES=compute,video,utility

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    cmake \
    curl \
    file \
    git \
    gnupg2 \
    less \
    locales \
    lsb-release \
    openssh-client \
    sudo \
    tzdata \
    udev \
    wget \
    zstd && \
    locale-gen en_US.UTF-8 && \
    update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8 && \
    ln -snf /usr/share/zoneinfo/${TZ} /etc/localtime && \
    echo "${TZ}" > /etc/timezone && \
    rm -rf /var/lib/apt/lists/*

RUN wget -q -P /etc/apt/trusted.gpg.d https://repo.download.nvidia.com/jetson/jetson-ota-public.asc && \
    wget -q -P /etc/apt/preferences.d https://repo.download.nvidia.com/jetson/nvidia-repo-pin-600 && \
    echo "deb https://repo.download.nvidia.com/jetson/common ${L4T_RELEASE} main" \
    > /etc/apt/sources.list.d/nvidia-l4t-apt-source.list && \
    apt-get update && apt-get install -y --no-install-recommends \
    "${CUDA_TOOLKIT_PKG}" \
    nvidia-tensorrt \
    nvidia-tensorrt-dev && \
    rm -rf /var/lib/apt/lists/* \
    /etc/apt/sources.list.d/nvidia-l4t-apt-source.list \
    /etc/apt/preferences.d/nvidia-repo-pin-600 \
    /etc/apt/trusted.gpg.d/jetson-ota-public.asc

# -----------------------------------
# Nvidia Jetson
# -----------------------------------

RUN wget -q -P /etc/apt/trusted.gpg.d https://repo.download.nvidia.com/jetson/jetson-ota-public.asc && \
    wget -q -P /etc/apt/preferences.d https://repo.download.nvidia.com/jetson/nvidia-repo-pin-600 && \
    echo "deb https://repo.download.nvidia.com/jetson/common ${L4T_RELEASE} main" \
    > /etc/apt/sources.list.d/nvidia-l4t-apt-source.list && \
    apt-get update && apt-get install -y --no-install-recommends "${CUDA_TOOLKIT_PKG}" && \
    rm -rf /var/lib/apt/lists/* \
    /etc/apt/sources.list.d/nvidia-l4t-apt-source.list \
    /etc/apt/preferences.d/nvidia-repo-pin-600 \
    /etc/apt/trusted.gpg.d/jetson-ota-public.asc

# ------------------------------------
# Zed sdk installer
# ------------------------------------

RUN wget -q --no-check-certificate -O /tmp/ZED_SDK_Linux.run \
    "https://download.stereolabs.com/zedsdk/${ZED_SDK_MAJOR}.${ZED_SDK_MINOR}.${ZED_SDK_PATCH}/l4t${L4T_MAJOR}.${L4T_MINOR}/jetsons" \
    && chmod +x /tmp/ZED_SDK_Linux.run \
    && /tmp/ZED_SDK_Linux.run silent skip_tools skip_drivers skip_cuda \
    && rm -rf /tmp/ZED_SDK_Linux.run /usr/local/zed/resources/* \
    && ln -sf /usr/lib/aarch64-linux-gnu/tegra/libv4l2.so.0 /usr/lib/aarch64-linux-gnu/libv4l2.so \
    && chmod -R a+rX /usr/local/lib/python3.12/dist-packages

# ------------------------------------
# ROS Jazzy apt repository
# ------------------------------------

RUN curl -fsSL -o /tmp/ros2-apt-source.deb \
    "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.noble_all.deb" \
    "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.noble_all.deb" \
    && dpkg -i /tmp/ros2-apt-source.deb \
    && rm /tmp/ros2-apt-source.deb

# ------------------------------------
# ROS packages used at runtime
# ------------------------------------

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-colcon-common-extensions \
    python3-pip \
    python3-rosdep \
    python3-serial \
    ros-jazzy-ros-base \
    ros-jazzy-rosbridge-server \
    ros-jazzy-cv-bridge \
    ros-jazzy-vision-opencv \
    ros-jazzy-vision-msgs \
    && rosdep init \
    && rm -rf /var/lib/apt/lists/*

# ------------------------------------
# Ultralytics YOLO26 (object detection)
# ------------------------------------

# PyTorch build must match CUDA_TOOLKIT_PKG. NumPy stays on the apt 1.x that
# cv_bridge is compiled against.
ARG ULTRALYTICS_VERSION=8.4.208
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cu132
RUN echo "numpy<2" > /tmp/constraints.txt \
    && pip install --no-cache-dir --break-system-packages -c /tmp/constraints.txt \
    --index-url "${TORCH_INDEX_URL}" torch torchvision \
    && pip install --no-cache-dir --break-system-packages -c /tmp/constraints.txt \
    "ultralytics==${ULTRALYTICS_VERSION}" \
    && rm /tmp/constraints.txt

# ------------------------------------
# ZED ROS 2 wrapper (source in src-platform/zed-ros2-wrapper, installed to /opt/zed_ws)
# ------------------------------------

RUN --mount=type=bind,source=src-platform/zed-ros2-wrapper,target=/tmp/zed-ros2-wrapper \
    apt-get update \
    && rosdep update --rosdistro jazzy \
    && rosdep install --from-paths /tmp/zed-ros2-wrapper --ignore-src -r -y --rosdistro jazzy \
    && . /opt/ros/jazzy/setup.sh \
    && colcon --log-base /tmp/zed_log build \
    --base-paths /tmp/zed-ros2-wrapper \
    --build-base /tmp/zed_build \
    --install-base /opt/zed_ws/install \
    --packages-skip zed_debug \
    --cmake-args -DCMAKE_BUILD_TYPE=Release \
    && rm -rf /var/lib/apt/lists/* /root/.ros/rosdep /tmp/zed_build /tmp/zed_log

RUN usermod --login trickfire --home /home/trickfire --move-home ubuntu \
    && groupmod --new-name trickfire ubuntu \
    && usermod -aG video,zed,dialout trickfire \
    && mkdir -p /home/trickfire/trickfire-urc \
    && chown -R trickfire:trickfire /home/trickfire/trickfire-urc \
    && echo "trickfire ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/trickfire \
    && chmod 0440 /etc/sudoers.d/trickfire

USER trickfire
COPY --chown=trickfire:trickfire .devcontainer/trickfire.bashrc /home/trickfire/.bashrc
WORKDIR /home/trickfire/trickfire-urc


# ------------------------------------
# Dev setup
# ------------------------------------

FROM ubuntu:24.04 AS dev
ARG DEBIAN_FRONTEND=noninteractive
ARG ROS_APT_SOURCE_VERSION=1.3.0

ENV LANG=en_US.UTF-8 \
    TZ=UTC

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    clang-format \
    clang-tidy \
    clang-tools \
    clangd \
    cmake \
    curl \
    gdb \
    git \
    git-lfs \
    locales \
    openssh-client \
    pipx \
    procps \
    python3-pip \
    shfmt \
    sudo \
    tzdata \
    unzip \
    && locale-gen en_US.UTF-8 \
    && update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8 \
    && ln -snf /usr/share/zoneinfo/${TZ} /etc/localtime \
    && echo "${TZ}" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

# ------------------------------------
# ROS Jazzy apt repository
# ------------------------------------

RUN curl -fsSL -o /tmp/ros2-apt-source.deb \
    "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.noble_all.deb" \
    "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.noble_all.deb" \
    && dpkg -i /tmp/ros2-apt-source.deb \
    && rm /tmp/ros2-apt-source.deb

# ------------------------------------
# ROS packages used for development
# ------------------------------------

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-colcon-common-extensions \
    python3-rosdep \
    python3-serial \
    ros-jazzy-desktop \
    ros-jazzy-rosbridge-server \
    ros-jazzy-cv-bridge \
    ros-jazzy-vision-opencv \
    ros-jazzy-pinocchio \
    ros-jazzy-coal \
    ros-jazzy-vision-msgs \
    && rosdep init \
    && rm -rf /var/lib/apt/lists/*

RUN PIPX_HOME=/opt/pipx PIPX_BIN_DIR=/usr/local/bin pipx install ruff==0.15.14 \
    && PIPX_HOME=/opt/pipx PIPX_BIN_DIR=/usr/local/bin pipx install pre-commit \
    && chmod -R a+rX /opt/pipx

# ------------------------------------
# Ultralytics YOLO26 (object detection)
# ------------------------------------

# CPU-only PyTorch keeps the dev image small; prod uses the CUDA build.
# NumPy stays on the apt 1.x that cv_bridge is compiled against.
ARG ULTRALYTICS_VERSION=8.4.208
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
RUN echo "numpy<2" > /tmp/constraints.txt \
    && pip install --no-cache-dir --break-system-packages -c /tmp/constraints.txt \
    --index-url "${TORCH_INDEX_URL}" torch torchvision \
    && pip install --no-cache-dir --break-system-packages -c /tmp/constraints.txt \
    "ultralytics==${ULTRALYTICS_VERSION}" \
    && rm /tmp/constraints.txt

# ------------------------------------
# Zenoh bridge to the simulator (see docs/simulation.mdx)
# ------------------------------------

# Must match VERSION in simulation/sim-bridge.sh.
ARG ZENOH_BRIDGE_VERSION=1.10.1
ARG TARGETARCH
RUN case "${TARGETARCH}" in \
    amd64) target=x86_64-unknown-linux-gnu ;; \
    arm64) target=aarch64-unknown-linux-gnu ;; \
    *) echo "unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    amd64) target=x86_64-unknown-linux-gnu ;; \
    arm64) target=aarch64-unknown-linux-gnu ;; \
    *) echo "unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
    && curl -fsSL -o /tmp/zenoh-bridge.zip \
    "https://github.com/eclipse-zenoh/zenoh-plugin-ros2dds/releases/download/${ZENOH_BRIDGE_VERSION}/zenoh-plugin-ros2dds-${ZENOH_BRIDGE_VERSION}-${target}-standalone.zip" \
    "https://github.com/eclipse-zenoh/zenoh-plugin-ros2dds/releases/download/${ZENOH_BRIDGE_VERSION}/zenoh-plugin-ros2dds-${ZENOH_BRIDGE_VERSION}-${target}-standalone.zip" \
    && unzip -oq /tmp/zenoh-bridge.zip zenoh-bridge-ros2dds -d /usr/local/bin \
    && chmod +x /usr/local/bin/zenoh-bridge-ros2dds \
    && rm /tmp/zenoh-bridge.zip

# ------------------------------------
# arduino-cli
# ------------------------------------

ENV ARDUINO_DIRECTORIES_DATA=/opt/arduino-cli \
    ARDUINO_DIRECTORIES_DOWNLOADS=/opt/arduino-cli/downloads

ARG ARDUINO_CLI_VERSION=1.6.0
RUN case "${TARGETARCH}" in \
    amd64) arduino_arch=Linux_64bit ;; \
    arm64) arduino_arch=Linux_ARM64 ;; \
    *) echo "unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
    && curl -fsSL -o /tmp/arduino-cli.tar.gz \
    "https://github.com/arduino/arduino-cli/releases/download/v${ARDUINO_CLI_VERSION}/arduino-cli_${ARDUINO_CLI_VERSION}_${arduino_arch}.tar.gz" \
    && tar -xzf /tmp/arduino-cli.tar.gz -C /usr/local/bin arduino-cli \
    && rm /tmp/arduino-cli.tar.gz \
    && arduino-cli core update-index \
    && arduino-cli core install arduino:avr \
    && chmod -R a+rX /opt/arduino-cli

RUN usermod --login trickfire --home /home/trickfire --move-home ubuntu \
    && groupmod --new-name trickfire ubuntu \
    && usermod -aG video,dialout trickfire \
    && mkdir -p /home/trickfire/trickfire-urc \
    && chown -R trickfire:trickfire /home/trickfire/trickfire-urc \
    && echo "trickfire ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/trickfire \
    && chmod 0440 /etc/sudoers.d/trickfire

USER trickfire
COPY --chown=trickfire:trickfire .devcontainer/trickfire.bashrc /home/trickfire/.bashrc
WORKDIR /home/trickfire/trickfire-urc
