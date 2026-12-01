# AstContext

[**python api**] All information about the AstContext Python object.

# Description

------------------------------------------------------------------------

Triton converts the x86, x86-64 and AArch64 instruction set architecture into an AST representation. This class is used to build your own AST nodes.

# Python API - Methods of the AstContext class

------------------------------------------------------------------------

- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) array(integer addrSize)**  
  Creates an `array` node.  
  e.g: `(Array (_ BitVec addrSize) (_ BitVec 8))`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) assert_([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node)**  
  Creates a `assert` node. e.g: `(assert node)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) bswap([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node)**  
  Creates a `bswap` node. e.g: `(bswap node)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) bv(integer value, integer size)**  
  Creates a `bv` node (bitvector). The `size` must be in bits.  
  e.g: `(_ bv<balue> size)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) bvadd([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node1, [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node2)**  
  Creates a `bvadd` node.  
  e.g: `(bvadd node1 epxr2)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) bvand([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node1, [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node2)**  
  Creates a `bvand` node.  
  e.g: `(bvand node1 epxr2)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) bvashr([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node1, [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node2)**  
  Creates a `bvashr` node (arithmetic shift right).  
  e.g: `(bvashr node1 epxr2)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) bvfalse(void)**  
  This is an alias on the `(_ bv0 1)` ast expression.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) concat([[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html), ...])**  
  Concatenates several nodes.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) declare([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) sort)**  
  Declare a function without argument. Mainly used to delcare a variable or an array.  
  e.g: `(declare-fun SymVar_0 () (_ BitVec 64))`
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) distinct([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node1, [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node2)**  
  Creates a `distinct` node.  
  e.g: `(distinct node1 node2)`
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) equal([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node1, [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node2)**  
  Creates an `equal` node.  
  e.g: `(= node1 epxr2)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) extract(integer high, integer low, [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node1)**  
  Creates an `extract` node. The `high` and `low` fields represent the bits position.  
  e.g: `((_ extract high low) node1)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) forall([[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html), ...], [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) body)**  
  Creates an `forall` node.  
  e.g: `(forall ((x (_ BitVec <size>)), ...) body)`.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) variable([SymbolicVariable](https://triton-library.github.io/documentation/doxygen/py_SymbolicVariable_page.html) symVar)**  
  Creates a `variable` node.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) zx(integer sizeExt, [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node1)**  
  Creates a `zx` node (zero extend).  
  e.g: `((_ zero_extend sizeExt) node1)`.

# Python API - Utility methods of the AstContext class

------------------------------------------------------------------------

- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) dereference([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node)**  
  Returns the first non referene node encountered.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) duplicate([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node)**  
  Duplicates the node and returns a new instance as [AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html).
- **[[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html), ...] search([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node, [AST_NODE](https://triton-library.github.io/documentation/doxygen/py_AST_NODE_page.html) match)**  
  Returns a list of collected matched nodes via a depth-first pre order traversal.
- **z3.ExprRef tritonToZ3([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node)**  
  Convert a Triton AST to a Z3 AST.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) unroll([AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) node)**  
  Unrolls the SSA form of a given AST.
- **[AstNode](https://triton-library.github.io/documentation/doxygen/py_AstNode_page.html) z3ToTriton(z3.ExprRef expr)**  
  Convert a Z3 AST to a Triton AST.

# Python API - Operators

------------------------------------------------------------------------

As we can not overload all AST operators only the following operators are overloaded:

| Python's Operator | e.g: SMT2-Lib format |
|-------------------|----------------------|
| a + b             | (bvadd a b)          |
| a - b             | (bvsub a b)          |
| a * b             | (bvmul a b)          |
| a / b             | (bvudiv a b)         |
| a \| b            | (bvor a b)           |
| a & b             | (bvand a b)          |
| a ^ b             | (bvxor a b)          |
| a % b             | (bvurem a b)         |
| a << b            | (bvshl a b)          |
| a >> b            | (bvlshr a b)         |
| ~a                | (bvnot a)            |
| -a                | (bvneg a)            |
| a == b            | (= a b)              |
| a != b            | (not (= a b))        |
| a <= b            | (bvule a b)          |
| a >= b            | (bvuge a b)          |
| a < b             | (bvult a b)          |
| a > b             | (bvugt a b)          |

# The SMT or Python Syntax

------------------------------------------------------------------------

By default, Triton represents semantics in [SMT-LIB](http://smtlib.cs.uiowa.edu/) which is an international initiative aimed at facilitating research and development in Satisfiability Modulo Theories (SMT). However, Triton also allows you to display your AST using a Python syntax.

``` python
>>> ctxt = TritonContext()
>>> ctxt.setArchitecture(ARCH.X86_64)
>>> ctxt.setAstRepresentationMode(AST_REPRESENTATION.PYTHON)
>>> inst = Instruction()
>>> inst.setOpcode(b"\x48\x01\xd8") # add rax, rbx
>>> inst.setAddress(0x400000)
>>> ctxt.setConcreteRegisterValue(ctxt.registers.rax, 0x1122334455667788)
>>> ctxt.setConcreteRegisterValue(ctxt.registers.rbx, 0x8877665544332211)
>>> ctxt.processing(inst)
True
>>> print(inst)
0x400000: add rax, rbx

>>> for expr in inst.getSymbolicExpressions():
...     print(expr)
...
ref_0 = ((0x1122334455667788 + 0x8877665544332211) & 0xFFFFFFFFFFFFFFFF) # ADD operation
ref_1 = (0x1 if (0x10 == (0x10 & (ref_0 ^ (0x1122334455667788 ^ 0x8877665544332211)))) else 0x0) # Adjust flag
ref_2 = ((((0x1122334455667788 & 0x8877665544332211) ^ (((0x1122334455667788 ^ 0x8877665544332211) ^ ref_0) & (0x1122334455667788 ^ 0x8877665544332211))) >> 63) & 0x1) # Carry flag
ref_3 = ((((0x1122334455667788 ^ (~(0x8877665544332211) & 0xFFFFFFFFFFFFFFFF)) & (0x1122334455667788 ^ ref_0)) >> 63) & 0x1) # Overflow flag
ref_4 = ((((((((0x1 ^ (((ref_0 & 0xFF) >> 0x0) & 0x1)) ^ (((ref_0 & 0xFF) >> 0x1) & 0x1)) ^ (((ref_0 & 0xFF) >> 0x2) & 0x1)) ^ (((ref_0 & 0xFF) >> 0x3) & 0x1)) ^ (((ref_0 & 0xFF) >> 0x4) & 0x1)) ^ (((ref_0 & 0xFF) >> 0x5) & 0x1)) ^ (((ref_0 & 0xFF) >> 0x6) & 0x1)) ^ (((ref_0 & 0xFF) >> 0x7) & 0x1)) # Parity flag
ref_5 = ((ref_0 >> 63) & 0x1) # Sign flag
ref_6 = (0x1 if (ref_0 == 0x0) else 0x0) # Zero flag
ref_7 = 0x400003 # Program Counter
```
