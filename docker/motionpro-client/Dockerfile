FROM --platform=linux/amd64 rockylinux:8

ENV LD_LIBRARY_PATH=/opt/MotionPro

RUN dnf install -y \
        ca-certificates \
        file \
        iproute \
        net-tools \
        procps-ng \
        psmisc \
        libX11 \
        libXext \
        libXrender \
        fontconfig \
        freetype \
        dbus-libs \
        glib2 \
        libSM \
        libXcomposite \
        libXcursor \
        libXdamage \
        libXi \
        libXrandr \
        libXScrnSaver \
        libXfixes \
        libxml2 \
        nss \
        which \
    && dnf clean all

COPY MotionPro_Linux_CentOS_x64.sh /tmp/MotionPro_Linux_CentOS_x64.sh
COPY docker/motionpro-client/entrypoint.sh /usr/local/bin/motionpro-entrypoint

RUN chmod +x /usr/local/bin/motionpro-entrypoint \
    && mkdir -p /tmp/motionpro \
    && sh /tmp/MotionPro_Linux_CentOS_x64.sh --keep --noexec --target /tmp/motionpro \
    && cd /tmp/motionpro \
    && bash install.sh \
    && rm -rf /tmp/motionpro /tmp/MotionPro_Linux_CentOS_x64.sh

ENTRYPOINT ["/usr/local/bin/motionpro-entrypoint"]
CMD ["/bin/bash"]
