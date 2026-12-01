# Tutorial: Using Rust in seL4 Userspace

seL4 has official support for Rust in userspace, funded by the seL4 Foundation:

<https://github.com/seL4/rust-sel4>

The exports of this project covered in this tutorial are:

- Rust bindings for the seL4 API
- A runtime for root tasks
- Rust bindings for the seL4 Microkit API
- A runtime for [seL4 Microkit](https://github.com/seL4/microkit) protection domains
- Custom rustc [target specifications](https://docs.rust-embedded.org/embedonomicon/custom-target.html) for seL4 userspace

[Part I](https://docs.sel4.systems/projects/rust/tutorial/root-task/) covers the Rust bindings for the seL4 API and the runtime for root tasks. Familiarity with the seL4 API isn't necessarily assumed or required, but this text doesn't introduce its elements in as much detail as the [seL4 Manual](https://sel4.systems/Info/Docs/seL4-manual-17.0.0.pdf).

[Part II](https://docs.sel4.systems/projects/rust/tutorial/microkit/) is much shorter, and covers the Rust language runtime for seL4 Microkit protection domains and implementation of the Microkit API. This part does assume that the reader is familiar with the basics of the Microkit framework and API, or is using a companion resource to learn about the Microkit in parallel.
