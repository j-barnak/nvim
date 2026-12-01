## Overview

In this article we’re going to introduce virtualization, the various forms of virtualization, terminology, and a high level view of the abstraction that is virtualization. We’ll also be building out a test function for support of virtual machine instructions, followed by defining structures to represent various architectural registers and components. The reason for using structures to represent these things is because it’s common for people to use **[preprocessor macros](https://www.programiz.com/c-programming/c-preprocessor-macros)**, however, I find the abuse of **[preprocessor macros](https://gcc.gnu.org/onlinedocs/cpp/Macros.html)** to be vague, ugly and bad practice overall. **[Preprocessor macros](https://www.cprogramming.com/tutorial/cpreprocessor.html)** have their place, and we will use them in our project, but sparingly. All types, flags, bits, etc., will be defined using structures or unions. In the type definition section I’ll discuss a common problem seen among driver developers and encountered by other **[hypervisor](https://en.wikipedia.org/wiki/Hypervisor)** developers. After all type definitions are created we’ll write a quick test to determine if our machine supports VMX and then we’ll close with recommended reading before the big article that is heavy on implementation details.

The recommended reading list is provided at the bottom and I strongly encourage you to read each entry in the list in its entirety, take notes, and connect the dots from the article if something was misunderstood.

**Notice:** At the time of writing all information has been checked and verified with the sources provided, any additional changes or modifications that may occur at a later date should be forwarded to the author. However, always check the sources should the information in the article be dated.

All development took place on [**Windows 10 x64 (Version 1803)**](https://www.catalog.update.microsoft.com/Search.aspx?q=windows+10+1803+x64). If you’re on a different version, higher or lower, you may experience issues/conflicts during testing. This is not a guarantee, but a warning that you should – for the sake of correctness – be on the same version of Windows and developing for the same target version.

#### — Virtual-Machine Monitors (VMM or Hypervisor)

The virtual machine monitor is what is referred to in virtualization software as the host (also known as VMM, or hypervisor). It controls the processors and other platform hardware. It’s an abstraction between the guest environment (guest OS) and the logical processor. A hypervisor is in charge of managing processor resources, system memory, interrupts, and I/O. The hypervisor is a piece of software that gives the impression to the guest environment that they are operating on physical hardware. It’s the technology that allows for multiple operating systems to share a single host platform and its hardware and resources.

There are two types of hypervisors, and as stated in the overview post we’re going to write a **[Type 2 Hypervisor](https://searchservervirtualization.techtarget.com/definition/hosted-hypervisor-Type-2-hypervisor)** (also known as a hosted hypervisor.) The other type, which won’t be covered in this series unless doing comparisons, is a **[Type 1 Hypervisor](https://www.golinuxhub.com/2014/07/comparison-type-1-vs-type-2-hypervisor.html)** – otherwise referred to as a native, or baremetal hypervisor. These are incredibly complex and time consuming to write, not to mention the challenge of achieving stability on more than one machine. I’ll provide some information on the two different types below.

**Type 1 Hypervisor (Baremetal/Native)**

- Operates directly on hardware of the host, and can monitor operating systems that run above the VMM.
- Can modify boot structures, and CPU features.
- Independent of an operating system.
- Small, compact, with the main task of sharing and resource management for all systems operating above it.
- Used in virtualization products like **[VMware ESXi Server](https://www.vmware.com/products/esxi-and-esx.html)**, **[Microsoft Hyper-V](https://docs.microsoft.com/en-us/virtualization/hyper-v-on-windows/about/)** and **[Xen Server](https://xenserver.org/)**.

**Type 2 Hypervisor (Hosted)**

- Installed on an operating system, usually running at the lowest privilege level and supports operating systems above it.
- Dependent on host operating system for operations.
- Issues on base operating system affect entire system.
- To run at the lowest privilege level it is usually written as a device driver that performs virtualization of each processor using kernel provided API.
- This is primarily seen in products such as **[VMware Workstation](https://www.vmware.com/products/workstation-pro.html)**, **[Microsoft Virtual PC](https://www.microsoft.com/en-us/download/details.aspx?id=3702)**, **[WSL2](https://learn.microsoft.com/en-us/windows/wsl/install)**, **[Virtual Box](https://www.virtualbox.org/)**, **[FireCracker](https://github.com/firecracker-microvm/firecracker)**, and **[QEMU](https://www.linux-kvm.org/page/Main_Page)**.

On **[Intel processors](https://www.intel.com/content/www/us/en/products/processors/core.html)** support for virtualization is provided as a processor operation called VMX operation. During VMX operation there are two operation states – root operation and non-root operation. One can venture to guess that the hypervisor will run in root operation, and the guest will run in non-root operation. Much like transitions from user to kernel operations when a VMM is not present, the transitions while in VMX operation are called VMX transitions. These transitions are caused by a variety of conditions, the main two we’ll be covering in this introduction are VM entries and VM exits. To enter non-root operation (or guest operation) the VMM performs a VM entry, and to exit non-root operation and enter root operation (or the VMM) a VM exit is performed.

It’s important to note that VM entries are primarily performed by a set of instructions introduced only while in VMX operation, and in the VMM. If a guest attempts to perform a VM entry it will actually cause a VM exit and transition into VMX root operation for the VMM to handle the use of a privileged instruction. As mentioned above a set of instructions are introduced while in VMX operation, if an application attempts to execute them outside of VMX operation they’ll be met with a **[#UD (invalid opcode exception)](https://xem.github.io/minix86/manual/intel-x86-and-64-manual-vol3/o_fe12b1e2a880e0ce-212.html)**. The instructions introduced are listed below, however, we won’t be going into extreme detail until the 3rd article in this series is published when we enter VMX operation ourselves.

![](https://i0.wp.com/revers.engineering/wp-content/uploads/2018/10/Untitled-Diagram.png?resize=276%2C191&ssl=1)

#### — Bit fields

Before we dive into defining our structures I want to link a few resources over bit fields for those who aren’t familiar with them. If you’re comfortable with bit fields and proficient with using them, feel free to ignore these resources.

- **[What is a bit field?](https://en.wikipedia.org/wiki/Bit_field)**
- **[Bit fields in practice](https://msdn.microsoft.com/en-us/library/yszfawxh.aspx)**
- **[When to use bit fields in C?](https://stackoverflow.com/questions/24933242/when-to-use-bit-fields-in-c)**

#### — The Definitions

For a hypervisor you need to have structures for representing the following:

- Model-specific registers (VMX related, and some architectural)
- Control Registers (cr0, cr2, cr3, cr4, cr8)
- RFLAGS
- CPUID (the feature flags, particularly)
- Debug Registers (dr0-4, dr6, and dr7)
- VM Execution Controls

The below structures will be defined later on…

- VMM Context
- VCPU Context (Virtual CPU, representing the current logical processor)
- VMX Fields
- Special Registers (GDTR, LDTR, IDTR)
- Segment Information

We’re going to start with definitions of the various MSR’s and briefly discuss each one and their importance. You should be creating your own project structure that separates these definitions into their respective headers for use throughout the project. I *seriously* recommend against putting them all in one header.

**IA32_EFER_MSR (0xC0000080)**

``` c
union __ia32_efer_t
{
  unsigned __int64 control;
  struct
  {
    unsigned __int64 syscall_enable : 1;
    unsigned __int64 reserved_0 : 7;
    unsigned __int64 long_mode_enable : 1;
    unsigned __int64 reserved_1 : 1;
    unsigned __int64 long_mode_active : 1;
    unsigned __int64 execute_disable : 1;
    unsigned __int64 reserved_2 : 52;
  } bits;
};
```

## Support Test

In this section we’re going to use our definitions to write a function that will be called in the driver entry point to determine if virtual machine extensions are supported on the current CPU. This will employ our latest structure definition for CPUID, and give you a general idea of how and when testing for support should be done. Note that testing for support of virtual machine extensions is only required on a single physical processor.

This is the implementation of our test function to determine if virtual machine extensions are supported.

``` c
int VmHasCpuidSupport( void )
{
  union __cpuid_t cpuid = { 0 };
  __cpuid( cpuid.cpu_info, 1 );

  return cpuid.feature_ecx.virtual_machine_extensions;
}
```

This function calls **[cpuid](https://en.wikipedia.org/wiki/CPUID)** the function ID 1 to get processor feature information. Using our cpuid definition from earlier we can easily test if virtual machine extensions are supported and report back to our driver that we are all systems go for initializing the VM. This function will be used in our driver entry point and in the next article we’ll build out what will occur if VMX is supported, and unsupported.

#### Recommended Reading

The items in this section are strongly recommended to be read and understood. It’s critical to your success in hypervisor development. There are no shortcuts, and my articles only scratch the surface of a very large topic. The goal of these articles is not to give every single detail of every nuance, but to provide a foundation for learning how to write your own hypervisor and understand the fundamentals of VMX.

- **[Intel SDM Chapter 23, Vol. 3C – Introduction to Virtual Machine Extensions](https://software.intel.com/en-us/download/intel-64-and-ia-32-architectures-sdm-combined-volumes-1-2a-2b-2c-2d-3a-3b-3c-3d-and-4)**
- **[CPUID Usage](https://en.wikipedia.org/wiki/CPUID)**
- **[Understanding Virtualization](https://www.redhat.com/en/topics/virtualization)**
- **[How does a hypervisor work?](https://www.youtube.com/watch?v=FTOde-5yLzA)**
- **[Type 1 versus Type 2 Hypervisors](https://www.youtube.com/watch?v=UEk0CKoeUnA)**
