# Part II Generating tests

### 7.2 Introduction to candidate relaxations

Consider again our classical example, from a SC perspective. We briefly argued that the outcome “0:EAX = 0 ∧ 1:EAX = 0” is forbidden by SC. We now present a more complete reasoning:

- From the condition on outcome, we get the values in read events: (*b*) Rx0 and (*d*) Ry0.
- Because of these values, (*b*) Rx0 must precede the write (*c*) Wx1 in the final interleaving of SC. Similarly, (*d*) Ry0 must precede the write (*a*) Wy1. This we note (*b*) →ᶠʳ (*c*) and (*d*) →ᶠʳ (*a*).
- Because of sequential execution order on one single processor (a.k.a. *program order*), (*a*) Wy1 must precede (*b*) Rx0 (first processor); while (*c*) Wx1 must precede (*d*) Ry0 (second processor). This we note (*a*) →ᵖᵒ (*b*) and (*c*) →ᵖᵒ (*d*).
- We synthesise the four constraints above as the following graph:
  ![](http://diy.inria.fr/doc/classic-sc.png)

  Constraint arrows or *global* arrows are shown in brown colour. As the graph contains a cycle of brown arrows, the events cannot be ordered. Hence the execution presented is not allowed by SC.

We get the cycles of Fig. [1](#fig%3Airiw),

Figure 1: Cycles for iriw and iriw-internal

![](http://diy.inria.fr/doc/iriw-small-caps.png)

![](http://diy.inria.fr/doc/iriw-internal.png)

and the litmus tests of Fig. [2](#fig%3Airiw%3Atest).

Figure 2: Litmus tests iriw and iriw-internal

```
X86 iriw
"Rfe PodRR Fre Rfe PodRR Fre"
{ }
 P0          | P1         | P2          | P3         ;
 MOV EAX,[y] | MOV [x],$1 | MOV EAX,[x] | MOV [y],$1 ;
 MOV EBX,[x] |            | MOV EBX,[y] |            ;
exists (0:EAX=1 /\ 0:EBX=0 /\ 2:EAX=1 /\ 2:EBX=0)
```

```
X86 iriw-internal
"Rfi PodRR Fre Rfi PodRR Fre"
{ }
 P0          | P1          ;
 MOV [x],$1  | MOV [y],$1  ;
 MOV EAX,[x] | MOV EAX,[y] ;
 MOV EBX,[y] | MOV EBX,[x] ;
exists
(0:EAX=1 /\ 0:EBX=0 /\
 1:EAX=1 /\ 1:EBX=0)
```

#### 7.4.1 Communication candidate relaxations

We call communication candidate relaxations the relations between two events communicating through memory, though they could belong to the same processor. Thus, these events operate on the same memory location.

|  |  |  |  |  |
|----|----|----|----|----|
| diy7 syntax | Source | Target | Processor | Additional property |
| `Rfi` | W | R | Same | Target reads its value from source |
| `Rfe` | W | R | Different | Target reads its value from source |
| `Coi` | W | W | Same | Source precedes target in coherence order |
| `Coe` | W | W | Different | Source precedes target in coherence order |
| `Fri` | R | W | Same | Source reads a value from a write that precedes target in coherence order |
| `Fre` | R | W | Different | Source reads a value from a write that precedes target in coherence order |

The table in figure [3](#fence%3Arelax%3Afig) lists all fence prefixes for all supported architectures:

Figure 3: Fence prefixes per architecture

| Arch | Fence prefixes |
|----|----|
| X86 | `MFence` |
| PPC | `Sync LwSync Eieio ISync` |
| ARM | `DSB DMB DMB.ST DSB.ST ISB` |
| AArch64[^1] | `DMB.SY DMB.ST DMB.LD ISB` |
| MIPS | `Fence` |
| RISCV | `Fence.rw.rw Fence.rw.r Fence.rw.w Fence.r.rw Fence.r.r Fence.r.w Fence.w.rw Fence.w.r Fence.w.w` |
| C | `FenceSc FenceAR FenceAcq FenceRel FenceCons FenceRlx` |
| LISA[^2] | `FenceAn…` |

------------------------------------------------------------------------

[^1]: More fences available through command line option `-moreedges true`

[^2]: Fence annotations *an* are defined in the bell file as `instructions F[…,’an,…]`.

#### 11.2.3 Performance of observers

As an indication of the performance of the various sorts of observers, the following table summarises a litmus7 experiment performed on a 8-cores 4-ways SMT Power7 machine machine— [complete litmus7 log](http://diy.inria.fr/doc/W.00).

|  | **2+2W** | **2+2WObs** | **2+2WObsFenced** | **2+2WObsLoop** | **2+2WLocal** | **2+2WLocalFenced** | **2+2WLocalLoop** |
|----|----|----|----|----|----|----|----|
| Positive | 2.2M/160M | 0/80M | 326/80M | 25k/80M | 2/160M | 34k/160M | 111k/160M |

|      |         |                     |
|------|---------|---------------------|
| 2+2W | `WW+WW` | PodWW Coe PodWW Coe |
| LB   | `RW+RW` | PodRW Rfe PodRW Rfe |
| MP   | `WW+RR` | PodWW Rfe PodRR Fre |
| R    | `WW+WR` | PodWW Coe PodWR Fre |
| S    | `WW+RW` | PodWW Rfe PodRW Coe |
| SB   | `WR+WR` | PodWR Fre PodWR Fre |

#### 12.1.2 Descriptive names for variants

Every family has a prototype, homonymous test where every thread code consists in one (for `W` or `R`) or two memory accesses to different locations (for `WW`, `WR` etc.). For instance, the [**MP**](http://diy.inria.fr/doc/MP.litmus) test is derived from the cycle “PodWW Rfe PodRR Fre”. Variants are described by tags that illustrate the various program order relaxations: they appear after the family name, still with “`+`” as a separation. For instance the test derived from “LwSyncdWW Rfe DpAddrdR Fre” is named [**MP+lwsync+addr**](http://diy.inria.fr/doc/MP+lwsync+addr.litmus).

In critical mode (`-mode critical`), cycles are strictly specified as follows:

1.  Communication candidate relaxations sequences are limited to Rf,Fr,Co,[Co,Rf] and [Fr,Rf], as in all other modes.
2.  No two internal[^5] candidates follow one another.
3.  If the option `-cumul false` is specified, diy7 will not construct the sequence of Rfe followed by a fence (or A-cumulativity) candidate relaxation or of a fence candidate relaxation followed by Rfe (B-cumulativity).
4.  Cycles that access one single memory location are rejected.
5.  None of the rules above applies to the internal sequences of composite candidate relaxations. For instance, if [Rfi,PodRR] is given as a candidate relaxation, the sequence “Rfi,PodRR” appears in cycles.

------------------------------------------------------------------------

[^5]: That is, the source and target accesses are by the same processor.
