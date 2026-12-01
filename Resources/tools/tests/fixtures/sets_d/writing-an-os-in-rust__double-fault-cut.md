# Double Faults

Jun 18, 2018

This post explores the double fault exception in detail, which occurs when the CPU fails to invoke an exception handler. By handling this exception, we avoid fatal *triple faults* that cause a system reset. To prevent triple faults in all cases, we also set up an *Interrupt Stack Table* to catch double faults on a separate kernel stack.

This blog is openly developed on [GitHub](https://github.com/phil-opp/blog_os). If you have any problems or questions, please open an issue there. You can also leave comments [at the bottom](https://os.phil-opp.com/double-fault-exceptions/#comments). The complete source code for this post can be found in the [`post-06`](https://github.com/phil-opp/blog_os/tree/post-06) branch.

## What is a Double Fault?

In simplified terms, a double fault is a special exception that occurs when the CPU fails to invoke an exception handler. For example, it occurs when a page fault is triggered but there is no page fault handler registered in the [Interrupt Descriptor Table](https://os.phil-opp.com/cpu-exceptions/#the-interrupt-descriptor-table) (IDT). So it’s kind of similar to catch-all blocks in programming languages with exceptions, e.g., `catch(...)` in C++ or `catch(Exception e)` in Java or C#.

A double fault behaves like a normal exception. It has the vector number `8` and we can define a normal handler function for it in the IDT. It is really important to provide a double fault handler, because if a double fault is unhandled, a fatal *triple fault* occurs. Triple faults can’t be caught, and most hardware reacts with a system reset.

### Triggering a Double Fault

Let’s provoke a double fault by triggering an exception for which we didn’t define a handler function:

``` rust
// in src/main.rs

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    println!("Hello World{}", "!");

    blog_os::init();

    // trigger a page fault
    unsafe {
        *(0xdeadbeef as *mut u8) = 42;
    };

    // as before
    #[cfg(test)]
    test_main();

    println!("It did not crash!");
    loop {}
}
```

We use `unsafe` to write to the invalid address `0xdeadbeef`. The virtual address is not mapped to a physical address in the page tables, so a page fault occurs. We haven’t registered a page fault handler in our [IDT](https://os.phil-opp.com/cpu-exceptions/#the-interrupt-descriptor-table), so a double fault occurs.

When we start our kernel now, we see that it enters an endless boot loop. The reason for the boot loop is the following:

1.  The CPU tries to write to `0xdeadbeef`, which causes a page fault.
2.  The CPU looks at the corresponding entry in the IDT and sees that no handler function is specified. Thus, it can’t call the page fault handler and a double fault occurs.
3.  The CPU looks at the IDT entry of the double fault handler, but this entry does not specify a handler function either. Thus, a *triple* fault occurs.
4.  A triple fault is fatal. QEMU reacts to it like most real hardware and issues a system reset.

So in order to prevent this triple fault, we need to either provide a handler function for page faults or a double fault handler. We want to avoid triple faults in all cases, so let’s start with a double fault handler that is invoked for all unhandled exception types.

## A Double Fault Handler

A double fault is a normal exception with an error code, so we can specify a handler function similar to our breakpoint handler:

``` rust
// in src/interrupts.rs

lazy_static! {
    static ref IDT: InterruptDescriptorTable = {
        let mut idt = InterruptDescriptorTable::new();
        idt.breakpoint.set_handler_fn(breakpoint_handler);
        idt.double_fault.set_handler_fn(double_fault_handler); // new
        idt
    };
}

// new
extern "x86-interrupt" fn double_fault_handler(
    stack_frame: InterruptStackFrame, _error_code: u64) -> !
{
    panic!("EXCEPTION: DOUBLE FAULT\n{:#?}", stack_frame);
}
```

Our handler prints a short error message and dumps the exception stack frame. The error code of the double fault handler is always zero, so there’s no reason to print it. One difference to the breakpoint handler is that the double fault handler is [*diverging*](https://doc.rust-lang.org/stable/rust-by-example/fn/diverging.html). The reason is that the `x86_64` architecture does not permit returning from a double fault exception.

When we start our kernel now, we should see that the double fault handler is invoked:

![QEMU printing EXCEPTION: DOUBLE FAULT and the exception stack frame](https://os.phil-opp.com/double-fault-exceptions/qemu-catch-double-fault.png)

It worked! Here is what happened this time:

1.  The CPU tries to write to `0xdeadbeef`, which causes a page fault.
2.  Like before, the CPU looks at the corresponding entry in the IDT and sees that no handler function is defined. Thus, a double fault occurs.
3.  The CPU jumps to the – now present – double fault handler.

The triple fault (and the boot-loop) no longer occurs, since the CPU can now call the double fault handler.

That was quite straightforward! So why do we need a whole post for this topic? Well, we’re now able to catch *most* double faults, but there are some cases where our current approach doesn’t suffice.

## Causes of Double Faults

Before we look at the special cases, we need to know the exact causes of double faults. Above, we used a pretty vague definition:

> A double fault is a special exception that occurs when the CPU fails to invoke an exception handler.

What does *“fails to invoke”* mean exactly? The handler is not present? The handler is [swapped out](http://pages.cs.wisc.edu/~remzi/OSTEP/vm-beyondphys.pdf)? And what happens if a handler causes exceptions itself?

For example, what happens if:

1.  a breakpoint exception occurs, but the corresponding handler function is swapped out?
2.  a page fault occurs, but the page fault handler is swapped out?
3.  a divide-by-zero handler causes a breakpoint exception, but the breakpoint handler is swapped out?
4.  our kernel overflows its stack and the *guard page* is hit?

Fortunately, the AMD64 manual ([PDF](https://www.amd.com/system/files/TechDocs/24593.pdf)) has an exact definition (in Section 8.2.9). According to it, a “double fault exception *can* occur when a second exception occurs during the handling of a prior (first) exception handler”. The *“can”* is important: Only very specific combinations of exceptions lead to a double fault. These combinations are:

| First Exception | Second Exception |
|----|----|
| [Divide-by-zero](https://wiki.osdev.org/Exceptions#Division_Error), [Invalid TSS](https://wiki.osdev.org/Exceptions#Invalid_TSS), [Segment Not Present](https://wiki.osdev.org/Exceptions#Segment_Not_Present), [Stack-Segment Fault](https://wiki.osdev.org/Exceptions#Stack-Segment_Fault), [General Protection Fault](https://wiki.osdev.org/Exceptions#General_Protection_Fault) | [Invalid TSS](https://wiki.osdev.org/Exceptions#Invalid_TSS), [Segment Not Present](https://wiki.osdev.org/Exceptions#Segment_Not_Present), [Stack-Segment Fault](https://wiki.osdev.org/Exceptions#Stack-Segment_Fault), [General Protection Fault](https://wiki.osdev.org/Exceptions#General_Protection_Fault) |
| [Page Fault](https://wiki.osdev.org/Exceptions#Page_Fault) | [Page Fault](https://wiki.osdev.org/Exceptions#Page_Fault), [Invalid TSS](https://wiki.osdev.org/Exceptions#Invalid_TSS), [Segment Not Present](https://wiki.osdev.org/Exceptions#Segment_Not_Present), [Stack-Segment Fault](https://wiki.osdev.org/Exceptions#Stack-Segment_Fault), [General Protection Fault](https://wiki.osdev.org/Exceptions#General_Protection_Fault) |

So, for example, a divide-by-zero fault followed by a page fault is fine (the page fault handler is invoked), but a divide-by-zero fault followed by a general-protection fault leads to a double fault.

With the help of this table, we can answer the first three of the above questions:

1.  If a breakpoint exception occurs and the corresponding handler function is swapped out, a *page fault* occurs and the *page fault handler* is invoked.
2.  If a page fault occurs and the page fault handler is swapped out, a *double fault* occurs and the *double fault handler* is invoked.
3.  If a divide-by-zero handler causes a breakpoint exception, the CPU tries to invoke the breakpoint handler. If the breakpoint handler is swapped out, a *page fault* occurs and the *page fault handler* is invoked.

In fact, even the case of an exception without a handler function in the IDT follows this scheme: When the exception occurs, the CPU tries to read the corresponding IDT entry. Since the entry is 0, which is not a valid IDT entry, a *general protection fault* occurs. We did not define a handler function for the general protection fault either, so another general protection fault occurs. According to the table, this leads to a double fault.

### Kernel Stack Overflow

Let’s look at the fourth question:

> What happens if our kernel overflows its stack and the guard page is hit?

A guard page is a special memory page at the bottom of a stack that makes it possible to detect stack overflows. The page is not mapped to any physical frame, so accessing it causes a page fault instead of silently corrupting other memory. The bootloader sets up a guard page for our kernel stack, so a stack overflow causes a *page fault*.

When a page fault occurs, the CPU looks up the page fault handler in the IDT and tries to push the [interrupt stack frame](https://os.phil-opp.com/cpu-exceptions/#the-interrupt-stack-frame) onto the stack. However, the current stack pointer still points to the non-present guard page. Thus, a second page fault occurs, which causes a double fault (according to the above table).

So the CPU tries to call the *double fault handler* now. However, on a double fault, the CPU tries to push the exception stack frame, too. The stack pointer still points to the guard page, so a *third* page fault occurs, which causes a *triple fault* and a system reboot. So our current double fault handler can’t avoid a triple fault in this case.

Let’s try it ourselves! We can easily provoke a kernel stack overflow by calling a function that recurses endlessly:

``` rust
// in src/main.rs

#[unsafe(no_mangle)] // don't mangle the name of this function
pub extern "C" fn _start() -> ! {
    println!("Hello World{}", "!");

    blog_os::init();

    fn stack_overflow() {
        stack_overflow(); // for each recursion, the return address is pushed
    }

    // trigger a stack overflow
    stack_overflow();

    […] // test_main(), println(…), and loop {}
}
```

When we try this code in QEMU, we see that the system enters a bootloop again.

So how can we avoid this problem? We can’t omit the pushing of the exception stack frame, since the CPU itself does it. So we need to ensure somehow that the stack is always valid when a double fault exception occurs. Fortunately, the x86_64 architecture has a solution to this problem.

## Summary

In this post, we learned what a double fault is and under which conditions it occurs. We added a basic double fault handler that prints an error message and added an integration test for it.

We also enabled the hardware-supported stack switching on double fault exceptions so that it also works on stack overflow. While implementing it, we learned about the task state segment (TSS), the contained interrupt stack table (IST), and the global descriptor table (GDT), which was used for segmentation on older architectures.

## What’s next?

The next post explains how to handle interrupts from external devices such as timers, keyboards, or network controllers. These hardware interrupts are very similar to exceptions, e.g., they are also dispatched through the IDT. However, unlike exceptions, they don’t arise directly on the CPU. Instead, an *interrupt controller* aggregates these interrupts and forwards them to the CPU depending on their priority. In the next post, we will explore the [Intel 8259](https://en.wikipedia.org/wiki/Intel_8259) (“PIC”) interrupt controller and learn how to implement keyboard support.
