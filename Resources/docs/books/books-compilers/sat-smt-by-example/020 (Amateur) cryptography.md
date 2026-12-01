# (Amateur) cryptography

## 19.1 Professional cryptography

Let’s back to the method we previously used (17.1) to construct expressions using running Python function.

We can try to build expression for the output of XXTEA encryption algorithm:

<https://smt.st/current_tree/crypto/xxtea.py> A key is chosen according to input data, and, obviously, we can’t know it during symbolic execution, so we leave expression like `k[...]`.

Now results for just one round, for each of 4 outputs:

<https://smt.st/current_tree/crypto/1round.txt> Somehow, the size of the expression for each subsequent output is bigger. I hope I haven’t been mistaken? And this is just for 1 round. For 2 rounds, size of all 4 expression is ≈ 970KB. For 3 rounds, this is ≈ 115MB. For 4 rounds, I have not enough RAM on my computer. Expressions exploding exponentially. And there are 19 rounds. You can weigh it.

Perhaps, you can simplify these expressions: there are a lot of excessive parenthesis, but I’m highly pessimistic, cryptoalgorithms constructed in such a way to not have any spare operations.

In order to crack it, you can use these expressions as system of equation and try to solve it using SMT-solver. This is called “algebraic attack”.

In other words, theoretically, you can build a system of equation like this: MD5(x) = 12341234..., but expressions are so huge so it’s impossible to solve them. Yes, cryptographers are fully aware of this and one of the goals of the successful cipher is to make expressions as big as possible, using reasonable time and size of algorithm.

Nevertheless, you can find numerous papers about breaking these cryptosystems with reduced number of rounds: when expression isn’t exploded yet, sometimes it’s possible. This cannot be applied in practice, but such an experience has some interesting theoretical uses.

### 19.1.1 Attempts to break “serious” crypto

CryptoMiniSat itself exist to support XOR operation, which is ubiquitous in cryptography.

- Bitcoin mining with CBMC and SAT solver: <http://jheusser.github.io/2013/02/03/satcoin.html>, <https://github.com/msoos/sha256-sat-bitcoin>.
- [Alexander Semenov, attempts to break A5/1, etc. (Russian presentation)](http://2015.phdays.ru/program/dev/40400/)
- [Vegard Nossum - SAT-based preimage attacks on SHA-1](https://yurichev.com/mirrors/SAT_SMT_crypto/thesis-output.pdf)
- [Algebraic Attacks on the Crypto-1 Stream Cipher in MiFare Classic and Oyster Cards](https://yurichev.com/mirrors/SAT_SMT_crypto/166.pdf)
- [Attacking Bivium Using SAT Solvers](https://yurichev.com/mirrors/SAT_SMT_crypto/Attacking-Bivium-Using-SAT-Solvers.pdf)
- [Extending SAT Solvers to Cryptographic Problems](https://yurichev.com/mirrors/SAT_SMT_crypto/Extending_SAT_2009.pdf)
- [Applications of SAT Solvers to Cryptanalysis of Hash Functions](https://yurichev.com/mirrors/SAT_SMT_crypto/sat-hash.pdf)
- [Algebraic-Differential Cryptanalysis of DES](https://yurichev.com/mirrors/SAT_SMT_crypto/slidesC2DES.pdf)
- Attempt to break Speck cipher: <https://github.com/TechSecCTF/z3_splash_class>.

## 19.2 Amateur cryptography

(Another term is Low-Complexity Cryptography.)

This is what you can find in serial numbers, license keys, executable file packers, CTF[^1], malware, etc. Sometimes even ransomware (but rarely nowadays, in 2017-2021).

Java obfuscators encrypts text strings using very simple algorithms. Amateur cryptography is often can be broken using SMT solver, or even KLEE.

Amateur cryptography is usually based not on theory, but on visual complexity: if its creator getting results which are seems chaotic enough, often, one stops to improve it further. This is security based not even on obscurity, but on a chaotic mess. This is also sometimes called “The Fallacy of Complex Manipulation” [see [RFC4086](https://tools.ietf.org/html/rfc4086)].

Devising your own cryptoalgorithm is a very tricky thing to do. This can be compared to devising your own PRNG. Even famous Donald Knuth in 1959 constructed one, and it was visually very complex, but, as it turns out in practice, it has very short cycle of length 3178 [see TAOCP vol.II page 4, (1997).]

The very first problem is that making an algorithm which can generate very long expressions is tricky thing itself. A common mistake is to use operations like XOR and rotations/permutations, which can’t help much. Even worse: some people think that XORing a value several times can be better, like: (x⊕1234)⊕ 5678. Obviously, these two XOR operations (or more precisely, any number of it) can be reduced to a single one. Same story about applied operations like addition and subtraction—they all also can be reduced to single one.

Real cryptoalgorithms, like IDEA, can use several operations from different groups, like XOR, addition and multiplication. Applying them all in specific order will make resulting expression irreducible.

When I prepared this article, I tried to make an example of such amateur hash function:

```c
// copypasted from http://blog.regehr.org/archives/1063
uint32_t rotl32b (uint32_t x, uint32_t n)
{
    assert (n<32);
    if (!n) return x;
    return (x<<n) | (x>>(32-n));
}

uint32_t rotr32b (uint32_t x, uint32_t n)
{
    assert (n<32);
    if (!n) return x;
    return (x>>n) | (x<<(32-n));
}

void megahash (uint32_t buf[4])
{
    for (int i=0; i<4; i++)
     {
        uint32_t t0=buf[0]^0x12345678^buf[1];
        uint32_t t1=buf[1]^0xabcdef01^buf[2];
        uint32_t t2=buf[2]^0x23456789^buf[3];
        uint32_t t3=buf[3]^0x0abcdef0^buf[0];

        buf[0]=rotl32b(t0, 1);
        buf[1]=rotr32b(t1, 2);
        buf[2]=rotl32b(t2, 3);
        buf[3]=rotr32b(t3, 4);
     };
};

int main()
{
    uint32_t buf[4];
    klee_make_symbolic(buf, sizeof buf);
    megahash (buf);
    if (buf[0]==0x18f71ce6      // or whatever
            && buf[1]==0xf37c2fc9
            && buf[2]==0x1cfe96fe
            && buf[3]==0x8c02c75e)
        klee_assert(0);
};
```

KLEE can break it with little effort. Functions of such complexity is common in shareware, which checks license keys, etc.

Here is how we can make its work harder by making rotations dependent of inputs, and this makes number of possible inputs much, much bigger:

```c
void megahash (uint32_t buf[4])
{
    for (int i=0; i<16; i++)
     {
        uint32_t t0=buf[0]^0x12345678^buf[1];
        uint32_t t1=buf[1]^0xabcdef01^buf[2];
        uint32_t t2=buf[2]^0x23456789^buf[3];
        uint32_t t3=buf[3]^0x0abcdef0^buf[0];

        buf[0]=rotl32b(t0, t1&0x1F);
        buf[1]=rotr32b(t1, t2&0x1F);
        buf[2]=rotl32b(t2, t3&0x1F);
        buf[3]=rotr32b(t3, t0&0x1F);
     };
};
```

Addition (or modular addition[^2], as cryptographers say) can make things even harder:

```c
void megahash (uint32_t buf[4])
{
    for (int i=0; i<4; i++)
     {
        uint32_t t0=buf[0]^0x12345678^buf[1];
        uint32_t t1=buf[1]^0xabcdef01^buf[2];
        uint32_t t2=buf[2]^0x23456789^buf[3];
        uint32_t t3=buf[3]^0x0abcdef0^buf[0];

        buf[0]=rotl32b(t0, t2&0x1F)+t1;
        buf[1]=rotr32b(t1, t3&0x1F)+t2;
        buf[2]=rotl32b(t2, t1&0x1F)+t3;
        buf[3]=rotr32b(t3, t2&0x1F)+t4;
     };
};
```

Heavy operations for SAT/SMT are shifts/rotates by a variable, division, remainder. Easy operations: shifts/rotates by constant, bit twiddling.

As en exercise, you can try to make a block cipher which KLEE wouldn’t break. This is quite sobering experience.

Another exercise is to make an algorithm that converts a plain text in English or your native language to the block of the same length, but with highest possible entropy. It’s not an easy task. (Data compression is cheating.)

An easy way to test your algorithm: encrypt numbers starting at 0 and feed the resulting ciphertext to diehard test[^4] (like in Counter/CTR encryption mode). These tests are designed to check PRNGs. In other words, these tests shouldn’t find any regularities in a list of random numbers, as well as in a ciphertext.

Summary: if you deal with amateur cryptography, you can always give KLEE and SMT solver a try. Even more: sometimes you have only decryption function, and if algorithm is simple enough, KLEE or SMT solver can reverse things back.

If a SAT/SMT solver can find a key faster than bruteforce, this is usually a very bad symptom for the algorithm.

One amusing thing to mention: if you try to implement amateur cryptoalgorithm in Verilog/VHDL language to run it on FPGA, maybe in brute-force way, you can find that EDA[^5] tools can optimize many things during synthesis (this is the word they use for “compilation”) and can leave cryptoalgorithm much smaller/simpler than it was. Even if you try to implement DES[^6] algorithm in bare metal with a fixed key, Altera Quartus can optimize first round of DES and make it slightly smaller/faster than others.

### 19.2.1 Avalanche effect

A significant property of the serious cryptography is: “The two inputs differ by only a single bit, but approximately half the bits are different in the digests.” [cited from Alan A. A. Donovan, Brian W. Kernighan — The Go Programming Language]. This is also known as the avalanche effect in cryptography.

Let’s see, how two SHA256 hashes will differ if the input strings are differ in one bit?

*Listing 19.1: \*NIX shell*

```
% echo hello0 | sha256sum
aa36f6c221b2295332d8de275e4b9e1fd2383a8ca3f2598022958b82a1f85ce0  -

% echo hello1 | sha256sum
8d678c54ff53cac1efd6d62697aeb5a005491cd04b83228fd8411ba9f02b98e7  -
```

*Listing 19.2: Wolfram Mathematica*

```
In[]:= a=16^^aa36f6c221b2295332d8de275e4b9e1fd2383a8ca3f2598022958b82a1f85ce0
```

```
Out[]=76990297064032879667747642138410318794708739067059518462895617345038449138912
```

```
In[]:= b=16^^8d678c54ff53cac1efd6d62697aeb5a005491cd04b83228fd8411ba9f02b98e7
```

```
Out[]=63959065433925909480062682925690708784612992082320075146058498580507093866727
```

```
In[]:= diff=BitXor[a,b]
Out[]=17784161787513000877216087191171407793188241648243295249170496887068053193735
```

```
In[]:= DigitCount[diff, 2, 1]
Out[]= 130

In[]:= 256/130//N
Out[]= 1.96923
```

Almost a half (130 bits of 256).

### 19.2.2 Bugs

Another prominent feature of amateur cryptography is bugs. Bugs here often left uncaught because output of encrypting function visually looked “good enough” or “obfuscated enough”, so a developer stopped to work on it.

This is especially feature of hash functions, because when you work on block cipher, you have to do two functions (encryption/decryption), while hashing function is single.

Weirdest ever amateur encryption algorithm I once saw, encrypted only odd bytes of input block, while even bytes left untouched, so the input plain text has been partially seen in the resulting encrypted block. It was encryption routine used in license key validation. Hard to believe someone did this on purpose. Most likely, it was just an unnoticed bug.

Not uncommon thing is when both encryption and decryption functions are laying side-by-side in the code: probably a programmer just wrote two functions and they are residing in the same source code file/object file. So if you see a license decryption function in code, try to inspect functions near it.

Also, not uncommon bug is when a encryption key(s) are present in the executable file. Even, (RSA) private keys that can be used to sign license.

### 19.2.3 XOR ciphers

Simplest possible amateur cryptography is just application of XOR operation using some kind of table. Maybe even simpler. This is a real algorithm I once saw:

```
for (i=0; i<size; i++)
    buf[i]=buf[i]^(31*(i+1));
```

This is not even encryption, rather concealing or hiding.

Some other examples of simple XOR-cipher cryptoanalysis are present in the “Reverse Engineering for Beginners”[^7] book.

### 19.2.4 Other features

**Tables** There are often table(s) with pseudorandom data, which is/are used chaotically.

**Checksumming** End-users can have proclivity of changing license codes, serial numbers, etc., with a hope this could affect behaviour of software. So there is often some kind of checksum: starting at simple summing and CRC. This is close to MAC[^8] in real cryptography.

**Entropy level** Maybe (significantly) lower, despite the fact that data looks random.

### 19.2.5 Examples of amateur cryptography

- A popular FLEXlm license manager was based on a simple amateur cryptoalgorithm (before they switched to ECC[^9]), which can be cracked easily.
- Pegasus Mail Password Decoder: <http://phrack.org/issues/52/3.html>
- a very typical example.
- You can find a lot of blog posts about breaking CTF-level crypto using Z3, etc. Like: <https://yurichev.com/mirrors/SAT_SMT_crypto/Keygenning%20using%20the%20Z3%20SMT%20Solver.pdf>, <http://doar-e.github.io/blog/2015/08/18/keygenning-with-klee/>.
- Many examples of amateur cryptography I’ve taken from an old Fravia website, etc: <https://yurichev.com/mirrors/amateur_crypto_examples_from_Fravia/>, <https://yurichev.com/mirrors/amateur_crypto/aol_aim.txt>.
- Dmitry Sklyarov’s book ”The art of protecting and breaking information” (2004, in Russian) contains many examples of amateur cryptography and misused cryptographical algorithms as well.

This is a real snippet from some software. This function converts MAC address of your network card or HDD’s serial number to a license key that is to be compared with what user is supplied.

Note usage of srand()/rand() functions as blackbox functions.

```c
#include <stdio.h>

int __cdecl sub_832EC0(unsigned int MAC_or_HDD_SN, char*out_str)
{
    unsigned int v4; // eax
    signed int v5; // ST24_4
    int v6; // edi
    int v7; // edi
    int v8; // eax
    int v2; // [esp+8h] [ebp+8h]
    int v1; // [esp+Ch] [ebp+Ch]

    v4 = MAC_or_HDD_SN;
    if ( MAC_or_HDD_SN <= 1000000 )
     {
        if ( MAC_or_HDD_SN <= 1000 )
            v4 = 1001001 * MAC_or_HDD_SN;
        else
            v4 = 1001 * MAC_or_HDD_SN;
     }
    v5 = 112 + v4 % (532123 + 916245078);
    v6 = (signed int)(112 + v4 % (532123 + 916245078)) %1000000;
    v2 = v5 % 1000;
    srand(v5);
    v1 = rand() % 1000;
    srand(v6);
    v7 = rand() % 1000;
    srand(v2);
    v8 = rand();
    sprintf(
            out_str,
            (const char *)L"%03d%03d%03d%03d",
              v1,
              v7,
            v8 % 1000,
            (v8 % 1000 + 1000 * (v7 + 1000 * v1)) % 719);
}

int main()
{
    char tmp[128];
    sub_832EC0(0x29d989d4, tmp);
    printf ("%s\n", tmp);
};
```

### 19.2.6 Examples of breaking it using SAT/SMT solvers

- Reversing the petya ransomware with constraint solvers (Z3)[^10].
- Dcoder – kao’s “Toy Project” and Algebraic Cryptanalysis[^11].

### 19.2.7 Case study: a simple hash function

(This piece of text was initially added to my “Reverse Engineering for Beginners” book (<file://beginners.re>) at March 2014)[^12].

Here is one-way hash function, that converted a 64-bit value to another and we need to try to reverse its flow back.

Manual decompiling

Here its assembly language listing in IDA:

```
sub_401510      proc near
    ; ECX = input
    mov     rdx, 5D7E0D1F2E0F1F84h
    mov     rax, rcx        ; input
    imul    rax, rdx
    mov     rdx, 388D76AEE8CB1500h
    mov     ecx, eax
    and     ecx, 0Fh
    ror     rax, cl
    xor     rax, rdx
    mov     rdx, 0D2E9EE7E83C4285Bh
    mov     ecx, eax
    and     ecx, 0Fh
    rol     rax, cl
    lea     r8, [rax+rdx]
    mov     rdx, 8888888888888889h
    mov     rax, r8
    mul     rdx
    shr     rdx, 5
    mov     rax, rdx
    lea     rcx, [r8+rdx*4]
    shl     rax, 6
    sub     rcx, rax
    mov     rax, r8
    rol     rax, cl
    ; EAX = output
    retn
sub_401510      endp
```

The example was compiled by GCC, so the first argument is passed in ECX. If you don’t have Hex-Rays or Ghidra, or if you don’t trust to it, you can try to reverse this code manually. One method is to represent the CPU registers as local C variables and replace each instruction by a one-line equivalent expression, like:

```
uint64_t f(uint64_t input)
{
    uint64_t rax, rbx, rcx, rdx, r8;

    ecx=input;

    rdx=0x5D7E0D1F2E0F1F84;
    rax=rcx;
    rax*=rdx;
    rdx=0x388D76AEE8CB1500;
    rax=_lrotr(rax, rax&0xF); // rotate right
    rax^=rdx;
    rdx=0xD2E9EE7E83C4285B;
    rax=_lrotl(rax, rax&0xF); // rotate left
    r8=rax+rdx;
    rdx=0x8888888888888889;
    rax=r8;
    rax*=rdx;
    rdx=rdx>>5;
    rax=rdx;
    rcx=r8+rdx*4;
    rax=rax<<6;
    rcx=rcx-rax;
    rax=r8;
    rax=_lrotl (rax, rcx&0xFF); // rotate left
    return rax;
};
```

If you are careful enough, this code can be compiled and will even work in the same way as the original.

Then, we are going to rewrite it gradually, keeping in mind all registers usage. Attention and focus is very important here—any tiny typo may ruin all your work!

Here is the first step:

```
uint64_t f(uint64_t input)
{
    uint64_t rax, rbx, rcx, rdx, r8;

    ecx=input;

    rdx=0x5D7E0D1F2E0F1F84;
    rax=rcx;
    rax*=rdx;
    rdx=0x388D76AEE8CB1500;
    rax=_lrotr(rax, rax&0xF); // rotate right
    rax^=rdx;
    rdx=0xD2E9EE7E83C4285B;
    rax=_lrotl(rax, rax&0xF); // rotate left
    r8=rax+rdx;

    rdx=0x8888888888888889;
    rax=r8;
    rax*=rdx;
    // RDX here is a high part of multiplication result
    rdx=rdx>>5;
    // RDX here is division result!
    rax=rdx;

    rcx=r8+rdx*4;
    rax=rax<<6;
    rcx=rcx-rax;
    rax=r8;
    rax=_lrotl (rax, rcx&0xFF); // rotate left
    return rax;
};
```

Next step:

```
uint64_t f(uint64_t input)
{
    uint64_t rax, rbx, rcx, rdx, r8;

    ecx=input;

    rdx=0x5D7E0D1F2E0F1F84;
    rax=rcx;
    rax*=rdx;
    rdx=0x388D76AEE8CB1500;
    rax=_lrotr(rax, rax&0xF); // rotate right
    rax^=rdx;
    rdx=0xD2E9EE7E83C4285B;
    rax=_lrotl(rax, rax&0xF); // rotate left
    r8=rax+rdx;

    rdx=0x8888888888888889;
    rax=r8;
    rax*=rdx;
    // RDX here is a high part of multiplication result
    rdx=rdx>>5;
    // RDX here is division result!
    rax=rdx;

    rcx=(r8+rdx*4)-(rax<<6);
    rax=r8;
    rax=_lrotl (rax, rcx&0xFF); // rotate left
    return rax;
};
```

We can spot the division using multiplication. Indeed, let’s calculate the divider in Wolfram Mathematica:

*Listing 19.3: Wolfram Mathematica*

```
In[1]:=N[2^(64 + 5)/16^^8888888888888889]
Out[1]:=60.
```

We get this:

```
uint64_t f(uint64_t input)
{
    uint64_t rax, rbx, rcx, rdx, r8;

    ecx=input;

    rdx=0x5D7E0D1F2E0F1F84;
    rax=rcx;
    rax*=rdx;
    rdx=0x388D76AEE8CB1500;
    rax=_lrotr(rax, rax&0xF); // rotate right
    rax^=rdx;
    rdx=0xD2E9EE7E83C4285B;
    rax=_lrotl(rax, rax&0xF); // rotate left
    r8=rax+rdx;

    rax=rdx=r8/60;

    rcx=(r8+rax*4)-(rax*64);
    rax=r8;
    rax=_lrotl (rax, rcx&0xFF); // rotate left
    return rax;
};
```

One more step:

```
uint64_t f(uint64_t input)
{
    uint64_t rax, rbx, rcx, rdx, r8;

    rax=input;
    rax*=0x5D7E0D1F2E0F1F84;
    rax=_lrotr(rax, rax&0xF); // rotate right
    rax^=0x388D76AEE8CB1500;
    rax=_lrotl(rax, rax&0xF); // rotate left
    r8=rax+0xD2E9EE7E83C4285B;

    rcx=r8-(r8/60)*60;
    rax=r8;
    rax=_lrotl (rax, rcx&0xFF); // rotate left
    return rax;
}
```

By simple reducing, we finally see that it’s calculating the remainder, not the quotient:

```
uint64_t f(uint64_t input)
{
    uint64_t rax, rbx, rcx, rdx, r8;

    rax=input;
    rax*=0x5D7E0D1F2E0F1F84;
    rax=_lrotr(rax, rax&0xF); // rotate right
    rax^=0x388D76AEE8CB1500;
    rax=_lrotl(rax, rax&0xF); // rotate left
    r8=rax+0xD2E9EE7E83C4285B;

    return _lrotl (r8, r8 % 60); // rotate left
};
```

We end up with this fancy formatted source-code:

```c
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <intrin.h>

#define C1 0x5D7E0D1F2E0F1F84
#define C2 0x388D76AEE8CB1500
#define C3 0xD2E9EE7E83C4285B

uint64_t hash(uint64_t v)
{
    v*=C1;
    v=_lrotr(v, v&0xF); // rotate right
    v^=C2;
    v=_lrotl(v, v&0xF); // rotate left
    v+=C3;
    v=_lrotl(v, v % 60); // rotate left
    return v;
};

int main()
{
    printf ("%llu\n", hash(...));
};
```

Since we are not cryptanalysts we can’t find an easy way to generate the input value for some specific output value. The rotate instruction’s coefficients look frightening—it’s a warranty that the function is not bijective, it is rather surjective, it has collisions, or, speaking more simply, many inputs may be mapped to one output.

Brute-force is not solution because values are 64-bit ones, that’s beyond reality.

Now let’s use Z3

Still, without any special cryptographic knowledge, we may try to break this algorithm using Z3.

Here is the Python source code:

```
 1  #!/usr/bin/env python3
 2
 3  from z3 import *
 4
 5  C1=0x5D7E0D1F2E0F1F84
 6  C2=0x388D76AEE8CB1500
 7  C3=0xD2E9EE7E83C4285B
 8
 9  inp, i1, i2, i3, i4, i5, i6, outp = BitVecs('inp i1 i2i3 i4 i5 i6 outp', 64)
10
11  s = Solver()
12  s.add(i1==inp*C1)
13  s.add(i2==RotateRight (i1, i1 & 0xF))
14  s.add(i3==i2 ^ C2)
15  s.add(i4==RotateLeft(i3, i3 & 0xF))
16  s.add(i5==i4 + C3)
17  s.add(outp==RotateLeft (i5, URem(i5, 60)))
18
19  s.add(outp==10816636949158156260)
20
21  print (s.check())
22  m=s.model()
23  print (m)
24  print (" inp=0x%X" % m[inp].as_long())
25  print ("outp=0x%X" % m[outp].as_long())
```

This is going to be our first solver.

We see the variable definitions on line 7. These are just 64-bit variables. `i1..i6` are intermediate variables, representing the values in the registers between instruction executions.

Then we add the so-called constraints on lines 10..15. The last constraint at 17 is the most important one: we are going to try to find an input value for which our algorithm will produce 10816636949158156260.

RotateRight, RotateLeft, URem—are functions from Z3 Python API, not related to Python language.

Then we run it:

```
...>python.exe 1.py
sat
[i1 = 3959740824832824396,
 i3 = 8957124831728646493,
 i5 = 10816636949158156260,
 inp = 1364123924608584563,
 outp = 10816636949158156260,
 i4 = 14065440378185297801,
 i2 = 4954926323707358301]
 inp=0x12EE577B63E80B73
outp=0x961C69FF0AEFD7E4
```

“sat” mean “satisfiable”, i.e., the solver was able to find at least one solution. The solution is printed in the square brackets. The last two lines are the input/output pair in hexadecimal form. Yes, indeed, if we run our function with `0x12EE577B63E80B73` as input, the algorithm will produce the value we were looking for.

But, as we noticed before, the function we work with is not bijective, so there may be other correct input values. An SMT solver is not capable of producing more than one result, but let’s hack our example slightly, by adding line 21, which implies “look for any other results than this”:

```
1  #!/usr/bin/env python3
2
3  from z3 import *
4
5  C1=0x5D7E0D1F2E0F1F84
6  C2=0x388D76AEE8CB1500
 7  C3=0xD2E9EE7E83C4285B
 8
 9  inp, i1, i2, i3, i4, i5, i6, outp = BitVecs('inp i1 i2i3 i4 i5 i6 outp', 64)
10
11  s = Solver()
12  s.add(i1==inp*C1)
13  s.add(i2==RotateRight (i1, i1 & 0xF))
14  s.add(i3==i2 ^ C2)
15  s.add(i4==RotateLeft(i3, i3 & 0xF))
16  s.add(i5==i4 + C3)
17  s.add(outp==RotateLeft (i5, URem(i5, 60)))
18
19  s.add(outp==10816636949158156260)
20
21  s.add(inp!=0x12EE577B63E80B73)
22
23  print (s.check())
24  m=s.model()
25  print (m)
26  print (" inp=0x%X" % m[inp].as_long())
27  print ("outp=0x%X" % m[outp].as_long())
```

Indeed, it finds another correct result:

```
...>python.exe 2.py
sat
[i1 = 3959740824832824396,
 i3 = 8957124831728646493,
 i5 = 10816636949158156260,
 inp = 10587495961463360371,
 outp = 10816636949158156260,
 i4 = 14065440378185297801,
 i2 = 4954926323707358301]
 inp=0x92EE577B63E80B73
outp=0x961C69FF0AEFD7E4
```

This can be automated. Each found result can be added as a constraint and then the next result will be searched for. Here is a slightly more sophisticated example:

```
 1  #!/usr/bin/env python3
 2
 3  from z3 import *
 4
 5  C1=0x5D7E0D1F2E0F1F84
 6  C2=0x388D76AEE8CB1500
 7  C3=0xD2E9EE7E83C4285B
 8
 9  inp, i1, i2, i3, i4, i5, i6, outp = BitVecs('inp i1 i2 i3 i4 i5 i6 outp', 64)
10
11  s = Solver()
12  s.add(i1==inp*C1)
13  s.add(i2==RotateRight (i1, i1 & 0xF))
14  s.add(i3==i2 ^ C2)
15  s.add(i4==RotateLeft(i3, i3 & 0xF))
16  s.add(i5==i4 + C3)
17  s.add(outp==RotateLeft (i5, URem(i5, 60)))
18
19  s.add(outp==10816636949158156260)
20
21  # copypasted from http://stackoverflow.com/questions/11867611/z3py-checking-all-solutions-for-equation
22  result=[]
23  while True:
24      if s.check() == sat:
25          m = s.model()
26           print (m[inp])
27           result.append(m)
28          # Create a new constraint the blocks the current model
29           block = []
30           for d in m:
31               # d is a declaration
32               if d.arity() > 0:
33                   raise Z3Exception("uninterpreted functions are not supported")
34               # create a constant from declaration
35              c=d()
36              if is_array(c) or c.sort().kind() == Z3_UNINTERPRETED_SORT:
37                   raise Z3Exception("arrays and uninterpreted sorts are notsupported")
38               block.append(c != m[d])
39          s.add(Or(block))
40      else:
41               print ("results total=",len(result))
42               break
```

We got:

So there are 16 correct input values for `0x92EE577B63E80B73` as a result. The second is 1234567890—it is indeed the value which was used by me originally while preparing this example.

Let’s also try to research our algorithm a bit more. Acting on a sadistic whim, let’s find if there are any possible input/output pairs in which the lower 32-bit parts are equal to each other?

Let’s remove the outp constraint and add another, at line 17:

```
1  #!/usr/bin/env python3
2
3  from z3 import *
 4
 5  C1=0x5D7E0D1F2E0F1F84
 6  C2=0x388D76AEE8CB1500
 7  C3=0xD2E9EE7E83C4285B
 8
 9  inp, i1, i2, i3, i4, i5, i6, outp = BitVecs('inp i1 i2i3 i4 i5 i6 outp', 64)
10
11  s = Solver()
12  s.add(i1==inp*C1)
13  s.add(i2==RotateRight (i1, i1 & 0xF))
14  s.add(i3==i2 ^ C2)
15  s.add(i4==RotateLeft(i3, i3 & 0xF))
16  s.add(i5==i4 + C3)
17  s.add(outp==RotateLeft (i5, URem(i5, 60)))
18
19  s.add(outp & 0xFFFFFFFF == inp & 0xFFFFFFFF)
20
21  print (s.check())
22  m=s.model()
23  print (m)
24  print (" inp=0x%X" % m[inp].as_long())
25  print ("outp=0x%X" % m[outp].as_long())
```

It is indeed so:

```
sat
[i1 = 14869545517796235860,
 i3 = 8388171335828825253,
 i5 = 6918262285561543945,
 inp = 1370377541658871093,
 outp = 14543180351754208565,
 i4 = 10167065714588685486,
 i2 = 5541032613289652645]
 inp=0x13048F1D12C00535
outp=0xC9D3C17A12C00535
```

Let’s be more sadistic and add another constraint: last 16 bits must be

```
   0x1234:

1  #!/usr/bin/env python3
2
3  from z3 import *
4
5  C1=0x5D7E0D1F2E0F1F84
6  C2=0x388D76AEE8CB1500
7  C3=0xD2E9EE7E83C4285B
8
9  inp, i1, i2, i3, i4, i5, i6, outp = BitVecs('inp i1 i2i3 i4 i5 i6 outp', 64)
11  s = Solver()
12  s.add(i1==inp*C1)
13  s.add(i2==RotateRight (i1, i1 & 0xF))
14  s.add(i3==i2 ^ C2)
15  s.add(i4==RotateLeft(i3, i3 & 0xF))
16  s.add(i5==i4 + C3)
17  s.add(outp==RotateLeft (i5, URem(i5, 60)))
18
19  s.add(outp & 0xFFFFFFFF == inp & 0xFFFFFFFF)
20  s.add(outp & 0xFFFF == 0x1234)
21
22  print (s.check())
23  m=s.model()
24  print (m)
25  print (" inp=0x%X" % m[inp].as_long())
26  print ("outp=0x%X" % m[outp].as_long())
```

Oh yes, this possible as well:

```
sat
[i1 = 2834222860503985872,
 i3 = 2294680776671411152,
 i5 = 17492621421353821227,
 inp = 461881484695179828,
 outp = 419247225543463476,
 i4 = 2294680776671411152,
 i2 = 2834222860503985872]
 inp=0x668EEC35F961234
outp=0x5D177215F961234
```

Z3 works very fast and it implies that the algorithm is weak, it is not cryptographic at all (like the most of the amateur cryptography).

## 19.3 Swapping encryption and decryption procedures

By the way, this is quite important property of symmetric cryptography: encryption and decryption procedures can be swapped without loss of security:

```python
# copypasted from https://pypi.org/project/pycrypto/ and reworked:

from Crypto.Cipher import AES

obj = AES.new('This is a key123', AES.MODE_CBC, 'This is an IV456')
message = "Hello, world!!!!" # message's size must be multiple of 16

# decrypt "Hello, world" message:
rubbish = obj.decrypt(message)

print rubbish # rubbish printed

# encrypt it back:
obj2 = AES.new('This is a key123', AES.MODE_CBC, 'This is an IV456')
plaintext_again=obj2.encrypt(rubbish)

print plaintext_again # "Hello, world" printed
```

The author saw this in shareware checking license keys, etc, when a key is encrypted (yes) to get information from it. Perhaps, their key generator decrypted data when putting it to key file. Hopefully, they swapped functions just by mistake, but it worked, so they left it all as is.

There is also a case of 3DES or Triple DES. Several variants are available, and the most popular encryption procedure (DES-EDE3) is: 1) encrypt with key1; 2) decrypt with key2; 3) encrypt with key3. The decryption procedure is inverted. This procedure is as secure as triple encryption using 3 keys (DES-EEE3).

[^1]: Capture the Flag
[^2]: Read more about it in Untitled collection of math notes^3
[^4]: <https://en.wikipedia.org/wiki/Diehard_tests>
[^5]: Electronic design automation
[^6]: Data Encryption Standard
[^7]: <http://beginners.re>
[^8]: Message authentication code
[^9]: Elliptic curve cryptography
[^10]: <https://0xec.blogspot.com/2016/04/reversing-petya-ransomware-with.html>
[^11]: <https://yurichev.com/mirrors/SAT_SMT_crypto/solution.pdf>
[^12]: This example was also used by Murphy Berzish in his lecture about SAT and SMT: <http://mirror.csclub.uwaterloo.ca/csclub/mtrberzi-sat-smt-slides.pdf>, <http://mirror.csclub.uwaterloo.ca/csclub/mtrberzi-sat-smt.mp4>
