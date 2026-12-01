### 3.1. EUF: Equality and Uninterpreted Functions

The logic of *equality and uninterpreted function*, EUF, is a basic ingredient for first-order predicate logic. Before there are theories, there are constants, functions and predicate symbols, and the built-in relation of equality. In the following example, *f* is a unary function, *x* a constant. The first invocation of `solve` is feasible with a model where *x* is interpreted as an element in *S* and *f* is an identify function. The second invocation of *solve* is infeasible; there are no models where *f* maps *x* to anything but itself given the two previous equalities.

``` python
  S = DeclareSort('S')
  f = Function('f', S, S)
  x = Const('x', S)
  solve(f(f(x)) == x, f(f(f(x))) == x)
  solve(f(f(x)) == x, f(f(f(x))) == x, f(x) != x)
```

Decision procedures for quantifier-free EUF formulas are usually based on *union-find* [[59](#tarjan75)] to maintain equivalence classes of terms that are equated. Pictorially, a sequence of equality assertions $a = b, b = c, b = s$ produce one equivalence class that captures the transitivity of equality.

``` latex
\begin{tikzpicture}
\matrix[nodes={draw}, row sep=0.3cm,column sep=0.5cm] {
  \node [rectangle, draw=none] (eq) {$a = b, b = c, d = e, b = s, d = t: $}; & 
  \node [circle, draw] (abcs) {$a, b, c, s$}; &
  \node [circle, draw] (det) {$d, e, t$}; \\
 };
\end{tikzpicture}
```

It is possible to check for satisfiability of disequalities by checking whether the equivalence classes associated with two disequal terms are the same or not. Thus, adding $a \neq d$ does not produce a contradiction, and it can be checked by comparing $a$'s class representative with $d$'s representative.

``` latex
\begin{tikzpicture}
\matrix[nodes={draw}, row sep=0.3cm,column sep=0.5cm] {
  \node [rectangle, draw=none] (eq) {$a = b, b = c, d = e, b = s, d = t, a \neq d: $}; & 
  \node [circle, draw] (abcs) {$a, b, c, s$}; &
  \node [circle, draw] (det) {$d, e, t$}; \\
 };
\end{tikzpicture}
```

On the other hand, when asserting $c \neq s$, we can deduce a conflict as the two terms asserted to be disequal belong to the same class. Class membership with union-find data-structures is amortized nearly constant time.

``` latex
\begin{tikzpicture}
\matrix[nodes={draw}, row sep=0.3cm,column sep=0.5cm] {
  \node [rectangle, draw=none] (eq) {$a = b, b = c, d = e, b = s, d = t, c \neq s: $}; & 
  \node [circle, draw] (abcs) {$a, b, c, s$}; &
  \node [circle, draw] (det) {$d, e, t$}; \\
 };
\end{tikzpicture}
```

Union-find alone is insufficient when function symbols are used, as with the following example,

$$
a = b, b = c, d = e, b = s, d = t, f(a, g(d)) \neq f(b, g(e))
$$

In this case decision procedures require reasoning with the congruence rule

$$
x_1 = y_1 \cdots x_n = y_n \ \Rightarrow \ f(x_1, \ldots, x_n) = f(y_1, \ldots, y_n)
$$

As a preparation for solving our example, let us introduce constants that can be used as shorthands for sub-terms. Thus, introduce constants $v_1, v_2, v_3, v_4$ as representatives for the four compound sub-terms.

$a = b, b = c, d = e, b = s, d = t, v_3 \neq {v_4}$ $v_1 := g(e), v_2 := g(d), v_3 := f(a, v_2), {v_4 := f(b, v_1)}$

Having only the equality information available we obtain the equivalence classes:

``` latex
\begin{tikzpicture}
\matrix[nodes={draw}, row sep=0.3cm,column sep=0.5cm] {
  \node [circle, draw] (abcs) {$a, b, c, s$}; &
  \node [circle, draw] (det) {$d, e, t$}; & 
  \node [circle, draw] (v1) {$v_1$}; & 
  \node [circle, draw] (v2) {$v_2$}; & 
  \node [circle, draw] (v3) {$v_3$}; & 
  \node [circle, draw] (v4) {$v_4$}; \\
 };
\end{tikzpicture}
```

Working bottom-up, the congruence rule dictates that the classes for $v_1$ and $v_2$ should be merged. Thus,

$$
e = d \ \Rightarrow \ g(e) = g(d)
$$

implies the following coarser set of equivalences.

``` latex
\begin{tikzpicture}
\matrix[nodes={draw}, row sep=0.3cm,column sep=0.5cm] {
  \node [circle, draw] (abcs) {$a, b, c, s$}; &
  \node [circle, draw] (det) {$d, e, t$}; & 
  \node [circle, draw] (v12) {$v_1, v_2$}; & 
  \node [circle, draw] (v3) {$v_3$}; & 
  \node [circle, draw] (v4) {$v_4$}; \\
 };
\end{tikzpicture}
```

At this point, the congruence rule can be applied a second time,

$$
a = b, v_2 = v_1 \Rightarrow \ f(a, v_2) = f(b, v_1)
$$

producing the equivalence classes

``` latex
\begin{tikzpicture}
\matrix[nodes={draw}, row sep=0.3cm,column sep=0.5cm] {
  \node [circle, draw] (abcs) {$a, b, c, s$}; &
  \node [circle, draw] (det) {$d, e, t$}; & 
  \node [circle, draw] (v12) {$v_1, v_2$}; & 
  \node [circle, draw] (v34) {$v_3, v_4$}; \\ 
 };
\end{tikzpicture}
```

The classes for $v_3$ and $v_4$ are now merged. As our original formula required these to be distinct, congruence closure reasoning determines that the formula is unsatisfiable.

#### 3.1.1. Congruence Closure

We have implicitly used the notion of *congruence closure* [[27](#downeyst80)] to check satisfiability of equalities. Let us more formally define this notion. Let $\mathcal{T}$ be a set of terms and $\mathcal{E}$ set of equalities over $\mathcal{T}$. A *congruence closure* over $\mathcal{T}$ modulo $\mathcal{E}$ is the finest partition $cc$ of $\mathcal{T}$, such that:

- if $(s = t) \in \mathcal{E}$, then $s, t$ are in the same partition in $cc$.

- for $s := f(s_1, \ldots, s_k), t := f(t_1, \ldots, t_k) \in \mathcal{T}$,

  - if $s_i, t_i$ are in same partition of $cc$ for each $i = 1, \ldots k$,
  - then $s, t$ are in the same partition under $cc$.

**Definition 1.**  
$cc: \mathcal{T} \rightarrow 2^{\mathcal{T}}$, maps term to its equivalence class.
