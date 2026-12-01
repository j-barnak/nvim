# Crafting an EFI Emulator and Interactive Debugger

In 2016 I reversed Apple’s EFI firmware password reset scheme using **SCBO** files. There was an old rumor that these files were able to unlock firmware password locked Macs (and even a sketchy video about a universal SCBO able to unlock any Mac). That post is available at [Apple EFI firmware passwords and the SCBO myth](https://reverse.put.as/2016/06/25/apple-efi-firmware-passwords-and-the-scbo-myth/).

All the interesting computing action happened at the EFI execution level. I made good reversing progress with static analysis, but dynamic analysis with a debugger would make the job much easier. I love debuggers because they allow you to quickly test ideas and cut corners while reversing a target. Reading disassembly listings for long periods is tiring. (U)EFI debuggers can be found in the market but they are usually quite expensive (a couple thousand USD).

My solution was to create an emulator and debugger based on [Unicorn](https://www.unicorn-engine.org). At the time I was working a lot with Unicorn so it was natural to use it to solve this problem (“if all you have is a hammer, everything looks like a nail”). After I wrote the blogpost some people directed me to some emulators ([TianoCore EmulatorPkg](https://github.com/tianocore/tianocore.github.io/wiki/EmulatorPkg) and [efiperun](https://github.com/jethrogb/uefireverse/tree/master/efiperun)). I never tried them to see if they contained an interactive debugger like I wanted. The pain wasn’t big since this was a couple of days project and it was quite fun to write.

For different reasons I never released the code and three years later it is finally time to do it and explain how it was built. The main driver was “I want things working ASAP” so code quality isn’t the best and security is almost nonexistent (C is a lot more fun when you don’t care about security - that takes time and energy to implement). I spent some time cleaning up the code and fixing a few bugs found while writing this post.

The debugger has a gdbinit appearance and most cli commands are copied from gdb. gdb command syntax is far from perfect but still far better than LLDB.

![efi emulator](https://reverse.put.as/images/2019/10/efi_emulator.png#center)

The posted code isn’t a generic EFI emulator. This is not an impossible mission (keep reading) but I think that is a waste of time and effort. It is more efficient to solve the problems posed by specific targets you want to debug rather than to solve all problems before you even start.

The main goal of this post is to show you how to solve emulation problems related to EFI and Unicorn. On top of this codebase it is very easy to solve other problems and extend the concept to other targets. For example, I used this code to build a macOS kernel extension (kext) emulator and debugger. The target was an obfuscated/encrypted kext and debugging it this way is easier because of some code stepping complications in remote kernel debugging.

The research was done with MacBook Pro 8,2, which is already an old system. So firmware version is also old and doesn’t contain updates to Apple’s EFI (lots of changes did happen). This shouldn’t invalidate most techniques described here, it just might need extra reverse engineering work to understand how to emulate any newer features.

### Unicorn

Unicorn describes itself as:

> Unicorn is a lightweight multi-platform, multi-architecture CPU emulator framework.

It’s basically a scriptable CPU emulator based on QEMU. It is more flexible and faster to setup than QEMU, and can run arbitrary pieces of code (for example, emulate shellcode snippets or [string decryption routines](https://github.com/gdbinit/unicorn_string_deobfuscator) extracted from binaries). If C isn’t your favorite language there are [bindings](https://github.com/unicorn-engine/unicorn/tree/master/bindings) for several other languanges.

You can find a Unicorn vs QEMU comparison [here](http://www.unicorn-engine.org/docs/beyond_qemu.html).

Unicorn is a great tool and I have written a few tools based on it to assist in reverse engineering processes. The [list](http://www.unicorn-engine.org/showcase/) of tools written using it is already extensive.

Personally I like how easy it is to create a small program to emulate a piece of binary code and instrument it. It is not perfect, but with some creativity it is possible to workaround its problems and achieve what we want.

### Unicorn Memory Layout

Whatever memory is needed for emulation must be previously allocated (mapped to be more specific). In this case we need to map memory inside Unicorn emulator for the executable binaries, stack and heap areas, EFI related system tables, and trampolines (more on this later on).

To simplify all this and because Unicorn demands 4K page aligned addresses I have created below’s well defined and separate memory areas.

``` c
#define EXEC_ADDRESS                0x10000000
#define EXEC_SIZE             64 * 1024 * 1024
#define STACK_ADDRESS               0x20000000
#define STACK_SIZE             8 * 1024 * 1024
#define EFI_SYSTEM_TABLE_ADDRESS    0x30000000
#define EFI_SYSTEM_TABLE_SIZE  2 * 1024 * 1024
#define EFI_HEAP_ADDRESS            0x40000000
#define EFI_HEAP_SIZE         64 * 1024 * 1024
#define EFI_TRAMPOLINE_ADDRESS      0x50000000
#define EFI_TRAMPOLINE_SIZE        1024 * 1024
```

The Unicorn API required for this task is the following:

``` c
/*
 Map memory in for emulation.
 This API adds a memory region that can be used by emulation.

 @uc: handle returned by uc_open()
 @address: starting address of the new memory region to be mapped in.
    This address must be aligned to 4KB, or this will return with UC_ERR_ARG error.
 @size: size of the new memory region to be mapped in.
    This size must be multiple of 4KB, or this will return with UC_ERR_ARG error.
 @perms: Permissions for the newly mapped region.
    This must be some combination of UC_PROT_READ | UC_PROT_WRITE | UC_PROT_EXEC,
    or this will return with UC_ERR_ARG error.

 @return UC_ERR_OK on success, or other value on failure (refer to uc_err enum
   for detailed error).
*/
UNICORN_EXPORT
uc_err uc_mem_map(uc_engine *uc, uint64_t address, size_t size, uint32_t perms);
```

Once all memory areas are mapped we can finally write to emulator memory. Don’t forget the important Unicorn address alignment requirement: `This address must be aligned to 4KB, or this will return with UC_ERR_ARG error`.

### Mapping the PEs

Mapping the binary sections into Unicorn memory is a simple exercise. We just need to use `uc_mem_write` Unicorn API.

``` c
/*
 Write to a range of bytes in memory.

 @uc: handle returned by uc_open()
 @address: starting memory address of bytes to set.
 @bytes:   pointer to a variable containing data to be written to memory.
 @size:   size of memory to write to.

 NOTE: @bytes must be big enough to contain @size bytes.

 @return UC_ERR_OK on success, or other value on failure (refer to uc_err enum
   for detailed error).
*/
UNICORN_EXPORT
uc_err uc_mem_write(uc_engine *uc, uint64_t address, const void *bytes, size_t size);
```

The main issue is the address where to write the binary. Most Apple DXE binaries have a **0x10000000** preferred address. I found at least two exceptions but this isn’t an important enough problem to justify gathering data about it and worrying. These binaries contain Position Independent Code (PIC) so we can easily relocate them to any address (and it’s less work because they are 64 bit).

For the main binary we use that preferred address and map each section using its `VirtualAddress` from `IMAGE_SECTION_HEADER` structure.

``` c
typedef struct _IMAGE_SECTION_HEADER {
    BYTE    Name[IMAGE_SIZEOF_SHORT_NAME];
    DWORD   VirtualSize;
    DWORD   VirtualAddress;
    DWORD   SizeOfRawData;
    DWORD   PointerToRawData;
    DWORD   PointerToRelocations;
    DWORD   PointerToLinenumbers;
    WORD    NumberOfRelocations;
    WORD    NumberOfLinenumbers;
    DWORD   Characteristics;
} IMAGE_SECTION_HEADER, *PIMAGE_SECTION_HEADER;
```

Regarding the size to write we should use `min(SizeOfRawData, VirtualSize)`. The values can be different because of file alignment issues such that `VirtualSize <= SizeOfRawData`. Using `SizeOfRawData` can lead to out-of-bounds reads.

Other executables are mapped sequentially after the main one. All the binary’s information is stored in a tail queue so we always know where last binary was mapped.

### NVRAM

The target binary reads data from the NVRAM so it is necessary to emulate it. The NVRAM variables are accessed via a Runtime service. In this case I have mapped a copy of a NVRAM dump from a real Mac’s EFI, and my **GetVariable** Runtime service hook will basically look up the variable in the file and return the data if it exists.

The only problem to solve is the type of NVRAM stores and variable, because there are different formats.

``` c
#define NVRAM_VSS_STORE_SIGNATURE            0x53535624 // $VSS
#define NVRAM_APPLE_SVS_STORE_SIGNATURE      0x53565324 // $SVS
#define NVRAM_APPLE_FSYS_STORE_SIGNATURE     0x73797346 // Fsys
#define NVRAM_APPLE_GAID_STORE_SIGNATURE     0x64696147 // Gaid
```

The first **DWORD** points to the signature, from which we can identify the type of store and then parse it. The sample code implements parsing of `NVRAM_VSS_STORE_SIGNATURE`and `NVRAM_APPLE_SVS_STORE_SIGNATURE` stores, which can be parsed by the same code. [UEFITool](https://github.com/LongSoft/UEFITool/tree/new_engine) (use the new_engine branch) is a good codebase if you want to learn how to parse all kinds of NVRAM variables (and everything else about (U)EFI parsing).

### Apple’s public key problem

The previous hook code snippet contains an hardcoded breakpoint address related to the Apple public keys for signature verification. What happens is that Apple RSA public keys are located in a EFI file that contains 4 raw sections. The protocol that searches and loads these keys uses the **AC5E4829-A8FD-440B-AF33-9FFE013B12D8** GUID, installed by EFI module with GUID **8B24E4D4-C84C-4FFC-81E5-D3EACC3F08DD**. The GUID for the file with the keys is **B2CB10B1-714A-4E0C-9ED3-35688B2C99F0**. You should be able to find all these by loading an [Apple firmware file](https://github.com/gdbinit/firmware_vault) into [UEFITool](https://github.com/LongSoft/UEFITool). To avoid implementing the protocol and any dependencies it might have, I set a breakpoint at the protocol call address, copy the public key directly to the allocated buffer, set a success return value, and advance the instruction pointer to skip the call.

![patch](https://reverse.put.as/images/2019/10/pubkey_patch.png#center)

While it would be nice to have everything emulated and running it is not necessary and can be a waste of time when simple tricks solve the problems faster.

### Serial number

The target machine serial number is required for the SCBO operation. On real machines the serial number can be found in a fixed memory area at address **0xffffff08**. Because of Unicorn memory alignment requirements, the allocation address starts at **0xffff0000**. The memory layout of the serial number seems to always end with “\x20\xFF” bytes, probably some end marker bytes. Other EFI binaries might require access to other machine information that is located in this area. If that’s the case we just need to find it out and emulate.

Nikolaj from UEFITool told me this isn’t true anymore in newer firmware versions (thanks for the headsup!). This data is now stored in the PDR region. I have to give it a look in newer versions but it shouldn’t be a major obstacle given that we can always breakpoint on code that is trying to read the serial number and fix it like the public key case.

### The end

And that’s it. The main problems and workarounds were described and the result is a working EFI DXE emulator and interactive debugger. As you can see it’s not very complicated to create. It just requires some understanding of the emulation target specifics and some creativity to solve some of the problems. The idea can be extended to other Unicorn-supported CPU targets. For example, baseband firmware, Apple’s SEP OS, kernel extensions, and so on. Fuzzing is also something that could be implemented to find nice bugs. The emulation approach was used to fuzz TrustZone binaries in the following paper released this week, [PARTEMU: Enabling Dynamic Analysis of Real-World TrustZone Software Using Emulation](https://people.eecs.berkeley.edu/~rohanpadhye/files/partemu-usenixsec20.pdf). The paper’s authors used the same kind of approach to fuzz TrustZone binaries. QEMU is used instead of Unicorn but you can see they used the same type of ideas I just described. Emulate the minimum necessary to get things going instead of wasting time in full implementation.

I forgot to mention in the original post, but Saumil Shah new [ARM-X Firmware Emulation Framework](https://armx.exploitlab.net) also looks like a very interesting project if you are interested in IoT devices emulation. I had no time yet to try it but Saumil has been into ARM hacking for quite a while.

The code can be found [here](https://github.com/gdbinit/efi_dxe_emulator). It’s BSD licensed so feel free to do whatever you want. Just give some credits back if you do something useful :-).

I quit Apple almost a month ago so this blog might become more active again. Have to waste creativity and funemployment time somewhere!

A big thanks to Jeffrey Czerniak ([@geekable](https://twitter.com/geekable)) for pre-publication editing (contact him if you need technical review work) and Francisco Alonso ([@revskills](https://twitter.com/revskills)) for initial draft read.

Have fun,  
fG!
