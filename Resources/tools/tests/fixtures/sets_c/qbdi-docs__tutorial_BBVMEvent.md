# Basic block events

## Introduction

The [Instrument Callback](https://qbdi.readthedocs.io/en/stable/api_description.html#api-desc-instcallback) can insert callbacks on all or specific instructions. With a callback on every instruction, it’s trivial to follow the execution pointer and obtain a trace of the execution. However, performances are bad because the execution is stopped on each instruction for the callback to be run. For some traces, a higher-level callback may have better performances.

The [VM callbacks](https://qbdi.readthedocs.io/en/stable/api_description.html#api-desc-vmcallback) is called when some conditions are reached during the execution. This tutorial introduces 3 *VMEvent*:

- `BASIC_BLOCK_NEW` is triggered when a new basic block has been instrumented and added to the cache. It can be used to create coverage of the execution.
- `BASIC_BLOCK_ENTRY` is triggered before the execution of a basic block.
- `BASIC_BLOCK_EXIT` is triggered after the execution of a basic block.

## A basic block in QBDI

QBDI doesn’t analyze the whole program before the run. Basic blocks are dynamically detected and so may not match basic blocks given by other tools. In QBDI, a basic block is a sequence of consecutive instructions that do not modify the instruction pointer except for the last one. Any instruction that may modify the instruction pointer (method call, jump, conditional jump, method return, …) are always the last instruction of a basic block.

For QBDI, is the beginning for a basic block:

- the very first instruction to be executed in QBDI;
- the first instruction to be executed after the end of the previous basic block;
- the first instruction to be executed if the user modifies the execution flow (add a new callback, clear the cache, return `BREAK_TO_VM`, …)

Due to the dynamic detection of the basic block, basic blocks may overlap each other. This behavior can be observed in the following code:

``` nasm
# BB
   push rbp                          # 0x1000
   mov  rbp, rsp                     # 0x1001
   mov  dword ptr [rbp - 0x14], edi  # 0x1004
   mov  edx, dword ptr [rbp - 0x14]  # 0x1007
   mov  eax, edx                     # 0x100a
   shl  eax, 2                       # 0x100c
   add  eax, edx                     # 0x100f
   mov  dword ptr [rbp - 4], eax     # 0x1011
   cmp  dword ptr [rbp - 0x14], 0xa  # 0x1014
   jle  0x1027                       # 0x1018
# BB
   add  dword ptr [rbp - 4], 0x33    # 0x101e
   jmp  0x1033                       # 0x1022
# BB
   mov  eax, dword ptr [rbp - 4]     # 0x1027
   imul eax, eax                     # 0x102a
   add  eax, 0x57                    # 0x102d
   mov  dword ptr [rbp - 4], eax     # 0x1030
# BB
   mov  edx, dword ptr [rbp - 4]     # 0x1033
   mov  eax, dword ptr [rbp - 0x14]  # 0x1036
   add  eax, edx                     # 0x1039
   pop  rbp                          # 0x103b
   ret                               # 0x103c
```

In this snippet, QBDI can detect 4 different basic blocks. If the first jump isn’t taken:

- The begin of the method, between 0x1000 and 0x101e;
- The block between 0x101e and 0x1027;
- The last block between 0x1033 and 0x103d.

If the first jump is taken:

- The begin of the method, between 0x1000 and 0x101e;
- The last block between 0x1027 and 0x103d.

## Getting basic block information

To receive basic block information, a `VMCallback` should be registered to the VM with `addVMEventCB` for one of `BASIC_BLOCK_*` events. Once a registered event occurs, the callback is ran with a description of the VM (`VMState`).

The address of the current basic block can be retrieved with `VMState.basicBlockStart` and `VMState.basicBlockEnd`.

> [!NOTE]
> A callback may register for both `BASIC_BLOCK_NEW` and `BASIC_BLOCK_ENTRY` events but would be called only once would these two events happen at the same time. You can retrieve the events that triggered the callback in `VMState.event`.

The following example registers for the three events in the VM and displays the basic block’s bounds.

### C basic block information

Reference: [`VMCallback`](https://qbdi.readthedocs.io/en/stable/api_c.html#_CPPv410VMCallback), [`qbdi_addVMEventCB()`](https://qbdi.readthedocs.io/en/stable/api_c.html#_CPPv417qbdi_addVMEventCB13VMInstanceRef7VMEvent10VMCallbackPv), [`VMState`](https://qbdi.readthedocs.io/en/stable/api_c.html#_CPPv47VMState)

``` c
VMAction vmcbk(VMInstanceRef vm, const VMState* vmState, GPRState* gprState, FPRState* fprState, void* data) {

    printf("start:0x%" PRIRWORD ", end:0x%" PRIRWORD "%s%s%s\n",
        vmState->basicBlockStart,
        vmState->basicBlockEnd,
        (vmState->event & QBDI_BASIC_BLOCK_NEW)? " BASIC_BLOCK_NEW":"",
        (vmState->event & QBDI_BASIC_BLOCK_ENTRY)? " BASIC_BLOCK_ENTRY":"",
        (vmState->event & QBDI_BASIC_BLOCK_EXIT)? " BASIC_BLOCK_EXIT":"");
    return QBDI_CONTINUE;
}

qbdi_addVMEventCB(vm, QBDI_BASIC_BLOCK_NEW | QBDI_BASIC_BLOCK_ENTRY | QBDI_BASIC_BLOCK_EXIT, vmcbk, NULL);
```

### C++ basic block information

Reference: [`QBDI::VMCallback`](https://qbdi.readthedocs.io/en/stable/api_cpp.html#_CPPv4N4QBDI10VMCallbackE), [`QBDI::VM::addVMEventCB()`](https://qbdi.readthedocs.io/en/stable/api_cpp.html#_CPPv4N4QBDI2VM12addVMEventCBE7VMEvent10VMCallbackPv), [`QBDI::VMState`](https://qbdi.readthedocs.io/en/stable/api_cpp.html#_CPPv4N4QBDI7VMStateE)

``` cpp
QBDI::VMAction vmcbk(QBDI::VMInstanceRef vm, const QBDI::VMState* vmState, QBDI::GPRState* gprState, QBDI::FPRState* fprState, void* data) {

    std::cout << std::setbase(16) << "start:0x" << vmState->basicBlockStart
              << ", end:0x" << vmState->basicBlockEnd;
    if (vmState->event & QBDI::BASIC_BLOCK_NEW) {
        std::cout << " BASIC_BLOCK_NEW";
    }
    if (vmState->event & QBDI::BASIC_BLOCK_ENTRY) {
        std::cout << " BASIC_BLOCK_ENTRY";
    }
    if (vmState->event & QBDI::BASIC_BLOCK_EXIT) {
        std::cout << " BASIC_BLOCK_EXIT";
    }
    std::cout << std::endl;
    return QBDI::CONTINUE;
}

vm.addVMEventCB(QBDI::BASIC_BLOCK_NEW | QBDI::BASIC_BLOCK_ENTRY | QBDI::BASIC_BLOCK_EXIT, vmcbk, nullptr);
```

### PyQBDI basic block information

Reference: [`pyqbdi.VMCallback()`](https://qbdi.readthedocs.io/en/stable/api_pyqbdi.html#pyqbdi.pyqbdi.VMCallback), [`pyqbdi.VM.addVMEventCB()`](https://qbdi.readthedocs.io/en/stable/api_pyqbdi.html#pyqbdi.VM.addVMEventCB), [`pyqbdi.VMState`](https://qbdi.readthedocs.io/en/stable/api_pyqbdi.html#pyqbdi.VMState)

``` python
def vmcbk(vm, vmState, gpr, fpr, data):
    # user callback code

    print("start:0x{:x}, end:0x{:x} {}".format(
        vmState.basicBlockStart,
        vmState.basicBlockEnd,
        vmState.event & (pyqbdi.BASIC_BLOCK_NEW | pyqbdi.BASIC_BLOCK_ENTRY | pyqbdi.BASIC_BLOCK_EXIT) ))
    return pyqbdi.CONTINUE

vm.addVMEventCB(pyqbdi.BASIC_BLOCK_NEW | pyqbdi.BASIC_BLOCK_ENTRY | pyqbdi.BASIC_BLOCK_EXIT, vmcbk, None)
```

### Frida/QBDI basic block information

Reference: [`VMCallback()`](https://qbdi.readthedocs.io/en/stable/api_js.html#VMCallback), [`VM.addVMEventCB()`](https://qbdi.readthedocs.io/en/stable/api_js.html#VM.addVMEventCB), [`VMState()`](https://qbdi.readthedocs.io/en/stable/api_js.html#VMState)

``` js
var vmcbk = vm.newVMCallback(function(vm, state, gpr, fpr, data) {
    var msg = "start:0x" + state.basicBlockStart.toString(16) + ", end:0x" + state.basicBlockEnd.toString(16);
    if (state.event & VMEvent.BASIC_BLOCK_NEW) {
        msg = msg + " BASIC_BLOCK_NEW";
    }
    if (state.event & VMEvent.BASIC_BLOCK_ENTRY) {
        msg = msg + " BASIC_BLOCK_ENTRY";
    }
    if (state.event & VMEvent.BASIC_BLOCK_EXIT) {
        msg = msg + " BASIC_BLOCK_EXIT";
    }
    console.log(msg);
    return VMAction.CONTINUE;
});

vm.addVMEventCB(VMEvent.BASIC_BLOCK_NEW | VMEvent.BASIC_BLOCK_ENTRY | VMEvent.BASIC_BLOCK_EXIT, vmcbk, null);
```
