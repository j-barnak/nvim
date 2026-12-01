# Tables

A compact table (pandoc writes one when a row is too long to align) stays compact:

| Platform | Arch | Virtualisation | IOMMU | Proofs | Proof config |
|----|----|----|----|----|----|
| [PC99 (32-bit)](https://docs.sel4.systems/Hardware/IA32.html) | x86 | VT-X | VT-D | - | - |
| [PC99 (64-bit)](https://docs.sel4.systems/Hardware/X64.html) | x64 | VT-X | VT-D | yes | yes |
| __u8 | x86 | - | - | - | - |

An aligned table stays aligned, its delimiter row resized:

| macro | parameters |
|-------|------------|
| _IO   | none       |
| _IOW  | write      |

The same inside a blockquote:

> |       |     |                                              |
> |-------|-----|----------------------------------------------|
> | _IO   | an  | ioctl with no parameters                     |
> | _IOW  | an  | ioctl with write parameters (copy_from_user) |
> | _IOR  | an  | ioctl with read parameters (copy_to_user)    |
> | _IOWR | an  | ioctl with both write and read parameters.   |

A code span that fits the cell's padding:

| name    | meaning        | x   |
|---------|----------------|-----|
| __u8    | `<byte>` thing | -   |
| abcdefg | y              | z   |

An escaped pipe in a cell stays:

| op     | meaning |
|--------|---------|
| a \| b | or      |
