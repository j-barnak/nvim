# A compact relocation format for ELF

This article introduces CREL (previously known as RELLEB), a new relocation format offering incredible size reduction ([LLVM implementation in my fork](https://github.com/MaskRay/llvm-project/tree/demo-crel)).

ELF's design emphasizes natural size and alignment guidelines for its control structures. This principle, outlined in Proceedings of the Summer 1990 USENIX Conference, *ELF: An Object File to Mitigate Mischievous Misoneism*, promotes ease of random access for structures like program headers, section headers, and symbols.

> All data structures that the object file format defines follow the "natural" size and alignment guidelines for the relevant class. If necessary, data structures contain explicit padding to ensure 4-byte alignment for 4-byte objects, to force structure sizes to a multiple of four, etc. Data also have suitable alignment from the beginning of the file. Thus, for example, a structure containing an Elf32_Addr member will be aligned on a 4-byte boundary within the file. Other classes would have appropriately scaled definitions. To illustrate, the 64-bit class would define Elf64 Addr as an 8-byte object, aligned on an 8-byte boundary. Following the strictest alignment for each object allows the format to work on any machine in a class. That is, all ELF structures on all 32-bit machines have congruent templates. For portability, ELF uses neither bit-fields nor floating-point values, because their representations vary, even among pro- cessors with the same byte order. Of course the programs in an ELF file may use these types, but the format itself does not.

While RISC architectures often require multiple relocations with different types to access global data, making type omission slightly less beneficial than x86, the frequent use of call instructions offers large size reduction with type omission.

With a limited number of types and frequent zero addends (except `R_*_RELATIVE` and `R_*_IRELATIVE`), dynamic relocations also benefit from type/addend omission.

------------------------------------------------------------------------

I have developed a prototype at [https://github.com/MaskRay/llvm-project/tree/demo-crel](https://github.com/MaskRay/llvm-project/tree/demo-crel). CREL demonstrates superrior size reduction compared to the `SHF_COMPRESSED SHT_RELA` approach.

### LEB128 among variable-length integer encodings

LEB128 and UTF-8 stand out as the two most commonly used byte-oriented, variable-length integer encoding schemes. Binary encodings often employ LEB128. While alternatives like PrefixVarInt (or a suffix-based variant) might excel when encoding larger integers, LEB128 offers advantages when most integers fit within one or two bytes, as it avoids the need for shift operations in the common one-byte representation.

``` c
#include <assert.h>
#include <stdbit.h>
#include <stdio.h>
#include <string.h>
#include <inttypes.h>

/*
little-endian suffix varint

xxxxxxx1:      7 value bits, 1 byte
xxxxxx10 ...: 14 value bits, 2 bytes
xxxxx100 ...: 21 value bits, 3 bytes
xxxx1000 ...: 28 value bits, 4 bytes
xxx10000 ...: 35 value bits, 5 bytes
xx100000 ...: 42 value bits, 6 bytes
x1000000 ...: 49 value bits, 7 bytes
10000000 ...: 56 value bits, 8 bytes
00000000 xxxxxxx1 ...: 63 value bits, 9 bytes
00000000 xxxxxx10 ...: 70 value bits, 10 bytes

(We could also take bit 9 and use 00000000 xxxxxxx0 ... (71 value bits))
*/

typedef __uint128_t u128;
typedef uint64_t uu64 [[gnu::aligned(1)]];

// Read variable-length unsigned 70-bit integer
u128 read_suffixvarint(unsigned char **buf) {
  uint64_t x = *(uu64 *)*buf;
  if ((*buf)[0] == 0x00) {
    unsigned char b1 = (*buf)[1];
    if ((b1 & 0x01) == 0x01) {
      // 9 bytes: 00000000 xxxxxxx1 ... (63 value bits)
      *buf += 9;
      return *(uu64 *)(*buf - 8) >> 1;
    }

    // 10 bytes: 00000000 xxxxxx10 ... (70 value bits)
    *buf += 10;
    uint64_t low = *(uu64 *)(*buf - 9) >> 2;
    return low | ((u128)((*buf)[-1]) << 62);
  }

  unsigned n = stdc_trailing_zeros(x) + 1;
  *buf += n;
  return x << (64 - 8 * n) >> (64 - 7 * n);
}

// Write variable-length unsigned 70-bit integer
unsigned write_suffixvarint(unsigned char *buf, u128 x) {
  assert(x < ((u128)1 << 70) && "needs modification to handle wider integers");
  unsigned sig_bits = x ? 128 - stdc_leading_zeros(x) : 1;
  unsigned n = sig_bits >= 64 ? 10 : (sig_bits + 6) / 7;
  if (n > 8) {
    if (n == 9) {
      // 9 bytes: 00000000 xxxxxxx1 ...
      buf[0] = 0x00;
      *(uu64 *)(buf + 1) = (x << 1) | 1;
      return 9;
    }

    // 10 bytes: 00000000 xxxxxx10 ...
    buf[0] = 0x00;
    *(uu64 *)(buf + 1) = (x << 2) | 2;
    buf[9] = x >> 62;
    return 10;
  }

  *(uu64 *)buf = (x << n) | (1ull << (n - 1));
  return n;
}

static void print_u128(u128 x) {
  if (x > UINT64_MAX)
    printf("%4llx%016llx", (unsigned long long)(x >> 64), (unsigned long long)x);
  else
    printf("%20llx", (unsigned long long)x);
}

int main() {
  unsigned char buf[16];
  const u128 tests[] = {
      0,
      1,
      127,
      128,
      255,
      1000,
      16383,
      16384,
      0x7fffffffffffffull,
      0xffffffffffffffull,
      0x7fffffffffffffffull,
      0x8000000000000000ull,
      0xffffffffffffffffull,
      (u128)0xffffffffffffffffull << 1,
      (u128)0xffffffffffffffffull << 6,
  };

  for (int i = 0; i < sizeof(tests)/sizeof(tests[0]); i++) {
    u128 original = tests[i];
    memset(buf, 0, sizeof(buf));
    unsigned bytes = write_suffixvarint(buf, original);
    unsigned char *ptr = buf;
    u128 decoded = read_suffixvarint(&ptr);
    print_u128(original);
    printf(" | Bytes: %2u | Hex: ", bytes);
    for (unsigned j = 0; j < bytes; j++)
      printf("%02x ", buf[j]);
    printf("| Decoded: ");
    print_u128(decoded);
    printf(" | %s\n", (original == decoded) ? "✓" : "✗");
  }
  return 0;
}
```

### Experiments

| build         | format | `.o size`  | `size(.rel*)` | .o size decrease |
|---------------|--------|------------|---------------|------------------|
| -O3           | RELA   | 136012504  | 28235448      |                  |
| -O3           | CREL   | 111583312  | 3806234       | 18.0%            |
| aarch64 -O3   | RELA   | 124965808  | 25855800      |                  |
| aarch64 -O3   | CREL   | 102529784  | 3388307       | 18.0%            |
| ppc64le -O3   | RELA   | 129017272  | 26589192      |                  |
| ppc64le -O3   | CREL   | 105860576  | 3432419       | 17.9%            |
| riscv64 -O3   | RELA   | 227189744  | 91396344      |                  |
| riscv64 -O3   | CREL   | 149343352  | 13549699      | 34.3%            |
| -O1 -g        | RELA   | 1506173760 | 340965576     |                  |
| -O1 -g        | CREL   | 1202445768 | 37237274      | 20.2%            |
| -O3 -g $SPLIT | RELA   | 549003848  | 104227128     |                  |
| -O3 -g $SPLIT | CREL   | 459768736  | 14992114      | 16.3%            |

`SPLIT="-gpubnames -gsplit-dwarf"`

Let's compare x86_64 -O3 builds of lld. `size(.crel*)/size(.rel*) = 3806234 / 28235448`, 13.5%. The total .o file size has decreased by 18.0%. In addition, the maximum resident set size of the linker (also lld) using mimalloc has decreased by 4.2%.

### Marker relocations

Marker relocations are utilized to indicate certain linker optimization/relaxation is applicable. While many marker relocations are used scarcely, RISC-V relocatable files are typically filled up with `R_RISCV_RELAX` relocations. Their size contribution is quite substantial.

### `.llvm_addrsig`

On many Linux targets, Clang emits a special section called `.llvm_addrsig` (type `SHT_LLVM_ADDRSIG`, LLVM address-significance table) by default to allow `ld.lld --icf=safe`. The `.llvm_addrsig` section stores symbol indexes in ULEB128 format, independent of relocations. Consequently, tools like `ld -r` and objcopy risk invalidate the section due to symbol table modifications.

Ideally, using relocations would allow certain operations. However, the size concern of REL/RELA in ELF hinders this approach. In contrast, lld's Mach-O port [chose](https://discourse.llvm.org/t/problems-with-mach-o-address-significance-table-generation/63392) a relocation-based representation for `__DATA,__llvm_addrsig`.

If CREL is adopted, we can consider switching to the relocation representation.

*Add text below:*

- `DT_CREL` - This element is similar to `DT_REL`, except its table uses the CREL format. The relocation count can be inferred from the header.

*Update `DT_PLTREL` and `DT_PLTRELSZ`:*

- `DT_PLTRELSZ`: This element holds the total size, in bytes, of the relocation entries associated with the procedure linkage table. If an entry of type `DT_JMPREL` is present and the `DT_PLTREL` entry value is `DT_REL` or `DT_RELA`, a `DT_PLTRELSZ` must accompany it.
- `DT_PLTREL`: This member specifies the type of relocation entry to which the procedure linkage table refers. The `d_val` member holds `DT_REL`, `DT_RELA`, or `DT_CREL`, as appropriate. All relocations in a procedure linkage table must use the same relocation type.
