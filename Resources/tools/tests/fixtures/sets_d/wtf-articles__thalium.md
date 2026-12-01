# Fuzzing RDPEGFX with "what the fuzz"

Last year, in 2021, Valentino Ricotta performed his first internship with us working on fuzzing RDP clients. He found some vulnerabilities and got four CVEs by fuzzing various RDP clients. Most of his work was presented [here in a three blog posts series](https://blog.thalium.re/posts/fuzzing-microsoft-rdp-client-using-virtual-channels/). Valentino’s setup was built around WinAFL and, despite his successes, had some inherent limitations:

- some channels were not available;
- some crashes were linked to an unknown internal state of the target, and thus not reproducible;
- some invalid messages triggered a connection reset that negatively impacted the rate of the fuzzer.

Here is an overview of the blit commands taken from [Microsoft’s documentation](https://docs.microsoft.com/en-us/openspecs/windows_protocols/ms-rdpegfx/5229ee1e-1cb4-4178-9739-a36f1258b685):

![Overview of the blit commands](https://blog.thalium.re/posts/img/rdpegfx/RDPEGFX_blit_cmds.png)

In order to simplify this CFG, we assigned colors to basic blocks and grouped them together. We want to fuzz the basic blocks in white, where the received message is processed. We can clearly see a dispatcher with twenty options. Abstracting away most of the code we get this much simpler high level view:

![mstscax.dll!RdpGfxProtocolClientDecoder::Decode](https://blog.thalium.re/posts/img/rdpegfx/RdpGfxProtocolClientDecoder-Decode_grouped.png)

1.  First, in blue, the function preamble and some pre-processing of the received buffer (decompressing in particular);

2.  then a loop (in white and orange) in which each command (or PDU) in the buffer is processed individually:

    - some pre-processing and basic checks
    - a switch on `cmdId`, an invalid PDU is just skipped using its `pduLength`
    - the corresponding handler is called: before processing the PDU its `pduLength` is checked against a minimal value, after processing and if no error occurred the consumed length is returned
    - the consumed length is then checked against the `pduLength` declared in the header, if they differ an error is reported

    the loop continues until an error occurs or all PDUs are processed

3.  every exit conditions are collapsed in a single red node

First, we got issues with logging: with no I/O available our fuzzer would crash. We decided to stop fuzzing whenever an error was logged:

``` cpp
  g_Backend->SetBreakpoint("mstscax!RdpGfxProtocolClientDecoder::LogError",
                           [](Backend_t* Backend) {
                             DebugPrint("LogError!\n");
                             Backend->Stop(Ok_t());
                           });
```

In order to retrieve the jitted code we used a tenet trace generated with:

```
./wtf run --name rdpegfx --state state --backend=bochscpu --input crashes\crash-ACCESS_VIOLATION_WRITE-0x7df491561122 --trace-type=tenet
```

The multiplication is performed on 32 bits and overflows in the crashing trace:

```
2 0400 * 7f02 = 1 0000 0800
```

## Impact

In our RDP context, the out of bounds write occurs when the following two PDUs are received by the client:

- `CREATE_SURFACE_PDU`
  - width, height
- `SOLIDFILL_PDU`
  - left, right, top, bottom
  - fillPixel

while `width*bottom*4` overflows, among other constraints.

With the notations of the following figure, this allows us to write (X) in the memory defined by `SOLIDFILL_PDU` (**l**eft, **r**ight, **t**op, **b**ottom) partly out of the memory (.) defined by `CREATE_SURFACE_PDU` (**w**idth, **h**eight):

|       | 0   | -   | -   | -   | l   | -   | -   | r   | -   | -   | -   | -   | w   |
|-------|-----|-----|-----|-----|-----|-----|-----|-----|-----|-----|-----|-----|-----|
| **0** | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   |     |
| \|    | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   |     |
| \|    | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   |     |
| \|    | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   | .   |     |
| **t** | .   | .   | .   | .   | X   | X   | X   | .   | .   | .   | .   | .   |     |
| \|    | .   | .   | .   | .   | X   | X   | X   | .   | .   | .   | .   | .   |     |
| \|    | .   | .   | .   | .   | X   | X   | X   | .   | .   | .   | .   | .   |     |
| **h** |     |     |     |     | X   | X   | X   |     |     |     |     |     |     |
| -     |     |     |     |     | X   | X   | X   |     |     |     |     |     |     |
| -     |     |     |     |     | X   | X   | X   |     |     |     |     |     |     |
| -     |     |     |     |     | X   | X   | X   |     |     |     |     |     |     |
| -     |     |     |     |     | X   | X   | X   |     |     |     |     |     |     |
| **b** |     |     |     |     |     |     |     |     |     |     |     |     |     |

We have an almost arbitrary remote write, which is pretty cool, except for the “almost” part:

- we only control 3 of the 4 bytes written, the transparency byte of the `fillPixel` ARGB value is replaced with 0xFF;
- `width*bottom*4` must be over `2^32` (otherwise there won’t be an integer overflow), thus the last write is 4GB after the start of the surface;
- `bottom`, like other dimensions, is a 16 bits integer. For the overflow to occur `width` must be bigger than `2^14`. Since we are writing our value line by line, those write operations occur periodically at least once every 65KB to 256KB.

![Timeline](https://blog.thalium.re/posts/img/rdpegfx/Timeline.svg)

# Conclusion

Thanks to [whatthefuzz](https://github.com/0vercl0k/wtf) we were able to get up and fuzzing relatively easily on Microsoft RDP client. The hardest part was to get a suitable initial snapshot. The flexibility of wtf allowed us to try several modifications on our fuzzing campaigns. The most successful one was the classical approach of skipping some checks and fixing some values in the test buffer. The structure of our target, looping over every PDUs, never looking back, allowed us to apply those fixes on the fly on all PDUs headers.

Alternating between campaigns using different coverage and restarting from various subsets of our aggregated corpus, we were able to find an out-of-bound write caused by an integer overflow in d3d10warp. Trace minimization, differential analysis, and [tenet](https://github.com/gaasedelen/tenet) greatly helped us analyze that crash.

Despite the convoluted attack scenario (a client without 3D hardware acceleration connecting to a malicious RDP server), the limitations of the out-of-bound writes, and our inability to exploit it, MSRC awarded us with a nice bounty before releasing a fix, four month after our initial report.

Our initial aim was to try whatthefuzz on microsoft RDP clients and we eventually found a bug in another component. Again the vulnerability is not in RDP or its use of d3d10warp. Considering that it is loaded by almost all processes when no 3D hardware acceleration is present, it might be an interesting target for further research.
