# Hypervisor From Scratch - Part 1: Basic Concepts & Configure Testing Environment

![](https://rayanfam.com/assets/images/hypervisor-from-scratch-1-cover.png)

**If you’re looking to use a hypervisor for analysis and reverse engineering tasks, check out [HyperDbg](https://github.com/HyperDbg/HyperDbg) Debugger. It’s a hypervisor-based debugger designed specifically for analyzing, fuzzing, and reversing applications. A free and comprehensive tutorial on hypervisor-based reverse engineering is available at [OpenSecurityTraining2’s website](https://ost2.fyi/dbg3301) (*preferred*) and [YouTube](https://www.youtube.com/playlist?list=PLUFkSN0XLZ-kF1f143wlw8ujlH2A45nZY), which demonstrates numerous practical examples on how to utilize hypervisors for reverse engineering.**

**Notice**: The ***Hypervisor From Scratch*** tutorial is completely revised in **August 2022**. Codes from all parts are updated, unnecessary details are removed, and new explanations and materials are added to the tutorial.

## **Introduction**

Welcome to the first part of a multi-part series of tutorials called “**Hypervisor From Scratch**”. As the name implies, this course contains technical details to create a basic Virtual Machine based on hardware virtualization. If you follow this tutorial, you’ll be able to create your own virtual environment and understand how VMWare, VirtualBox, KVM, and other virtualization software use processors’ facilities to create a virtual environment. Moreover, you can learn how the “VMM” module of the [HyperDbg Debugger](https://github.com/HyperDbg/HyperDbg) works internally.

The full source code of this tutorial is available on GitHub :

[<https://github.com/SinaKarvandi/Hypervisor-From-Scratch>]

## **Table of Contents**

- **Introduction**
- **Table of Contents**
- **Overview**
- **Hypervisors and Platforms**
- **Installing Tools**
- **Configuring A Testing Environment**
- **Creating A Driver**
  - Disabling The Driver Signature Enforcement (DSE)
- **Nested-Virtualization**
  - Hyper-V’s Nested-Virtualization
  - VMware Workstation’s Nested-Virtualization
- **Concepts**
- **VMX Instructions**
- **Related Work**
- **Conclusion**
- **References**

In the driver entry, our driver needs to register a device so we can communicate with our virtual environment from the user-mode. On the other hand, I defined **DrvUnload**, which uses the PnP Windows driver feature, and we can easily unload our driver and remove the device, then reload and create a new one.

The following code is responsible for creating a new device :

``` c
    RtlInitUnicodeString(&DriverName, L"\\Device\\MyHypervisor");
    RtlInitUnicodeString(&DosDeviceName, L"\\DosDevices\\MyHypervisor");

    NtStatus = IoCreateDevice(DriverObject, 0, &DriverName, FILE_DEVICE_UNKNOWN, FILE_DEVICE_SECURE_OPEN, FALSE, &DeviceObject);

    if (NtStatus == STATUS_SUCCESS)
    {
        DriverObject->DriverUnload = DrvUnload;
        DeviceObject->Flags |= IO_TYPE_DEVICE;
        DeviceObject->Flags &= (~DO_DEVICE_INITIALIZING);
        IoCreateSymbolicLink(&DosDeviceName, &DriverName);
    }
```

### **Disabling The Driver Signature Enforcement (DSE)**

If you use Windows, you should disable Driver Signature Enforcement to load our driver. That’s because Microsoft prevents any not verified code from running in Windows Kernel (Ring 0).

To do this, press and hold the shift key and restart your computer. You should see a new window.

1.  Click **Advanced options**.
2.  On the new Window, Click **Startup Settings**.
3.  Click on **Restart**.
4.  On the Startup Settings screen, press 7 or F7 to disable driver signature enforcement.

![Disable DSE](https://rayanfam.com/assets/images/driver-signature-enforcement-boot-menu.png)

The latest thing I remember is enabling Windows Debugging messages through the registry. This way we can get **DbgPrint()** results through **SysInternals DebugView**.

Just perform the following steps:

Save the following content as `dbgview.reg`.

``` c
Windows Registry Editor Version 5.00

[HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Session Manager\Debug Print Filter]
"DEFAULT"=dword:0000000f
```

Double-click on `dbgview.reg`. Reboot the machine, and it’s good to go.

## **VMX Instructions**

VMX introduces the following new instructions.

| Intel Mnemonic | Description                                        |
|----------------|----------------------------------------------------|
| INVEPT         | Invalidate Translations Derived from EPT           |
| INVVPID        | Invalidate Translations Based on VPID              |
| VMCALL         | Call to VM Monitor                                 |
| VMCLEAR        | Clear Virtual-Machine Control Structure            |
| VMFUNC         | Invoke VM function                                 |
| VMLAUNCH       | Launch Virtual Machine                             |
| VMRESUME       | Resume Virtual Machine                             |
| VMPTRLD        | Load Pointer to Virtual-Machine Control Structure  |
| VMPTRST        | Store Pointer to Virtual-Machine Control Structure |
| VMREAD         | Read Field from Virtual-Machine Control Structure  |
| VMWRITE        | Write Field to Virtual-Machine Control Structure   |
| VMXOFF         | Leave VMX Operation                                |
| VMXON          | Enter VMX Operation                                |

## **VMM Life Cycle**

![VM Cycle](https://rayanfam.com/assets/images/vmm-life-cycle.png)

- The following items summarize the life cycle of a VMM and its guest software, as well as the interactions between them:
  - Software enters VMX operation by executing a VMXON instruction.
  - Using VM entries, a VMM can turn guests into VMs (one at a time). The VMM affects a VM entry using instructions VMLAUNCH and VMRESUME; it regains control using VM exits.
  - VM exits transfer control to an entry point specified by the VMM. The VMM can take action appropriate to the cause of the VM exit and then return to the VM using a VM entry.
  - Eventually, the VMM may decide to shut itself down and leave VMX operation. It does so by executing the VMXOFF instruction.

## **References**

[1] Intel® 64 and IA-32 architectures software developer’s manual combined volumes 3 (<https://software.intel.com/en-us/articles/intel-sdm>)

[2] Hardware-assisted Virtualization (<http://www.cs.cmu.edu/~412/lectures/L04_VTx.pdf>)

[8] HyperDbg Documentation – (<https://docs.hyperdbg.org>)
