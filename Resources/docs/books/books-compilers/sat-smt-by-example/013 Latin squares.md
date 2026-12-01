# Latin squares

Magic/Latin square is a square filled with numbers/letters, which are all distinct in each row and column. Sudoku is 9\*9 magic square with additional constraints (for each 3\*3 subsquare).

## 12.1 A simple Latin Square

A popular way of representing LS[^1] as cube. Third dimension is added: symbol (number).

Sometimes also called “incidence cube” [see: Mark T. Jacobson, Peter Matthews – Generating Uniformly Distributed Random Latin Squares (1996)].

For example, this is the normalized LS[^2] I visualized using matplotlib:

![Figure](media/sat-smt-by-example-p340-121-183.png)

![Figure](media/sat-smt-by-example-p340-362-182.png)

By looking from all three sides, you’ll see all 6⋅6 = 36 cubelets, but only one in each slot:

![Figure](media/sat-smt-by-example-p341-121-198.png)

![Figure](media/sat-smt-by-example-p341-279-209.png)

![Figure](media/sat-smt-by-example-p341-437-203.png)

Also, see the video for L(6) LS: <https://www.youtube.com/watch?v=Fk-ysMqcO98> See the video for L(10): <https://www.youtube.com/watch?v=zT04G60VKD8>. Notice the distinctive “V” shape, which is the result of normalization (`0..9` in first row and column).

Also L(16): <https://www.youtube.com/watch?v=Lovt41KVkwM>, L(25): <https://www.youtube.com/watch?v=1eVsFy_gLaY>, L(36): <https://www.youtube.com/watch?v=IgYuqRXry0A>.

Adding constraints for such a cube is easy:

```python
def latin_add_constraints(SIZE, s, ar):
    # 'cube'

    # one hot for each r, c.
    for r in range(SIZE):
        for c in range(SIZE):
            tmp=[ar[r][c][n] for n in range(SIZE)]
            s.make_one_hot(tmp)

    # one hot for each r, n
    for r in range(SIZE):
        for n in range(SIZE):
            tmp=[ar[r][c][n] for c in range(SIZE)]
            s.make_one_hot(tmp)

    # one hot for each c, n
    for c in range(SIZE):
        for n in range(SIZE):
            tmp=[ar[r][c][n] for r in range(SIZE)]
            s.make_one_hot(tmp)
```

( The full file: <https://smt.st/current_tree/latin/latin_utils.py> )

Adding ormalization constraints are also easy:

```python
def fix_first_row_increasing(s, a, SIZE):
    # setting first row of $a$ to [0..SIZE-1]
    for _c in range(SIZE):
        _r=0
        tmp=SAT_lib.n_to_BV(1 << _c, SIZE)
        s.fix_BV(a[_r][_c], tmp)

def fix_first_col_increasing(s, a, SIZE):
    # setting all columns to [0..SIZE-1]
    for _r in range(SIZE):
        _c=0
        tmp=SAT_lib.n_to_BV(1 << _r, SIZE)
        s.fix_BV(a[_r][_c], tmp)
```

( The full file: <https://smt.st/current_tree/latin/latin_utils.py> )

Generating small LS is easy, see source code: <https://smt.st/current_tree/latin/simple/LS.py>.

The largest LS I could generate is of order 180 – 8 hours on AMD Ryzen 5 3600 6-Core Processor using the Gimsatul parallel SAT solver running on 6 threads: <https://smt.st/current_tree/latin/simple/L180.txt>.

An important note: forcing a Latin square to be normalized makes search space much smaller. Obviously, there are much less normalized squares than usual ones.

See a number of Latin squares in OEIS[^3]:

```
A002860 Number of Latin squares of order n; or labeled quasigroups.
1, 2, 12, 576, 161280, 812851200, 61479419904000, ...
```

( <https://oeis.org/A002860> )

A number of normalized/reduced Latin squares:

```
A000315 Number of reduced Latin squares of order n;
also number of labeled loops (quasigroups with anidentity element)
with a fixed identity element.
1, 1, 1, 4, 56, 9408, 16942080, 535281401856, ...
```

( <https://oeis.org/A000315> )

And these is symmetry breaking constraints that makes Latin square to be normalized/reduced. Sometimes they make SAT solver work faster, but sometimes not. As they say, your mileage may vary, they can help for your specific problem, or may not.

## 12.2 Mutually orthogonal Latin squares: naive idea

AKA Graeco-Latin squares.

### 12.2.1 The principle

First I created a function that multiply two one-hot values. Which seemed to be very simple. To multiply x and y, create square where each variable would be True if both variables from x and y would be True at this intersection.

```
def mult_one_hots(self, x:List[int], y:List[int]) ->List[int]:
    assert len(x)==len(y)
    in_size=len(x)
    z=[]
    for i in range(in_size):
        for j in range(in_size):
            z.append(self.AND(x[i], y[j]))
    assert len(z)==in_size**2
    return z
```

( The full file: <https://smt.st/current_tree/libs/SAT_lib.py> )

Using this function, I can join two LS into MOLS:

```python
def make_mutually_orthogonal(SIZE, s, a, b):
    t=[]
    for r in range(SIZE):
        for c in range(SIZE):
            t.append(s.mult_one_hots(a[r][c], b[r][c]))

    for x in my_utils.transpose_matrix(t):
        s.OR_always(x)
```

( The full file: <https://smt.st/current_tree/latin/latin_utils.py> )

Each pair must be present in the final solution, hence you see OR_always() at the end.

The full source code: <https://smt.st/current_tree/latin/MOLS_naive/MOLS2_par.py>.

In reasonable time, it can find: 2-MOLS(7): <https://smt.st/current_tree/latin/MOLS_naive/2-MOLS7.txt>; 2-MOLS(8): <https://smt.st/current_tree/latin/MOLS_naive/2-MOLS8.txt>; 2-MOLS(9): <https://smt.st/current_tree/latin/MOLS_naive/2-MOLS9.txt>; 2-MOLS(10): <https://smt.st/current_tree/latin/MOLS_naive/2-MOLS10.txt>. Using Gimsatul (10 threads) on AMD Ryzen 5 3600 6-Core Processor.

### 12.2.2 Donald Knuth’s exercise

We will try to solve this problem from Donald Knuth – TAOCP – Introduction to combinatorial searching[^4]:

![Figure 12.1: The problem](media/sat-smt-by-example-p344-324-120.png)

*Figure 12.1: The problem*

![Figure 12.2: The solution](media/sat-smt-by-example-p345-121-120.png)

*Figure 12.2: The solution*

I’m fixing solution’s column to be in ascending order (0,1,2,3...) like in D.Knuth’s solutions: solutions count would be multiple of 10! otherwise (number of isomorphic squares).

*Listing 12.1: Commands*

```
# 2 solutions
# Knuth_a="314...645"
my_time.py ./MOLS2_par.py --solver gimsatul \
        --all-solutions --normalize --first 314...645

# 6 solutions
# Knuth_c="057...740"
my_time.py ./MOLS2_par.py --solver gimsatul \
        --all-solutions --normalize --first 057...740

# 12,265,168 solutions
# Knuth_e="782...234"
my_time.py ./MOLS2_par.py --solver gimsatul \
        --all-solutions --normalize --first 782...234
```

2 solutions for (a): <https://smt.st/current_tree/latin/MOLS_naive/TAOCP_a.txt>

6 solutions for (c): <https://smt.st/current_tree/latin/MOLS_naive/TAOCP_c.txt>

Some solutions for (e) (not all): <https://smt.st/current_tree/latin/MOLS_naive/TAOCP_e.txt>

All timings: Gimsatul using 10 threads running on AMD Ryzen 5 3600 6-Core Processor.

### 12.2.3 Proofs

Thirty-six officers problem is a well-known classic problem. Citing Wikipedia:

A problem similar to the card problem above was circulating in St. Petersburg in the late 1700s and, according to folklore, Catherine the Great asked Euler to solve it, since he was residing at her court at the time.[7] This problem is known as the thirty-six officers problem,[8] and Euler introduced it as follows:[9][10]

A very curious question, which has exercised for some time the ingenuity of many people, has involved me in the following studies, which seem to open a new field of analysis, in particular the study of combinations. The question revolves around arranging 36 officers to be drawn from 6 different regiments so that they are ranged in a square so that in each line (both horizontal and vertical) there are 6 officers of different ranks and different regiments. — Leonhard Euler

( [wikipedia: Mutually orthogonal Latin squares](https://en.wikipedia.org/wiki/Mutually_orthogonal_Latin_squares) ) It was proved by Gaston Tarry in 1901. But we can prove it as well. In other words, we will try to find a 2-MOLS(6), but this is impossible, my script would report UNSAT. But can we create a proof?

```
my_time.py ./MOLS2_par.py --solver gimsatul \
        --normalize --proof --size 6
```

The proof file size: ≈ 31 MiB.

However, when I tried to find a proof for non-normalized LS, things are bad. Gimsatul was running for more than 14 hours and it produced already ≈ 200 GiB proof, so I had to interrupt it.

Presumably, the problem in much larger search space. There are just 9,408 reduced L(6) (OEIS: A000315), but 812,851,200 non-reduced L(6) (OEIS: A002860).

It’s also possible to find proofs for two L(10) from TAOCP that has no MOLS:

```
# Knuth_b
my_time.py ./MOLS2_par.py --solver gimsatul \
        --all-solutions --normalize --proof --first 271...971
```

≈ 5 minutes using Gimsatul on 10 cores. The proof size: ≈ 600 MiB.

```
# Knuth_d
my_time.py ./MOLS2_par.py --solver gimsatul \
        --all-solutions --normalize --proof --first 168...869
```

≈ 5 minutes using Gimsatul on 10 cores. The proof size: ≈ 600 MiB.

### 12.2.4 Finding 3-MOLS

Almost the same, but 3 LS, all 3 pairs are orthogonal to each other. <https://smt.st/current_tree/latin/MOLS_naive/MOLS3_par.py>.

In reasonable time, it can find: 3-MOLS(7): <https://smt.st/current_tree/latin/MOLS_naive/3-MOLS7.txt>; 3-MOLS(8): <https://smt.st/current_tree/latin/MOLS_naive/3-MOLS8.txt>. Using Gimsatul (10 threads) on AMD Ryzen 5 3600 6-Core Processor.

Of course, finding 3-MOLS(10) is not (yet?) possible.

Finding 3 Latin squares of order 10 is a problem marked as having maximal

50. difficulty in TAOCP. [See the problem 15: 12.1.] A discussion on the Stack

Exchange:

[URL](https://math.stackexchange.com/questions/649548/find-three-10-times10-orthogonal-latin-squares).

3-MOLS(9) is also out of reach.

However, we can prove that there is no 3-MOLS(10) for specific LS. Let’s take L(10) (a) from TAOCP, for which 2 MOLS exists.

```
my_time.py ./MOLS3_par.py --solver gimsatul \
        --all-solutions --normalize --proof --first 314...645
```

The proof file is ≈ 1 GiB.

I tried to do the same for L(10) (e) LS, but that is out of reach, because (e) LS has 12,265,168 MOLS and search space is much larger.

Of course, checking all L(10) (even narrowed to reduced/normalized, isotopy/main classes) is not possible[^5]. There are 34,817,397,894,749,939 main classes for L(10).

## 12.3 Mutually orthogonal Latin squares: finding via transversals

This is the method mentioned in Donald Knuth – TAOCP – Introduction to combinatorial searching[^6]. Named by D.Knuth as Euler-Parker method.

First, find all transversals in LS. Transversal is a set of squares/symbols. All symbols must be differrent in transversal. All rows and columns must be also different.

These are first 3 transversals of L(10) (a) from TAOCP:

![Figure](media/sat-smt-by-example-p348-121-164.png)

More transversals for that L(10): <https://www.youtube.com/watch?v=8pDCTNvgOmE>. On average, L(10) has ≈ 800 transversals.

Then find such a set of 10 transversals, so that L(10) will be covered and each square will be covered by one transversal. This is no different from pentomino tiling problem 22.7 and solved using exact cover problem.

For L(10) (a) from TAOCP there are two ways of covering (each transversal colored by each color):

![Figure](media/sat-smt-by-example-p349-121-224.png)

(L(10) (e) from TAOCP has 5504 transversals[^7]. Here is also a video where these transversals are combined: <https://www.youtube.com/watch?v=ifvKt_ts8DE>.)

Then add the following constraint: second square (or mate): each transversal in mate must have same number/symbol.

This divides the task to 3 subtasks: 1) find all transversals in LS (fast); 2) combine order transversals using exact cover problem (toughest step); 3) find mate for transversals set (order! permutations).

That method was used in 1959 by E.T.Parker. Citing Wikipedia:

Then E. T. Parker found a counterexample of order 10 using a one-hour computer search on a UNIVAC 1206 Military Computer while working at the UNIVAC division of Remington Rand (this was one of the earliest combinatorics problems solved on a digital computer).

( [wikipedia: Mutually orthogonal Latin squares](https://en.wikipedia.org/wiki/Mutually_orthogonal_Latin_squares) ) The famous magazine cover:

![Figure 12.3: Scientific American, November 1959](media/sat-smt-by-example-p350-121-181.jpg)

*Figure 12.3: Scientific American, November 1959*

( See also: <http://www.martin-gardner.org/SciAm12.html>. ) Of course, this method is way more faster than my first naive idea. But more sophisticated.

Here I found mates for TAOCP squares. (a): <https://smt.st/current_tree/latin/MOLS_transv/TAOCP_a.txt>; (c): <https://smt.st/current_tree/latin/MOLS_transv/TAOCP_c.txt>; some mates for (e): <https://smt.st/current_tree/latin/MOLS_transv/TAOCP_e.txt>.

The source code: <https://smt.st/current_tree/latin/MOLS_transv/MOLS.py>. Some transversals code is in: <https://smt.st/current_tree/latin/latin_utils.py>.

Using this method I can find 2-MOLS(11): <https://smt.st/current_tree/latin/MOLS_transv/2-MOLS11.txt>, 2-MOLS(12): <https://smt.st/current_tree/latin/MOLS_transv/2-MOLS12.txt>, 2-MOLS(13): <https://smt.st/current_tree/latin/MOLS_transv/2-MOLS13.txt>. (All timings are for AMD Ryzen 5 3600.) I had no success in finding 2-MOLS(14), for days.

The proofs of MOLS absence are possible as well:

```
# no solutions
# Knuth_b="271...971"
my_time.py ./MOLS.py --proof --first 271...971
```

The proof file filesize: ≈ 47MiB.

```
# no solutions
# Knuth_d="168...869"
my_time.py ./MOLS.py --proof --first 168...869
```

The proof file filesize: ≈ 49MiB.

But this proof is different from proofs generated by my naive version. These are proofs of inexistance of solutions for exact cover problem. Which are, of course, the same as proofs of inexistance of mates for these LS.

However, finding 3-MOLS(n) using this method is not as good as my naive method, described previously. The naive method can find 3-MOLS(8) easily, but this method is not competitive.

Probably because the naive method find triple in parallel.

While this method do this sequentially: it finds a first LS, then tries to find a LS that is MOLS for the first LS, then tries to find a third LS which is MOLS for first and second LS. That is 3 stages.

## 12.4 Practical use of Latin squares

For example, it turns out that orthogonal latin squares are enormously useful, particularly in the design of experiments. Already in 1788, Francois Crette de Palluel used a 4x4 latin square to study what happens when sixteen sheep - four each from four different breeds - were fed four different diets and harvested at four different times. [Memoires d’Agriculture (Paris: Societe Royale d’Agriculture, trimestre d’ete, 1788), 17-23.] The latin square allowed him to do this with 16 sheep instead of 64; with a Greco-Latin square he could also have varied another parameter by trying, say, four different quantities of food or four different grazing paradigms.

But if we had focused our discussion on his approach to animal husbandry, we might well have gotten bogged down in details about breeding, about root vegetables versus grains and the costs of growing them, etc. Readers who aren’t farmers might therefore have decided to skip the whole topic, even though latin square designs apply to a wide range of studies. (Think about testing five kinds of pills, on patients in five stages of some disease, five age brackets, and five weight groups.) Moreover, a concentration on experimental design could lead readers to miss the fact that latin squares also have important applications to coding and cryptography (see exercises 18-24).

( Donald Knuth – TAOCP – Introduction to combinatorial searching[^8]. )

Maybe you got a program you want to test against different compilers, different optimization options, etc. Maybe this program is CPU intensive app, like Bitcoin miner, SETI@home client or whatever. And you’re unsure, which compiler would produce the best code.

Say, you have 4 compilers, 4 optimization options and 4 computers to test everything. Full test will take one day. You can arrange all this like:

|  |  |  |  |  |
|---|---|---|---|---|
| Day | Computer 1 | Computer 2 | Computer 3 | Computer 4 |
|  | Compiler 1 | Compiler 2 | Compiler 3 | Compiler 4 |
| Day 1 | Opt.options 1 | Opt.options 2 | Opt.options 3 | Opt.options 4 |
| Day 2 | Opt.options 2 | Opt.options 3 | Opt.options 4 | Opt.options 1 |
| Day 3 | Opt.options 3 | Opt.options 4 | Opt.options 1 | Opt.options 2 |
| Day 4 | Opt.options 4 | Opt.options 1 | Opt.options 2 | Opt.options 3 |
| After testing, | you’ll find | a best pair of compiler | and optimization | options. |
| This is | a Latin square. You | saw it often in | Sudoku form, which | is also Latin |

square, but with additional constraints (9 3*3 boxes).

Thanks to Latin square, you could test all pairs in 4 days using only 4 computers. Even if you have no idea about Latin squares and will try to find this arrangement manually, you’ll come with a solution similar to that, because there is no smaller solution.

Now the problem is harder: you have 4 frameworks/libraries/APIs to test. Finally, you want to find a best triple: compiler + optimization options + framework.

For the problem like that it would be hard to find a good arrangement manually. I’m using my small utility to find two Latin squares, that are mutually orthogonal to each other:

```
first:   | mate:
0 1 2 3  | 0 3 1 2
1 0 3 2  | 1 2 0 3
2 3 0 1  | 2 1 3 0
3 2 1 0  | 3 0 2 1

concatenated:
00 13 21 32
11 02 30 23
22 31 03 10
33 20 12 01
```

Each pair in the final ’concatenated’ (or superimposed) table is unique. Now add this ’concatenated’ table to ours:

|  |  |  |  |  |
|---|---|---|---|---|
| Day | Computer 1 | Computer 2 | Computer 3 | Computer 4 |
|  | Compiler 1 | Compiler 2 | Compiler 3 | Compiler 4 |
| Day 1 | 0+0 | 1+3 | 2+1 | 3+2 |
| Day 2 | 1+1 | 0+2 | 3+0 | 2+3 |
| Day 3 | 2+2 | 3+1 | 0+3 | 1+0 |
| Day 4 | 3+3 | 2+0 | 1+2 | 0+1 |

Each pair of digits would reflect optimization options + framework. Thanks to MOLS (Mutually Orthogonal Latin Squares) you can test all triplets (compiler + optimization options + framework) (again) in 4 days using 4 computers.

Now the next problem: you also have 4 different operating systems. macOS, Windows, and maybe two flavours of Unix. 3 MOLS would help.

```
first:   | mate 1:  | mate 2:
0 1 2 3  | 0 2 3 1  | 0 3 1 2
1 0 3 2  | 1 3 2 0  | 1 2 0 3
2 3 0 1  | 2 0 1 3  | 2 1 3 0
3 2 1 0  | 3 1 0 2  | 3 0 2 1

first+mate 1 | first+mate 2 | mate 1+mate 2
00 12 23 31  | 00 13 21 32  | 00 23 31 12
11 03 32 20  | 11 02 30 23  | 11 32 20 03
22 30 01 13  | 22 31 03 10  | 22 01 13 30
33 21 10 02  | 33 20 12 01  | 33 10 02 21

first+mate 1+mate2:
000 123 231 312
111 032 320 203
222 301 013 130
333 210 102 021
```

These are 3 Latin squares where any pair of these 3 squares are orthogonal to each other. Hence, in the final table you see only unique triplets. Let’s add this to our table:

|  |  |  |  |  |
|---|---|---|---|---|
| Day | Computer 1 | Computer 2 | Computer 3 | Computer 4 |
|  | Compiler 1 | Compiler 2 | Compiler 3 | Compiler 4 |
| Day 1 | 0+0+0 | 1+2+3 | 2+3+1 | 3+1+2 |
| Day 2 | 1+1+1 | 0+3+2 | 3+2+0 | 2+0+3 |
| Day 3 | 2+2+2 | 3+0+1 | 0+1+3 | 1+3+0 |
| Day 4 | 3+3+3 | 2+1+0 | 1+0+2 | 0+2+1 |

Each unique triplet is: optimization options + framework + OS. Again you need only 4 days and 4 computers to test each pair of these parameters and pick the best set of compiler + optimization options + framework + OS.

Unfortunately, MOLS generation has its limits too. Only small squares of order less than 10 are easy to generate. Generation of larger is a very hard problem. Despite of that, small MOLS are very useful.

## 12.5 Further reading

- Donald Knuth – TAOCP – Introduction to combinatorial searching[^9].
- Martin Gardner – New Mathematical Diversions, 1995, pp 162-172.
- Combinatorics: Ancient & Modern (2013), Lars Døvling Andersen – Latin Squares, pp 251-283.
- Hantao Zhang – Combinatorial Designs by SAT Solvers[^10].

[^1]: Latin Square
[^2]: A Normalized/reduced Latin square has first row and column consisting of ascending number- s/symbols (0,1,2,3...)
[^3]: On-Line Encyclopedia of Integer Sequences
[^4]: <https://yurichev.com/mirrors/Donald%20Knuth/TAOCP%200a%207/fasc0a.pdf>
[^5]: At OEIS, see: A002860, A000315, A040082, A003090.
[^6]: <https://yurichev.com/mirrors/Donald%20Knuth/TAOCP%200a%207/fasc0a.pdf>
[^7]: By the way, that square visualized as a cube: <https://www.youtube.com/watch?v=gnNq-J5kcl4>. Clearly, you can see here some symmetries/regularities.
[^8]: <https://yurichev.com/mirrors/Donald%20Knuth/TAOCP%200a%207/fasc0a.pdf>
[^9]: <https://yurichev.com/mirrors/Donald%20Knuth/TAOCP%200a%207/fasc0a.pdf>
[^10]: <https://www.researchgate.net/publication/242029072_Combinatorial_Designs_by_SAT_Solvers>, <https://ebooks.iospress.nl/volumearticle/5002>, <https://ebooks.iospress.nl/volumearticle/56529>.
