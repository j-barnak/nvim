# Writing a Cached Interpreter

by DenSinH on 31 Jan 2021

A while ago, I rewrote my GBA emulator (GBAC-) in C++ (DSHBA) to make it faster. I wanted to add a hardware renderer, and really focus on optimizing it all the way. After I was “done”, and had reached framerates higher than I had ever hoped before, I recently came back to it, and wanted to try to write a cached interpreter. I have heard a lot of talks about JITs and cached interpreters for performance gain, and since I had reached pretty insane framerates already, I wanted to go even further.

**Note: this is not a general guide for writing a cached interpreter, and this approach might not be viable on every system. In this post I will explain why that is, and focus on my thought process and the implementation for my cached interpreter.**

### How does a cached interpreter work?

First of all, this is how my interpreter loop looked before my cached interpreter:

``` plaintext
check scheduler:
    if there are events to handle: do events 
    otherwise: step once
```

Then let’s first look at the classic interpreter. The idea for this is very simple:

``` plaintext
fetch opcode from memory
decode opcode 
run instruction handler
```

Now, the GBA memory map has some mirroring, and code cannot be ran from all regions. So I decided to split things up a bit. There are 3 regions I allow caching in:

- the BIOS: this region cannot be written to, so once we make a cached block, we never have to delete it again!
- ROM: this region is also not writeable, so we can save the cache blocks forever!
- iWRAM: code often gets run from here because it takes very few cycles to fetch data from here. We have to handle this region slightly differently though, because code can get overwritten.

This might seem a bit abstract, so here is some actual code. Before I added the cached interpreter, the main loop essentially looked like this (some details like pipeline stuff are left out):

``` cpp
while (true) {
    while (!Scheduler.ShouldDoEvents()) {
        CPU.Step();
    }

    Scheduler.DoEvents();
}
```

with

``` cpp
ARM7TDMI::Step() {
    u32 instruction;
    if (ARMMode){ 
        instruction = Mem->Read<u32>(pc - 8);
        if (CheckCondition(instruction >> 28)) {
            (this->*ARMInstructions[ARMHash(instruction)])(instruction);
        }
    }
    else {
        instruction = Mem->Read<u16>(pc - 4);
        (this->*THUMBInstructions[THUMBHash(instruction)])(instruction);
    }
}
```
