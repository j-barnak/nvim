## Introduction

Rooting an Android emulator is essential for mobile app security research because it allows researchers to use powerful instrumentation and debugging tools that require root privileges. By obtaining full root (superuser) access on an AVD, you can modify system files, bypass certain security controls, and run apps or scripts that would otherwise be restricted. Many dynamic analysis tools and custom agents need actual root access to function properly. However, stock emulators, especially those using production build images do not grant true root access. For example, trying to run `adb root` on a standard Google Play emulator results in “**adbd cannot run as root in production builds**” as shown in the screenshot below:

![Terminal showing adb root command failing with adbd cannot run as root in production builds](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup001.png)

You’ll also note that using the command `su` on such standard images do not allow us to get superuser access on the device as shown in the screenshot below:

![Terminal showing su command denied on unrooted standard Android emulator](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup003.png)

Sometimes, certain applications request for superuser permissions on the device, such applications will crash on the non-rooted Android device. The screenshot below shows how [FridaLoader](https://github.com/dineshshetty/FridaLoader/releases/download/v4/FridaLoader.apk) is such an application that crashes when launched on a device where there is no real “root access” on the Android device.

![FridaLoader app crashing on unrooted emulator due to missing root access](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup005.png)

This means unrooted emulators will fail to run apps that require real root access, or will be detected and stopped by apps with root-detection mechanisms. In this blog, we demonstrate how to root an Android Virtual Device (AVD) using the open-source rootAVD tool so you can fully unlock the emulator for security testing.

## Prerequisites

Before we begin, make sure you have the following set up:

- **Android Studio** with the Android SDK installed on your macOS or Linux system. Ensure you have the latest SDK Platform Tools (which include `adb`) and the Android Emulator package.

- **Android Virtual Device (AVD)** created (we will create one targeting **API Level 35 (Android 15)** in the steps below). Use an AVD with Google Play Services for realistic app behavior. Note that such images are normally non-rootable without this process. This means commands like `su` should fail.

- **Git** installed to clone the rootAVD repository.

- **Internet connection:** The rooting script will download the Magisk binaries during the process.

- **Command-line environment configured:** On macOS/Linux, add the Android SDK’s tools to your `PATH` so that `adb` and `emulator` can be invoked from the terminal. After updating PATH, open a new terminal and test with `adb --version` and `emulator -list-avds` to ensure the tools are accessible.

**macOS (Zsh/Bash):** Add lines to your `~/.zshrc` or `~/.bash_profile` and make sure to run `source` on the file:

``` bash
export ANDROID_SDK_ROOT="$HOME/Library/Android/sdk"
export PATH="$PATH:$ANDROID_SDK_ROOT/platform-tools:$ANDROID_SDK_ROOT/emulator"
```

## Setting Up an Android 15 Google Play AVD (API 35)

1.  **Create a new AVD using Android Studio’s Device Manager:**

In Android Studio, head over to `Tools > Device Manager`.

![Android Studio Device Manager showing Tools menu navigation](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup002.png)

Click `Create Device` and select a device profile. In our case we’ll choose the “Small Phone” but feel free to choose any of the other skins you might want from the provided list.

![Android Studio Create Device dialog showing Small Phone device profile selection](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup004.png)

In the system image selection, choose an Android 15 (API 35) image. As shown in the screenshot below, choose an image with Google APIs or Google Play Services support so that apps requiring Google Play will run.

![Android Studio system image selection showing API 35 with Google Play for ARM64](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup006.png)

In our case, we chose API 35 with Google Play. Download the image if needed and finish creating the AVD. In our case we’ll save this AVD device with the name as **`targetdevice1`**.

![Android Studio AVD configuration screen saving the device as targetdevice1](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup007.png)

*Note: An important note here will be that if you are on an Apple Silicon Mac, use the ARM64-v8a image; on Intel/AMD, use an x86_64 image.*

2.  **Disable Snapshots for a Cold Boot:**

By default, the emulator may use Quick Boot which is a saved state. We need a full cold boot to apply root changes and persist them. Open the AVD’s settings in Device Manager and turn off “Save to Quick Boot” (snapshots). Alternatively, you can perform a one-time cold boot by clicking the drop-down arrow next to the device’s `Launch` button and selecting the `Cold Boot` option. This is critical because if you boot from a saved snapshot, any rooting changes might be lost on the next start. This is because the AVD would potentially revert to its previous unrooted state. Ensure the AVD is configured to start from scratch so the root patch will stick.

3.  **Launch the emulator (cold boot):**

Start the AVD fresh. You can do this from Android Studio as shown above, or via command line:

``` bash
# Replace targetdevice1 with your AVD name from `emulator -list-avds`
emulator -avd targetdevice1 -no-snapshot-load
```

This will launch the emulator without loading any snapshot, forcing a full boot. Wait for the Android home screen to appear.

4.  **Verify the AVD is unrooted:**

This is going to be a baseline check. Once the emulator is running, verify that it does not have root yet. In a terminal, run:

``` bash
adb devices    # make sure your emulator is listed as "device"
adb shell      # open a shell on the device
$ whoami       # or id -un, should output "shell"
$ su
```

Since the emulator is not rooted at this point, running `su` should result in an error or “not found” message as shown in the following screenshot:

![ADB shell showing su command fails with not found on unrooted emulator](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup009.png)

## Rooting the Emulator with rootAVD

Now we will use the **rootAVD** utility to patch the emulator’s images with Magisk (the popular rooting solution) and achieve root access. The rootAVD script automates the process of injecting Magisk into the AVD’s boot image/ramdisk.

Here are the steps on how to go about rooting the emulator with rootAVD.

1.  **Download and initialize rootAVD:**

Clone the rootAVD repository from GitLab (open-source by NewBit):

``` bash
git clone https://gitlab.com/newbit/rootAVD.git
cd rootAVD
```

![Terminal showing git clone of rootAVD repository from GitLab](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup010.png)

This repository contains a script `rootAVD.sh`. Run it once without arguments to ensure it’s executable:

``` bash
./rootAVD.sh
```

You should see usage information printed, confirming the tool is ready as shown in the following screenshot:

![rootAVD.sh usage information printed to terminal confirming the tool is ready](https://www.8ksec.io/images/blog/blog_rootingandroidem-setup011.png)

2.  **List available AVD targets:**

The tool can auto-detect installed AVD system images. Run the following command:

``` bash
./rootAVD.sh ListAllAVDs
```

This will list **command examples** for all installed AVD images on your system. Look for the entry corresponding to the AVD you created (API 35). For instance, you might see output for API 35 such as:

``` plaintext
./rootAVD.sh system-images/android-35/google_apis_playstore/arm64-v8a/ramdisk.img
./rootAVD.sh system-images/android-35/google_apis_playstore/arm64-v8a/ramdisk.img FAKEBOOTIMG
./rootAVD.sh system-images/android-35/google_apis_playstore/arm64-v8a/ramdisk.img restore
```

The first line is the basic command to root that AVD. The second line includes a `FAKEBOOTIMG` option — more on this later. The third line is for restoring the original images in case you need to undo the root. Make sure to copy the command that corresponds to your AVD’s ramdisk path.

3.  **Start the rooting process:**

Note that this script uses `adb` to communicate with the emulator. So make sure the emulator is still running, and execute the rootAVD command to patch the AVD. For example:

``` bash
./rootAVD.sh system-images/android-35/google_apis_playstore/arm64-v8a/ramdisk.img
```
