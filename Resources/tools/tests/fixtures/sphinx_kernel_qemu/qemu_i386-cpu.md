# Recommendations for KVM CPU model configuration on x86 hosts

## ABI compatibility levels for CPU models

The x86_64 architecture has a number of [ABI compatibility levels](https://gitlab.com/x86-psABIs/x86-64-ABI/) defined. Traditionally most operating systems and toolchains would only target the original baseline ABI. It is expected that in future OS and toolchains are likely to target newer ABIs. The table that follows illustrates which ABI compatibility levels can be satisfied by the QEMU CPU models. Note that the table only lists the long term stable CPU model versions (eg Haswell-v4). In addition to what is listed, there are also many CPU model aliases which resolve to a different CPU model version, depending on the machine type is in use.

**x86-64 ABI compatibility levels**

| Model                 | baseline | v2  | v3  | v4  |
|-----------------------|----------|-----|-----|-----|
| 486-v1                |          |     |     |     |
| Broadwell-v1          | ✅       | ✅  | ✅  |     |
| Broadwell-v2          | ✅       | ✅  | ✅  |     |
| Broadwell-v3          | ✅       | ✅  | ✅  |     |
| Broadwell-v4          | ✅       | ✅  | ✅  |     |
| Cascadelake-Server-v1 | ✅       | ✅  | ✅  | ✅  |
| Cascadelake-Server-v2 | ✅       | ✅  | ✅  | ✅  |
| Cascadelake-Server-v3 | ✅       | ✅  | ✅  | ✅  |
| Cascadelake-Server-v4 | ✅       | ✅  | ✅  | ✅  |
| Cascadelake-Server-v5 | ✅       | ✅  | ✅  | ✅  |
| Conroe-v1             | ✅       |     |     |     |
| Cooperlake-v1         | ✅       | ✅  | ✅  | ✅  |
