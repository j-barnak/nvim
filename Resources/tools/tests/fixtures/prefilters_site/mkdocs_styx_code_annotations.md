# Adding New Hook Types

## CpuEngine Backend Test Implementation

Before actually making the implementation (and because this task is pretty well defined), we’re going to make the tests first. This step is probably the most important step in the entire process. Good and thorough testing of the hooks is essential, since the rest of the emulation stack is going to be built on top of it!

In general you should always have the testing of hooks utilize a simple `TestMachine` that is easy to follow. And then make some simple assembler code that directly performs behavior that will emit the event. It’s not worth it to attempt to do anything fancy at first. While this is a unit-test for the hook code we’re adding, there’s a **lot** going on under the hood that can make things go wrong.

``` rust
#[test]
#[cfg_attr(miri, ignore)]
#[cfg_attr(asan, ignore)]
fn test_unmapped_read_hooks() {
    // tests that the hook gets called when we read from an unmapped address

    // (1) test fixture will attempt to read from address `0x9999`
    let machine = TestMachine::with_code("movw r1, #0x9999;ldr r4, [r1];");

    // create the callback variant without userdata
    let cb = |cpu: &CpuBackend, addr: u64, size: u32, fault_data: MemFaultData| {
        println!(
            "unmapped fault: 0x{:x} of size: {}, type: {:?}",
            addr, size, fault_data
        );

        cpu.write_register(ArmRegister::R2, 1u32).unwrap();


        false
    };

    // create the callback variant with userdata
    let cb_data = |cpu: &CpuBackend,
                   addr: u64,
                   size: u32,
                   fault_data: MemFaultData,
                   userdata: HookUserData| {
        let value = userdata.downcast_ref::<String>().unwrap();

        println!(
            "unmapped fault: 0x{:x} of size: {}, type: {:?}",
            addr, size, fault_data
        );
        println!("\twith userdata: {:?}", value);

        cpu.write_register(ArmRegister::R3, 1u32).unwrap();

        false
    };

    // (2) insert hooks and collect tokens for removal later
    let token1 = machine
        .proc
        .unmapped_fault_hook(0, u64::MAX, Box::new(cb))
        .unwrap();
    let token2 = machine
        .proc
        .unmapped_fault_hook_data(
            0,
            u64::MAX,
            Box::new(cb_data),
            Arc::new(String::from("userdata!")),
        )
        .unwrap();

    // (3) run the code, and assert that the exit condition is our unmapped read
    machine.run_and_assert_exit_reason(TargetExitReason::UnmappedMemoryRead);

    let end_pc = machine.proc.pc().unwrap();

    // (4) basic assertions are correct
    assert_eq!(
        0x4004u64, end_pc,
        "Stopped at incorrect instruction: {:#x}",
        end_pc,
    );
    assert_eq!(
        0x9999,
        machine.proc.read_register::<u32>(ArmRegister::R1).unwrap(),
        "r1 is incorrect immediate value",
    );

    // (5) assertions to test that the hooks we successfully called
    assert_eq!(
        1,
        machine.proc.read_register::<u32>(ArmRegister::R2).unwrap(),
        "normal hook failed"
    );
    assert_eq!(
        1,
        machine.proc.read_register::<u32>(ArmRegister::R3).unwrap(),
        "userdata hook failed"
    );

    // removal of hooks is correct
    machine.proc.delete_hook(token1).unwrap();
    machine.proc.delete_hook(token2).unwrap();
```

1.  > [!NOTE] Test Machine fixture
    > In this case we re-use the in-tree `TestMachine`, but you could also make your own, use a `CpuBackendBuilder`, `ProcessorBuilder` etc.

2.  > [!NOTE] HookToken management
    > Here we make sure to keep track of the `HookToken`’s so we can ensure that the backend can remove them later. It’s important to ensure things cleanup nicely

3.  > [!NOTE] Behavior Assertion
    > This method is probably not the best practice, but it’s going to spot implementation errors fast and its pretty self explanatory what’s going on.

4.  > [!NOTE] Simple Assertions
    > Some might argue these aren’t helpful, but this is testing and abstracting over an entire other codebase, so it’s nice to ensure that it’s doing what we assume it is, think of it like an integration test

5.  > [!NOTE] Test Assertions
    > These assertions are the ones actually asserting that our hooks were called, and able to execute our code correctly.

Now that we have the basic read implementation for the unmapped fault, we can extrapolate the remaining 3 tests we need to write, and knock them out! The only difference for the write case is changing the `ldr` instruction to a `str`, and the difference from the unmapped fault to the protection fault is to change the protection of the region, and then read + write from the region.
