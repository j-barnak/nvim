# Preface

# Welcome

This is the entry point to a series of electronic textbooks on various aspects of *Software Foundations*, the mathematical underpinnings of reliable software. Topics in the series include basic concepts of logic, computer-assisted theorem proving, the Rocq prover, functional programming, operational semantics, logics and techniques for reasoning about programs, static type systems, property-based random testing, verification of practical C code, and security. The exposition is intended for a broad range of readers, from advanced undergraduates to PhD students and researchers. No specific background in logic or programming languages is assumed, though a degree of mathematical maturity will be helpful.

The principal novelty of the series is that it is one hundred percent formalized and machine-checked: each text is literally a script for Rocq. The books are intended to be read alongside (or inside) an interactive session with Rocq. All the details in the text are fully formalized in Rocq, and most of the exercises are designed to be worked using Rocq.

The files in each book are organized into a sequence of core chapters, covering about one semester's worth of material and organized into a coherent linear narrative, plus a number of "offshoot" chapters covering additional topics. All the core chapters are suitable for both upper-level undergraduate and graduate students.

This book, *Logical Foundations*, lays groundwork for the others, introducing the reader to the basic ideas of functional programming, constructive logic, and the Rocq prover.

# Practicalities

## System Requirements

Rocq runs on Windows, Linux, and macOS. The files in this book have been tested with Rocq 9.0.0.

### Recommended Installation Method: VSCode + Docker

The Visual Studio Code IDE can cooperate with the Docker virtualization platform to compile Rocq scripts without the need for any separate Rocq installation. This method is recommended for most Software Foundations readers.

- Install Docker from [https://www.docker.com/get-started/](https://www.docker.com/get-started/)or make sure your existing installation is up to date.
- Make sure Docker is running.
- Install VSCode from [https://code.visualstudio.com](https://code.visualstudio.com)and start it running.
- Install VSCode's Dev Containers Extension from [https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)

  (Note that this extension only works with the official version of VSCode, not with some VSCode forks like VsCodium.)
- Set up a directory for this SF volume by downloading the provided `.tgz` file. Besides the `.v` file for each chapter, this directory will contain a `.devcontainer` subdirectory with instructions for VSCode about where to find an appropriate Docker image and a `_CoqProject` file, whose presence triggers the VSRocq extension.
- In VSCode, use `File > Open Folder` to open the new directory. VSCode should ask you whether you want to run the project in the associated Docker container. (If it does not ask you, you can open the command palette by pressing F₁ and run the command “Dev Containers: Reopen in Container”.)

  This step may take some time.
- Check that VSRocq is working by double-clicking the file `Basics.v` from the list on the left (you should see a blinking cursor in the window that opens; if not you can click in that window to select it), and pressing `alt+downarrow` (on MacOS, `control+option+downarrow`) a few times. You should see the cursor move through the file and the region above the cursor get highlighted.

  - If VSRocq does not work and you receive an error indicating that `vsrocqtop` was not found, open a new terminal in the container (you can do this by opening the command palette and running the command “Terminal: Create New Terminal”) and run the command `which vsrocqtop`. This should print the path to the VSRocq installation inside the container. Copy this path and paste it into the “VSRocq: Path” textbox in the VSRocq extension settings (accessible via the gear icon on the VSRocq extension page in VSCode), then reload your window.
- To see what other key bindings are available, press F₁ and then type `Coq:`, or visit the VSRocq web pages: [https://github.com/rocq-prover/vsrocq](https://github.com/rocq-prover/vsrocq).

## Alternative Installation Methods

If you prefer, there are several other ways to use Rocq. You will need:

- A current installation of Rocq, available from the Rocq home page ([https://rocq-prover.org/install](https://rocq-prover.org/install)). The "Rocq Platform" offers the easiest installation experience for most people, especially on Windows.
- An IDE for interacting with Rocq. There are several choices:

  - *VsRocq* is an extension for Visual Studio Code that offers a simple interface via a familiar IDE. This option is the recommended default.

    VsRocq can be used as an ordinary IDE or it can be combined with Docker (see below) for a lightweight installation experience.

  - *Proof General* is an Emacs-based IDE. It tends to be preferred by users who are already comfortable with Emacs. It requires a separate installation (google "Proof General", but generally all you need to do is `M-x package-list-packages`, then select the `proof-general` package from the list and hit the `i` key for install, then hit the `x` key for execute).

    There are only a few commands you need to know to use ProofGeneral effectively. They are:

    - `C-c C-n`: send the next command to Rocq.
    - `C-c C-u`: undo (retract) the most recently executed command.
    - `C-c C-RET`: submit everything up to the current cursor location to Rocq for processing.
    - `C-c C-.`: move the cursor to the end of the last command which has been processed by Rocq.
    - `C-c .`: toggle "electric terminator mode". When this mode is turned on, simply typing a period will send the current command to Rocq (normally you have to type a period and then type `C-c C-n`).

    Adventurous users of Rocq within Emacs may want to check out extensions such as `company-coq` and `control-lock`.

  - *RocqIDE* is a simpler stand-alone IDE. It is distributed with the Rocq Platform, so it should be available once you have Rocq installed. It can also be compiled from scratch, but on some platforms this may involve installing additional packages for GUI libraries and such.

    Users who like RocqIDE should consider running it with the "asynchronous" and "error resilience" modes disabled:

    ```
    coqide -async-proofs off \
           -async-proofs-command-error-resilience off Foo.v &
    ```

## Exercises

Each chapter includes numerous exercises. Each is marked with a "star rating," which can be interpreted as follows:

- One star: easy exercises that underscore points in the text and that, for most readers, should take only a minute or two. Get in the habit of working these as you reach them.
- Two stars: straightforward exercises (five or ten minutes).
- Three stars: exercises requiring a bit of thought (ten minutes to half an hour).
- Four and five stars: more difficult exercises (half an hour and up).

Those using SF in a classroom setting should note that the autograder assigns extra points to harder exercises:

```
1 star  = 1 point
2 stars = 2 points
3 stars = 3 points
4 stars = 6 points
5 stars = 10 points
```

Some exercises are marked "advanced," and some are marked "optional." Doing just the non-optional, non-advanced exercises should provide good coverage of the core material. Optional exercises provide a bit of extra practice with key concepts and introduce secondary themes that may be of interest to some readers. Advanced exercises are for readers who want an extra challenge and a deeper cut at the material.

*Please do not post solutions to the exercises in a public place*. Software Foundations is widely used both for self-study and for university courses. Having solutions easily available makes it much less useful for courses, which typically have graded homework assignments. We especially request that readers not post solutions to the exercises anyplace where they can be found by search engines.

## Downloading the Rocq Files

A tar file containing the full sources for the "release version" of this book (as a collection of Rocq scripts and HTML files) is available at [https://softwarefoundations.cis.upenn.edu](https://softwarefoundations.cis.upenn.edu).

If you are using the book as part of a class, your professor may give you access to a locally modified version of the files; you should use that one instead of the public release version, so that you get any local updates during the semester.

## Chapter Dependencies

A diagram of the dependencies between chapters and some suggested paths through the material can be found in the file [`deps.html`](https://softwarefoundations.cis.upenn.edu/lf-current/deps.html).

## Recommended Citation Format

If you want to refer to this volume in your own writing, please do so as follows:

```
@book            {Pierce:SF₁,
author       =   {Benjamin C. Pierce and
                  Arthur Azevedo de Amorim and
                  Chris Casinghino and
                  Marco Gaboardi and
                  Michael Greenberg and
                  Cătălin Hriţcu and
                  Vilhelm Sjöberg and
                  Brent Yorgey},
editor       =   {Benjamin C. Pierce},
title        =   "Logical Foundations",
series       =   "Software Foundations",
volume       =   "1",
year         =   "2026",
publisher    =   "Electronic textbook",
note         =   {Version 7.1, \URL{http://softwarefoundations.cis.upenn.edu}}
}
```

``` coq
(* 2026-08-24 10:03 *)
```
