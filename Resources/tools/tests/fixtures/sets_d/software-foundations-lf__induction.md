# Induction: Proof by Induction

# Separate Compilation

Before getting started on this chapter, we need to import all of our definitions from the previous chapter:

``` coq
From LF Require Export Basics.
```

For this `Require` command to work, Rocq needs to be able to find a compiled version of the previous chapter (`Basics.v`). This compiled version, called `Basics.vo`, is analogous to the `.class` files compiled from `.java` source files and the `.o` files compiled from `.c` files.

To compile `Basics.v` and obtain `Basics.vo`, first make sure that the files `Basics.v`, `Induction.v`, and `_CoqProject` are in the current directory.

The `_CoqProject` file should contain just the following line:

```
-Q . LF
```

This maps the current directory ("`.`", which contains `Basics.v`, `Induction.v`, etc.) to the prefix (or "logical directory") "`LF`". Proof General, CoqIDE, and VSCoq read `_CoqProject` automatically, to find out to where to look for the file `Basics.vo` corresponding to the library `LF.Basics`.

Once the files are in place, there are various ways to build `Basics.vo` from an IDE, or you can build it from the command line. From an IDE...

- In Proof General: The compilation can be made to happen automatically when you submit the `Require` line above to PG, by setting the emacs variable `coq-compile-before-require` to `t`. This can also be found in the menu: "Coq" > "Auto Compilation" > "Compile Before Require".
- In CoqIDE: One thing you can do on all platforms is open `Basics.v`; then, in the "Compile" menu, click on "Compile Buffer".
- For VSCode users, open the terminal pane at the bottom and then follow the command line instructions below. (If you downloaded the project setup .tgz file, just doing `make` should build all the code.)

To compile `Basics.v` from the command line...

- First, generate a `Makefile` using the `rocq makefile` utility, which comes installed with Rocq. (If you obtained the whole volume as a single archive, a `Makefile` should already exist and you can skip this step.)

  ```
  rocq makefile -f _CoqProject *.v -o Makefile
  ```

  You should rerun that command whenever you add or remove Rocq files in this directory.

- Now you can compile `Basics.v` by running `make` with the corresponding `.vo` file as a target:

  ```
  make Basics.vo
  ```

  All files in the directory can be compiled by giving no arguments:

  ```
  make
  ```

- Under the hood, `make` uses the Rocq compiler, `rocq compile`. You can also run `rocq compile` directly:

  ```
  rocq compile -Q . LF Basics.v
  ```

- Since `make` also calculates dependencies between source files to compile them in the right order, `make` should generally be preferred over running `rocq compile` explicitly. But as a last (but not terrible) resort, you can simply compile each file manually as you go. For example, before starting work on the present chapter, you would need to run the following command:

  ```
  rocq compile -Q . LF Basics.v
  ```

  Then, once you've finished this chapter, you'd do

  ```
  rocq compile -Q . LF Induction.v
  ```

  to get ready to work on the next one. If you ever remove the .vo files, you'd need to give both commands again (in that order).

Troubleshooting:

- For many of the alternatives above you need to make sure that the `rocq` executable is in your `PATH`.

- If you get complaints about missing identifiers, it may be because the "load path" for Rocq is not set up correctly. The `Print LoadPath.` command may be helpful in sorting out such issues.

- When trying to compile a later chapter, if you see a message like

  ```
  Compiled library Induction makes inconsistent assumptions over
  library Basics
  ```

  a common reason is that the library `Basics` was modified and recompiled without also recompiling `Induction` which depends on it. Recompile `Induction`, or everything if too many files are affected (for instance by running `make` and if even this doesn't work then `make clean; make`).

- If you get complaints about missing identifiers later in this file it may be because the "load path" for Rocq is not set up correctly. The `Print LoadPath.` command may be helpful in sorting out such issues.

  In particular, if you see a message like

  ```
  Compiled library Foo makes inconsistent assumptions over
  library Bar
  ```

  check whether you have multiple installations of Rocq on your machine. It may be that commands (like `rocq compile`) that you execute in a terminal window are getting a different version of Rocq than commands executed by Proof General or CoqIDE.

- One more tip for CoqIDE users: If you see messages like `Error: Unable to locate library Basics`, a likely reason is inconsistencies between compiling things *within CoqIDE* vs *using `rocq` from the command line*. This typically happens when there are two incompatible versions of Rocq installed on your system (one associated with CoqIDE, and one associated with `rocq` from the terminal). The workaround for this situation is compiling using CoqIDE only (i.e. choosing "make" from the menu), and avoiding using `rocq` directly at all.

(The use of the `intros` tactic in these proofs is actually redundant. When applied to a goal that contains quantified variables, the `induction` tactic will automatically move them into the context as needed.)

#### Exercise: 2 stars, standard, especially useful (basic_induction)

Prove the following using induction. You might need previously proven results.

``` coq
Theorem mul_0_r : ∀ n:nat,
  n × 0 = 0.
Proof.
  (* FILL IN HERE *) Admitted.

Theorem plus_n_Sm : ∀ n m : nat,
  S (n + m) = n + (S m).
Proof.
  (* FILL IN HERE *) Admitted.

Theorem add_comm : ∀ n m : nat,
  n + m = m + n.
Proof.
  (* FILL IN HERE *) Admitted.

Theorem add_assoc : ∀ n m p : nat,
  n + (m + p) = (n + m) + p.
Proof.
  (* FILL IN HERE *) Admitted.
```

☐

... and if you're used to Rocq you might be able to step through the tactics one after the other in your mind and imagine the state of the context and goal stack at each point, but if the proof were even a little bit more complicated this would be next to impossible.

A (pedantic) mathematician might write the proof something like this:

- *Theorem*: For any `n`, `m` and `p`,

  ```
  n + (m + p) = (n + m) + p.
  ```

  *Proof*: By induction on `n`.

  - First, suppose `n = 0`. We must show that

    ```
    0 + (m + p) = (0 + m) + p.
    ```

    This follows directly from the definition of `+`.

  - Next, suppose `n = S n'`, where

    ```
    n' + (m + p) = (n' + m) + p.
    ```

    We must now show that

    ```
    (S n') + (m + p) = ((S n') + m) + p.
    ```

    By the definition of `+`, this follows from

    ```
    S (n' + (m + p)) = S ((n' + m) + p),
    ```

    which is immediate from the induction hypothesis. *Qed*.

The overall form of the proof is basically similar, and of course this is no accident: Rocq has been designed so that its `induction` tactic generates the same sub-goals, in the same order, as the bullet points that a mathematician would usually write. But there are significant differences of detail: the formal proof is much more explicit in some ways (e.g., the use of `reflexivity`) but much less explicit in others (in particular, the "proof state" at any given point in the Rocq proof is completely implicit, whereas the informal proof reminds the reader several times where things stand).

#### Exercise: 2 stars, advanced, optional (add_comm_informal)

Translate your solution for `add_comm` into an informal proof:

Theorem: Addition is commutative.

Proof: `(* FILL IN HERE *)`

``` coq
(* Do not modify the following line: *)
Definition manual_grade_for_add_comm_informal : option (nat×string) := None.
```

☐

#### Exercise: 2 stars, standard, optional (eqb_refl_informal)

Write an informal proof of the following theorem, using the informal proof of `add_assoc` as a model. Don't just paraphrase the Rocq tactics into English!

Theorem: `(n =? n) = true` for any `n`.

Proof: `(* FILL IN HERE *)`

``` coq
(* Do not modify the following line: *)
Definition manual_grade_for_eqb_refl_informal : option (nat×string) := None.
```

☐

``` coq
(* 2026-08-24 09:55 *)
```
