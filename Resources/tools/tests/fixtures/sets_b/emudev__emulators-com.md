**NO EXECUTE!**

**(c) 2008 by Darek Mihocka, founder, Emulators.com.**

**September 3 2008  
(source code and benchmark data updated September 8 2008)**

------------------------------------------------------------------------

**A Year Of NO EXECUTE!**

Welcome to this week's bonus posting of NO EXECUTE!, the 25th posting and one year anniversary of this particular blog which is devoted to debunking the myths about virtual machines, compilers, and overly complicated microprocessors. In this past year we've seen AMD perform its annual fall flat on its face, as if like clockwork, when its much touted Barcelona core and Phenom processor failed to beat Intel's Core 2 in performance and failed to even get multi-threaded virtualization right the first time around. The AMD Phenom is the poster child of why silicon designers have gone crazy with overly complex and impossible to verify designs that scream for a much simpler and reliable approach. And if the recent ISCA and Hot Chips conferences are any indication, the writing is now on the wall pointing the way toward simpler, scaled down CPU cores that bring back decades olds concepts such as in-order execution, and the use of binary translation to offload complex instructions from hardware into software.

For this anniversary posting, I am going to tackle the one giant gaping hole of my argument that I haven't touched on so far. Over the past few months I've demonstrated how straightforward it is to implement many aspects of a virtual machine in a portable and efficient manner - how to simulate guest conditional flags without explicit use of the host processor's flags register, how to handle byte-swapping and endianness differences without an explicit byte-swapping instruction on the host, how to perform safe guest-to-host memory access translation and security checks without need for a host MMU or hardware virtualization hardware, and how to optimize away most of the branch mispredictions of a typical CPU intepreter such as to achieve purely-interpreted simulation speed levels of 100 guest MIPS or faster.

But as I hinted at last week, there is still one area I haven't explored with you, and that is the crucial indirection at the heart of any interpreter loop; the indirect call or indirect jump which directs the interpreter to the next guest instruction's handler. An indirection that by design is doomed to always mispredict and thus severely limit the maximum speed of any interpreter. As the data that Stanislav and I presented at ISCA shows, the speed ratio between purely interpreted Bochs and purely jitted QEMU is almost exactly due to the extra cost of a branch misprediction on every guest x86 instruction simulated. Eliminate or reduce the rate of that branch misprediction, and you can almost close the performance gap between an interpreter and a jitter, and thus debunk one of the greatest virtual machine myths of all - the blind faith in the use of jitting as a performance accelerator.

I will first show why this misprediction happens and why today's C/C++ compilers and microprocessors are missing one very obvious optimization that could make this misprediction go away. Then I will show you the evolution of what I call the **Nostradamus Distributor**, an interpreter dispatch mechanism that reduces most of the mispredictions of the inner CPU loop by helping the host CPU predict the address of the next guest instruction's handler. A form of this mechanism was already implemented in the Gemulator 9 Beta 4 release posted a few months ago, and what I will describe is the more general C/C++ based portable implementation that I plan to test out in Bochs and use in the portable C implementation of Gemulator.

Oh, and since it is the one year anniversary this is where I hit you guys up for coffee. If you have been reading this blog over the past year, or have recently found out about it and enjoy reading the past year's worth of postings, **show your appreciation with coffee!** I am a card-carrying Starbucks addict and it takes a lot of caffeine to keep me going, especially after the almost 10,000-mile cross-continent drive I put myself through in August. Feed... the... Darek. Go to the [Starbucks Online Store](http://www.starbucks.com/shoponline/), purchase a prepaid gift card, and send it to me at:

> Darek Mihocka c/o Emulators  
> 14150 N.E. 20th Street, Suite 302  
> Bellevue, WA 98007-3700  
> U.S.A.

------------------------------------------------------------------------

**The Common CPU Interpreter Loop Revisited**

I introduced you to a basic CPU interpreter loop last October in [Part 7](http://www.emulators.com/docs/nx07_vm101.htm), which I will now bore you with again for the last time:

void **Emulate6502**()  
{  
    register short unsigned int PC, SP, addr;  
    register unsigned char A, X, Y, P;  
    unsigned char memory[65536];  
  
    memset(memory, 0, 65536);  
    load_rom();  
  
    /* set initial power-on values */  
    A = X = Y = P = 0;  
    SP = 0x1FF;  
    PC = peekw(0xFFFC);

    for(;;)  
        {  
        switch(peekb(PC++))  
            {  
        default: /* undefined opcode! treat as nop */  
        case opNop:  
            break;  
  
        case opIncX:  
            X++;  
            break;  
  
        case opLdaAbs16:  
            addr = peekw(PC);  
            PC += 2;  
            A = peekb(addr);  
            break;

...  
            }  
        }  
}

This is a hypothetical piece of sample code that could be used as a template to implement at 6502 interpreter. In fact, this is exactly what the original code for ST Xformer looked like back in 1986 when I set out to develop an Apple II emulator for my Atari ST. I wrote my first 6502 interpreter in C (Megamax C on the Atari ST to be exact) but had to discard the code and rewrite it in assembly language because it was just plain too slow. An 8 MHz 68000 processor just did not have the speed to run the above compiled C code to deliver the 0.5 to 1.0 guest MIPS throughput required for real-time Apple II emulation.

The culprit is one line of code which performance the "fetch and dispatch", this one:

        switch(peekb(PC++))

which is actually a Pandora's box of performance problem. In any simple interpreter that uses this loop mechanism, you have some variable ("PC", for "Program Counter") that points at the next guest bytecode instruction. That could be a Java bytecode, an x86 opcode, a 6502 opcode, or a tokenized BASIC command. The fetch and dispatch operation requires the PC to be indirected (a memory load operation of the guest instruction opcode), then incremented, and then the loaded opcode itself looked up in a table of handlers, and then a jump or call made to that handler. In this case I am showing a C "switch" statement, which really compiles into a table lookup and an indirect jump.

Worst case, and unfortunately some C/C++ compilers are stupid enough to generate such code, there are three branches in each iteration of this loop:

1.  The table lookup and indirect jump to the specific opcode handler,
2.  The "break" keyword at the end of each handler that results in an unconditional jump to the end of the switch statement, and,
3.  The reverse jump to the top of the "for" loop.

Most compilers are hopefully smart enough to optimize away the "jump to a jump", and simply have each "break" statement jump right back to the top of the for loop. You can hint this to the compiler by using the "continue" keyword instead of "break".

**Handler Chaining**

What I have never seen a C or C++ compiler do for such interpreter loop code is make one further optimization. What is if instead of generating the jump instruction to the top of the "for" loop the compiler was smart enough to simply compile in the fetch and dispatch into each handler? In other words, if there was some kind of funky "goto" keyword syntax that would allow you to write this in your source code to hint to the compiler to do that:

        switch(peekb(PC++))  
            {  
        default: /* undefined opcode! treat as nop */  
        case opNop:  
            goto case(peekb(PC++));  
  
        case opIncX:  
            X++;  
            goto case(peekb(PC++));  
  
        case opLdaAbs16:  
            addr = peekw(PC);  
            PC += 2;  
            A = peekb(addr);  
            goto case(peekb(PC++));

You would now have an interpreter loop that simply jumped from instruction handler to instruction handler without even looping. Unless I missed something obvious, C and C++ lack the syntax to specify this design pattern, and the optimizing compilers don't catch it. It is for this reason that for all of my virtual machine projects over the past 20+ years I have resorted to using assembly language to implement CPU interpreters. Because in assembly language you can have a calculated jump target that you branch to from the end of each handler, as this x86 example code which represents the typical instruction dispatch code used in most past versions of Gemulator and SoftMac and Fusion PC:

    movzx ebx,word ptr gs:[esi]  
    add esi,2  
    jmp fs:[ebx*4]

The 68040 guest program counter is in the ESI register, the 68040 opcode is loaded into EBX, the 68040 program counter is then incremented, and then the opcode is dispatched using an indirect jump. In Fusion PC the GS and FS segment registers are used to point to guest RAM and the dispatch table respectively, while in Gemulator and SoftMac there were explicit 32-bit address displacements used. But the mechanism is the same and you will see this pattern in many other interpreters.

**Stop the presses!** After I posted a draft of this blog late last night, an astute reader Mark quickly emailed me to point out that **gcc does have** a syntax extension allow for a **computed goto**, as described in this Sun blog posting: <http://blogs.sun.com/nike/entry/fast_interpreter_using_gcc_s>. The contrived example in that posting doesn't show the overhead of incrementing a guest program counter, but it does show that gcc can generate code which chains from one basic block to another based on a computed jump instruction. If this was the magic solution I'd stop right now and we'd be done, but it is not. First of all, apparently nobody checked the code generated by the gcc compiler for such a code pattern. I did. The output of the Cygwin gcc compiler for me generates this code for x86 when compiled with optimizations:

> L13:  
>     movsbl (%ebx),%edx  
>     movl -24(%ebp,%edx,4), %eax  
>     jmp *%eax  
> L3:  
>     movl $LC1, (%esp)  
>     incl %ebx  
>     call _puts  
>     jmp L13  
> L2:  
>     movsbl 1(%ebx),%ecx  
>     addl $2, %ebx  
>     movl $LC0, (%esp)  
>     movl %ecx, 4(%esp)  
>     call _printf  
>     jmp L13

Note that as is commonly done with common pieces of code in switch statements, all the compiler does is tail-merge the calculated jumps into one spot, which thus utterly and **completely defeats the whole point of the calculated goto functionality!** This is one example where the gcc compiler blows it and adds a language extension that has no purpose. If anything, a smart compiler would detect the interpreter dispatch code pattern and just do the right thing by *not* tail merging flow that leads to a common indirect jump.

**A Faster Solution Yet?**

What we've learned so far:

- An interpreter should not have one central dispatch point,
- AGI stalls should be avoided,
- Loops should be avoided,
- Accessing arrays in order is good,
- There is some "free" computation to be had in the window of a pipeline stall.

So finally, you may be saying to yourself this is all fine and dandy but **does it translate to non-x86 CPU architectures?** The good news is that I have verified this test code (it is written in portable C++ after all) and it works on the PowerPC G5 of my PowerMac G5 just as well as on the x86 cores. The 9 micro-op dispatch time on a 2.0 GHz PowerMac G5, running Fedora 9 Linux and using the GCC 4.3 PowerPC compiler, drops **from 352 clock cycles** (close to 40 cycles per micro-op dispatch, yikes!) to about 240 cycles for the software pipelined loop, and **down to 150 cycles** for the Nostradamus Distributor, barely 16 or 17 cycles per micro-op dispatch. In fact the characteristics of the G5 seem very similar to that of the 2.0 GHz Pentium 4, with the relative speed of the various dispatchers being similar between the P4 and G5. I have also reproduced this under Fedora 9 on my Sony Playstation 3, and you guessed it, fastest dispatcher; although the PowerPC chip in the PS/3 seems to have vastly different timings from a G5 overall.

What this is telling me is that even PowerPC based interpreters are capable to well beyond 100 MIPS performance, which I know is not the performance level of most emulators on Macs and the PS/3. I read some posting a few weeks ago where somebody got Windows to boot on a PS/3 in 25 minutes. At 40 cycles minimum for a mispredicted dispatch most PowerPC based interpreters will be running slower than lousy Pentium 4 machines. It doesn't have to be that way, 25 minutes is garbage, it should be on the order of 2 to 3 minutes. Over the past year I have shown numerous optimization tricks for handling flags simulation, memory translation, and now instruction dispatch itself. **Let there never be another sloppy slow emulator released ever again!**
