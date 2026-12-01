# Part III Simulating memory models with herd7

## 14 Writing simple models

This section introduces `cat`, our language for describing memory models. The `cat` language is a domain specific language for writing and executing memory models. From the language perspective, `cat` is loosely inspired by OCaml. That is, it is a functional language, with similar syntax and constructs. The basic values of `cat` are sets of events, which include memory events but also additional events such as fence events, and relations over events.

### 14.1 Sequential consistency

The simulator herd7 accepts models written in text files. For instance here is [`sc.cat`](http://diy.inria.fr/doc/sc.cat), the definition of the sequentially consistent (SC) model in the partial-order style:

```
SC

(* Define the co and fr relation *)
include "cos.cat"

(* Group communication relations together *)
let com = rf | fr | co

(* Sequential consistency condition *)
acyclic po | com as sc

```

The model above illustrates some features of model definitions:

1.  A model file starts with a tag (here `SC`), which can also be a string (in double quotes) in case the tag includes special characters or spaces.
2.  Pre-defined bindings. Here `po` (program order) and `rf` (read from) are pre-defined. The remaining two communication relations (`co` and `fr`) are computed by the included file `cos.cat`, which we describe later — See Sec. [14.4](#sec%3Acos). For simplicity, we may as well assume that `co` and `fr` are pre-defined.
3.  The computation of new relations from other relations, and their binding to a name with the `let` construct. Here, a new relation `com` is the union “`|`” of the three pre-defined communication relations.
4.  The performance of some checks. Here the relation “`po | com`” (*i.e.* the union of program order po and of communication relations) is required to be acyclic. Checks can be given names by suffixing them with “`as `*name*”. This last feature will be used in Sec. [15.2](#name%3Acheck)

One can then run some litmus test, for instance [**SB**](http://diy.inria.fr/doc/SB.litmus) (for *Store Buffering*, see also Sec. [1.1](http://diy.inria.fr/doc/litmus.html#litmus%3Asimple)), on top of the SC model:

```
% herd7 -cat ./sc.cat SB.litmus
Test SB Allowed
States 3
0:EAX=0; 1:EAX=1;
0:EAX=1; 1:EAX=0;
0:EAX=1; 1:EAX=1;
No
Witnesses
Positive: 0 Negative: 3
Condition exists (0:EAX=0 /\ 1:EAX=0)
Observation SB Never 0 3
Hash=7dbd6b8e6dd4abc2ef3d48b0376fb2e3
```

The output of herd7 mainly consists in the list of final states that are allowed by the simulated model. Additional output relates to the test condition. One sees that the test condition does not validate on top of SC, as “`No`” appears just after the list of final states and as there is no “Positive” witness. Namely, the condition “`exists (0:EAX=0 /\ 1:EAX=0)`” reflects a non-SC behaviour, see Sec. [14.1](#intro%3Acandidate).

The simulator herd7 works by generating all candidate executions of a given test. By “candidate execution” we mean a choice of events, program order po, of the read-from relation `rf` and of final writes to memory (last write to a given location)[^6]. In the case of the **SB** example, we get the following four executions:

![](http://diy.inria.fr/doc/SB-00.png) ![](http://diy.inria.fr/doc/SB-01.png) ![](http://diy.inria.fr/doc/SB-02.png) ![](http://diy.inria.fr/doc/SB-03.png)

Indeed, there is no choice for the program order po, as there are no conditional jumps in this example; and no choice for the final writes either, as there is only one store per location, which must be co-after the initial stores (pictured as small red dots). Then, there are two read events from locations *x* and *y* respectively, which take their values either from the initial stores or from the stores in program. As a result, there are four possible executions. The model [`sc.cat`](http://diy.inria.fr/doc/sc.cat) gets executed on each of the four candidate executions. The three first executions are accepted and the last one is rejected, as it presents a cycle in `po | fr`. On the following diagram, the cycle is obvious:

![](http://diy.inria.fr/doc/SB+SC.png)

Figure 5: Failed attempts of SC scheduling orders *S*.

![](http://diy.inria.fr/doc/SB+L-00.png) ![](http://diy.inria.fr/doc/SB+L-01.png) ![](http://diy.inria.fr/doc/SB+L-02.png)  
![](http://diy.inria.fr/doc/SB+L-03.png) ![](http://diy.inria.fr/doc/SB+L-04.png) ![](http://diy.inria.fr/doc/SB+L-05.png)

Observe that all attempts fail as `rf` and `rf-S` are different in all diagrams.

We also show all successful SC scheduling in figure [6](#sbok).

{ *e*₁ ⋃ *e*₂ ⋃ ⋯ ⋃ *e*_(*n*) ∣ *e*₁ ∈ *S*₁, *e*₂ ∈ *S*₂, …, *e*_(*n*) ∈ *S*_(*n*) }

One may notice that if *S* is empty, then `cross` should return one relation exactly: the empty relation, *i.e.* the neutral element of the union operator. This choice for `cross(`∅`)` is natural when we define `cross` inductively:

`cross`(*S*₁ `++`*S*) = ∪_(*e*₁ ∈ *S*₁, *t* ∈ `cross`(*S*)) { *e*₁ ⋃ *t* }

### 16.2 Identifiers

*letter* ::= `a` … `z` ∣ `A` … `Z`  
*digit* ::= `0` … `9`  
*id* ::= [*letter*](#letter) { [*letter*](#letter) ∣ [*digit*](#digit) ∣ `_` ∣ `.` ∣ `-` }

Identifiers are rather standard: they are a sequence of letters, digits, “`_`” (the underscore character), “`.`” (the dot character) and “`-`” (the minus character), starting with a letter. Using the minus character inside identifiers may look a bit surprising. We did so as to allow identifiers such as `po-loc`.

At startup, pre-defined identifiers are bound to event sets and to relations between events.

Those pre-defined identifiers first describe the events of the candidate execution as various sets, as described by the first table of figure [8](#predefset).

Figure 8: Pre-defined event sets.

| identifier | name | description |
|----|----|----|
| emptyset | empty set of events |  |
| W | write events |  |
| R | read events |  |
| M | memory events | we have M = W ∪ R |
| IW | initial writes | feed reads that read from the initial state |
| FW | final writes | writes that are observed at the end of test execution |
| B | branch events |  |
| RMW | read-modify-write events |  |
| F | fence events |  |
| *NAME* | specific fence events | those depend on the test architecture |

| architecture | fence sets                                         |
|--------------|----------------------------------------------------|
| X86          | MFENCE, SFENCE, LFENCE                             |
| PPC          | SYNC, LWSYNC, EIEIO, ISYNC                         |
| ARM          | DMB, DMB.ST, DSB, DSB.ST, ISB                      |
| MIPS         | SYNC                                               |
| AArch64      | DMB.SY, DMB.ST, DMB.ST, …DSB.SY, DSB.ST, DSB.ST, … |

Specific fence event sets depend on the test architecture, their name is always uppercase and derives from the mnemonic of the instruction that generates them. The second table of figure [8](#predefset) shows a (non-exhaustive) list.

Other pre-defined identifiers are relations. Most of those are the program order `po` and its refinements:

| identifier | name | description |
|----|----|----|
| `po` | program order | instruction order lifted to events |
| `addr` | address dependency | the address of the second event depends on the value loaded by the first (read) event |
| `data` | data dependency | the value stored by the second (write) event depends on the value loaded by the first (read) event |
| `ctrl` | control dependency | the second event is in a branch controlled by the value loaded by the commfirst (read) event |
| `rmw` | read-exclusive write-exclusive pair | relate the read and write events emitted by matching successful load-reserve store conditional instructions, or atomic rmw instructions. |
| `amo` | atomic modify | relate the read and write events emitted by atomic rmw instructions. |

------------------------------------------------------------------------

[^6]: Alternatively, we may adopt the simpler view that a candidate execution includes a choice of all communication relations.
