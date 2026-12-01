## Laws

There are several laws that instances of `Monad` should satisfy (see also the [Monad laws](https://wiki.haskell.org/index.php?title=Monad_laws) wiki page). The standard presentation is:

``` haskell
return a >>= k  =  k a
m >>= return    =  m
m >>= (\x -> k x >>= h)  =  (m >>= k) >>= h
```

The first and second laws express the fact that `return` behaves nicely: if we inject a value `a` into a monadic context with `return`, and then bind to `k`, it is the same as just applying `k` to `a` in the first place; if we bind a computation `m` to `return`, nothing changes. The third law essentially says that `(>>=)` is associative, sort of.

∗ I like to pronounce this operator “fish”.

However, the presentation of the above laws, especially the third, is marred by the asymmetry of `(>>=)`. It’s hard to look at the laws and see what they’re really saying. I prefer a much more elegant version of the laws, which is formulated in terms of `(>=>)` ∗. Recall that `(>=>)` “composes” two functions of type `a -> m b` and `b -> m c`. You can think of something of type `a -> m b` (roughly) as a function from `a` to `b` which may also have some sort of effect in the context corresponding to `m`. `(>=>)` lets us compose these “effectful functions”, and we would like to know what properties `(>=>)` has. The monad laws reformulated in terms of `(>=>)` are:

``` haskell
return >=> g  =  g
g >=> return  =  g
(g >=> h) >=> k  =  g >=> (h >=> k)
```

∗ As fans of category theory will note, these laws say precisely that functions of type `a -> m b` are the arrows of a category with `(>=>)` as composition! Indeed, this is known as the *Kleisli category* of the monad `m`. It will come up again when we discuss `Arrow`s.

Ah, much better! The laws simply state that `return` is the identity of `(>=>)`, and that `(>=>)` is associative ∗.

There is also a formulation of the monad laws in terms of `fmap`, `return`, and `join`; for a discussion of this formulation, see the Haskell [wikibook page on category theory](http://en.wikibooks.org/wiki/Haskell/Category_theory).

**Exercises**

1.  Given the definition `g >=> h = \x -> g x >>= h`, prove the equivalence of the above laws and the usual monad laws.

## `do` notation

Haskell’s special `do` notation supports an “imperative style” of programming by providing syntactic sugar for chains of monadic expressions. The genesis of the notation lies in realizing that something like `a >>= \x -> b >> c >>= \y -> d ` can be more readably written by putting successive computations on separate lines:

``` haskell
a >>= \x ->
b >>
c >>= \y ->
d
```

This emphasizes that the overall computation consists of four computations `a`, `b`, `c`, and `d`, and that `x` is bound to the result of `a`, and `y` is bound to the result of `c` (`b`, `c`, and `d` are allowed to refer to `x`, and `d` is allowed to refer to `y` as well). From here it is not hard to imagine a nicer notation:

``` haskell
do { x <- a
   ;      b
   ; y <- c
   ;      d
   }
```

(The curly braces and semicolons may optionally be omitted; the Haskell parser uses layout to determine where they should be inserted.) This discussion should make clear that `do` notation is just syntactic sugar. In fact, `do` blocks are recursively translated into monad operations (almost) like this:

``` text
                  do e → e
       do { e; stmts } → e >> do { stmts }
  do { v <- e; stmts } → e >>= \v -> do { stmts }
do { let decls; stmts} → let decls in do { stmts }
```

This is not quite the whole story, since `v` might be a pattern instead of a variable. For example, one can write

``` haskell
do (x:xs) <- foo
   bar x
```

but what happens if `foo` is an empty list? There is [an instance](https://hackage.haskell.org/package/base-4.14.0.0/docs/src/Control.Monad.Fail.html#fail) of `MonadFail` for `[]`, and the `fail` function in the `MonadFail` instance will be used as the value for the `do`-expression. See also the discussion of `MonadPlus` and `MonadZero` in the [section on other monoidal classes](#Other_monoidal_classes:_Alternative,_MonadPlus,_ArrowPlus).

A final note on intuition: `do` notation plays very strongly to the “computational context” point of view rather than the “container” point of view, since the binding notation `x <- m` is suggestive of “extracting” a single `x` from `m` and doing something with it. But `m` may represent some sort of a container, such as a list or a tree; the meaning of `x <- m` is entirely dependent on the implementation of `(>>=)`. For example, if `m` is a list, `x <- m` actually means that `x` will take on each value from the list in turn.

## Laws

Of course, instances of `Alternative` should satisfy the monoid laws

``` haskell
empty <|> x = x
x <|> empty = x
(x <|> y) <|> z = x <|> (y <|> z)
```

The documentation for `some` and `many` states that they should be the "least solution" (i.e. least in the definedness partial order) to their characterizing, mutually recursive default definitions. However, [this is controversial](https://www.reddit.com/r/haskell/comments/2j8bvl/laws_of_some_and_many/), and probably wasn't really thought out very carefully.

Since `Alternative` is a subclass of `Applicative`, a natural question is, "how should `empty` and `(<|>)` interact with `(<*>)` and `pure`?"

Almost everyone agrees on the *left zero* law (though see the discussion of the *right zero* law below):

``` haskell
empty <*> f = empty
```

After this is where it starts to get a bit hairy though. It turns out there are several other laws one might imagine adding, and different instances satisfy different laws.

- *Right Zero*:

  Another obvious law would be

  ``` haskell
  f <*> empty = empty
  ```

  This law is satisfied by most instances; however, it is not satisfied by `IO`. Once the effects in `f` have been executed, there is no way to roll them back if we later encounter an exception. Now consider the `Backwards` applicative transformer from the `transformers` package. If `f` is `Applicative`, then so is `Backwards f`; it works the same way but performs the actions of the arguments to `(<*>)` in the reverse order. There is also an instance `Alternative f => Alternative (Backwards f)`. If some `f` (such as `IO`) satisfies *left zero* but not *right zero*, then `Backwards f` satisfies *right zero* but not *left zero*! So even the *left zero* law is suspect. The point is that given the existence of `Backwards` we cannot privilege one direction or the other.

- *Left Distribution*:

  ``` haskell
  (a <|> b) <*> c = (a <*> c) <|> (b <*> c)
  ```

  This distributivity law is satisfied by `[]` and `Maybe`, as you may verify. However, it is *not* satisfied by `IO` or most parsers. The reason is that `a` and `b` can have effects which influence execution of `c`, and the left-hand side may end up failing where the right-hand side succeeds.

  For example, consider `IO`, and suppose that `a` always executes successfully, but `c` throws an I/O exception after `a` has run. Concretely, say, `a` might ensure that a certain file does not exist (deleting it if it does exist or doing nothing if it does not), and then `c` tries to read that file. In that case `(a <|> b) <*> c` will first delete the file, ignoring `b` since `a` is successful, and then throw an exception when `c` tries to read the file. On the other hand, `b` might ensure that the same file in question *does* exist. In that case `(a <*> c) <|> (b <*> c)` would succeed: after `(a <*> c)` throws an exception, it would be caught by `(<|>)`, and then `(b <*> c)` would be tried.

  This law does not hold for parsers for a similar reason: `(a <|> b) <*> c` has to "commit" to parsing with `a` or `b` before running `c`, whereas `(a <*> c) <|> (b <*> c)` allows backtracking if `a <*> c` fails. In the particular case that `a` succeeds but `c` fails after `a` but not after `b`, these may give different results. For example, suppose `a` and `c` both expect to see two asterisks, but `b` expects to see only one. If there are only three asterisks in the input, `b <*> c` will be successful whereas `a <*> c` will not.

- *Right Distribution*:

  ``` haskell
  a <*> (b <|> c) = (a <*> b) <|> (a <*> c)
  ```

  This law is not satisfied by very many instances, but it's still worth discussing. In particular the law is still satisfied by `Maybe`. However, it is *not* satisfied by, for example, lists. The problem is that the results come out in a different order. For example, suppose `a = [(+1), (*10)]`, `b = [2]`, and `c = [3]`. Then the left-hand side yields `[3,4,20,30]`, whereas the right-hand side is `[3,20,4,30]`.

  `IO` does not satisfy it either, since, for example, `a` may succeed only the *second* time it is executed. Parsers, on the other hand, may or may not satisfy this law, depending on how they handle backtracking. Parsers for which `(<|>)` by itself does full backtracking will satisfy the law; but for many parser combinator libraries this is not the case, for efficiency reasons. For example, parsec fails this law: if `a` succeeds while consuming some input, and afterwards `b` fails without consuming any input, then the left-hand side may succeed while the right-hand side fails: after `(a <*> b)` fails, the right-hand side tries to re-run `a` without backtracking over the input the original `a` consumed.

- *Left Catch*:

  ``` haskell
  (pure a) <|> x = pure a
  ```

  Intuitively, this law states that `pure` should always represent a "successful" computation. It is satisfied by `Maybe`, `IO`, and parsers. However, it is not satisfied by lists, since lists collect *all* possible results: it corresponds to `[a] ++ x == [a]` which is obviously false.

This, then, is the situation: we have a lot of instances of `Alternative` (and `MonadPlus`), with each instance satisfying some *subset* of these laws. Moreover, it's not always the *same* subset, so there is no obvious "default" set of laws to choose. For now at least, we just have to live with the situation. When using a particular instance of `Alternative` or `MonadPlus`, it's worth thinking carefully about which laws it satisfies.

## Utility functions

There are a few `Alternative`-specific utility functions worth mentioning:

- ``` haskell
  guard :: Alternative f => Bool -> f ()
  ```

  checks the given condition, and evaluates to `pure ()` if the condition holds, and `empty` if not. This can be used to create a conditional failure point in the middle of a computation, where the computation only proceeds if a certain condition holds.

- ``` haskell
  optional :: Alternative f => f a -> f (Maybe a)
  ```

  reifies potential failure into the `Maybe` type: that is, `optional x` is a computation which always succeeds, returning `Nothing` if `x` fails and `Just a` if `x` successfully results in `a`. It is useful, for example, in the context of parsers, where it corresponds to a production which can occur zero or one times.

# Colophon

The Typeclassopedia was written by Brent Yorgey and initially published in March 2009. Painstakingly converted to wiki syntax by [User:Geheimdienst](https://wiki.haskell.org/index.php?title=User:Geheimdienst) in November 2011, after asking Brent’s permission.

If something like this TeX to wiki syntax conversion ever needs to be done again, here are some vim commands that helped:

- %s/\\\section{\\([^}]*\\)}/=\1=/gc
- %s/\\\subsection{\\([^}]*\\)}/==\1==/gc
- %s/^ \*\\\item /\r\* /gc
- %s/---/—/gc
- %s/\\\$\\([^\$]*\\)\\\$/\<math\>\1\\\ \<\\/math\>/gc *Appending “\ ” forces images to be rendered. Otherwise, Mediawiki would go back and forth between one font for short \<math\> tags, and another more TeX-like font for longer tags (containing more than a few characters)""*
- %s/|\\([^|]*\\)|/\<code\>\1\<\\/code\>/gc
- %s/\\\dots/.../gc
- %s/^\\\label{.*$//gc
- %s/\\\emph{\\([^}]*\\)}/''\1''/gc
- %s/\\\term{\\([^}]*\\)}/''\1''/gc

The biggest issue was taking the academic-paper-style citations and turning them into hyperlinks with an appropriate title and an appropriate target. In most cases there was an obvious thing to do (e.g. online PDFs of the cited papers or CiteSeer entries). Sometimes, however, it’s less clear and you might want to check the [original Typeclassopedia PDF](https://wiki.haskell.org/wikiupload/e/e9/Typeclassopedia.pdf) with the [original bibliography file](http://code.haskell.org/~byorgey/TMR/Issue13/typeclassopedia.bib).

To get all the citations into the main text, I first tried processing the source with TeX or Lyx. This didn’t work due to missing unfindable packages, syntax errors, and my general ineptitude with TeX.

I then went for the next best solution, which seemed to be extracting all instances of “\cite{something}” from the source and *in that order* pulling the referenced entries from the .bib file. This way you can go through the source file and sorted-references file in parallel, copying over what you need, without searching back and forth in the .bib file. I used:

- egrep -o "\cite\\{[^\\}]*\\}" ~/typeclassopedia.lhs | cut -c 6- | tr "," "\n" | tr -d "}" > /tmp/citations
- for i in \$(cat /tmp/citations); do grep -A99 "\$i" ~/typeclassopedia.bib|egrep -B99 '^\\}\$' -m1 ; done > ~/typeclasso-refs-sorted
