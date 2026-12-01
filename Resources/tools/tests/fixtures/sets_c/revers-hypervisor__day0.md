## Overview

For this series you will need the following installed on your development machine:

- **[Windows Driver Kit for Windows 10](https://docs.microsoft.com/en-us/windows-hardware/drivers/download-the-wdk)**
- **[VMware Workstation 15 Professional](https://store.vmware.com/store?SiteID=vmware&Action=DisplayProductDetailsPage&productID=5222154500)** (there is a trial version)
- **[Visual Studio 2017 Community](https://visualstudio.microsoft.com/vs/)** (or higher)
- **[IDA Pro](https://www.hex-rays.com/products/ida/)** (*optional: good for structure definitions in ntoskrnl and uxtheme)
- **[SysInternals](https://docs.microsoft.com/en-us/sysinternals/)**

To get started, you’re going to create a new virtual machine (if you don’t already have one setup) using the **Typical** option as shown below.

![](https://i0.wp.com/i.imgur.com/4vPX5eF.png?resize=426%2C363&ssl=1)

Proceed forward and browse to where the Windows 10 Professional ISO is located. Select it and click next, enter your product key, name your virtual machine, and choose a location for all the VM files. Once that’s complete, leave the default disk size at 60 GB, and split the virtual disk into multiple files. Now we’re going to make an important change that won’t be modified until [**Day 3**](https://revers.engineering/7-days-to-virtualization-a-series-on-hypervisor-development/).

You’re going to click on ‘*Customize Hardware*‘, and navigate to the Processors selection, once selected you need to change whatever the current setting is (default should be 1 processor, 2 cores) to the following:

![](https://i0.wp.com/i.imgur.com/8Mqe94x.png?resize=353%2C95&ssl=1)

#### **— Disable** [**Windows Defender**](https://www.microsoft.com/en-us/windows/comprehensive-security)

You’ll need to open regedit, and navigate to the registry tree `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Session Manager`. After locating, right click and create a new *Key* called *Debug Print Filter*. Select the new key, right click in the value view pane and create a new DWORD value named **IHVDRIVER** with the value 0xFFFF.

#### — Project Setup and Debug Output

It’s time to create our project and write some test code. I’m going to quickly summarize what project type and what I did to test that everything was working prior to development. If you’re new to driver basics/development, please refer to the recommended reading section at the end of the article.

At this point you should have **[Windows Driver Kit](https://docs.microsoft.com/en-us/windows-hardware/drivers/download-the-wdk)** installed and working in Visual Studio. Assuming this, I use an empty WDM driver as the project type, and create with the default settings. Upon creation you should create an entrypoint source file and create a **[DriverEntry](https://docs.microsoft.com/en-us/windows-hardware/drivers/ddi/content/wdm/nc-wdm-driver_initialize)**.

``` c
#include <ntddk.h>

NTSTATUS
DriverEntry(
  PDRIVER_OBJECT DriverObject,
  PUNICODE_STRING RegistryPath
)
{
  UNREFERENCED_PARAMETER( DriverObject );
  UNREFERENCED_PARAMETER( RegistryPath );

  DbgPrint( "%s - Output Test from ReHV.\n", __FUNCTION__ );

  return STATUS_SUCCESS;
}
```

Embedded above is the **[DriverEntry](https://docs.microsoft.com/en-us/windows-hardware/drivers/ddi/content/wdm/nc-wdm-driver_initialize)** definition I used when testing the project. **[DbgPrint](https://docs.microsoft.com/en-us/windows-hardware/drivers/ddi/content/wdm/nf-wdm-dbgprint)** is the API that will be outputting the information above in DebugView. Prior to creating the shared folder between systems be sure to save and build your project so that the build folder is available for selection. Once done, we’re going to setup shared folders, build, perform our first init test on the VM, and finish up with setting up our kernel debugger. Shared folders will be incredibly useful for testing speed and efficiency, as well as used in our scripts later on. To start, we’re going to configure the build shared folder.

Once the shared folder is setup, power on your VM. Locate your shared folder by opening a new File Explorer. A network directory with the name *vmware-host* should be visible. Inside of here is where your shared folders are created, find where your build folder is. The path should look like `\\vmware-host\Shared Folders\`. This is the path that will be used when you create your service using the **[Service Control Manager](https://docs.microsoft.com/en-us/windows/desktop/services/service-control-manager)** and for use in the Batch script for creating the service. The contents of this folder should include the security catalog (.cat), setup information (.inf), and the driver system file (.sys). If these contents are not in this folder you’ll need to remap your Shared Folder host path, or navigate to the correct folder and save the path.

Once done, open an administrator command prompt. We’re going to use the **[Service Control Manager](https://docs.microsoft.com/en-us/windows/desktop/services/service-control-manager)** to create and start our service and see our test print. To do so, we need to create our service by typing the following command: `sc create binPath="\\vmware-host\Shared Folders\.sys" type=kernel`. After pressing enter you should have been greeted with a success message.

At this point DebugView should be open and properly configured to capture kernel debug output. To start our service and test that our debug output is working we will type `sc start `, in my case it is rehv. After pressing enter, information regarding the service status should appear with the state value 4 (running). Bring DebugView back into the foreground and look at the debug display. You should see your **[DriverEntry](https://www.codeproject.com/Articles/9504/Driver-Development-Part-1-Introduction-to-Drivers)** debug output displayed in the debug log.

#### — rehv_start.bat

```
sc create rehv binPath="\\vmware-host\Shared Folders\rehv.sys" type=kernel
sc start rehv
```

#### — rehv_stop.bat

```
sc stop rehv
sc delete rehv
```

Quick, simple, effective. You’ll need to substitute your own project parameters in the commands. To make this a single file ordeal you could employ the use of **[Global System Variables](https://www.howtogeek.com/51807/how-to-create-and-use-global-system-environment-variables/)** to determine whether the service was started or stopped properly, and perform error checking / handling using these variables in the script. I don’t want to unnecessarily over-complicate things, however the resource is provided in the highlighted keyword should you be interested in implementing this yourself.

**Note:** The stop argument will hang if no unload or device creation/deletion takes place because of a reference to an object that can not be dereferenced until system reset. This can be seen by using **[ObGetObjectPointerCount](https://doxygen.reactos.org/de/df6/ndk_2obfuncs_8h.html#a3c63b7da0f0a405e5805560fd63328c7)** to get a reference count on the object in question. To prevent this from happening we will implement an unload routine and create/destroy a device in their respective functions in the next article.

I recommend for this type of development and testing to have *Source mode* enabled. As well as using the following windows:

1.  Registers
2.  Locals
3.  Call Stack
4.  Command Window

------------------------------------------------------------------------

**Non-Comprehensive Resources for Day 0**

- **[Using global variables in batch](https://stackoverflow.com/questions/3803581/setting-a-system-environment-variable-from-a-windows-batch-file)**
- **[Performing basic WinDbg tasks](https://docs.microsoft.com/en-us/windows-hardware/drivers/debugger/debugging-using-windbg)**
- **Driver Basics** **[Part 1](https://www.codeproject.com/Articles/9504/Driver-Development-Part-1-Introduction-to-Drivers)**, **[Part 2](https://www.codeproject.com/Articles/9575/Driver-Development-Part-2-Introduction-to-Implemen)**, **[Part 3](https://www.codeproject.com/Articles/9636/Driver-Development-Part-3-Introduction-to-driver-c)**
- **[Kernel Debugging w/ IDA Pro / WinDbg / VirtualKd](http://www.hexblog.com/?p=123)**

**Recommended Reading/Review For Day 1**

- **[What is nested virtualization?](https://communities.vmware.com/docs/DOC-8970)**
- **[Glossary of Virtualization](https://communities.vmware.com/docs/DOC-6277)**
- **[x86 Virtualization](https://en.wikipedia.org/wiki/X86_virtualization#Intel-VT-x)**
- **[Bit fields in C](https://en.wikipedia.org/wiki/Bit_field)**
- [**CPU Identification (CPUID)**](https://en.wikipedia.org/wiki/CPUID)
  - More information in the **[Intel SDM Vol. 2A 3-190](https://software.intel.com/en-us/download/intel-64-and-ia-32-architectures-sdm-combined-volumes-1-2a-2b-2c-2d-3a-3b-3c-3d-and-4)**

As always, your questions, comments, or general feedback is appreciated. See you tomorrow!
