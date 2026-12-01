# The Evolution of Linux

> From a hobby project to running the world's infrastructure

## Visual Timeline

``` mermaid
flowchart LR
    A["1991-1994<br/>Linux announced<br/>v1.0 released"]
    B["1996-2000<br/>SMP support<br/>Enterprise interest"]
    C["2001-2007<br/>v2.6, Git created"]
    D["2007-2012<br/>Android, cgroups"]
    E["2011-2022<br/>100% TOP500<br/>Rust in kernel"]
    A --> B --> C --> D --> E
```

## Timeline at a Glance

| Year | Event                          | Kernel Impact                   |
|------|--------------------------------|---------------------------------|
| 1991 | Linus announces Linux          | Monolithic kernel for i386      |
| 1992 | GPL adoption                   | Community contributions begin   |
| 1994 | v1.0 released                  | Production-ready                |
| 1996 | v2.0: SMP support              | Multi-processor systems         |
| 1999 | v2.2: Enterprise features      | Large memory, better networking |
| 2001 | v2.4: Enterprise adoption      | IBM, Oracle, SAP support        |
| 2003 | v2.6: O(1) scheduler           | Scalability improvements        |
| 2005 | Git created for kernel         | Development scales              |
| 2007 | Android announced              | Mobile era begins               |
| 2008 | v2.6.28: Containers (cgroups)  | Cloud foundation                |
| 2011 | v3.0: Version numbering change | 20th anniversary                |
| 2017 | 100% of TOP500                 | Supercomputer dominance         |
| 2018 | Meltdown/Spectre               | Security hardening era begins   |
| 2022 | v6.1: Rust in kernel           | Language evolution              |

------------------------------------------------------------------------

### Development Statistics (2023)

- ~14,000 contributors per release
- ~10,000 patches per release
- ~8 week release cycle
- 30+ million lines of code
