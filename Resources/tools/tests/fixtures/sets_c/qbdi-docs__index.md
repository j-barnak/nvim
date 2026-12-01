# QBDI Documentation

QuarkslaB Dynamic binary Instrumentation (QBDI) is a modular, cross-platform and cross-architecture DBI framework. It aims to support Linux, macOS, Android, iOS and Windows operating systems running on x86, x86-64, ARM and AArch64 architectures. In addition of C/C++ API, Python and JS/frida bindings are available to script QBDI. Information about what is a DBI framework and how QBDI works can be found in the [documentation introduction](https://qbdi.readthedocs.io/en/stable/intro.html).

QBDI modularity means it doesn’t contain a preferred injection method and it is designed to be used in conjunction with an external injection tool. QBDI includes a tiny (`LD_PRELOAD` based) Linux and macOS injector for dynamic executables (QBDIPreload). QBDI is also fully integrated with [Frida](https://frida.re), a reference dynamic instrumentation toolkit, allowing anybody to use their combined powers.

A current limitation is that QBDI doesn’t handle signals, multithreading (it doesn’t deal with new threads creation) and C++ exception mechanisms. However, those system-dependent features will probably not be part of the core library (KISS), and should be integrated as a new layer (to be determined how).

## Status

| CPU     | Operating Systems              | Execution | Memory Access Information |
|---------|--------------------------------|-----------|---------------------------|
| x86-64  | Android, Linux, macOS, Windows | Supported | Supported                 |
| x86     | Android, Linux, macOS, Windows | Supported | Supported                 |
| ARM     | Android, Linux                 | Supported | Supported                 |
| AArch64 | Android, Linux, macOS, IOs (*) | Supported | Supported                 |

\* IOs support is unstable and need a jailbroken device.

**stable**

[![Documentation Status](https://readthedocs.org/projects/qbdi/badge/?version=stable)](https://qbdi.readthedocs.io/en/stable/) [![](https://github.com/QBDI/QBDI/actions/workflows/windows.yml/badge.svg?branch=master)](https://github.com/QBDI/QBDI/actions/workflows/windows.yml?query=branch%3Amaster) [![](https://github.com/QBDI/QBDI/actions/workflows/linux.yml/badge.svg?branch=master)](https://github.com/QBDI/QBDI/actions/workflows/linux.yml?query=branch%3Amaster) [![](https://github.com/QBDI/QBDI/actions/workflows/osx.yml/badge.svg?branch=master)](https://github.com/QBDI/QBDI/actions/workflows/osx.yml?query=branch%3Amaster)

**dev**

[![Documentation Status](https://readthedocs.org/projects/qbdi/badge/?version=dev-next)](https://qbdi.readthedocs.io/en/dev-next/) [![](https://github.com/QBDI/QBDI/actions/workflows/windows.yml/badge.svg?branch=dev-next)](https://github.com/QBDI/QBDI/actions/workflows/windows.yml?query=branch%3Adev-next) [![](https://github.com/QBDI/QBDI/actions/workflows/linux.yml/badge.svg?branch=dev-next)](https://github.com/QBDI/QBDI/actions/workflows/linux.yml?query=branch%3Adev-next) [![](https://github.com/QBDI/QBDI/actions/workflows/osx.yml/badge.svg?branch=dev-next)](https://github.com/QBDI/QBDI/actions/workflows/osx.yml?query=branch%3Adev-next)

## Contents

- [Introduction](https://qbdi.readthedocs.io/en/stable/intro.html)
  - [Why a DBI?](https://qbdi.readthedocs.io/en/stable/intro.html#why-a-dbi)
  - [Why QBDI?](https://qbdi.readthedocs.io/en/stable/intro.html#why-qbdi)
  - [QBDI : How does it work?](https://qbdi.readthedocs.io/en/stable/intro.html#qbdi-how-does-it-work)
  - [Limitations](https://qbdi.readthedocs.io/en/stable/intro.html#limitations)
- [Installation and Integration](https://qbdi.readthedocs.io/en/stable/installation_and_integration.html)
  - [C/C++ API installation](https://qbdi.readthedocs.io/en/stable/installation_and_integration.html#c-c-api-installation)
  - [PyQBDI installation](https://qbdi.readthedocs.io/en/stable/installation_and_integration.html#pyqbdi-installation)
  - [Frida/QBDI installation](https://qbdi.readthedocs.io/en/stable/installation_and_integration.html#frida-qbdi-installation)
  - [Docker Linux images](https://qbdi.readthedocs.io/en/stable/installation_and_integration.html#docker-linux-images)
  - [Compilation from source code](https://qbdi.readthedocs.io/en/stable/installation_and_integration.html#compilation-from-source-code)
  - [CMake integration](https://qbdi.readthedocs.io/en/stable/installation_and_integration.html#cmake-integration)
- [Getting Started](https://qbdi.readthedocs.io/en/stable/get_started.html)
  - [C API](https://qbdi.readthedocs.io/en/stable/get_started-c.html)
  - [C++ API](https://qbdi.readthedocs.io/en/stable/get_started-cpp.html)
  - [PyQBDI](https://qbdi.readthedocs.io/en/stable/get_started-pyqbdi.html)
  - [Frida/QBDI](https://qbdi.readthedocs.io/en/stable/get_started-frida.html)
  - [QBDIPreload](https://qbdi.readthedocs.io/en/stable/get_started-QBDIPreload.html)
  - [PyQBDIPreload](https://qbdi.readthedocs.io/en/stable/get_started-PyQBDIPreload.html)
- [Tutorial](https://qbdi.readthedocs.io/en/stable/tutorial.html)
  - [BasicBlock VMEvent](https://qbdi.readthedocs.io/en/stable/tutorial_BBVMEvent.html)
  - [Execution transfert event](https://qbdi.readthedocs.io/en/stable/tutorial_ExecBrokerEvent.html)
- [API Reference](https://qbdi.readthedocs.io/en/stable/api.html)
  - [API description](https://qbdi.readthedocs.io/en/stable/api_description.html)
  - [C API](https://qbdi.readthedocs.io/en/stable/api_c.html)
  - [C++ API](https://qbdi.readthedocs.io/en/stable/api_cpp.html)
  - [PyQBDI API](https://qbdi.readthedocs.io/en/stable/api_pyqbdi.html)
  - [Frida/QBDI API](https://qbdi.readthedocs.io/en/stable/api_js.html)
  - [QBDIPreload API](https://qbdi.readthedocs.io/en/stable/api_qbdipreload.html)
  - [PyQBDIPreload API](https://qbdi.readthedocs.io/en/stable/api_pyqbdipreload.html)
- [Architecture Support](https://qbdi.readthedocs.io/en/stable/architecture_support.html)
  - [AARCH64](https://qbdi.readthedocs.io/en/stable/architecture_support.html#aarch64)
  - [ARMv7](https://qbdi.readthedocs.io/en/stable/architecture_support.html#armv7)
  - [Intel x86-64](https://qbdi.readthedocs.io/en/stable/architecture_support.html#intel-x86-64)
  - [Intel x86](https://qbdi.readthedocs.io/en/stable/architecture_support.html#intel-x86)
- [Developer Documentation](https://qbdi.readthedocs.io/en/stable/dev.html)
  - [Compilation](https://qbdi.readthedocs.io/en/stable/compilation.html)
  - [Repository Organization](https://qbdi.readthedocs.io/en/stable/repo_organization.html)
  - [Testing](https://qbdi.readthedocs.io/en/stable/testing.html)
  - [Technical Reference](https://qbdi.readthedocs.io/en/stable/techref.html)
- [Changelog](https://qbdi.readthedocs.io/en/stable/changelog.html)
  - [Version (0.12.1)](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-12-1)
  - [Version (0.12.0)](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-12-0)
  - [Version (0.11.0)](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-11-0)
  - [Version 0.10.0](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-10-0)
  - [Version 0.9.0](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-9-0)
  - [Version 0.8.0](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-8-0)
  - [Version 0.7.1](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-7-1)
  - [Version 0.7.0](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-7-0)
  - [Version 0.6.2](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-6-2)
  - [Version 0.6.1](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-6-1)
  - [Version 0.6](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-6)
  - [Version 0.5](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-5)
  - [Version 0.5 RC3](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-5-rc3)
  - [Version 0.5 RC2](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-5-rc2)
  - [Version 0.5 RC1](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-5-rc1)
  - [Version 0.4](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-4)
  - [Version 0.3](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-3)
  - [Version 0.2](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-2)
  - [Version 0.1](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-1)
  - [Version 0.0](https://qbdi.readthedocs.io/en/stable/changelog.html#version-0-0)
- [References](https://qbdi.readthedocs.io/en/stable/references.html)
  - [Conferences and Workshops](https://qbdi.readthedocs.io/en/stable/references.html#conferences-and-workshops)
  - [Blog Post](https://qbdi.readthedocs.io/en/stable/references.html#blog-post)

# Indices and Tables

- [Index](https://qbdi.readthedocs.io/en/stable/genindex.html)
- [Search Page](https://qbdi.readthedocs.io/en/stable/search.html)
