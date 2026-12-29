# Faux serveur Ubuntu vierge, avec systemd et SSH, pour les essais de la session 36.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update -qq \
    && apt-get install -yqq --no-install-recommends \
       systemd systemd-sysv dbus dbus-user-session openssh-server sudo git curl ca-certificates iproute2 nano rsyslog >/dev/null \
    && systemctl mask systemd-udevd getty.target console-getty.service systemd-resolved
CMD ["/sbin/init"]
