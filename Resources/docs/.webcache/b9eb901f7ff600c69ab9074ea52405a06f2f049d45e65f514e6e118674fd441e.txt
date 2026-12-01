# 3.1.2. EUF Models

A satisfiable version of the running example is:

$a = b, b = c, d = e, b = s, d = t, f(a, g(d)) \neq {f(g(e), b)}$

It induces the following definitions and equalities: $a = b, b = c, d = e, b = s, d = t, v_3 \neq v_4$  
$v_1 := g(e), v_2 := g(d), v_3 := f(a, v_2), v_4 := f(v_1, b)$ and we can associate a distinct value with each equivalence class.

``` latex
\begin{tikzpicture}
\matrix[nodes={draw}, row sep=0.3cm,column sep=0.5cm] {
  \node [circle, draw] (abcs) {$\diamond_0: a, b, c, s$}; &
  \node [circle, draw] (det) {$\diamond_1: d, e, t$}; & 
  \node [circle, draw] (v12) {$\diamond_2: v_1, v_2$}; & 
  \node [circle, draw] (v3) {$\diamond_3: v_3$}; & 
  \node [circle, draw] (v4) {$\diamond_4: v_4$}; \\
 };
\end{tikzpicture}
```

When presenting the formula to Z3 as

``` python
S = DeclareSort('S')
a, b, c, d, e, s, t = Consts('a b c d e s t', S)
f = Function('f', S, S, S)
g = Function('g', S, S)
solve([a == b, b == c, d == e, b == s, 
       d == t, f(a, g(d)) != f(g(e), b)])
```

it produces a model, that may look as follows:

``` python
[s = S!val!0, b = S!val!0, a = S!val!0,
 c = S!val!0, d = S!val!1, e = S!val!1, t = S!val!1,
 f = [(S!val!2, S!val!0) -> S!val!4, else -> S!val!3],
 g = [else -> S!val!2]]
```

In the model the value `S!val!0` is a fresh constant that is distinct from `S!val!1`. The graph for `f` maps the arguments `(S!val!2, S!val!0)` to `S!val!4`. All other arguments are mapped by the `else` clause to `S!val!3`. The `else` clause is used as the default interpretation of arguments that are not listed in the interpretation. The interpretation of *S* is a finite set

``` python
    {S!val!0, S!val!1, S!val!2, S!val!3, S!val!4}.
```
