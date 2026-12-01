# Graph coloring

## 9.1 Map coloring

It’s possible to color all countries on any political map (or planar graph) using only 4 colors.

Any map or vertices on a planar graph can be colored using at most 4 colors. This is quite interesting story behind this. This is a first serious proof finished using automated theorem prover (Coq): <https://en.wikipedia.org/wiki/Four_color_theorem>.

An example where I use graph coloring: 22.7.1.

Let’s try to color map of Europe:

<https://smt.st/current_tree/color/map/1.py> The output is to be fed to Wolfram Mathematica – I’m using it to draw a map ^1:

```
coloring = {Entity["Country", "Lithuania"] -> RGBColor[0, 0, 1],
  Entity["Country", "Luxembourg"] -> RGBColor[0, 0, 1],
  Entity["Country", "Andorra"] -> RGBColor[0, 1, 0],
  Entity["Country", "Ireland"] -> RGBColor[1, 0, 0],
  Entity["Country", "Belarus"] -> RGBColor[0, 1, 0],
  Entity["Country", "Slovenia"] -> RGBColor[1, 0, 0],
  Entity["Country", "BosniaHerzegovina"] -> RGBColor[1, 1, 0],
  Entity["Country", "Belgium"] -> RGBColor[1, 1, 0],
  Entity["Country", "Spain"] -> RGBColor[0, 0, 1],
  Entity["Country", "Netherlands"] -> RGBColor[1, 0, 0],
  Entity["Country", "UnitedKingdom"] -> RGBColor[0, 1, 0],
  Entity["Country", "Denmark"] -> RGBColor[1, 0, 0],
  Entity["Country", "Poland"] -> RGBColor[1, 1, 0],
  Entity["Country", "Moldova"] -> RGBColor[0, 0, 1],
  Entity["Country", "Croatia"] -> RGBColor[0, 1, 0],
  Entity["Country", "Monaco"] -> RGBColor[0, 1, 0],
  Entity["Country", "Switzerland"] -> RGBColor[1, 1, 0],
  Entity["Country", "VaticanCity"] -> RGBColor[1, 0, 0],
  Entity["Country", "CzechRepublic"] -> RGBColor[1, 0, 0],
  Entity["Country", "Albania"] -> RGBColor[0, 0, 1],
  Entity["Country", "Estonia"] -> RGBColor[1, 0, 0],
  Entity["Country", "Kosovo"] -> RGBColor[1, 1, 0],
  Entity["Country", "Cyprus"] -> RGBColor[1, 0, 0],
  Entity["Country", "Italy"] -> RGBColor[0, 1, 0],
```

1I

copypasted pieces of it from <https://www.wolfram.com/mathematica/new-in-10/entity-based-geocomputation/find-a-four-coloring-of-a-map-of-europe.html>

```
  Entity["Country", "Malta"] -> RGBColor[1, 0, 0],
  Entity["Country", "France"] -> RGBColor[1, 0, 0],
  Entity["Country", "Slovakia"] -> RGBColor[0, 1, 0],
  Entity["Country", "SanMarino"] -> RGBColor[0, 0, 1],
  Entity["Country", "Norway"] -> RGBColor[1, 0, 0],
  Entity["Country", "Iceland"] -> RGBColor[1, 0, 0],
  Entity["Country", "Montenegro"] -> RGBColor[1, 0, 0],
  Entity["Country", "Germany"] -> RGBColor[0, 1, 0],
  Entity["Country", "Ukraine"] -> RGBColor[1, 0, 0],
  Entity["Country", "Finland"] -> RGBColor[0, 1, 0],
  Entity["Country", "Macedonia"] -> RGBColor[0, 1, 0],
  Entity["Country", "Liechtenstein"] -> RGBColor[0, 1, 0],
  Entity["Country", "Latvia"] -> RGBColor[1, 1, 0],
  Entity["Country", "Bulgaria"] -> RGBColor[1, 0, 0],
  Entity["Country", "Romania"] -> RGBColor[0, 1, 0],
  Entity["Country", "Portugal"] -> RGBColor[1, 1, 0],
  Entity["Country", "Serbia"] -> RGBColor[0, 0, 1],
  Entity["Country", "Sweden"] -> RGBColor[0, 0, 1],
  Entity["Country", "Austria"] -> RGBColor[0, 0, 1],
  Entity["Country", "Greece"] -> RGBColor[1, 1, 0],
  Entity["Country", "Hungary"] -> RGBColor[1, 1, 0],}

GeoGraphics[{EdgeForm[
   Directive[Thin,
    Black]], {GeoStyling[#2], Tooltip[Polygon[#1], #1[[2]]]} & @@@
   coloring}]
```

![Figure 9.1: Colored map](media/sat-smt-by-example-p319-393-120.jpg)

*Figure 9.1: Colored map*

### 9.1.1 MaxSMT or optimization problem

Now let’s have fun. Out of pure whim, we may want to make as many countries colored as red as possible[^2]:

```
s=Optimize()

...

s.maximize(Sum(*[If(country_color[i]==0, 1, 0)
                 for i in range(countries_total)]))
```

![Figure 9.2: The map](media/sat-smt-by-example-p320-266-120.jpg)

*Figure 9.2: The map*

*Listing 9.1: Statistics*

```
22 red
 7 green
10 blue
 6 yellow
```

Or maybe we have a shortage of red paint?

```
s.minimize(Sum(*[If(country_color[i]==0, 1, 0)
                 for i in range(countries_total)]))
```

![Figure 9.3: The map](media/sat-smt-by-example-p321-121-120.jpg)

*Figure 9.3: The map*

*Listing 9.2: Statistics*

```
 3 red
17 green
10 blue
15 yellow
```

Two colors can be minimized/maximized simultaneously:

```
...
s.minimize(Sum(*[If(Or(country_color[i]==0, country_color[i]==1), 1, 0)
                 for i in range(countries_total)]))
...
```

## 9.2 Using graph coloring in scheduling

I’ve found this problem in the “Discrete Structures, Logic and Computability” book by James L. Hein:

![Figure 9.4: Graph](media/sat-smt-by-example-p322-121-206.png)

*Figure 9.4: Graph*

Suppose some people form committees to do various tasks. The problem is to schedule the committee meetings in as few time slots as possible. To simplify the discussion, we’ll represent each person with a number. For example, let S = 1, 2, 3, 4, 5, 6, 7 represent a set of seven people, and suppose they have formed six three-person committees as follows:

S1 = 1, 2, 3, S2 = 2, 3, 4, S3 = 3, 4, 5, S4 = 4, 5, 6, S5 = 5, 6, 7, S6 = 1, 6, 7.

We can model the problem with the graph pictured in Figure 1.4.4, where the committee names are the vertices and an edge connects two vertices if a person belongs to both committees represented by the vertices. If each committee meets for one hour, what is the smallest number of hours needed for the committees to do their work? From the graph, it follows that an edge between two committees means that they have at least one member in common. Thus, they cannot meet at the same time. No edge between committees means that they can meet at the same time. For example, committees S1 and S4 can meet the first hour. Then committees S2 and S5 can meet the second hour. Finally, committees S3 and S6 can meet the third hour. Can you see why three hours is the smallest number of hours that the six committees can meet?

And this is solution:

```python
#!/usr/bin/env python3

import itertools
from z3 import *

# 7 peoples, 6 committees

S={}
S[1]=set([1, 2, 3])
S[2]=set([2, 3, 4])
S[3]=set([3, 4, 5])
S[4]=set([4, 5, 6])
S[5]=set([5, 6, 7])
S[6]=set([1, 6, 7])

committees=len(S)

s=Solver()

Color_or_Hour=[Int('Color_or_hour_%d' % i) for i in range(committees)]

# enumerate all possible pairs of committees:
for pair in itertools.combinations(S, r=2):
    # if intersection of two sets has *something* (i.e., if twocommittees has at least one person in common):
    if len(S[pair[0]] & S[pair[1]])>0:
        # ... add an edge between vertices (or persons) -- thesecolors (or hours) must differ:
        s.add(Color_or_Hour[pair[0]-1] != Color_or_Hour[pair[1]-1])

# limit all colors (or hours) in 0..2 range (3 colors/hours):
for i in range(committees):
    s.add(And(Color_or_Hour[i]>=0, Color_or_Hour[i]<=2))

assert s.check()==sat
m=s.model()
#print (m)

schedule={}

for i in range(committees):
    hour=m[Color_or_Hour[i]].as_long()
    if hour not in schedule:
        schedule[hour]=[]
    schedule[hour].append(i+1)

for t in schedule:
    print ("hour:", t, "committees:", schedule[t])
```

The result:

```
hour: 0 committees: [1, 4]
hour: 1 committees: [2, 5]
hour: 2 committees: [3, 6]
```

If you increase total number of hours to 4, the result is somewhat sparser:

```
hour: 0 committees: [3]
hour: 1 committees: [1, 4]
hour: 2 committees: [2, 5]
hour: 3 committees: [6]
```

## 9.3 Another example

In place of epigraph:

Suppose that you are organizing housing accommodations for a group of four hundred university students. Space is limited and only one hundred of the students will receive places in the dormitory. To complicate matters, the Dean has provided you with a list of pairs of incompatible students, and requested that no pair from this list appear in your final choice.

( <https://www.claymath.org/millennium-problems/p-vs-np-problem> )

What if we want to divide our community/company/university by groups. There are 16 persons and, which must be divided by 4 groups, 4 persons in each. However, several persons hate each other, maybe, for personal reasons. Can we group all them so the ”haters” would be separated?

```python
#!/usr/bin/env python3

from z3 import *

# 16 peoples, 4 groups

PERSONS=16
GROUPS=4

s=Solver()

person=[Int('person_%d' % i) for i in range(PERSONS)]

# each person must belong to some group in 0..GROUPS range:
for i in range(PERSONS):
    s.add(And(person[i]>=0, person[i]<GROUPS))

# each pair of persons can't be in the same group, because they hateeach other.
# IOW, we add an edge between vertices.
s.add(person[0] != person[7])
s.add(person[0] != person[8])
s.add(person[0] != person[9])
s.add(person[2] != person[9])
s.add(person[9] != person[14])
s.add(person[11] != person[15])
s.add(person[11] != person[1])
s.add(person[11] != person[2])
s.add(person[11] != person[9])
s.add(person[10] != person[1])

persons_in_group=[Int('persons_in_group_%d' % i) for i in range(GROUPS
```

 `)]`

```python
def count_persons_in_group(g):
    """
    Form expression like:

    If(person_0 == g, 1, 0) +
    If(person_1 == g, 1, 0) +
    If(person_2 == g, 1, 0) +
     ...
    If(person_15 == g, 1, 0)

     """
    return Sum(*[If(person[i]==g, 1, 0) for i in range(PERSONS)])

# each group must have 4 persons:
for g in range(GROUPS):
    s.add(count_persons_in_group(g)==4)

assert s.check()==sat
m=s.model()

groups={}
for i in range(PERSONS):
    g=m[person[i]].as_long()
    if g not in groups:
        groups[g]=[]
    groups[g].append(i)

for g in groups:
    print ("group %d, persons:" % g, groups[g])
```

The result:

```
group 0, persons: [1, 2, 5, 8]
group 1, persons: [4, 7, 9, 12]
group 2, persons: [0, 3, 11, 13]
group 3, persons: [6, 10, 14, 15]
```

## 9.4 Register allocation using graph coloring

This is an implementation of nuth-Morris-Pratt algorithm, it searches for a substring in a string[^3].

```c
#include <stdlib.h>
#include <stdio.h>
#include <string.h>

char *kmp_search(char *haystack, size_t haystack_size, char *needle, size_tneedle_size);

int64_t T[1024];

char *kmp_search(char *haystack, size_t haystack_size, char *needle, size_tneedle_size)
{
    //int *T;
    int64_t i, j;
    char *result = NULL;

    if (needle_size==0)
        return haystack;

    /* Construct the lookup table */
    //T = (int*) malloc((needle_size+1) * sizeof(int));
    T[0] = -1;
    for (i=0; i<needle_size; i++)
     {
        T[i+1] = T[i] + 1;
        while (T[i+1] > 0 && needle[i] != needle[T[i+1]-1])
            T[i+1] = T[T[i+1]-1] + 1;
     }

    /* Perform the search */
    for (i=j=0; i<haystack_size; )
     {
        if (j < 0 || haystack[i] == needle[j])
         {
            ++i, ++j;
            if (j == needle_size)
              {
                result = haystack+i-j;
                break;
              }
         }
        else j = T[j];
     }

    //free(T);
    return result;
}

char* helper(char* haystack, char* needle)
{
    return kmp_search(haystack, strlen(haystack), needle, strlen(needle));
};

int main()
{
    printf ("%s\n", helper("hello world", "world"));
    printf ("%s\n", helper("hello world", "ell"));
};
```

... as you can see, I simplified it a bit, there are no more calls to malloc/free and T[] array is now global.

Then I compiled it using GCC 7.3 x64 and reworked assembly listing a little, now there are no registers, but rather vXX variables, each one is assigned only once, in a SSA manner. No variable assigned more than once. This is AT&T syntax.

<https://smt.st/current_tree/color/reg_alloc/KMP_template.s> Dangling ”noodles” you see at right are ”live ranges” of each vXX variable. ”D” means ”defined”, ”U” - ”used” or ”used and then defined again”. Whenever live range is started, we need to allocate variable (in a register or a local stack). When it’s ending, we do not need to keep it somewhere in storage (in a register or a local stack).

As you can see, the function has two parts: preparation and processing. You can clearly see how live ranges are divided by two groups, except of first 4 variables, which are function arguments.

You see, there are 16 variables. But we want to use as small number of registers, as possible. If several live ranges are present at some address or point of time, these variables cannot be allocated in the same register.

This is how we can assign a register to each live range using Z3 SMT-solver: <https://smt.st/current_tree/color/reg_alloc/solver.py> What we’ve got for 12, 11 and 10 registers:

```
* colors= 12
v1=RDI
v2=RSI
v3=RDX
v4=RCX
v5=R8
v6=R8
v7=R9
v8=R10
v9=R11
v10=R9
v11=R12
v12=R12
v13=R10
v14=R13
v15=R14
v16=R11
* colors= 11
v1=RDI
v2=RSI
v3=RDX
v4=RCX
v5=R14
v6=R8
v7=R13
v8=R8
v9=R12
v10=R11
v11=R9
v12=R11
v13=R9
v14=R10
v15=R9
v16=R10
* colors= 10
v1=RDI
v2=RSI
v3=RDX
v4=RCX
v5=R10
v6=R11
v7=R8
v8=R13
v9=R11
v10=R10
v11=R12
v12=R12
v13=R8
v14=R9
v15=R12
v16=R9
```

It’s not possible to assign 9 or less registers. 10 is a minimum. Now all I do is replacing vXX variables to registers the SMT-solver offered:

<https://smt.st/current_tree/color/reg_alloc/KMP.s> That works and it’s almost the same as GCC does.

The problem of register allocation as a graph coloring problem: each live range is a vertex. It a live range must coexist with another live range, put an edge between vertices, that means, vertices cannot share same color. Color reflecting register number.

Almost all compilers (except simplest) do this in code generator. They use simpler algorithms, though, instead of such a heavy machinery as SAT/SMT solvers.

See also: <https://en.wikipedia.org/wiki/Register_allocation>, <https://en.wikipedia.org/wiki/Live_variable_analysis>.

Since graph coloring can have many solutions, you can probably hide some information in ”coloring”. [See about ”Lehmer code” in Untitled collection of math notes[^4]].

[^2]: I took this idea from <https://www.cs.cmu.edu/~bryant/boolean/macgregor.html>
[^3]: Copypasted from <http://cprogramming.com/snippets/source-code/knuthmorrispratt-kmp-string-search-algorithm>
[^4]: <https://xn--mxacd.xn--qxam/math-prog.pdf>
