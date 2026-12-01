[← Part I: Android SELinux Internals](https://8ksec.io/android-selinux-internals-part-i-8ksec-blogs/)

## Introduction

I know, I know, it’s been a while since Part I dropped. A lot of you have been asking when Part II was coming, and honestly, this one took way longer than I expected. Turns out, once you start pulling at the SELinux thread on Android and going beyond the basics into real exploit chains and kernel internals, there’s a *lot* of ground to cover. I didn’t want to rush it and put out something half-baked, so I took my time, dug into the actual exploit code, tested everything on devices up to Android 16, and made sure what’s in here is stuff you can actually use. Hope the wait was worth it.

In [Part I](https://8ksec.io/android-selinux-internals-part-i-8ksec-blogs/) of this series, we covered the fundamentals of SELinux on Android. We looked at how security contexts work, how to read and inspect policies, and how to use tools like `sepolicy-inject` to modify policy rules at runtime. We ended with a demonstration of injecting a single allow rule to let the `shell` domain read from `rootfs`.

That was a warm-up. In this post, we go deeper into the practical side of SELinux — how Android decides which domain an app runs in, how to interpret the denials you’ll hit during testing, and how to manipulate SELinux policy using modern root solutions.

By the end of this post, you will understand:

- How Android maps applications to SELinux domains at install and launch time, including the role of Zygote and installd
- How to parse and decode AVC denial messages to understand exactly what SELinux is blocking
- How to change the SELinux context of files and processes on a rooted device
- How Magisk, KernelSU, and APatch each approach SELinux policy modification differently
- A step-by-step walkthrough for overcoming SELinux when testing exploit PoCs
- How to build a reusable Magisk module for persistent SELinux testing configurations

In the coming weeks we will be posting **Part III**, where we’ll go further into covering multiple kernel-level SELinux bypass techniques, real-world exploit chains (CVE-2019-2215, Dirty Pipe, Samsung in-the-wild 0-days, CVE-2024-44068, CVE-2024-53104), and what changed in Android 16.

Let’s get into it.

## How Android Assigns SELinux Domains to Apps

Before we can bypass anything, we need to understand the mechanism that assigns a security context to an app process in the first place. This is one of the most misunderstood parts of Android’s SELinux implementation, and getting it wrong leads to wasted time when you’re trying to figure out why a particular process can or can’t do something.

### The seapp_contexts File

When an application is launched, Android doesn’t just pick a domain at random. The mapping from app attributes to SELinux domain is defined in a file called `seapp_contexts`, located in the AOSP sepolicy source tree and shipped on every Android device.

Pull it from a device to see what’s actually running:

``` plaintext
$ adb shell cat /system/etc/selinux/plat_seapp_contexts
```

![Image1](https://www.8ksec.io/images/blog/selinux-part2-image1.png)

Each line in this file is a rule with **input selectors** on the left and **output assignments** on the right. The input selectors match against properties of the app being launched, and the output determines which SELinux domain and file type the app gets.

Here’s a trimmed version of the actual AOSP `seapp_contexts` from Android 16:

``` plaintext
# Input selectors:
#   isSystemServer (boolean)
#   isEphemeralApp  (boolean)
#   user            (string)
#   seinfo          (string)
#   name            (string)
#   isPrivApp       (boolean)
#   minTargetSdkVersion (integer)
#   isSdkSandbox    (boolean)        # Added in Android 13+
#   isIsolatedComputeApp (boolean)   # Added in Android 14+
#
# Output:
#   domain    (string)
#   type      (string)
#   levelFrom (string: user, app, or all)

isSystemServer=true domain=system_server_startup

user=system seinfo=platform domain=system_app type=system_app_data_file
user=bluetooth seinfo=platform domain=bluetooth type=bluetooth_data_file
user=nfc seinfo=platform domain=nfc type=nfc_data_file
user=radio seinfo=platform domain=radio type=radio_data_file

user=_app seinfo=platform isPrivApp=true name=com.android.permissioncontroller domain=permissioncontroller_app type=privapp_data_file levelFrom=all
user=_app isPrivApp=true domain=priv_app type=privapp_data_file levelFrom=all
user=_app seinfo=media domain=mediaprovider type=app_data_file levelFrom=user
user=_app isSdkSandbox=true domain=sdk_sandbox type=sdk_sandbox_data_file levelFrom=all
user=_app isEphemeralApp=true domain=ephemeral_app type=app_data_file levelFrom=all
user=_app domain=untrusted_app type=app_data_file levelFrom=all
```

The ordering matters! Android evaluates these rules top to bottom and uses the first match. This means more specific rules (with `name=` or `isPrivApp=true`) must come before the generic catch-all `user=_app domain=untrusted_app` at the bottom.

Let’s walk through what happens for a few different app types:

| App Type | Matching Rule | SELinux Domain | Why |
|----|----|----|----|
| Google Chrome (user-installed) | `user=_app domain=untrusted_app` | `untrusted_app` | No special flags, hits catch-all |
| Settings app | `user=system seinfo=platform` | `system_app` | Runs as `system` user with platform cert |
| Permission Controller | `name=com.android.permissioncontroller` | `permissioncontroller_app` | Matched by package name specifically |
| Instant App (Play Store) | `isEphemeralApp=true` | `ephemeral_app` | Flagged as ephemeral by package manager |
| SDK Runtime sandbox | `isSdkSandbox=true` | `sdk_sandbox` | Android 13+ SDK sandbox isolation |

### Where Does `seinfo` Come From?

You’ll notice the `seinfo` selector in several rules. This value is assigned based on the **signing certificate** of the APK, and the mapping lives in `/system/etc/selinux/plat_mac_permissions.xml`:

``` xml
<?xml version="1.0" encoding="utf-8"?>
<policy>
    <!-- Platform key -->
    <signer signature="308204a8...">
      <seinfo value="platform" />
    </signer>

    <!-- Media key -->
    <signer signature="308203e2...">
      <seinfo value="media" />
    </signer>

    <!-- Shared key -->
    <signer signature="308204e4...">
      <seinfo value="shared" />
    </signer>

    <!-- All other signatures -->
    <default>
      <seinfo value="default" />
    </default>
</policy>
```

The `signature` values are the hex-encoded X.509 certificates. Android ships with four signing keys which are `platform`, `shared`, `media`, and `testkey`, and each maps to a different `seinfo` tag. Any APK not signed with one of these keys gets `seinfo=default`.

So the complete chain works like this:

1.  An APK is installed. The PackageManagerService extracts its signing certificate.
2.  At install time, `mac_permissions.xml` is consulted to map that certificate to a `seinfo` tag (e.g., `platform`, `media`, or `default`). This tag is stored in the package’s metadata.
3.  When the app is launched, Zygote reads the `seinfo` tag from the package metadata, along with other attributes (`user`, `isPrivApp`, `name`, etc.)
4.  `seapp_contexts` is evaluated top-to-bottom using these attributes to select the SELinux domain
5.  Zygote calls `selinux_android_setcontext()` to apply the domain when forking the app process
6.  The forked process transitions into the selected domain before executing any app code

This is why a third-party app always ends up in `untrusted_app` as it doesn’t have a platform signing certificate, so it gets `seinfo=default`, and the only matching rule for `user=_app` with no special flags is the catch-all at the bottom.

### The Role of Zygote and installd

Understanding exactly *where* in the process lifecycle the SELinux context gets applied is important for exploitation. Here’s the sequence:

**At app install time (installd):**

``` plaintext
PackageManagerService → installd daemon
    → selinux_android_restorecon_pkgdir()
    → Labels /data/data/<package>/ with the correct file type
    → e.g., u:object_r:app_data_file:s0:c168,c256,c512,c768
```

The `installd` daemon runs as `u:r:installd:s0` and has specific SELinux permissions to set file contexts on app data directories. It reads the `seapp_contexts` rules to determine what `type` to assign to the app’s data directory.

**At app launch time (Zygote):**

``` plaintext
ActivityManagerService → Zygote (via socket)
    → fork()
    → selinux_android_setcontext(uid, isSystemServer, seinfo, pkgname, ...)
        → Looks up seapp_contexts
        → Calls setcon() to transition to the app's domain
    → The child process is now in u:r:untrusted_app:s0:c168,c256,...
    → exec() the app's code (or rather, the Dalvik/ART VM continues)
```

The critical detail: `setcon()` happens *after* the fork but *before* any app code runs. The Zygote process itself runs as `u:r:zygote:s0` and has the `transition` permission to all app domains. If you could somehow prevent the `setcon()` call from succeeding, the forked process would remain in the `zygote` domain which has far more privileges than `untrusted_app`.

This is actually a documented attack vector on older Android versions. On modern Android (12+), additional checks ensure the process cannot continue if the domain transition fails.

### Seeing It In Action

You can verify all of this on any device:

``` plaintext
$ adb shell ps -Z | grep com.example.myapp
u:r:untrusted_app:s0:c168,c256,c512,c768  u0_a168  5231  573  com.example.myapp
```

![Image2](https://www.8ksec.io/images/blog/selinux-part2-image2.png)

Compare that to a platform-signed app:

``` plaintext
$ adb shell ps -Z | grep com.android.settings
u:r:system_app:s0                          system   4892  573  com.android.settings
```

![Image3](https://www.8ksec.io/images/blog/selinux-part2-image3.png)

And look at system services:

``` plaintext
$ adb shell ps -Z | grep system_server
u:r:system_server:s0                       system   1284  573  system_server

$ adb shell ps -Z | grep zygote
u:r:zygote:s0                              root     573   1    zygote64
```

![Image4](https://www.8ksec.io/images/blog/selinux-part2-image4.png) ![Image5](https://www.8ksec.io/images/blog/selinux-part2-image5.png)

Notice that Zygote’s PID (573 in this example) appears as the PPID for all app processes and system_server. Every app on Android is a fork of Zygote.

The `c168,c256,c512,c768` categories at the end of the untrusted_app label are MLS (Multi-Level Security) categories derived from the app’s UID. They isolate apps from each other : app A with categories `c168,...` cannot access files labeled with categories `c234,...` belonging to app B, even though both are in the `untrusted_app` domain. The category assignment is deterministic: given a UID, the categories are always the same, calculated by `selinux_android_setcontext()`.

### Checking the Domain of Your Own App

From within an Android app (or via `adb shell run-as`), you can read your own SELinux context:

``` plaintext
$ adb shell run-as com.example.myapp cat /proc/self/attr/current
u:r:untrusted_app:s0:c168,c256,c512,c768

# Or from a shell:
$ adb shell cat /proc/self/attr/current
u:r:shell:s0
```

![Image6](https://www.8ksec.io/images/blog/selinux-part2-image6.png)

You can also check the context of any file your process can see:

``` plaintext
$ adb shell ls -Z /data/local/tmp/
u:object_r:shell_data_file:s0  test_binary
u:object_r:shell_data_file:s0  exploit.sh

$ adb shell ls -Z /system/bin/ls
u:object_r:system_file:s0  /system/bin/ls

$ adb shell su -c 'ls -Z /vendor/bin/hw/'
u:object_r:hal_audio_default_exec:s0   android.hardware.audio.service
u:object_r:hal_camera_default_exec:s0  android.hardware.camera.provider@2.7-service
```

## Deep Dive: Parsing AVC Denial Messages

Before we get into bypass techniques, you need to be able to read what SELinux is actually telling you. Every time SELinux blocks an operation, it logs an AVC (Access Vector Cache) denial message. These messages look cryptic at first, but once you know the format, they’re the single most useful debugging tool you have.

### The Anatomy of an AVC Denial

Here’s a real denial message:
