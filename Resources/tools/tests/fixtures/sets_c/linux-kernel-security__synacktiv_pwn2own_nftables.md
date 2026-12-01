# Old bug, shallow bug: Exploiting Ubuntu at Pwn2Own Vancouver 2023

Rédigé par Tanguy Dubroca - 01/09/2023 - dans Exploit

At this year Pwn2Own Vancouver we demonstrated Local Escalation of Privilege (LPE) exploits for the three desktop operating systems present at the competition: Windows, MacOS and Linux (Ubuntu). This blogpost explores the Ubuntu entry exploiting CVE-2023-35001, a 9 year old vulnerability in the Linux Kernel.

## Introduction

The surface available at Pwn2Own for LPEs is restricted to the kernel code. Through a survey of public exploits at the time of research, we found two areas in particular which were heavily targeted for exploitation.

## Exploit

### nftables 101: Core objects

The nftables subsystem implements a register based virtual machine for packet filtering. It revolves around a few nested components: tables, chains, rules and expressions.

Expressions are the lowest level object and the actual instructions executed by the vm. They operate on the payload or metadata of incoming packets and implement basic operations (byte comparisons, arithmetic operations, set manipulation, ...). In memory, expressions are composed of a vtable pointer followed by variable length expression specific data:

``` cpp
struct nft_expr {
    const struct nft_expr_ops *ops;
    unsigned char data[]
        __attribute__((aligned(__alignof__(u64))));
};
```

### Vulnerability description

The vulnerability found during the audit occurs during the evaluation of the `nft_byteorder` expression. This operation implements endianness swapping of the vm's register contents. It takes in a length, representing the total number of bytes on which to operate, as well an element size which can be 2, 4 or 8 bytes wide. The vulnerability occurs in the handling of 16 bits elements:

``` cpp
void nft_byteorder_eval(const struct nft_expr *expr,
          struct nft_regs *regs,
          const struct nft_pktinfo *pkt)
{
  const struct nft_byteorder *priv = nft_expr_priv(expr);
  u32 *src = &regs->data[priv->sreg];
  u32 *dst = &regs->data[priv->dreg];
  union { u32 u32; u16 u16; } *s, *d; // <---- [1]
  unsigned int i;

  s = (void *)src;
  d = (void *)dst;

  switch (priv->size) {
  case 8: {
            // ...
  }
  case 4:
      switch (priv->op) {
      case NFT_BYTEORDER_NTOH:
          for (i = 0; i < priv->len / 4; i++)
              d[i].u32 = ntohl((__force __be32)s[i].u32);
          break;
      case NFT_BYTEORDER_HTON:
          for (i = 0; i < priv->len / 4; i++)
              d[i].u32 = (__force __u32)htonl(s[i].u32);
          break;
      }
      break;
  case 2:
      switch (priv->op) {
      case NFT_BYTEORDER_NTOH:
          for (i = 0; i < priv->len / 2; i++)
              d[i].u16 = ntohs((__force __be16)s[i].u16); // <---- [2]
          break;
      case NFT_BYTEORDER_HTON:
          for (i = 0; i < priv->len / 2; i++)
              d[i].u16 = (__force __u16)htons(s[i].u16); // <---- [2]
          break;
      }
      break;
  }
}
```

In **[1]**, 2 pointers to an anonymous union are defined. These pointers are then aliased to the source and destination pointers defined above. The `sreg` and `dreg` fields of `priv` are correctly checked during the configuration phase, so `src` and `dst` are always in bounds. The same is true for the `len` field of `priv`.

The code for handling 4 bytes and 2 bytes elements uses the union for accessing the elements. While this implementation is valid for 4 bytes elements, it is invalid for handling the 2 bytes elements in **[2]**. In C, the size of an union is the size of its largest element. In this case the array accesses will be aligned on 4 bytes, regardless of the element size. This allows in the 2 bytes case to access memory out of bounds, which is on the stack as this is where the array of registers is allocated. The expected and actual behavior of the operation can be seen in the following illustration:

![Expected behavior](https://www.synacktiv.com/sites/default/files/inline-images/oob-expected_1.webp)

![Actual behavior](https://www.synacktiv.com/sites/default/files/inline-images/oob-real_1.webp)

### Exploit outline

The out-of-bounds access primitive has the following constraints:

- All accesses are 2 bytes wide
- All accesses are aligned on 4 bytes
- `priv->length` is still checked, and the overflow range is limited to few dozen bytes after the array

The jumpstack entry can be leaked through the registers by making the destination register point to the beginning of the array and the source to the end, where it will read out-of-bounds.

![Jumpstack leak](https://www.synacktiv.com/sites/default/files/inline-images/oob_leak.webp)

The registers in blue in the figure contain parts of the jumpstack pointers (bits [0:15] and [32:47]). They can be recovered from userland by writing them to a map object using the `nft_dynset` expression.

To overwrite the pointers, the rule doing the leak must be flushed and its expressions replaced by the opposite of the leak. Source and destination registers are swapped, and the chosen value for the overwrite must be placed inside the register array. Do note that at some point `src` will overlap with a value written through `dst`. Effectively, the values we input for the overwrite will be byteswapped twice before being written out-of-bounds.

![Jumpstack write](https://www.synacktiv.com/sites/default/files/inline-images/oob_write.webp)

In the end the setup consists of two chains:

- The **base-chain**, whose role is to jump to another chain to fill the jumpstack and store the leak pointer in a set
- The **leak-chain**, whose role is to contain the leak and overwrite operation
