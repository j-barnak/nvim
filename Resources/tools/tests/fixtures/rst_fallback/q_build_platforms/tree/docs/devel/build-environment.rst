
.. _setup-build-env:

Setup build environment
=======================

QEMU uses a lot of dependencies on the host system a large number of
which are optional. At a minimum we expect to have a system C library
(usually glibc but others can work), the glib2 library (used heavily
in the code base) and a few other core libraries for interfacing with
code modules and system build descriptions.

We use the ``libvirt-ci`` project to handle the mapping of
dependencies to a wide variety output formats including system install
scripts. For example:

.. code-block:: bash

  # THIS FILE WAS AUTO-GENERATED
  #
  #  $ lcitool buildenvscript debian-13 ./tests/lcitool/projects/qemu-minimal.yml
  #
  # https://gitlab.com/libvirt/libvirt-ci

  function install_buildenv() {
      export DEBIAN_FRONTEND=noninteractive
      apt-get update
      apt-get dist-upgrade -y
      apt-get install --no-install-recommends -y \
              bash \
              bc \
              bison \
              bzip2 \
              ca-certificates \
              ccache \
              findutils \
              flex \
              gcc \
              git \
              libc6-dev \
              libfdt-dev \
              libffi-dev \
              libglib2.0-dev \
              libpixman-1-dev \
              locales \
              make \
              meson \
              ninja-build \
              pkgconf \
              python3 \
              python3-venv \
              sed \
              tar
      sed -Ei 's,^# (en_US\.UTF-8 .*)$,\1,' /etc/locale.gen
      dpkg-reconfigure locales
      rm -f /usr/lib*/python3*/EXTERNALLY-MANAGED
      dpkg-query --showformat '${Package}_${Version}_${Architecture}\n' --show > /packages.txt
      mkdir -p /usr/libexec/ccache-wrappers
      ln -s /usr/bin/ccache /usr/libexec/ccache-wrappers/cc
      ln -s /usr/bin/ccache /usr/libexec/ccache-wrappers/gcc
