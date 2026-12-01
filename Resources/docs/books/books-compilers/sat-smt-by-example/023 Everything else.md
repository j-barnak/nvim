# Everything else

## 22.1 Minimal Unsatisfiable Subformula

It’s a bit frustrating to get a depressing ’UNSAT’ message from a SAT solver, and nothing else. What can you do for diagnostics? What can you do to fix your SAT instance? What can you do to unclog your (overconstrained) instance?

In some other place of this book, I used UNSAT core generation in Z3 to get a list of conflicting cells in spreadsheet [3.11.2](004%20Equations.md#section-3.11.2). Here I’ll see what can be done for a SAT instance.

I’ll use this problem from D.Knuth’s TAOCP 7.1.1[^1]:

![Figure](media/sat-smt-by-example-p568-422-120.png)

![Figure](media/sat-smt-by-example-p569-121-120.png)

I’m assigning 1..7 SAT variables to t,u,v,w,x,y,z variables and translating this to a CNF file (lines prefixed with ”c ” are comments, of course):

```
p cnf 7 16
c variables:
c 1 t
c 2 u
c 3 v
c 4 w
c 5 x
c 6 y
c 7 z
c clauses.
c first line (commented) is clause number and variablenames.
c second line: CNF clause
c #1 -t -w
-1 -4 0
c #2 -u -z
-2 -7 0
c #3 u y
2 -6 0
c #4 u z
2 7 0
c #5 -y z
-6 7 0
c #6 t -x
1 -5 0
c #7 t z
1 7 0
c #8 -x z
-5 7 0
c #9 -t -z
-1 -7 0
c #10 -v y
-3 6 0
c #11 v -w
3 -4 0
c #12 v -y
3 -6 0
c #13 -w -y
-4 -6 0
c #14 y x
2 5 0
c #15 -u v
-2 3 0
c #16 -v -x
-3 -5 0
```

The instance is UNSAT, of course. Now I’m running PicoMUS utility from Picosat SAT solver, that extracts MUS[^2]:

```
c [picomus] WARNING: no output file given
c [picomus] WARNING: PicoSAT compiled without tracegeneration
c [picomus] WARNING: core extraction disabled
s UNSATISFIABLE
c [picomus] computed MUS of size 8 out of 16 (50%)
v 2
v 4
v 5
v 6
v 9
v 10
v 14
v 15
v 0
```

This is a list of clauses. If all of them are removed from your instances, it will be transformed from UNSAT to SAT. Let’s see, what are these clauses?

```
-2 -7 0 # 2     -u -z
2 7 0    # 4      u z
-6 7 0  # 5      -y z
1 -5 0  # 6      t -x
-1 -7 0 # 9     -t -z
-3 6 0  # 10    -v y
-2 3 0  # 15    -u v
```

These are indeed clauses with variables that are in the vicious cycle^3 according to D.Knuth.

Note that the MUS is not the smallest possible (sub)set, but just a set that you can use for diagnostics. *Minimal* in MUS means that is cannot be reduced in its form. However, smallest MUSes are still possible to exist, but PicoMUS isn’t guaranteed to find a smallest MUS.

Now there is another tool in Picosat: PicoMCS, that extracts MCS[^4]. What can it say?

```
s UNSATISFIABLE
v 10 0
v 14 0
v 15 0
v 2 0
v 5 0
v 6 0
v 8 4 0
v 9 0
```

Each line in list is a list of clauses. If a list of clauses is removed from your instances, it transforms from UNSAT to SAT. Indeed, 10th clause is an element of *vicious cycle*. And so is 15th, etc. But 14th clause is not. But removing it from the instance will solve the problem. Also, if 8th and 4th clauses are both to be removed from the instance, it will be SAT, but not one-by-one.

Why not always using PicoMCS instead of PicoMUS? It’s way slower. And in practice, you can be satisfied with larger MUS.

Now what if we can represent each clause as weighted and use MaxSAT solver? (The same Open-WBO, I use so often.)

I prepend each clause with ’1’, that is a (smallest) weight of each clause:

```
p wcnf 7 16 1000
1 -1 -4 0
1 -2 -7 0
1 2 -6 0
1 2 7 0
1 -6 7 0
1 1 -5 0
1 7 0
1 -5 7 0
1 -1 -7 0
1 -3 6 0
1 3 -4 0
1 3 -6 0
```

^3<https://en.wikipedia.org/wiki/Virtuous_circle_and_vicious_circle>

```
1 -4 -6 0
1 2 5 0
1 -2 3 0
1 -3 -5 0
```

... and asking Open-WBO MaxSAT solver to find such an assignment, that can satisfy as many clauses, as possible:

```
s OPTIMUM FOUND
v -1 2 3 -4 -5 6 7
```

Let’s see, which clauses gets satisfied with this assignment? I manually added comments to the WCNF instance:

```
p wcnf 7 16 1000
1 -1 -4 0       # -t -w          OK
1 -2 -7 0       # -u -z         UNSAT
1 2 -6 0         # u y             OK
1 2 7 0          # u z             OK
1 -6 7 0        # -y z           OK
1 1 -5 0        # t -x           OK
1 1 7 0          # t z             OK
1 -5 7 0        # -x z           OK
1 -1 -7 0       # -t -z          OK
1 -3 6 0        # -v y           OK
1 3 -4 0        # v -w           OK
1 3 -6 0        # v -y           OK
1 -4 -6 0       # -w -y          OK
1 2 5 0          # y x             OK
1 -2 3 0        # -u v           OK
1 -3 -5 0       # -v -x          OK
```

The only 2nd clause is to be removed to break the *vicious cycle*.

Again, MaxSAT solvers are way slower than MUS extractors. So they cannot be always used in practice.

### 22.1.1 MUSer2

This is a tool^5 acting as a front-end MUS extractor on top of a SAT-solver like MiniSat, PicoSat, Glucose, UBCSAT, etc. Unlike PicoMUS, it produces a CNF file for our example, but it contains 8 clauses as well:

```
c 0 unknown clauses, 8 necessary clauses.
p cnf 7 8
-2 -7 0
2 7 0
-6 7 0
1 -5 0
-1 -7 0
-3 6 0
```

^5<https://github.com/meelgroup/muser>

```
2 5 0
-2 3 0
```

## 22.2 SAT solver on top of regex matcher

A SAT problem is an NP-problem, while regex matching is not. However, a quite popular regex *backreferences* extension extends regex matching to a (hard) NP-problem. Backreferences usually denoted as `\1`, `\2`, etc.

Perhaps, the most practical use of backreferences I’ve heard is HTML tag matching^6

*Listing 22.1:* This regex isn’t escaped properly

```
<(.*)> ... </\1>
```

To match successfully, the second group must coincide with the first, like `<b>test</b>`, but not `<a>test</b>`. Another practical usage I’ve heard: match `"string"` or `'string'`, but not `"string'`.

Also, you can find two longest repeating substrings in an input string ^7. √_ Some other uses are very arcane: divide input number by 2^8, detecting

factorial number^9.

This text has been inspired by “Reduction of 3-CNF-SAT to Perl Regular Expression Matching”^10, please read it first. However the author incorrectly states that only 3SAT problems are solvable. In fact, any SAT instance is solvable, consisting of clauses of arbitrary sizes.

Also, since my SAT/CNF instances usually has more variables than 9 and I can’t use backreferences like `\1 ... \9`, I use different method (Python):

```
The syntax for backreferences in an expression such as (...)\1 refers to the
number of the group. ’Theres naturally a variant that uses the group name
instead of the number. This is another Python extension: (?P=name) indicates
that the contents of the group called name should again be matched at the
current point. The regular expression for finding doubled words, \b(\w+)\s+\1\b
can also be written as \b(?P<word>\w+)\s+(?P=word)\b
```

( <https://docs.python.org/3/howto/regex.html> ) See also: <https://www.regular-expressions.info/replacebackref.html>. Now let’s take this small CNF instance:

```
p cnf 5 11
-2 -5 0
-2 -4 0
-4 -5 0
-2 -3 0
-1 -4 0
-1 -5 0
```

^6<https://www.regular-expressions.info/backref.html> ^7<https://stackoverflow.com/q/9177647> <https://stackoverflow.com/q/44465284> ^8<https://codegolf.stackexchange.com/questions/198427/shift-right-by-half-a-bit/198428#198428>

^9<https://codegolf.stackexchange.com/questions/121731/is-this-number-a-factorial/178979#178979>

^10<https://perl.plover.com/NPC/NPC-3SAT.html>

```
-1 -2 0
-1 -3 0
-3 -4 0
-3 -5 0
1 2 3 4 5 0
```

This is what I call *popcnt1*: only 1 variable must be true, all the rest are always false.

```
% picosat --all popcnt1.cnf

s SATISFIABLE
v -1 -2 -3 -4 5 0
s SATISFIABLE
v -1 -2 -3 4 -5 0
s SATISFIABLE
v -1 -2 3 -4 -5 0
s SATISFIABLE
v -1 2 -3 -4 -5 0
s SATISFIABLE
v 1 -2 -3 -4 -5 0
s SOLUTIONS 5
```

Now let’s translate it to regex:

```
string=xxxxx;x,x,x,x,x,x,x,x,x,x,x,
pattern=^(?P<a_1>x?)(?P<a_2>x?)(?P<a_3>x?)(?P<a_4>x?)(?P<a_5>x?).*;(?:(?P=a_2)x|(?P=a_5)x),(?:(?P=a_2)x|(?P=a_4)x),(?:(?P=a_4)x|(?P=a_5)x),(?:(?P=a_2)x|(?P=a_3)x),(?:(?P=a_1)x|(?P=a_4)x),(?:(?P=a_1)x|(?P=a_5)x),(?:(?P=a_1)x|(?P=a_2)x),(?:(?P=a_1)x|(?P=a_3)x),(?:(?P=a_3)x|(?P=a_4)x),(?:(?P=a_3)x|(?P=a_5)x),(?:(?P=a_1)|(?P=a_2)|(?P=a_3)|(?P=a_4)|(?P=a_5)),
SAT
1 -2 -3 -4 -5
```

You see: an input string has as many x’s as many variables the CNF instance has. Then, as many `x,` substrings, as many clauses the instance has.

Take the first part of the pattern:

```
^(?P<a_1>x?)(?P<a_2>x?)(?P<a_3>x?)(?P<a_4>x?)(?P<a_5>x?).*; ...
```

Roughly, it means that the group can match `x`, or may not. Let matcher decide on its own. The second part of the pattern are clauses. For the `1 2 3 4 5` clause we have `(?:(?P=a_1)|(?P=a_2)|(?P=a_3)|(?P=a_4)|(?P=a_5)),` there. That means, that the whole group *must* match `x`, but we don’t tell how: one of 5 subgroups may match, and each subgroup is actually backreference to the first part of pattern. But these terms are all positive. What about negative terms?

For the `-2 -5` clause, we have `(?:(?P=a_2)x|(?P=a_5)x),` there. That means that the whole group *must* match `x`, and again, we don’t tell how, but both backreferences `a_2` and `a_5` are prohibited, if present simultaneously. It’s OK for `a_2` to match `x`, but then the second part of the union would match. It’s OK for `a_5` to match `x`, and then the first part of the union would match. Also, it’s OK for both `a_2` and `a_5` match nothing: either part of union will match `x` then.

If regex can’t match, this means the input instance is unsatisfiable. Likewise, I can run my *popcnt4* instance, which commands to be 4 of input 8 variables be true:

<https://smt.st/current_tree/other/regex_SAT/1.txt> Also, I managed to solve the *Fred puzzle*[8.12](009%20Recreational%20mathematics%20and%20puzzles.md#section-8.12) in SAT/CNF form:

<https://smt.st/current_tree/other/regex_SAT/2.txt> It took 3 minutes on my old CPU clocked at 2GHz.

The files, including the *solver* in Python 3: <https://smt.st/current_tree/other/regex_SAT/files/>.

Of course, all this stuff isn’t practical at all. But it demonstrates *reduction* from one problem (regex matching with backreferences) to another (SAT). Find a better algorithm for any of these problem and this would lead to revolution in computer science.

A discussion at HN: <https://news.ycombinator.com/item?id=23597573>.

### 22.2.1 Integer factorization using regex (with backreferences)

*gbacon* [at HN](https://news.ycombinator.com/item?id=23597573) pointed to [a method of integer factorization using regex](https://cstheory.stackexchange.com/questions/448/regular-expressions-arent). (Unary encoding is ”” for 0, ”1” for 1, ”11” for 2, ”11111” for 5, etc.) I simplified it a bit, because the first part of `^1?$|^(11+?)\1+$` is just a check against an ”1” string (which is prime) and empty string (which is for 0) (`^1?$`), and I removed it for clarity:

```python
#!/usr/bin/env python3

import re

#n=12300 # composite
#n=123001 # prime, 27s
#n=12300200 # composite
n=123023 # composite, one factor: 43
#n=123027 # composite, one factor: 3
#n=223099 # prime, 87s

regex=re.compile("^(11+?)\\1+$")
res=regex.match("1"*n)
if res==None:
    print ("prime")
else:
    x=len(res[1])
    y=n/x
    print ("composite: %d * %d = %d" % (x, y, n))
```

It can find factors for small numbers. And here is how it works. In plain English, we asking regex matcher to find such a string, that consists of some number (≥ 2) of ”1”’s (`(11+?)`), which is glueled with the same string (`\1`) arbitrary number of times (`+`).

Of course it’s extremely slow, and even worse than bruteforce. For 87 seconds on my old 2GHz CPU I found out that 223099 is a prime.

But again, this is like a thought experiment. A reduction from one problem (integer factorization) to another (find equal substrings in a string).

### 22.2.2 Allan Wirth’s version

```
From: Allan Wirth <allanlw(a)gmail.com>
Subject: PCRE JITing your regex sat solver

Hi Dennis,

I really appreciated your simple "regex" to 3-sat reduction.

I was curious to see how much perf could be gained from using the PCRE
JIT with your regex SAT solver, so I reimplemented it in PHP (I don't
know Perl and PHP has native PCRE support).

Source: https://gist.github.com/allanlw/69df509519335b88db886d48503a0f15

Time comparison below. It's about 50% constant speedup. Thought you
might be interested.

Cheers,
Allan
```

Cached code: <https://archive.is/NEQMr>.

### 22.2.3 One more usage of backreferences

This time, I searched for good words that can serve as examples for my example about Knuth-Morris-Pratt algorithm [5.3](006%20Verification.md#section-5.3). I wanted a list of words that have repeated prefixes and suffixes.

I took [a good collection of English words here](https://github.com/dwyl/english-words).

Then I used `sed` to find words with repeated prefixes:

```
sed -E -n '/^(.+)\1(.+)$/p' words_alpha.txt
```

Some of them:

```
eel
oops
ooze
cocoa
cocos
kokos
mimic
cocoon
```

I couldn’t manage `sed` to find repeated suffixes, so I wrote a Racket program to do that (each suffix must have at least two characters):

```
#lang racket

;(define r (pregexp "^(.+)\\1(.+)$")) ; two prefixes
(define r (pregexp "^(.+)(..+)\\2$")) ; two suffixes >=2

(define (f s)
  (regexp-match r s))

(define result
  (sort
   (filter f (file->lines "words_alpha.txt"))
   (lambda (x y)
     (< (string-length x) (string-length y)))))

(for ([i result])
  (displayln i))
```

Some of these:

```
ceded
crisis
rococo
cantata
```

That sounds as a list of diseases:

```
hydrofluosilicic
integropallialia
interjaculateded
panmyelophthisis
plasmaphoresisis
pneumonophthisis
antihemagglutinin
ophthalmophthisis
bacterioagglutinin
erythrocytoschisis
phytohemagglutinin
thoracoceloschisis
craniorhachischisis
phytohaemagglutinin
thoracogastroschisis
```

I couln’d stand the itch and tried to find all words with 3 repeated suffixes:

```
(define r (pregexp "^(.+)(.+)\\2\\2$"))
```

That includes both words with 3 repeated characters at the end and the rare term ’ratatat’ – thricely repeated ’at’ suffix:

```
brrr
ieee
mmmm
oooo
viii
xiii
xviii
xxiii
ratatat
earlesss
```

(’earlesss’ seems to be a typo in the list of words I used.)

## 22.3 Ménage problem

In combinatorial mathematics, the ménage problem or problème des ménages[1] asks for the number of different ways in which it is possible to seat a set of male-female couples at a dining table so that men and women alternate and nobody sits next to his or her partner. This problem was formulated in 1891 by Édouard Lucas and independently, a few years earlier, by Peter Guthrie Tait in connection with knot theory.[2] For a number of couples equal to 3, 4, 5, ... the number of seating arrangements is

12, 96, 3120, 115200, 5836320, 382072320, 31488549120, ... (sequence A059375 in the OEIS).

( [Wikipedia](https://en.wikipedia.org/wiki/M%C3%A9nage_problem). ) We can count it using Z3, but also get actual men/women allocations: <https://smt.st/current_tree/other/menage/menage.py> For 3 couples:

```
  men 0 2 1
women  1 0 2

  men 1 2 0
women  0 1 2

  men 0 1 2
women  2 0 1

  men 2 1 0
women  0 2 1

  men 2 0 1
women  1 2 0

  men 1 0 2
women  2 1 0

results total= 6
however, according to https://oeis.org/A059375 : 12
```

We are getting “half” of results because men and women can be then swapped (their sex swapped (or reassigned)) and you’ve got another 6 results. 6+6=12 in total. This is kind of symmetry.

For 4 couples:

```
...

  men 3 0 2 1
women  1 3 0 2

  men 3 0 1 2
women  2 3 0 1

  men 1 0 2 3
women  3 1 0 2

  men 2 0 1 3
women  3 2 0 1

results total= 48
however, according to https://oeis.org/A059375 : 96
```

For 5 couples:

```
...

  men 0 4 1 2 3
women  1 3 0 4 2

  men 0 3 1 2 4
women  1 4 0 3 2

  men 0 3 1 2 4
women  1 0 4 3 2

  men 4 3 1 0 2
women  0 2 4 1 3

results total= 1560
however, according to https://oeis.org/A059375 : 3120
```

## 22.4 Dependency graphs and topological sorting

Topological sorting is an operation many programmers well familiar with: this is what “make” tool do when it find an order of items to process. Items not dependent of anything can be processed first. The most dependent items at the end.

Dependency graph is a graph and topological sorting is such a “contortion” of the a graph, when you can see an order of items.

For example, let’s create a sample graph in Wolfram Mathematica:

```
In[]:= g = Graph[{7 -> 1, 7 -> 0, 5 -> 1, 3 -> 0,
   3 -> 4, 1 -> 2, 1 -> 6,
   1 -> 4, 0 -> 6}, VertexLabels -> "Name"]
```

![Figure 22.1](media/sat-smt-by-example-p580-248-214.png)
*Figure 22.* 1

Each arrow shows that an item is needed by an item arrow pointing to, i.e., if “a -> b”, then item “a” must be first processed, because “b” needs it, or “b” depends on “a”.

How Mathematica would “sort” the dependency graph?

```
In[]:= TopologicalSort[g]
Out[]= {7, 3, 0, 5, 1, 4, 6, 2}
```

So you’re going to process item 7, then 3, 0, and 2 at the very end. [The algorithm in the Wikipedia article](https://en.wikipedia.org/wiki/Topological_sorting) is probably used in the “make” and whatever IDE you use for building your code.

Also, many UNIX platforms had separate “tsort” utility: <https://en.wikipedia.org/wiki/Tsort>, <https://www.gnu.org/software/coreutils/manual/html_node/tsort-invocation.html>.

How would “tsort” sort the graph? I’m making the text file with input data:

```
7 1
7 0
5 1
3 0
3 4
1 2
1 6
1 4
0 6
```

And run tsort:

Now I’ll use Z3 SMT-solver for topological sort, which is overkill, but quite spectacular: all we need to do is to add constraint for each edge (or “connection”) in graph, if “a -> b”, then “a” must be less then “b”, where each variable reflects ordering.

```python
#!/usr/bin/env python3

from z3 import *

TOTAL=8

order=[Int('%d' % i) for i in range(TOTAL)]

s=Solver()
s.add(Distinct(order))
for i in range(TOTAL):
    s.add(And(order[i]>=0, order[i]<TOTAL))

s.add(order[5]<order[1])

s.add(order[3]<order[4])
s.add(order[3]<order[0])

s.add(order[7]<order[0])
s.add(order[7]<order[1])

s.add(order[1]<order[2])
s.add(order[1]<order[4])
s.add(order[1]<order[6])

s.add(order[0]<order[6])

print (s.check())

m=s.model()
order_to_print=[None]*(TOTAL)
for i in range(TOTAL):
    order_to_print[m[order[i]].as_long()]=i
print (order_to_print)
```

Almost the same result, but also correct:

```
True
[5, 7, 1, 3, 0, 4, 6, 2]
```

The solution using MK85: <https://smt.st/current_tree/other/tsort/tsort_MK85.py>.

Yet another demonstration of topological sort: “less than” relation would indicate, who is whose boss, and who is whose “yes man”. The resulting order after sorting is then represent how good each position in social hierarchy is. See also: <https://en.wikipedia.org/wiki/Pecking_order>.

Another demonstration: when you write a textbook, you first put a material not dependent on anything else. At the end, you put the most advanced material, depending on everything placed before.

Another application: in spreadsheet ([3.11](004%20Equations.md#section-3.11)), you can reorder all cells in such a way, so that the queue will be started with cells not dependent on anything, etc. And then evaluate cells according to that order.

Another usage as found in Unix v7 man pages:

The lorder command is essentially obsolete. Use the following command in its place: % ar -ts file.a The lorder command reads one or more object or library archive files, looks for external references, and writes a list of paired filenames to standard output. The first of each pair of files contains references to identifiers that are defined in the second file. You can send this list to the tsort command to find an ordering of a library member file suitable for 1-pass access by ld.

( <https://www.unix.com/man-page/osf1/1/lorder/> )

## 22.5 Package manager

### 22.5.1 Simple package manager using Z3

Here is simplified example. We have libA, libB, libC and libD, available in various versions (and flavors). We’re going to install programA and programB, which use these libraries.

```python
#!/usr/bin/env python3
from z3 import *
s=Optimize()

libA=Int('libA')
# libA's version is 1..5 or 999 (which means library will not be installed):
s.add(Or(And(libA>=1, libA<=5),libA==999))

libB=Int('libB')
# libB's version is 1, 4, 5 or 999:
s.add(Or(libB==1, libB==4, libB==5, libB==999))

libC=Int('libC')
# libC's version is 10, 11, 14 or 999:
s.add(Or(libC==10, libC==11, libC==14, libC==999))

# libC is dependent on libA
# libC v10 is dependent on libA v1..3, but not newer
# libC v11 requires at least libA v3
# libC v14 requires at least libA v5
s.add(If(libC==10, And(libA>=1, libA<=3), True))
s.add(If(libC==11, libA>=3, True))
s.add(If(libC==14, libA>=5, True))

libD=Int('libD')
# libD's version is 1..10
s.add(Or(And(libD>=1, libD<=10),libD==999))

programA=Int('programA')
# programA came as v1 or v2:
s.add(Or(programA==1, programA==2))

# programA is dependent on libA, libB and libC
# programA v1 requires libA v2 (only this version), libB v4 or v5, libC v10:
s.add(If(programA==1, And(libA==2, Or(libB==4, libB==5), libC==10), True))
# programA v2 requires these libraries: libA v3, libB v5, libC v11
s.add(If(programA==2, And(libA==3, libB==5, libC==11), True))

programB=Int('programB')
# programB came as v7 or v8:
s.add(Or(programB==7, programB==8))

# programB v7 requires libA at least v2 and libC at least v10:
s.add(If(programB==7, And(libA>=2, libC>=10), True))
# programB v8 requires libA at least v6 and libC at least v11:
s.add(If(programB==8, And(libA>=6, libC>=11), True))

s.add(programA==1)
s.add(programB==7) # change this to 8 to make it unsat

# we want latest libraries' versions.
# if the library is not required, its version is "pulled up" to 999,
# and 999 means the library is not needed to be installed
s.maximize(Sum(libA,libB,libC,libD))

print (s.check())
print (s.model())
```

( The source code: <https://smt.st/current_tree/other/dep/dependency.py> ) The output:

```
sat
[libB = 5,
 libD = 999,
 libC = 10,
 programB = 7,
 programA = 1,
 libA = 2]
```

999 means that there is no need to install libD, it’s not required by other packages.

Change version of ProgramB to v8 and it will says “unsat”, meaning, there is a conflict: ProgramA requires libA v2, but ProgramB v8 eventually requires newer libA.

Still, there is a work to do: “unsat” message is somewhat useless to end user, some information about conflicting items should be printed.

Here is my another optimization problem example: [14.1](015%20MaxSAT-MaxSMT.md#section-14.1).

More about using SAT/SMT solvers in package managers: <https://research.swtch.com/version-sat>, <https://cseweb.ucsd.edu/~lerner/papers/opium.pdf>.

Now in the opposite direction: forcing aptitude package manager to solve Sudoku:

<http://web.archive.org/web/20160326062818/http://algebraicthunk.net/~dburrows/blog/entry/package-management-sudoku/>.

Some readers may ask, how to order libraries/programs/packages to be installed? This is simpler problem, which is often solved by topological sorting. The algorithm reorders graph in such a way so that vertices not depended on anything will be on the top of queue. Next, there will be vertices depended on vertices from the previous layer. And so on.

*make* UNIX utility does this while constructing order of items to be processed. Even more: older *make* utilities offloaded the job to the external utility *tsort*, which is included in POSIX standard^11.

### 22.5.2 Toy package manager under 200 SLOC on top of SAT solver

Ubuntu Linux

Many Ubuntu Linux users see this often:

```
% sudo apt install katomic
Reading package lists... Done
Building dependency tree
Reading state information... Done
The following packages were automatically installed and are no longer required:
  a2jmidid libsamplerate0:i386 pulseaudio-module-jack python3-cffi python3-jack-client python3-ply python3-pycparser qasmixer
  qastools-common zita-ajbridge
Use 'sudo apt autoremove' to remove them.
The following additional packages will be installed:
  kdoctools5 khelpcenter libgrantlee-templates5 libkf5kdegames-data libkf5kdegames7 libkf5newstuff-datalibkf5newstuff5
  libkf5newstuffcore5 qml-module-org-kde-newstuff
The following NEW packages will be installed:
  katomic kdoctools5 khelpcenter libgrantlee-templates5 libkf5kdegames-data libkf5kdegames7 libkf5newstuff-datalibkf5newstuff5
  libkf5newstuffcore5 qml-module-org-kde-newstuff
0 upgraded, 10 newly installed, 0 to remove and 20 not upgraded.
Need to get 7,175 kB of archives.
After this operation, 28.3 MB of additional disk space will be used.
Do you want to continue? [Y/n]
```

During installation of a package, other packages are to be installed - libraries, optional packages, etc. Also, ’apt’ utility tries to find the most fresh packages.

How an Ubuntu package is defined?

```
Format: 3.0 (quilt)
Source: katomic
Binary: katomic
```

^11<https://pubs.opengroup.org/onlinepubs/9699919799/utilities/tsort.html>

```
Architecture: any
Version: 4:20.08.0-1
...
Build-Depends: cmake (>= 3.5∼), debhelper-compat (= 13), extra-cmake-modules (>= 5.30.0∼), gettext, libkf5config-dev (>= 5.30.0∼), libkf5coreaddons-dev (>= 5.30.0∼), libkf5crash-dev (>= 5.30.0∼), libkf5dbusaddons-dev (>= 5.30.0∼), libkf5doctools-dev (>= 5.30.0∼), libkf5i18n-dev (>= 5.30.0∼), libkf5kdegames-dev (>= 4.9.0∼), libkf5newstuff-dev(>= 5.30.0∼), libkf5widgetsaddons-dev (>= 5.30.0∼), libkf5xmlgui-dev (>= 5.30.0∼), pkg-kde-tools(>> 0.15.15), qtbase5-dev (>= 5.7.0∼)
Package-List:
 katomic deb games optional arch=any
...
```

( [src](http://mirrors.edge.kernel.org/ubuntu/pool/universe/k/katomic/katomic_20.08.0-1.dsc) )

Here you see that the ’katomic’ package requires the ’debhelper-compat’ package of exact version 13, ’pkg-kde-tools’ newer than version 0.15.15, ’gettext’ package of unspecific version, etc...

More on .dsc files file format: [1](https://www.debian.org/doc/debian-policy/ch-relationships.html), [2](https://www.debian.org/doc/debian-policy/ch-controlfields), [3](https://www.debian.org/doc/manuals/debmake-doc/ch05.en.html), [4](https://www.debian.org/doc/manuals/maint-guide/dreq).

Almost all Linux distributions has some kind of this system. Haskell has ’Cabal’ system [example package](https://github.com/elben/sat/blob/master/sat.cabal).

This task is a good specimen of CSP, which is NP-problem, of course.

My JSON file format

My toy package manager uses config in JSON format.

This is example of `test100/vers.json` (available versions for each package). (I package numbers in [0..\<infinity>) limit and version numbers in [2000...2020] limit.)

```
...
        "8" : [2005, 2006, 2008, 2010, 2011, 2014, 2019],
        "9" : [2000, 2002, 2003, 2004, 2007, 2011, 2015, 2017],
...
```

This is `test100/deps.json` file (dependencies):

```
...
"8":
{
    "2005" : [[1, 0, 2005], [3, 0, 9999], [7, 0, 2005]],
    "2006" : [[1, 0, 9999], [3, 2005, 9999], [7, 0, 2006]],
    "2008" : [[1, 0, 2008], [3, 0, 2008], [7, 0, 9999]],
    "2010" : [[1, 0, 9999], [3, 0, 9999], [7, 2010, 9999]],
    "2011" : [[1, 0, 9999], [3, 0, 2011], [7, 0, 9999]],
    "2014" : [[1, 2008, 9999], [3, 2012, 9999], [7, 2010, 9999]],
    "2019" : [[1, 2019, 9999], [3, 0, 9999], [7, 0, 2019]]
},
"9":
{
    "2000" : [[5, 2000, 9999], [6, 2000, 9999], [7, 0, 9999], [8, 2000, 9999]],
    "2002" : [[5, 0, 9999], [6, 2002, 9999], [7, 0, 9999], [8, 2001, 9999]],
    "2003" : [[5, 2001, 9999], [6, 0, 2003], [8, 2003, 9999]],
    "2004" : [[5, 0, 2004], [6, 2004, 9999], [8, 0, 9999]],
    "2007" : [[5, 2007, 2007], [6, 0, 2007], [8, 0, 9999]],
    "2011" : [[4, 0, 9999], [5, 2002, 9999], [6, 0, 9999], [8, 0, 2011]],
    "2015" : [[4, 0, 9999], [5, 2007, 9999], [6, 0, 9999], [8, 0, 2015]],
    "2017" : [[4, 0, 9999], [5, 2010, 9999], [6, 0, 9999], [8, 0, 9999]]
},
...
```

It defines a list of dependencies for each package/version. Each dependency is a list of triplets. Each triple is: package number, minimal version allowed, maximal version allowed. 0 and 9999 are allowed for min/max versions.

And this a `test100/conflicts.json` file, that lists of conflicting packages:

```
[
[[40, 2013, 2017], [68, 2015, 2020]],
[[76, 2000, 2010], [32, 2000, 2012]],
[[40, 2013, 2017], [71, 2002, 2002]],
[[72, 2004, 2007], [15, 2001, 2016]],
[[36, 2001, 2007], [21, 2000, 2010]],
[[98, 2007, 2010], [14, 2004, 2012]],

...
```

This means, package number 80 in versions [2011..2012] cannot be installed with package 45 in versions [2005..2017]. However, other versions may be allowed.

Why JSON? To make hand/manual editing possible.

In my previous implementation of my toy package manager in Racket, I used S-expressions, but they are less familiar to a general audience. Another option is XML, but it’s too verbose...

Version 1: just get a solution

I’m assigning a boolean variable to each package/version.

Making only one version per package possible

First, only one version per package is allowed, so I’m using one-hot encoding and ’AtMost1’ constraint for each package. However, a bit may be absent at all. It will leave version value in undefined state.

IMPLY constraint

Second, for each dependency, I’m adding an IMPLY constraint. If a package 1 version 2004 requires package 2 versions 2000..2002, the following constraint is to be added:

```
pkg-1-ver-2004 =>
    pkg-2-ver-2000 OR pkg-2-ver-2001 OR pkg-2-ver-2002
```

( ⇒ is a sign for logical implication.)

That means that if pkg-1-ver-2004=True, one of pkg-2-... must be also true. However, converse is not required. It’s possible that pkg-2-ver-2002=True, but pkg-1-ver-2004=False.

See the wikipedia page about it^12.

For a common computer programmer, this can be explained in terms of algol-like programming language:

```
if pkg-1-ver-2004:
    set True to one of these: pkg-2-ver-2000 OR pkg-2-ver-2001 OR pkg-2-ver-2002
if another package/version:
    set True to ...
```

... but these things wouldn’t work in reverse.

Handling conflicts

For example, package 1 versions [2000..2001] cannot be installed simultaneously with package 2 versions [2005..2007]. I’ll add this constraint:

```
AND(pkg-1-ver-2000 OR pkg-1-ver-2001,
    pkg-2-ver-2005 OR pkg-2-ver-2006 OR pkg-2-ver-2007)=False
```

...or...

```
NOT(AND(pkg-1-ver-2000 OR pkg-1-ver-2001,
        pkg-2-ver-2005 OR pkg-2-ver-2006 OR pkg-2-ver-2007))==True
```

NAND gate can also be called ”not both”. In my example, in plain English language, that means: ”pkg-1-ver-2000 OR pkg-1-ver-2001 cannot be true if pkg-2-ver-2005 OR pkg-2-ver-2006 OR pkg-2-ver-2007 is also true and vice versa”.

In other words, these two OR expressions cannot be both true, but can be both false.

Getting solution

You’ll get a correct solution, but other package/versions may also be turned on. Because you can’t ’ground’ them to false by default. ’Unconnected packages’ are ’dangling’ chaotically each time you run SAT solver.

My idea is to collect information from solution recursively, starting at the initial list of desired packages supplied by an end-user. See the `collect_from_solution_recursively()` function.

Test

Let’s take a test data from ’test100’ folder and run it:

```
% python3 v1.py test100 0 1 5 10 50
get_first_solution
initial_pkgs: [0, 1, 5, 10, 50]
going to run solver
```

^12<https://en.wikipedia.org/wiki/Material_conditional>

```
SAT
first solution:
0:2018; 1:2020; 2:2019; 3:2019; 4:2020; 5:2015; 6:2016; 7:2020; 8:2014; 10:2015; 11:2018; 12:2019; 13:2020; 14:2012; 15:2020; 16:2017; 17:2019; 18:2020; 19:2018; 21:2020; 22:2000; 23:2001; 28:2001; 29:2020; 34:2020; 35:2014; 36:2015; 50:2014;
```

The solution is correct, but versions are ’random’ (in allowed limits), not maximized.

*Listing 22.2:* The source code

```python
#!/usr/bin/env python3

# the code is a bit Lispy, because it was rewritten from Racket...

# no maximize, no MUS, just get first solution

import my_utils, SAT_lib, sys, json
from collections import defaultdict

path=sys.argv[1]

deps=my_utils.string_keys_to_integers(json.load(open(path+"/deps.json")))
vers=my_utils.string_keys_to_integers(json.load(open(path+"/vers.json")))
conflicts=json.load(open(path+"/conflicts.json"))

packages_total=max(vers.keys())+1

def collect_from_solution_recursively (s, vars, sol, p):
    if p in sol.keys():
        return # already in
    for v in deps[p].keys():
        if (s.get_var_from_solution(vars[p][v])):
            sol[p]=v
            [collect_from_solution_recursively (s, vars, sol, dep[0]) for dep in deps[p][v]]

def get_first_solution(initial_pkgs):
    print ("get_first_solution")
    print ("initial_pkgs:", initial_pkgs)

    s=SAT_lib.SAT_lib(SAT_solver="libpicosat")
    #s=SAT_lib.SAT_lib(SAT_solver="picosat") # slightly faster!

    vars=defaultdict(dict)
    for p in range(packages_total):
        for v in vers[p]:
            vars[p][v]=s.create_var()

    # each variable is one-hot
    [s.AtMost1(list(vars[p].values())) for p in range(packages_total)]

    # ver_lo/ver_high can accept values like 0000 and 9999:
    def version_range_to_list_of_vars(pkg, ver_lo, ver_high):
        rt=[]
        # key=version, val=(str) SAT var
        vers=vars[pkg]
        # find 1st element >= ver_lo
        x=my_utils.find_1st_elem_GE (list(vers.keys()), ver_lo)
        assert x!=None
        # find 1st element <= ver_high
        y=my_utils.find_1st_elem_LE (list(vers.keys()), ver_high)
        assert y!=None
        return list(range(vers[x], vers[y]+1))

    for p in range(0, packages_total):
        for v in deps[p].keys():
            tmp=[s.OR_list(version_range_to_list_of_vars(dep[0], dep[1], dep[2])) for dep in deps[p][v]]
            if len(tmp)>0:
                s.fix_IMPLY(vars[p][v], s.AND_list(tmp))

    for pkg in initial_pkgs:
        assert pkg < packages_total
        SAT_vars_to_be_ORed=[vars[pkg][v] for v in deps[pkg].keys()]
        s.fix(s.OR_list(SAT_vars_to_be_ORed), True)

    # add conflicts
    for conflict in conflicts:
        c1, c2 = conflict[0], conflict[1]
        vars1=version_range_to_list_of_vars(c1[0], c1[1], c1[2])
        vars2=version_range_to_list_of_vars(c2[0], c2[1], c2[2])
        s.fix(s.NAND(s.OR_list(vars1), s.OR_list(vars2)), True) # not both

    print ("going to run solver")
    if s.solve():
        print ("SAT")
        sol={}
        [collect_from_solution_recursively (s, vars, sol, p) for p in initial_pkgs]
        return s, vars, sol
    else:
        print ("UNSAT")
        exit(0)

packages_to_install=my_utils.list_of_strings_to_list_of_ints(sys.argv[2:])

# fix packages_to_install. get initial solution
s, vars, solution=get_first_solution (packages_to_install)

print ("first solution:")
print ("; ".join([str(s)+":"+str(solution[s]) for s in sorted(solution.keys())])+"; ")
```

Circular dependencies

As a by-product, my toy package manager can support circular dependencies.

Open this example (deps.json) in the <https://smt.st/current_tree/other/dep/picosat/files/test_circ> folder:

```
{
"0":
{
    "2016" : [[2,2005,2015]]
},
"1":
{
    "2018" : [[0,2001,2016]]
},
"2":
{
    "2015" : [[1,2006,2018]]
}
}

% python3 v1.py test_circ 0
get_first_solution
initial_pkgs: [0]
going to run solver
SAT
first solution:
0:2016; 1:2018; 2:2015;
```

Indeed, there are 3 implications: 0 ⇒ 1; 1 ⇒ 2; 2 ⇒ 0. By the rules of boolean logic, that means, all 3 boolean variables would be simultaneously false or true.

I’m not sure if they are handled in a real package manager like Ubuntu’s ’apt’. But this feature is possible.

Version 2: maximize versions

The package manager in this form is somewhat useless — an end-user would want to get newest version for each package. So we would maximize them.

This problem seems to be natural to be solved using MaxSAT solver, and I tried, but stuck with a problem: MaxSAT solver tries to raise all package’s versions, including ’invisible’ ones, not limiting to the ones that has been picked during solving.

This is the algorithm I’ve conceived:

```
Get an initial solution (like in version 1);

Pick a package/version from solution, fix it at highestversion, check
if SAT:
    Leave it as is, pick another package/version
if UNSAT:
    Decrement current version until SAT
```

Example trace:

```
% python3 v2.py test100 5
get_first_solution
initial_pkgs: [5]
going to run solver
SAT
first solution:
0:2018; 5:2006;
trying version 2015 for package 5
SAT
solution: 0:2018; 1:2020; 4:2020; 5:2015;
trying version 2020 for package 4
fixed_versions: {5: 2015}
SAT
solution: 0:2018; 1:2020; 4:2020; 5:2015;
trying version 2020 for package 1
fixed_versions: {5: 2015, 4: 2020}
SAT
solution: 0:2018; 1:2020; 4:2020; 5:2015;
trying version 2018 for package 0
fixed_versions: {5: 2015, 4: 2020, 1: 2020}
SAT
solution: 0:2018; 1:2020; 4:2020; 5:2015;
final solution: 0:2018; 1:2020; 4:2020; 5:2015;
```

Now here I’m trying to ’install’ package 4 and 11. My toy package manager tries to raise versions of all packages, including dependent ones:

```
% python3 v2.py test100 4 11
get_first_solution
initial_pkgs: [4, 11]
going to run solver
SAT
first solution:
4:2020; 11:2007;
trying version 2018 for package 11
SAT
solution: 0:2018; 1:2006; 4:2020; 5:2015; 11:2018;
trying version 2015 for package 5
fixed_versions: {11: 2018}
SAT
solution: 0:2018; 1:2006; 4:2020; 5:2015; 11:2018;
trying version 2020 for package 4
fixed_versions: {11: 2018, 5: 2015}
SAT
solution: 0:2018; 1:2006; 4:2020; 5:2015; 11:2018;
trying version 2020 for package 1
fixed_versions: {11: 2018, 5: 2015, 4: 2020}
SAT
solution: 0:2018; 1:2020; 4:2020; 5:2015; 11:2018;
trying version 2018 for package 0
fixed_versions: {11: 2018, 5: 2015, 4: 2020, 1: 2020}
SAT
solution: 0:2018; 1:2020; 4:2020; 5:2015; 11:2018;
final solution: 0:2018; 1:2020; 4:2020; 5:2015; 11:2018;
```

By the way, it’s important to note that the first solution can coincide with the ’best’ solution. But may not.

*Listing 22.3:* The source code

```python
#!/usr/bin/env python3

# the code is a bit Lispy, because it was rewritten from Racket...

# maximize package versions, no MUS

import my_utils, SAT_lib, sys, json
from collections import defaultdict

path=sys.argv[1]

deps=my_utils.string_keys_to_integers(json.load(open(path+"/deps.json")))
vers=my_utils.string_keys_to_integers(json.load(open(path+"/vers.json")))
conflicts=json.load(open(path+"/conflicts.json"))

packages_total=max(vers.keys())+1

def collect_from_solution_recursively (s, vars, sol, p):
    if p in sol.keys():
        return # already in
    for v in deps[p].keys():
        if (s.get_var_from_solution(vars[p][v])):
            sol[p]=v
            [collect_from_solution_recursively (s, vars, sol, dep[0]) for dep in deps[p][v]]

def get_first_solution(initial_pkgs):
    print ("get_first_solution")
    print ("initial_pkgs:", initial_pkgs)

    s=SAT_lib.SAT_lib(SAT_solver="libpicosat")

    vars=defaultdict(dict)
    for p in range(packages_total):
        for v in vers[p]:
            vars[p][v]=s.create_var()

    # each variable is one-hot
    [s.AtMost1(list(vars[p].values())) for p in range(packages_total)]

    # ver_lo/ver_high can accept values like 0000 and 9999:
    def version_range_to_list_of_vars(pkg, ver_lo, ver_high):
        rt=[]
        # key=version, val=(str) SAT var
        vers=vars[pkg]
        # find 1st element >= ver_lo
        x=my_utils.find_1st_elem_GE (list(vers.keys()), ver_lo)
        assert x!=None
        # find 1st element <= ver_high
        y=my_utils.find_1st_elem_LE (list(vers.keys()), ver_high)
        assert y!=None
        return list(range(vers[x], vers[y]+1))

    for p in range(0, packages_total):
        for v in deps[p].keys():
            tmp=[s.OR_list(version_range_to_list_of_vars(dep[0], dep[1], dep[2])) for dep in deps[p][v]]
            if len(tmp)>0:
                s.fix_IMPLY(vars[p][v], s.AND_list(tmp))

    for pkg in initial_pkgs:
        assert pkg < packages_total
        SAT_vars_to_be_ORed=[vars[pkg][v] for v in deps[pkg].keys()]
        s.fix(s.OR_list(SAT_vars_to_be_ORed), True)

    # add conflicts
    for conflict in conflicts:
        c1, c2 = conflict[0], conflict[1]
        vars1=version_range_to_list_of_vars(c1[0], c1[1], c1[2])
        vars2=version_range_to_list_of_vars(c2[0], c2[1], c2[2])
        s.fix(s.NAND(s.OR_list(vars1), s.OR_list(vars2)), True) # not both

    print ("going to run solver")
    if s.solve():
        print ("SAT")
        sol={}
        [collect_from_solution_recursively (s, vars, sol, p) for p in initial_pkgs]
        return s, vars, sol
    else:
        print ("UNSAT")
        exit(0)

packages_to_install=my_utils.list_of_strings_to_list_of_ints(sys.argv[2:])

# fix packages_to_install. get initial solution
s, vars, solution=get_first_solution (packages_to_install)

print ("first solution:")
print ("; ".join([str(s)+":"+str(solution[s]) for s in sorted(solution.keys())])+"; ")

fixed_versions={}

def find_max_version_for_package(solution, s, vars, pkg, fixed_versions):
    found=False
    for v in vers[pkg][::-1]: # from highest to lowest
        print ("trying version", v, "for package", pkg)
        if len(fixed_versions)>0:
            print ("fixed_versions:", fixed_versions)
        SAT_var=vars[pkg][v]
        s.assume(SAT_var) # assume it's true

        res=s.solve()

        if res==False:
            print ("UNSAT")
            continue
        else:
            # new solution
            solution={}
            [collect_from_solution_recursively (s, vars, solution, p) for p in packages_to_install]
            print ("SAT")
            t="; ".join([str(s)+":"+str(solution[s]) for s in sorted(solution.keys())])+"; "
            print ("solution: "+t)
            # we stop here
            found=True
            fixed_versions[pkg]=v
            s.fix(SAT_var, True) # fix this package/version until the end
            return solution

    assert found

while True:
    # find a package that present in solution, but not in fixed_versions
    # (by computing set difference)
    in_solution_but_not_in_fixed_versions=set(solution.keys()) - set(fixed_versions.keys())
    # if we can't find one, finish
    if len(in_solution_but_not_in_fixed_versions)==0:
        s="; ".join([str(s)+":"+str(solution[s]) for s in sorted(solution.keys())])+"; "
        print ("final solution: "+s)
        exit(0)
    else:
        # found
        # pick a package with highest number
        # (we start enumerating all versions at the highest package number)
        pkg=max(in_solution_but_not_in_fixed_versions)
        solution=find_max_version_for_package(solution, s, vars, pkg, fixed_versions)
```

SAT assumptions

I’m using SAT assumptions. What is this?

Imagine you play Doom/Quake/another shooter videogame. You gone far and you stumbled before the fork in the road. You know you may get killed by a monster. So you save the state of the game, you take a first path, you get killed by a monster, you restore a state, you take a second path, etc, etc. You want to save the state because you don’t want to lose what you’ve achieved up to this point.

It takes a time for SAT solver to process input clauses, to ’warm up’, like an engine.

Here I’m using SAT assumption after all the constraints processed, and I ’assume’ that a package X has version Y. I execute sat() call of picosat, it returns SAT or UNSAT, and all ’assumptions’ are reset after each sat() call, but the picosat SAT solver is still ’warmed up’, and all constraints are still there. And then I ’assume’ that a package X has version Y-1, and execute sat() call again, etc, etc.

It’s impossible to add assumptions running picosat executable, so I have to load the libpicosat.so shared library and call all these functions one after another.

It’s important to note that I could run picosat executable instead, without any assumptions, but then the whole process would be longer: because you’ll have to generate CNF file each time, picosat SAT solver have to process all the clauses from the beginning, ’warm its engine’, etc.

Version 3: MUS: get info about conflicts

In case of conflict, my toy package manager just gives ”UNSAT”, which is probably not a very useful response. Can we get more information, which packages conflicts?

I use PicoMUS utility here.

The PicoMUS utility from picosat SAT solver suite will tell, which CNF clauses are to be removed to make UNSAT instance SAT. But for that we need to track, which clauses may be related to which packages.

For example, when IMPLY constraints are added, they clause numbers (from `c.CNF_next_idx`) are saved into a dictionary:

```
for p in range(0, packages_total):
    for v in deps[p].keys():
        tmp=[s.OR_list(version_range_to_list_of_vars(dep[0], dep[1], dep[2])) for dep in deps[p][v]]
        if len(tmp)>0:
            if get_MUS:
                clause_start=s.CNF_next_idx+1
            s.fix_IMPLY(vars[p][v], s.AND_list(tmp))
            if get_MUS:
                clause_stop=s.CNF_next_idx-1+1
                #print ("IMPLY", p, v, "clauses=[", clause_start, clause_stop, "]")
                [IMPLY_clauses_packages[c].add(p) for c in range(clause_start, clause_stop+1)]
```

And when PicoMUS utility returns list of clauses, we get a list of packages from our records, that are connected to these clauses:

```python
        print ("running picomus")
        MUS_clauses, MUS_vars=s.get_MUS_vars()
...
        IMPLY_clauses_packages_out=set()
...
        for c in MUS_clauses:
...
            if c in IMPLY_clauses_packages.keys():
                IMPLY_clauses_packages_out.update(IMPLY_clauses_packages[c])
...
        print ("conflicted packages (IMPLY):", sorted(list(IMPLY_clauses_packages_out)))
```

We also keep tabs on clauses added when fixing packages user wants to install and clauses generated during conflict.json file processing.

Now a small example.

*Listing 22.4:* vers.json

```
{
        "0" : [2011, 2016],
        "1" : [2013, 2018],
        "2" : [2010, 2015]
}
```

*Listing 22.5:* deps.json

```
{
"0":
{
    "2011" : [],
    "2016" : []
},
"1":
{
    "2013" : [],
    "2018" : []
},
"2":
{
    "2010" : [],
    "2015" : []
}
}
```

*Listing 22.6:* conflicts.json

```
[
[[1, 2013, 2018], [2, 2010, 2015]]
]
```

And I’m trying to ’install’ packages 0, 1 and 2, which is impossible:

```
% python3 v3.py test2 0 1 2
get_first_solution, get_MUS= False
initial_pkgs: [0, 1, 2]
going to run solver
UNSAT
get_first_solution, get_MUS= True
initial_pkgs: [0, 1, 2]
running picomus
conflicted packages (set by user): [1, 2]
conflicted packages (IMPLY): []
conflicted packages (from conflicts.json): [1, 2]
```

Now you see that packages 1 and 2 cannot be installed with each other. Another example (test6). Package 1 requires package 0 of version 2014 (only this version) and package 2 requires package 0 version 2011 only:

```
{
"0":
{
    "2011" : [],
    "2014" : []
},
"1":
{
    "2018" : [[0,2014,2014]]
},
"2":
{
    "2015" : [[0,2011,2011]]
}
}
```

My toy package manager find the conflict:

```
% python3 v3.py test6 1 2
get_first_solution, get_MUS= False
initial_pkgs: [1, 2]
going to run solver
UNSAT
get_first_solution, get_MUS= True
initial_pkgs: [1, 2]
running picomus
conflicted packages (set by user): [1, 2]
conflicted packages (IMPLY): [1, 2]
conflicted packages (from conflicts.json): []
```

Now example from my randomly generated test data (test100):

```
% python3 v3.py test200 138
get_first_solution, get_MUS= False
initial_pkgs: [138]
going to run solver
UNSAT
get_first_solution, get_MUS= True
initial_pkgs: [138]
running picomus
conflicted packages (set by user): [138]
conflicted packages (IMPLY): [1, 2, 3, 4, 5, 6, 8, 9, 11, 12, 13, 14, 15, 16, 21, 22, 28, 30, 31, 32, 34, 35, 37, 40, 44, 45, 50, 51, 54, 56, 58, 59, 61, 63, 70, 78, 81, 83, 85, 97, 98, 126, 128, 137,
```

```
      138]
conflicted packages (from conflicts.json): [12, 30, 52,
```

 `61]`

Unfortunately, PicoMUS is slow and usable only for debugging. It may take minutes to find a MUS.

On my Intel Core 2 Duo CPU clocked at 2.13GHz:

```bash
python3 v3.py test200 187  102.24s user 0.15s system 99% cpu 1:43.05 total
python3 v3.py test500 492  101.44s user 0.17s system 99% cpu 1:41.92 total
python3 v3.py test1000 980  38.11s user 0.17s system 99% cpu 38.602 total
```

It’s unlikely, an end user would wait this long. But my tests are much more complex than real-world cases, such as Ubuntu packages, etc. So it can be usable.

*Listing 22.7:* The source code

```python
#!/usr/bin/env python3

# the code is a bit Lispy, because it was rewritten from Racket...

# full version: maximize package versions, use MUS if conflict

import my_utils, SAT_lib, sys, json
from collections import defaultdict

path=sys.argv[1]

deps=my_utils.string_keys_to_integers(json.load(open(path+"/deps.json")))
vers=my_utils.string_keys_to_integers(json.load(open(path+"/vers.json")))
conflicts=json.load(open(path+"/conflicts.json"))

packages_total=max(vers.keys())+1

def collect_from_solution_recursively (s, vars, sol, p):
    if p in sol.keys():
        return # already in
    for v in deps[p].keys():
        if (s.get_var_from_solution(vars[p][v])):
            sol[p]=v
            [collect_from_solution_recursively (s, vars, sol, dep[0]) for dep in deps[p][v]]

def get_first_solution(initial_pkgs, get_MUS):
    print ("get_first_solution, get_MUS=", get_MUS)
    print ("initial_pkgs:", initial_pkgs)

    if get_MUS:
        s=SAT_lib.SAT_lib(SAT_solver="picomus")
    else:
        s=SAT_lib.SAT_lib(SAT_solver="libpicosat")

    vars=defaultdict(dict)
    for p in range(packages_total):
        for v in vers[p]:
            vars[p][v]=s.create_var()

    if get_MUS:
        fix_clauses_packages=defaultdict(set)
        IMPLY_clauses_packages=defaultdict(set)
        conflicts_clauses_packages=defaultdict(set)

    # each variable is one-hot
    [s.AtMost1(list(vars[p].values())) for p in range(packages_total)]

    # ver_lo/ver_high can accept values like 0000 and 9999:
    def version_range_to_list_of_vars(pkg, ver_lo, ver_high):
        rt=[]
        # key=version, val=(str) SAT var
        vers=vars[pkg]
        # find 1st element >= ver_lo
        x=my_utils.find_1st_elem_GE (list(vers.keys()), ver_lo)
        assert x!=None
        # find 1st element <= ver_high
        y=my_utils.find_1st_elem_LE (list(vers.keys()), ver_high)
        assert y!=None
        return list(range(vers[x], vers[y]+1))

    for p in range(0, packages_total):
        for v in deps[p].keys():
            tmp=[s.OR_list(version_range_to_list_of_vars(dep[0], dep[1], dep[2])) for dep in deps[p][v]]
            if len(tmp)>0:
                if get_MUS:
                    clause_start=s.CNF_next_idx+1
                s.fix_IMPLY(vars[p][v], s.AND_list(tmp))
                if get_MUS:
                    clause_stop=s.CNF_next_idx-1+1
                     #print ("IMPLY", p, v, "clauses=[", clause_start, clause_stop, "]")
                    [IMPLY_clauses_packages[c].add(p) for c in range(clause_start, clause_stop+1)]

    for pkg in initial_pkgs:
        assert pkg < packages_total
        if get_MUS:
            clause_start=s.CNF_next_idx+1
        SAT_vars_to_be_ORed=[vars[pkg][v] for v in deps[pkg].keys()]
        s.fix(s.OR_list(SAT_vars_to_be_ORed), True)
        if get_MUS:
            clause_stop=s.CNF_next_idx-1+1
            #print ("s.fix", pkg, "clauses=[", clause_start, clause_stop, "]")
            [fix_clauses_packages[c].add(pkg) for c in range(clause_start, clause_stop+1)]

    # add conflicts
    for conflict in conflicts:
        if get_MUS:
            clause_start=s.CNF_next_idx+1
        c1, c2 = conflict[0], conflict[1]
        vars1=version_range_to_list_of_vars(c1[0], c1[1], c1[2])
        vars2=version_range_to_list_of_vars(c2[0], c2[1], c2[2])
        s.fix(s.NAND(s.OR_list(vars1), s.OR_list(vars2)), True) # not both
        if get_MUS:
            clause_stop=s.CNF_next_idx-1+1
            #print ("conflict between", c1, c2, "clauses=[", clause_start, clause_stop, "]")
            for c in range(clause_start, clause_stop+1):
                conflicts_clauses_packages[c].add(c1[0])
                conflicts_clauses_packages[c].add(c2[0])

    if get_MUS:
        print ("running picomus")
        MUS_clauses, MUS_vars=s.get_MUS_vars()
        fix_clauses_packages_out=set()
        IMPLY_clauses_packages_out=set()
        conflicts_clauses_packages_out=set()
        for c in MUS_clauses:
            if c in fix_clauses_packages.keys():
                fix_clauses_packages_out.update(fix_clauses_packages[c])
            if c in IMPLY_clauses_packages.keys():
                IMPLY_clauses_packages_out.update(IMPLY_clauses_packages[c])
            if c in conflicts_clauses_packages.keys():
                conflicts_clauses_packages_out.update(conflicts_clauses_packages[c])

        print ("conflicted packages (set by user):", sorted(list(fix_clauses_packages_out)))
        print ("conflicted packages (IMPLY):", sorted(list(IMPLY_clauses_packages_out)))
        print ("conflicted packages (from conflicts.json):", sorted(list(conflicts_clauses_packages_out)))
        exit(0)

    print ("going to run solver")
    if s.solve():
        print ("SAT")
        sol={}
        [collect_from_solution_recursively (s, vars, sol, p) for p in initial_pkgs]
        return s, vars, sol
    else:
        print ("UNSAT")
        return None, None, None

packages_to_install=my_utils.list_of_strings_to_list_of_ints(sys.argv[2:])

# fix packages_to_install. get initial solution
s, vars, solution=get_first_solution (packages_to_install, get_MUS=False)
if solution==None:
    get_first_solution (packages_to_install, get_MUS=True)
    exit(0)

print ("first solution:")
print ("; ".join([str(s)+":"+str(solution[s]) for s in sorted(solution.keys())])+"; ")

fixed_versions={}

def find_max_version_for_package(solution, s, vars, pkg, fixed_versions):
    found=False
    for v in vers[pkg][::-1]: # from highest to lowest
        print ("trying version", v, "for package", pkg)
        if len(fixed_versions)>0:
            print ("fixed_versions:", fixed_versions)
        SAT_var=vars[pkg][v]
        s.assume(SAT_var) # assume it's true

        res=s.solve()

        if res==False:
            print ("UNSAT")
            continue
        else:
            # new solution
            solution={}
            [collect_from_solution_recursively (s, vars, solution, p) for p in packages_to_install]
            print ("SAT")
            t="; ".join([str(s)+":"+str(solution[s]) for s in sorted(solution.keys())])+"; "
            print ("solution: "+t)
            # we stop here
            found=True
            fixed_versions[pkg]=v
            s.fix(SAT_var, True) # fix this package/version until the end
            return solution

    assert found

while True:
    # find a package that present in solution, but not in fixed_versions
    # (by computing set difference)
    in_solution_but_not_in_fixed_versions=set(solution.keys()) - set(fixed_versions.keys())
    # if we can't find one, finish
    if len(in_solution_but_not_in_fixed_versions)==0:
        s="; ".join([str(s)+":"+str(solution[s]) for s in sorted(solution.keys())])+"; "
        print ("final solution: "+s)
        exit(0)
    else:
# found
# pick a package with highest number
# (we start enumerating all versions at the highest package number)
pkg=max(in_solution_but_not_in_fixed_versions)
solution=find_max_version_for_package(solution, s, vars, pkg, fixed_versions)
```

All the files

<https://smt.st/current_tree/other/dep/picosat/files>

## Future work

’Remove’ operation.

Further reading

Russ Cox: [1](https://research.swtch.com/version-sat), [2](https://news.ycombinator.com/item?id=13167446).

Several attempts exists on adding SAT solvers to package managers in major *NIX distributions:

Fedora-specific: [1](https://fedoraproject.org/wiki/Features/DNF#Detailed_Description), [2](https://github.com/rpm-software-management/libdnf).

Debian-specific: [1](https://lwn.net/Articles/656203/), [2](https://docs.0install.net/developers/solver/).

SUSE-specific: [1](https://en.opensuse.org/images/b/b9/Fosdem2008-solver.pdf), [2](https://en.opensuse.org/openSUSE:Libzypp_satsolver), [3](https://github.com/openSUSE/libsolv), [4](https://github.com/openSUSE/sat-solver), [5](https://doc.opensuse.org/projects/satsolver/11.2/).

FreeBSD: [1](https://github.com/freebsd/pkg/blob/master/libpkg/pkg_solve.c). Has picosat SAT solver: [1](https://github.com/freebsd/pkg/tree/master/external/picosat).

More comments: [Fedora, OpenSUSE, Windows 7](https://news.ycombinator.com/item?id=17685913), [PubGrub and Dart](https://news.ycombinator.com/item?id=17686824), [PHP,Anaconda](https://news.ycombinator.com/item?id=17685962).

A paper: [OPIUM: Optimal Package Install/Uninstall Manager](http://cseweb.ucsd.edu/~rjhala/papers/opium.pdf).

## 22.6 Stable marriage problem

See also in [Wikipedia](https://en.wikipedia.org/wiki/Stable_marriage_problem) and [Rosetta code](https://rosettacode.org/wiki/Stable_marriage_problem).

Layman’s explanation in Russian: <https://lenta.ru/articles/2012/10/15/nobel/>.

One interesting use of it:

The Internet infrastructure company Akamai, cofounded by Tom Leighton, also uses a variation of the Mating Ritual to assign web traffic to its servers.

In the early days, Akamai used other combinatorial optimization algorithms that got to be too slow as the number of servers (over 65,000 in 2010) and requests (over 800 billion per day) increased. Akamai switched to a Ritual-like approach, since a Ritual is fast and can be run in a distributed manner. In this case, web requests correspond to women and web servers correspond to men. The web requests have preferences based on latency and packet loss, and the web servers have preferences based on cost of bandwidth and co-location.

( Eric Lehman, F Thomson Leighton, Albert R Meyer - Mathematics for Computer Science )

My solution is much less efficient, because much simpler/better algorithm exists (Gale/Shapley algorithm), but I did it to demonstrate the essence of the problem plus as a yet another SMT-solvers and Z3 demonstration.

See comments: <https://smt.st/current_tree/other/stable_marriage/stable.py>

Result is seems to be correct:

```
sat

ManChoice:
abe <-> ivy
bob <-> cath
col <-> dee
dan <-> fay
ed <-> jan
fred <-> bea
gav <-> gay
hal <-> eve
ian <-> hope
jon <-> abi

WomanChoice:
abi <-> jon
bea <-> fred
cath <-> bob
dee <-> col
eve <-> hal
fay <-> dan
gay <-> gav
hope <-> ian
ivy <-> abe
jan <-> ed
```

This is what we did in plain English language. “Connect men and women somehow, we don’t care how. But no pair must exist of those who prefer each other (simultaneously) over their current spouses”. Gale/Shapley algorithm uses “steps” to “stabilize” marriage. There are no “steps”, all pairs are married couples already.

Another important thing to notice: only one solution must exist.

```
...

results=[]

# enumerate all possible solutions:
while True:
    if s.check() == sat:
        m = s.model()
        #print m
        results.append(m)
        block = []
        for d in m:
            c=d()
            block.append(c != m[d])
        s.add(Or(block))
    else:
        print "results total=", len(results)
        break

...
```

( The source code: <https://smt.st/current_tree/other/stable_marriage/stable2.py> ) That reports only 1 model available, which is correct indeed.

Wojciech Niedbala fixed chained If’s, but I left the old version, so readers can see a difference...

```python
...

def _if_x(x, ind, i):
    if i == len(x) - 1:
        return If(x[i] == ind, i, -1)
    return If(x[i] == ind, i, _if_x(x, ind, i+1))


def _if_xy(x, y, i):
    if i == len(y) - 1:
        return If(x == y[i], i, -1)
    return If(x == y[i], i, _if_xy(x, y, i+1))

...

    s.add(WomanChoice[i]== _if_x(ManChoice, i, 0))

...

    s.add (ManChoiceInOwnRating[m]== _if_xy(ManChoice[m], ManPrefer[m], 0))
```

( The source code: <https://smt.st/current_tree/other/stable_marriage/stable_fixed.py> )

## 22.7 Tiling puzzle

### 22.7.1 Tiling puzzle (SMT)

This is classic problem: given 12 polyomino titles, cover mutilated chessboard with them (it has 60 squares with no central 4 squares).

The problem is covered at least in [Donald E. Knuth - Dancing Links](https://arxiv.org/pdf/cs/0011047.pdf), and this Z3 solution has been inspired by it.

Another thing I’ve added: graph coloring ([9](010%20Graph%20coloring.md#graph-coloring)). You see, my script gives correct solutions, but somewhat unpleasant visually. So I used colored pseudo-graphics. There are 12 tiles, it’s not a problem to assign 12 colors to them. But there is another popular SAT problem: graph coloring.

Given a graph, assign a color to each vertex/node, so that colors wouldn’t be equal in adjacent nodes. The problem can be solved easily in SMT: assign variable to each vertex. If two vertices are connected, add a constraint: *vertex1_color != vertex2_color*. As simple as that. In my case, each polyomino is vertex and if polyomino is adjacent to another polyomino, an edge/link is added between vertices. So I did, and output is now colored.

But this is planar graph (i.e., a graph which is, if represented in two-dimensional space has no intersected edges/links). And here is a famous four color theorem can be used. The solution of tiled polyominos is in fact like planar graph, or, a map, like a world map. Theorem states that any planar graph (or map) can be colored only 4 colors.

This is true, even more, several tilings can be colors with only 3 colors: Now the classic: 12 pentominos and ”mutilated” chess board, several solutions:

![Figure 22.2](media/sat-smt-by-example-p602-121-212.png)
*Figure 22.* 2

![Figure 22.3](media/sat-smt-by-example-p603-144-207.png)
*Figure 22.* 3

![Figure 22.4](media/sat-smt-by-example-p604-121-208.png)
*Figure 22.* 4

The source code: <https://smt.st/current_tree/other/tiling/Z3/tiling.py>.

Further reading: <https://en.wikipedia.org/wiki/Exact_cover#Pentomino_tiling>.

### 22.7.2 Tiling puzzle (SAT)

This is the same problem, rewritten to be used with SAT solver.

This is different solution: it uses exact cover problem solver which function is in `SAT_lib.py`. (It is better to *offload* it to library.)

The exact cover problem is also used in another example: “Mutually orthogonal Latin squares: finding via transversals”: [12.3](013%20Latin%20squares.md#section-12.3).

What is also different: now a polyomino can be reused many times. (This is configurable.)

Also, the *mutilated chessboard problem*[^13] can be proven. Of course, no solution would be produced. But SAT solver can produce a proof. Resulting CNF file is very compact: 346 clauses, 110 variables. (This is an exact cover problem, of course.) If Kissat is used, the proof file size is only 14KiB.

The source code: <https://smt.st/current_tree/other/tiling/SAT/tiling.py>.

### 22.7.3 Kangaroo: Optimizing production of a cardboard toy using SAT-solver

This is a do-it-yourself toy kangaroo I once bought, made of cardboard parts:

![Figure](media/sat-smt-by-example-p605-408-301.jpg)

![Figure](media/sat-smt-by-example-p605-438-129.jpg)

(a) Final view (b) Assembly guide

All parts came in 3 plates:

![Figure](media/sat-smt-by-example-p606-146-301.jpg)

![Figure](media/sat-smt-by-example-p606-158-129.jpg)

(a) A guide (b) 3 cardboards

Now the question: can we put all the parts needed on smaller plates? To save some cardboard material?

I *digitized* all parts using usual notebook:

![Figure](media/sat-smt-by-example-p607-146-125.jpg)

I don’t know a real size of a square in notebook, probably, 5mm. I would call it *one [square] unit*.

Then I took the same piece of Python code I used before: [22.7.2](#section-22.7.2).

It was easy: there are just (a big) pack of Boolean variables and AMO1/ALO1 constraints, or, as I called them before, POPCNT1.

Thanks to parallelized Plingeling SAT-solver, I could find a solution for a 43*34 [units] plate in 10 minutes[^14]:

![Figure 22.8](media/sat-smt-by-example-p607-494-172.png)
*Figure 22.8:* All parts on a single 43*34 plate

Probably this is smallest plate possible. When I try smaller dimensions, SAT solver stuck. But if you wish, you can decrease dimensions and run it again and again...

Now the question: the toy factory wants to ship all parts in several (smaller) plates. Like, 3 of them. Because one plate is impractical for shipping, handling, etc.

To put all parts on 3 plates, I can just add 2 borders between them:

```
board=["*"*BOARD_SMALL_WIDTH + " " + "*"*BOARD_SMALL_WIDTH + " " + "*"*BOARD_SMALL_WIDTH]*BOARD_SMALL_HEIGHT
```

Smallest (3) plates I found: 19*27 [units]:

![Figure 22.9](media/sat-smt-by-example-p608-283-120.png)
*Figure 22.9:* All parts on a three 19*27 plates

This is slightly better than what was produced by the toy factory (20*30 [units], as measured by my notebook).

Now you can see there are two 2 ⋅ 1 notches at each *plate*:

![Figure 22.10](media/sat-smt-by-example-p609-121-120.jpg)
*Figure 22.10:* Note notches: upper left and bottom left

I don’t know why they been cut. Probably for easier stacking at factory? Who knows. Anyway, I think I can add this constraint to my solver. These are 3 initial plates:

```
board=["*****************   *****************   *****************  ",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       " ******************  ******************  ******************",
       " ******************  ******************  ******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************",
       "******************* ******************* *******************"]
```

![Figure 22.11](media/sat-smt-by-example-p610-121-120.png)
*Figure 22.11:* All parts on a three 19*27 plates with notches

Keep in mind, how coarse my *units* are ( 5mm). You can *digitize* better if you use a millimeter paper^15, but such a problem would be more hard for SAT solver, of course.

What I also did: this problem required huge AMO1/ALO1 constraints (several thousands Boolean variables). Naive quadratic encoding can’t manage this, also, CNF instances growing greatly.

I used *commander* encoding this time. For example, you need to add AMO1/ALO1 constraint to 100 variables. Divide them by 10 parts. Add naive/quadratic AMO1/ALO1 for each of these 10 parts. Add *OR* for each parts. Then you get 10 *OR result*. Each *OR result* is a *commander*, like, a commander of a squad. Join them together with quadratic AMO1/ALO1 constraint again.

I do this recursively, so it looks like a multi-tiered tree of *commanders*. Also, changing these constants (5 and 10) influences SAT solver’s performance significantly, probably, tuning is required for each type of task...

(The constants defines breadth and depth of a tree.)

```python
# naive/pairwise/quadratic encoding
def AtMost1_pairwise(self, lst:List[str]):
    for pair in itertools.combinations(lst, r=2):
        self.add_clause([self.neg(pair[0]), self.neg(pair[1])])

# "commander" (?) encoding
def AtMost1_commander(self, lst:List[str]) -> str:
    parts=my_utils.partition(lst, 5)
    c=[] # type: List[str]
    for part in parts:
        if len(part)<10:
            self.AtMost1_pairwise(part)
            c.append(self.OR_list(part))
        else:
            c.append(self.AtMost1_commander(part))
```

^15<https://en.wikipedia.org/wiki/Graph_paper>

```python
    self.AtMost1_pairwise(c)
    return self.OR_list(c)

def AtMost1(self, lst:List[str]):
    if len(lst)<=10:
        self.AtMost1_pairwise(lst)
    else:
        self.AtMost1_commander(lst)

# previously named POPCNT1
# make one-hot (AKA unitary) variable
def make_one_hot(self, lst:List[str]):
    self.AtMost1(lst)
    self.OR_always(lst)
```

( <https://smt.st/current_tree/libs/SAT_lib.py> )

The files: <https://smt.st/current_tree/other/tiling/kangaroo>.

## 22.8 Job Shop Scheduling/Problem

You have number of machines and number of jobs. Each jobs consists of tasks, each task is to be processed on a machine, in specific order.

Probably, this can be a restaurant, each dish is a job. However, a dish is to be cooked in a multi-stage process, and each stage/task require specific kitchen appliance and/or chef. Each appliance/chef at each moment can be busy with only one single task.

The problem is to schedule all jobs/tasks so that they will finish as soon as possible.

See also: <https://en.wikipedia.org/wiki/Job_shop_scheduling>, <https://developers.google.com/optimization/scheduling/job_shop>.

### 22.8.1 My first version

<https://smt.st/current_tree/other/job_shop/job.py>

The solution for the 3*3 (3 jobs and 3 machines) problem:

```
machines : 0 1 2
---------
t=  0     : 1 . .
t=  1     : 1 2 .
t=  2     : 0 2 .
t=  3     : 0 2 .
t=  4     : 0 2 1
t=  5     : . 0 2
t=  6     : . 0 2
t=  7     : . 1 2
t=  8     : . 1 0
t=  9     : . 1 0
t= 10     : . 1 .
```

It takes 20s on my venerable Intel Xeon E3-1220 3.10GHz to solve 10*10 (10 jobs and 10 machines) problem from <http://support.sas.com/documentation/cdl/en/orcpug/63973/HTML/default/viewer.htm#orcpug_clp_sect048.htm>: <https://smt.st/current_tree/other/job_shop/r2.txt>.

Further work: makespan can be decreased gradually, or maybe binary search can be used...

### 22.8.2 MaxSMT version by Chad Brewbaker

*Listing 22.8:* Diff

```python
--- job.py  2021-02-09 03:12:08.008504834 +0200
+++ job_fix.py  2021-02-09 03:14:03.338478978 +0200
@@ -27,26 +27,23 @@
 jobs.append([(9,  88),  (4,  54),  (6,  64),  (7,  32),  (0,  52), (2,   6),  (8,  54),  (5,  82),  (3,   6),  (1,  26)])

 machines=10
-makespan=842
+#makespan=842
 #"""
+makespan = Int('makespan')

 # two intervals must not overlap with each other:
 def must_not_overlap (s, i1, i2):
     (i1_begin, i1_end)=i1
     (i2_begin, i2_end)=i2
-    s.add(Or(i2_begin>=i1_end, i2_begin<i1_begin))
-    s.add(Or(i2_end>i1_end, i2_end<=i1_begin))
-    (i1_begin, i1_end)=i2
-    (i2_begin, i2_end)=i1
-    s.add(Or(i2_begin>=i1_end, i2_begin<i1_begin))
-    s.add(Or(i2_end>i1_end, i2_end<=i1_begin))
+    s.add(Or(i2_begin>=i1_end, i1_begin>=i2_end))

 def all_items_in_list_must_not_overlap_each_other(s, lst):
     # enumerate all pairs using Python itertools:
     for pair in itertools.combinations(lst, r=2):
         must_not_overlap(s, (pair[0][1], pair[0][2]), (pair[1][1], pair[1][2]))

-s=Solver()
+s = Optimize()
+s.add(makespan>0)

 # this is placeholder for tasks, to be indexed by machine number:
 tasks_for_machines=[[] for i in range(machines)]
@@ -88,16 +85,20 @@
 for jobs_array_tmp in jobs_array:
     all_items_in_list_must_not_overlap_each_other(s, jobs_array_tmp)

+h = s.minimize(makespan)
+
 if s.check()==unsat:
     print ("unsat")
     exit(0)
+s.lower(h)
 m=s.model()

 text_result=[]
 # construct Gantt chart:
+ms_long = m[makespan].as_long()
 for machine in range(machines):
-    st=[None for i in range(makespan)]
+    st=[None for i in range(ms_long)]
     for task in tasks_for_machines[machine]:
         job=task[0]
         begin=m[task[1]].as_long()
```

The patch: <https://smt.st/current_tree/other/job_shop/job_fix.patch> Full source-code: <https://smt.st/current_tree/other/job_shop/job_fix.py> Works faster, but using MaxSMT.

[^1]: <http://www.cs.utsa.edu/~wagner/knuth/fasc0b.pdf#page=18&zoom=200,-6,389>
[^2]: Minimal Unsatisfiable Subformula
[^4]: Minimal Correction Subset
[^13]: <https://en.wikipedia.org/wiki/Mutilated_chessboard_problem>
[^14]: 4 threads on Intel Xeon CPU E3-1270 v3 @ 3.50GHz
