# 4. Getting Started

This section is aimed at getting a user to a working state starting with a machine that may never have had *ns-3* installed. It covers supported platforms, prerequisites, ways to obtain *ns-3*, ways to build *ns-3*, and ways to verify your build and run simple programs.

## 4.2. Prerequisites

The entire set of available *ns-3* libraries has a number of dependencies on third-party libraries, but most of *ns-3* can be built and used with support for a few common (often installed by default) components: a C++ compiler, an installation of Python, a source code editor (such as vim, emacs, or Eclipse) and, if using the development repositories, an installation of Git source code control system. Most beginning users need not concern themselves if their configuration reports some missing optional features of *ns-3*, but for those wishing a full installation, the project provides an installation guide for various systems, available at [https://www.nsnam.org/docs/installation/html/index.html](https://www.nsnam.org/docs/installation/html/index.html).

As of the most recent *ns-3* release (ns-3.44), the following tools are needed to get started with *ns-3*:

| Prerequisite | Package/version |
|----|----|
| C++ compiler | `clang++` or `g++` (g++ version 9 or greater) |
| Python | `python3` version >=3.8 |
| CMake | `cmake` version >=3.13 |
| Build system | `make`, `ninja`, `xcodebuild` (XCode) |
| Git | any recent version (to access *ns-3* from [GitLab.com](https://gitlab.com/nsnam/ns-3-dev/)) |
| tar | any recent version (to unpack an [ns-3 release](https://www.nsnam.org/releases/)) |
| bunzip2 | any recent version (to uncompress an *ns-3* release) |

To check the default version of Python, type `python -V`. To check the default version of g++, type `g++ -v`. If your installation is missing or too old, please consult the *ns-3* [installation guide](https://www.nsnam.org/docs/installation/html/index.html) for guidance.

From this point forward, we are going to assume that the reader is working in Linux, macOS, or a Linux emulation environment, and has at least the above prerequisites.

For example, do not use a directory path such as the below, because one of the parent directories contains a space in the directory name:

``` console
$ pwd
/home/user/5G simulations/ns-3-dev
```

### 4.2.1. Downloading a release of ns-3 as a source archive

This option is for the new user who wishes to download and experiment with the most recently released and packaged version of *ns-3*. *ns-3* publishes its releases as compressed source archives, sometimes referred to as a tarball. A tarball is a particular format of software archive where multiple files are bundled together and the archive is usually compressed. The process for downloading *ns-3* via tarball is simple; you just have to pick a release, download it and uncompress it.

We recommend downloading the most recent release (highest release number). Prior to the ns-3.45 release, we offered one downloadable source code archive, called `ns-allinone-3.nn.tar.bz2` (where `nn` stands for the release number), which contained the network animator NetAnim, the bake build tool and the ns-3 release. Starting with ns-3.45, we offer two release archives:

1.  `ns-3.45.tar.bz2`: Contains only ns-3
2.  `ns-allinone-3.45.tar.bz2`: Contains ns-3 plus some compatible extension modules available in the [ns-3 App Store](https://apps.nsnam.org)

We will focus on the first option above. The instructions for the second one are basically the same, except that you will need to change into the `ns-3.nn` directory after unpacking it.

Let’s assume that you, as a user, wish to build *ns-3* in a local directory called `workspace`. If you adopt the `workspace` directory approach, you can get a copy of a release by typing the following into your Linux shell (substitute the appropriate version numbers, of course)

``` console
$ cd
$ mkdir workspace
$ cd workspace
$ wget https://www.nsnam.org/release/ns-3.45.tar.bz2
$ tar xjf ns-3.45.tar.bz2
```

Notice the use above of the `wget` utility, which is a command-line tool to fetch objects from the web; if you do not have this installed, you can use a browser for this step.

Following these steps, you should change into the directory `ns-3.45`. You are now ready to build the base *ns-3* distribution and may skip ahead to the section on building *ns-3*.

#### 4.4.1.3. Build Profiles

We already saw how you can configure CMake for `debug` or `optimized` builds:

``` console
$ ./ns3 configure --build-profile=debug
```

There is also an intermediate build profile, `release`. `-d` is a synonym for `--build-profile`.

The build profile controls the use of logging, assertions, and compiler optimization:

**Build profiles**

| Feature | Build Profile `debug` | Build Profile `default` | Build Profile `release` | Build Profile `optimized` |
|----|----|----|----|----|
| Enabled Features | `NS3_BUILD_PROFILE_DEBUG` `NS_LOG...` `NS_ASSERT...` | `NS3_BUILD_PROFILE_DEBUG` `NS_LOG...` `NS_ASSERT...` | `NS3_BUILD_PROFILE_RELEASE` | `NS3_BUILD_PROFILE_OPTIMIZED` |
| Code Wrapper Macro | `NS_BUILD_DEBUG(code)` | `NS_BUILD_DEBUG(code)` | `NS_BUILD_RELEASE(code)` | `NS_BUILD_OPTIMIZED(code)` |
| Compiler Flags | `-Og -g` | `-Os -g` | `-O3` | `-O3` `-march=native` `-mtune=native` |

As you can see, logging and assertions are only configured by default in debug builds, although they can be selectively enabled in other build profiles by using the `--enable-logs` and `--enable-asserts` flags during CMake configuration time. Recommended practice is to develop your scenario in debug mode, then conduct repetitive runs (for statistics or changing parameters) in optimized build profile.

If you have code that should only run in specific build profiles, use the indicated Code Wrapper macro:

``` cpp
NS_BUILD_DEBUG(std::cout << "Part of an output line..." << std::flush; timer.Start());
DoLongInvolvedComputation();
NS_BUILD_DEBUG(timer.Stop(); std::cout << "Done: " << timer << std::endl;)
```

By default ns3 puts the build artifacts in the `build` directory. You can specify a different output directory with the `--out` option, e.g.

``` console
$ ./ns3 configure --out=my-build-dir
```

Combining this with build profiles lets you switch between the different compile options in a clean way:

``` console
$ ./ns3 configure --build-profile=debug --out=build/debug
$ ./ns3 build
...
$ ./ns3 configure --build-profile=optimized --out=build/optimized
$ ./ns3 build
...
```

This allows you to work with multiple builds rather than always overwriting the last build. When you switch, ns3 will only compile what it has to, instead of recompiling everything.

When you do switch build profiles like this, you have to be careful to give the same configuration parameters each time. It may be convenient to define some environment variables to help you avoid mistakes:

``` console
$ export NS3CONFIG="--enable-examples --enable-tests"
$ export NS3DEBUG="--build-profile=debug --out=build/debug"
$ export NS3OPT=="--build-profile=optimized --out=build/optimized"

$ ./ns3 configure $NS3CONFIG $NS3DEBUG
$ ./ns3 build
...
$ ./ns3 configure $NS3CONFIG $NS3OPT
$ ./ns3 build
```

#### 4.4.1.6. Clean

Cleaning refers to the removal of artifacts (e.g. files) generated or edited by the build process. There are different levels of cleaning possible:

| Scope | Command | Description |
|----|----|----|
| clean | *./ns3 clean* | Remove artifacts generated by the CMake configuration and the build |
| distclean | *./ns3 distclean* | Remove artifacts from the configuration, build, documentation, test and Python |
| ccache | *ccache -C* | Remove all compiled artifacts from the ccache |

*clean* can be used if the focus is on reconfiguring the way that ns-3 is presently being compiled. *distclean* can be used if the focus is on restoring the ns-3 directory to an original state.

The ccache lies outside of the ns-3 directory (typically in a hidden directory at *~/.cache/ccache*) and is shared across projects. Users should be aware that cleaning the ccache will cause cache misses on other build directories outside of the current working directory. Cleaning this cache periodically may be helpful to reclaim disk space. Cleaning the ccache is completely separate from cleaning any files within the ns-3 directory.

Because clean operations involve removing files, the option conservatively refuses to remove files if one of the deleted files or directories lies outside of the current working directory. Users may wish to precede the actual clean with a *--dry-run*, when in doubt about what the clean command will do, because a dry run will print the warning if one exists. For example:

``` console
./ns3 clean --dry-run
./ns3 clean
```
