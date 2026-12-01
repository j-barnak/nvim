# Module aya::maps

[aya](https://docs.rs/aya/0.11.0/aya/index.html) · [Source](https://docs.rs/aya/0.11.0/src/aya/maps/mod.rs.html#1-624)

Data structures used to setup and share data with eBPF programs.

## Typed maps

The eBPF API includes many map types each supporting different operations. [`Bpf::map`](https://docs.rs/aya/0.11.0/aya/struct.Bpf.html#method.map) and [`Bpf::map_mut`](https://docs.rs/aya/0.11.0/aya/struct.Bpf.html#method.map_mut) always return the opaque [`MapRef`](https://docs.rs/aya/0.11.0/aya/maps/struct.MapRef.html) and [`MapRefMut`](https://docs.rs/aya/0.11.0/aya/maps/struct.MapRefMut.html) types respectively. Those two types can be converted to *typed maps* using the [`TryFrom`](https://doc.rust-lang.org/nightly/core/convert/trait.TryFrom.html) trait. For example:

``` rust
use std::convert::{TryFrom, TryInto};
use aya::maps::SockMap;
use aya::programs::SkMsg;

let intercept_egress = SockMap::try_from(bpf.map_mut("INTERCEPT_EGRESS")?)?;
let prog: &mut SkMsg = bpf.program_mut("intercept_egress_packet").unwrap().try_into()?;
prog.load()?;
prog.attach(&intercept_egress)?;
```

## Re-exports

- [`pub use queue::Queue;`](https://docs.rs/aya/0.11.0/aya/maps/queue/struct.Queue.html)
- [`pub use stack::Stack;`](https://docs.rs/aya/0.11.0/aya/maps/stack/struct.Stack.html)
- [`pub use stack_trace::StackTraceMap;`](https://docs.rs/aya/0.11.0/aya/maps/stack_trace/struct.StackTraceMap.html)

## Structs

- [Array](https://docs.rs/aya/0.11.0/aya/maps/struct.Array.html): A fixed-size array.
- [HashMap](https://docs.rs/aya/0.11.0/aya/maps/struct.HashMap.html): A hash map that can be shared between eBPF programs and user space.
- [Map](https://docs.rs/aya/0.11.0/aya/maps/struct.Map.html): A generic handle to a BPF map.
