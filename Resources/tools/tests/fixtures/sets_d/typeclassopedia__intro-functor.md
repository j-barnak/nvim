*By [Brent Yorgey](https://wiki.haskell.org/index.php?title=User:Byorgey), byorgey@gmail.com*

*Originally published 12 March 2009 in [issue 13](http://www.haskell.org/wikiupload/8/85/TMR-Issue13.pdf) of [the Monad.Reader](http://themonadreader.wordpress.com/). Ported to the Haskell wiki in November 2011 by [Geheimdienst](https://wiki.haskell.org/index.php?title=User:Geheimdienst).*

*This is now the official version of the Typeclassopedia and supersedes the version published in the Monad.Reader. Please help update and extend it by editing it yourself or by leaving comments, suggestions, and questions on the [talk page](https://wiki.haskell.org/index.php?title=Talk:Typeclassopedia).*

# Abstract

The standard Haskell libraries feature a number of type classes with algebraic or category-theoretic underpinnings. Becoming a fluent Haskell hacker requires intimate familiarity with them all, yet acquiring this familiarity often involves combing through a mountain of tutorials, blog posts, mailing list archives, and IRC logs.

The goal of this document is to serve as a starting point for the student of Haskell wishing to gain a firm grasp of its standard type classes. The essentials of each type class are introduced, with examples, commentary, and extensive references for further reading.

# Introduction

Have you ever had any of the following thoughts?

- What the heck is a monoid, and how is it different from a mon*a*d?

- I finally figured out how to use [Parsec](https://wiki.haskell.org/index.php?title=Parsec) with do-notation, and someone told me I should use something called `Applicative` instead. Um, what?

- Someone in the [#haskell](https://wiki.haskell.org/index.php?title=IRC_channel) IRC channel used `(***)`, and when I asked Lambdabot to tell me its type, it printed out scary gobbledygook that didn’t even fit on one line! Then someone used `fmap fmap fmap` and my brain exploded.

- When I asked how to do something I thought was really complicated, people started typing things like `zip.ap fmap.(id &&& wtf)` and the scary thing is that they worked! Anyway, I think those people must actually be robots because there’s no way anyone could come up with that in two seconds off the top of their head.

If you have, look no further! You, too, can write and understand concise, elegant, idiomatic Haskell code with the best of them.

There are two keys to an expert Haskell hacker’s wisdom:

1.  Understand the types.
2.  Gain a deep intuition for each type class and its relationship to other type classes, backed up by familiarity with many examples.

It’s impossible to overstate the importance of the first; the patient student of type signatures will uncover many profound secrets. Conversely, anyone ignorant of the types in their code is doomed to eternal uncertainty. “Hmm, it doesn’t compile ... maybe I’ll stick in an `fmap` here ... nope, let’s see ... maybe I need another `(.)` somewhere? ... um ...”

The second key—gaining deep intuition, backed by examples—is also important, but much more difficult to attain. A primary goal of this document is to set you on the road to gaining such intuition. However—

*There is no royal road to Haskell. —Euclid*

This document can only be a starting point, since good intuition comes from hard work, [not from learning the right metaphor](http://byorgey.wordpress.com/2009/01/12/abstraction-intuition-and-the-monad-tutorial-fallacy/). Anyone who reads and understands all of it will still have an arduous journey ahead—but sometimes a good starting point makes a big difference.

It should be noted that this is not a Haskell tutorial; it is assumed that the reader is already familiar with the basics of Haskell, including the standard [`Prelude`](https://hackage.haskell.org/package/base/docs/Prelude.html), the type system, data types, and type classes.

The type classes we will be discussing and their interrelationships ([source code for this graph can be found here](https://wiki.haskell.org/index.php?title=File:Dependencies.txt)):

![](https://wiki.haskell.org/wikiupload/d/df/Typeclassopedia-diagram.png)

∗ `Apply` can be found in the [`semigroupoids` package](http://hackage.haskell.org/package/semigroupoids), and `Comonad` in the [`comonad` package](http://hackage.haskell.org/package/comonad).

- Solid arrows point from the general to the specific; that is, if there is an arrow from `Foo` to `Bar` it means that every `Bar` is (or should be, or can be made into) a `Foo`.
- Dotted lines indicate some other sort of relationship.
- `Monad` and `ArrowApply` are equivalent.
- `Apply` and `Comonad` are greyed out since they are not actually (yet?) in the standard Haskell libraries ∗.

One more note before we begin. The original spelling of “type class” is with two words, as evidenced by, for example, the [Haskell 2010 Language Report](http://www.haskell.org/onlinereport/haskell2010/), early papers on type classes like [Type classes in Haskell](https://dl.acm.org/doi/pdf/10.1145/227699.227700) and [Type classes: an exploration of the design space](https://web.archive.org/web/20220920022231/https://citeseer.ist.psu.edu/viewdoc/download?doi=10.1.1.1085.8703&rep=rep1&type=pdf), and [Hudak et al.’s history of Haskell](https://web.archive.org/web/20150424040536/https://haskell.cs.yale.edu/wp-content/uploads/2011/02/history.pdf). However, as often happens with two-word phrases that see a lot of use, it has started to show up as one word (“typeclass”) or, rarely, hyphenated (“type-class”). When wearing my prescriptivist hat, I prefer “type class”, but realize (after changing into my descriptivist hat) that there's probably not much I can do about it.

[Instances of List and Maybe](https://wiki.haskell.org/index.php?title=Instances_of_List_and_Maybe) illustrates these type classes with simple examples using List and Maybe. We now begin with the simplest type class of all: `Functor`.

# Functor

The `Functor` class ([haddock](https://hackage.haskell.org/package/base/docs/Prelude.html#t:Functor)) is the most basic and ubiquitous type class in the Haskell libraries. A simple intuition is that a `Functor` represents a “container” of some sort, along with the ability to apply a function uniformly to every element in the container. For example, a list is a container of elements, and we can apply a function to every element of a list, using `map`. As another example, a binary tree is also a container of elements, and it’s not hard to come up with a way to recursively apply a function to every element in a tree.

Another intuition is that a `Functor` represents some sort of “computational context”. This intuition is generally more useful, but is more difficult to explain, precisely because it is so general. Some examples later should help to clarify the `Functor`-as-context point of view.

In the end, however, a `Functor` is simply what it is defined to be; doubtless there are many examples of `Functor` instances that don’t exactly fit either of the above intuitions. The wise student will focus their attention on definitions and examples, without leaning too heavily on any particular metaphor. Intuition will come, in time, on its own.

## Definition

Here is the type class declaration for `Functor`:

``` haskell
class Functor f where
  fmap :: (a -> b) -> f a -> f b

  (<$) :: a        -> f b -> f a
  (<$) = fmap . const
```

`Functor` is exported by the `Prelude`, so no special imports are needed to use it. Note that the `(<$)` operator is provided for convenience, with a default implementation in terms of `fmap`; it is included in the class just to give `Functor` instances the opportunity to provide a more efficient implementation than the default. To understand `Functor`, then, we really need to understand `fmap`.

First, the `f a` and `f b` in the type signature for `fmap` tell us that `f` isn’t a concrete type like `Int`; it is a sort of *type function* which takes another type as a parameter. More precisely, the *kind* of `f` must be `* -> *`. For example, `Maybe` is such a type with kind `* -> *`: `Maybe` is not a concrete type by itself (that is, there are no values of type `Maybe`), but requires another type as a parameter, like `Maybe Integer`. So it would not make sense to say `instance Functor Integer`, but it could make sense to say `instance Functor Maybe`.

Now look at the type of `fmap`: it takes any function from `a` to `b`, and a value of type `f a`, and outputs a value of type `f b`. From the container point of view, the intention is that `fmap` applies a function to each element of a container, without altering the structure of the container. From the context point of view, the intention is that `fmap` applies a function to a value without altering its context. Let’s look at a few specific examples.

Finally, we can understand `(<$)`: instead of applying a function to the values a container/context, it simply replaces them with a given value. This is the same as applying a constant function, so `(<$)` can be implemented in terms of `fmap`.

## Instances

∗ Recall that `[]` has two meanings in Haskell: it can either stand for the empty list, or, as here, it can represent the list type constructor (pronounced “list-of”). In other words, the type `[a]` (list-of-`a`) can also be written `[] a`.

∗ You might ask why we need a separate `map` function. Why not just do away with the current list-only `map` function, and rename `fmap` to `map` instead? Well, that’s a good question. The usual argument is that someone just learning Haskell, when using `map` incorrectly, would much rather see an error about lists than about `Functor`s.

As noted before, the list constructor `[]` is a functor ∗; we can use the standard list function `map` to apply a function to each element of a list ∗. The `Maybe` type constructor is also a functor, representing a container which might hold a single element. The function `fmap g` has no effect on `Nothing` (there are no elements to which `g` can be applied), and simply applies `g` to the single element inside a `Just`. Alternatively, under the context interpretation, the list functor represents a context of nondeterministic choice; that is, a list can be thought of as representing a single value which is nondeterministically chosen from among several possibilities (the elements of the list). Likewise, the `Maybe` functor represents a context with possible failure. These instances are:

``` haskell
instance Functor [] where
  fmap :: (a -> b) -> [a] -> [b]
  fmap _ []     = []
  fmap g (x:xs) = g x : fmap g xs
  -- or we could just say fmap = map

instance Functor Maybe where
  fmap :: (a -> b) -> Maybe a -> Maybe b
  fmap _ Nothing  = Nothing
  fmap g (Just a) = Just (g a)
```

As an aside, in idiomatic Haskell code you will often see the letter `f` used to stand for both an arbitrary `Functor` and an arbitrary function. In this document, `f` represents only `Functor`s, and `g` or `h` always represent functions, but you should be aware of the potential confusion. In practice, what `f` stands for should always be clear from the context, by noting whether it is part of a type or part of the code.

There are other `Functor` instances in the standard library as well:

- `Either e` is an instance of `Functor`; `Either e a` represents a container which can contain either a value of type `a`, or a value of type `e` (often representing some sort of error condition). It is similar to `Maybe` in that it represents possible failure, but it can carry some extra information about the failure as well.

- `((,) e)` represents a container which holds an “annotation” of type `e` along with the actual value it holds. It might be clearer to write it as `(e,)`, by analogy with an operator section like `(1+)`, but that syntax is not allowed in types (although it is allowed in expressions with the `TupleSections` extension enabled). However, you can certainly *think* of it as `(e,)`.

- `((->) e)` (which can be thought of as `(e ->)`; see above), the type of functions which take a value of type `e` as a parameter, is a `Functor`. As a container, `(e -> a)` represents a (possibly infinite) set of values of `a`, indexed by values of `e`. Alternatively, and more usefully, `((->) e)` can be thought of as a context in which a value of type `e` is available to be consulted in a read-only fashion. This is also why `((->) e)` is sometimes referred to as the *reader monad*; more on this later.

- `IO` is a `Functor`; a value of type `IO a` represents a computation producing a value of type `a` which may have I/O effects. If `m` computes the value `x` while producing some I/O effects, then `fmap g m` will compute the value `g x` while producing the same I/O effects.

- Many standard types from the [containers library](http://hackage.haskell.org/package/containers/) (such as `Tree`, `Map`, and `Sequence`) are instances of `Functor`. A notable exception is `Set`, which cannot be made a `Functor` in Haskell (although it is certainly a mathematical functor) since it requires an `Ord` constraint on its elements; `fmap` must be applicable to *any* types `a` and `b`. However, `Set` (and other similarly restricted data types) can be made an instance of a suitable generalization of `Functor`, either by [making `a` and `b` arguments to the `Functor` type class themselves](http://archive.fo/9sQhq), or by adding an [associated constraint](http://blog.omega-prime.co.uk/?p=127).

**Exercises**

1.  Implement `Functor` instances for `Either e` and `((->) e)`.

2.  Implement `Functor` instances for `((,) e)` and for `Pair`, defined as

    ``` haskell
    data Pair a = Pair a a
    ```

    Explain their similarities and differences.

3.  Implement a `Functor` instance for the type `ITree`, defined as

    ``` haskell
    data ITree a = Leaf (Int -> a) 
                 | Node [ITree a]
    ```

4.  Give an example of a type of kind `* -> *` which cannot be made an instance of `Functor` (without using `undefined`).

5.  Is this statement true or false?
    *The composition of two `Functor`s is also a `Functor`.*
    If false, give a counterexample; if true, prove it by exhibiting some appropriate Haskell code.
