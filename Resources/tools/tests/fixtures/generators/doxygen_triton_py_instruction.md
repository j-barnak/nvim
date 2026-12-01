# Instruction

[**python api**] All information about the Instruction Python object.

# Description

------------------------------------------------------------------------

This object is used to represent an Instruction.

## Constructor

``` python
>>> inst = Instruction()
>>> inst.setAddress(0x40000)
>>> inst.setOpcode(b"\x48\xC7\xC0\x01\x00\x00\x00")
>>> ctxt.processing(inst)
0
>>> print(inst)
0x40000: mov rax, 1
```

``` python
>>> inst = Instruction(b"\x48\xC7\xC0\x01\x00\x00\x00")
>>> inst.setAddress(0x40000)
>>> ctxt.processing(inst)
0
>>> print(inst)
0x40000: mov rax, 1
```

# Python API - Methods of the Instruction class

------------------------------------------------------------------------

- **integer getAddress(void)**  
  Returns the address of the instruction.
- **integer getCodeCondition(void)**  
  Returns the code condition of the instruction (mainly used for AArch64).
- **string getDisassembly(void)**  
  Returns the disassembly of the instruction.
- **[tuple, ...] getLoadAccess(void)**  
  Returns the list of all implicit and explicit LOAD accesses as a list of tuple <[MemoryAccess](https://triton-library.github.io/documentation/doxygen/py_MemoryAccess_page.html), [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html)>.
- **integer getNextAddress(void)**  
  Returns the next address of the instruction.
- **bytes getOpcode(void)**  
  Returns the opcode of the instruction.
- **[[Immediate](https://triton-library.github.io/documentation/doxygen/py_Immediate_page.html), [MemoryAccess](https://triton-library.github.io/documentation/doxygen/py_MemoryAccess_page.html), [Register](https://triton-library.github.io/documentation/doxygen/py_Register_page.html), ...] getOperands(void)**  
  Returns the operands of the instruction as a list of [Immediate](https://triton-library.github.io/documentation/doxygen/py_Immediate_page.html), [MemoryAccess](https://triton-library.github.io/documentation/doxygen/py_MemoryAccess_page.html) or [Register](https://triton-library.github.io/documentation/doxygen/py_Register_page.html).
- **[PREFIX](https://triton-library.github.io/documentation/doxygen/py_PREFIX_page.html) getPrefix(void)**  
  Returns the instruction prefix. Mainly used for X86.
