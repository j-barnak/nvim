# Multi-threaded TCG

System emulation will fall back to the original round robin approach if:

- forced by --accel tcg,thread=single
- enabling --icount mode

Pages 10–20 cover it – see the `--enable-debug` build (for --disable-werror too).
