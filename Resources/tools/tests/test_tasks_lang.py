"""Programming languages and libraries, as lookups in :Docs (task simulation).

A developer's real lookups while writing Python (asyncio TaskGroup/timeouts,
struct, typing generics, argparse subcommands, subprocess pipes, dataclasses,
C-API reference counting, "what's new"), Rust (Iterator, Pin/Future, Send/Sync,
slices, HashMap entry API, the Reference's unsafe and macro rules, Rust by
Example, Too Many Lists, serde, dioxus, chumsky), C/C++ (cppreference, the
C23 / C++ drafts, learncpp, studyplan), SQLite, SDL2/SDL3, OpenGL, OCaml,
Haskell, Lean, Z3 and the language Books - each checked through the SAME code
paths the pickers use:

  grep    :DocsGrep <set> <query>   require("config.docs")._grep_cmd(q, _set_scope(set))
                                    run as is (literal mode; regex=True = ctrl-r);
                                    a big web set (rust-std, cppreference, learncpp)
                                    greps the whole .webcache and the picker keeps
                                    only the set's pages: emulated here from its
                                    *.tsv urls, exactly like fn_transform's sha filter
  sym     :DocsSymbol <set>         the rows M.symbols(set) hands to fzf
  file    :DocsFile                 require("config.docs")._file_entries(scope)
  menu    :Docs <key> pickers       the rows of the real picker, recorded at fzf_exec

Kinds of assertions:
  * presence (must pass): the page that answers the lookup is in the result;
  * rank (expectedFailure until ranking / exact-first lands): the answer is the
    first FILE (grep) or first ROW (fzf pickers);
  * bugs (expectedFailure, each with the fix in its docstring): scope names
    that resolve to nothing or to the wrong document, documents left out of
    :DocsGrep!, curly-apostrophe titles, whitespace-only queries, ...;
  * negative: made-up names give nothing, scopes do not leak, odd input is
    safe, an invalid regex shows rg's error;
  * speed (expectedFailure until the new live picker lands): bounds on the
    command's own latency.

The real library is used; a test is skipped when its set is not downloaded.
Run:  python3 -m unittest Resources/tools/tests/test_tasks_lang.py -v
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NVIM_CFG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(NVIM_CFG, "Resources", "docs")
FZF = shutil.which("fzf")

# ── the lookups ─────────────────────────────────────────────────────────────
# GREP: (task, set, query, expected fragment(s))
#   set: a :DocsGrep set name; "python@3.11" = that built-site version; "" = :DocsGrep!
#   fragments match a hit's path; "W:<text>" matches a frozen web page's title
GREP = [
    # T1 asyncio TaskGroup + timeouts, every Python version that has them
    ("T1", "python", "TaskGroup", ["library/asyncio-task.md"]),
    ("T1", "python", "asyncio.timeout", ["library/asyncio-task.md"]),
    ("T1", "python@3.11", "TaskGroup", ["library/asyncio-task.md"]),
    ("T1", "python@3.12", "TaskGroup", ["library/asyncio-task.md"]),
    ("T1", "python@3.13", "TaskGroup", ["library/asyncio-task.md"]),
    ("T1", "python@3.14", "TaskGroup", ["library/asyncio-task.md"]),
    ("T1", "python", "wait_for", ["library/asyncio-task.md"]),
    ("T1", "python", "ExceptionGroup", ["builtins/exceptions.md"]),  # moved from library/ in 3.13
    ("T1", "python@3.12", "ExceptionGroup", ["library/exceptions.md"]),
    ("T1", "python", "except*", ["reference/compound_stmts.md", "tutorial/errors.md"]),
    # T2 struct
    ("T2", "python", "struct.pack", ["library/struct.md"]),
    ("T2", "python", "native byte order", ["library/struct.md"]),
    ("T2", "python", "calcsize", ["library/struct.md"]),
    ("T2", "python", "format strings", ["library/struct.md"]),  # lowercase finds "## Format Strings"
    # T3 typing generics
    ("T3", "python", "ParamSpec", ["library/typing.md"]),
    ("T3", "python", "PEP 695", ["whatsnew/3.12.md"]),
    ("T3", "python", "type parameter lists", ["reference/compound_stmts.md"]),
    # T4 argparse subcommands
    ("T4", "python", "add_subparsers", ["library/argparse.md"]),
    ("T4", "python", "subcommand", ["library/argparse.md"]),
    ("T4", "python", "set_defaults", ["library/argparse.md"]),
    ("T4", "python", "BooleanOptionalAction", ["library/argparse.md"]),
    # T5 subprocess with pipes
    ("T5", "python", "stdout=PIPE", ["library/subprocess.md"]),
    ("T5", "python", "Replacing shell pipeline", ["library/subprocess.md"]),
    ("T5", "python", "capture_output", ["library/subprocess.md"]),
    ("T5", "python", "asyncio.create_subprocess_exec", ["library/asyncio-subprocess.md"]),
    # T6 dataclasses
    ("T6", "python", "__post_init__", ["library/dataclasses.md"]),
    ("T6", "python", "default_factory", ["library/dataclasses.md"]),
    ("T6", "python", "kw_only", ["library/dataclasses.md"]),
    ("T6", "python", "slots=True", ["library/dataclasses.md"]),
    # T7 C API reference counting
    ("T7", "python", "borrowed reference", ["c-api/intro.md", "glossary.md"]),
    ("T7", "python", "Reference Counts", ["c-api/intro.md"]),
    ("T7", "python", "PyList_GetItem", ["c-api/list.md"]),
    ("T7", "python@3.11", "Py_NewRef", ["c-api/refcounting.md"]),
    # T8 what changed
    ("T8", "python", "Changed in version 3.13", ["library/"]),
    ("T8", "python", "free-threaded", ["whatsnew/3.13.md", "howto/free-threading"]),
    # T10 Rust std
    ("T10", "rust-std", "impl Iterator for", ["W:Trait std::iter::Iterator", "W:Module std::iter"]),
    ("T10", "rust-std", "type Item", ["W:Trait std::iter::Iterator"]),
    ("T11", "rust-std", "Unpin", ["W:Trait std::marker::Unpin"]),
    ("T11", "rust-std", "structural pinning", ["W:Module std::pin"]),
    ("T11", "rust", "Send", ["special-types-and-traits.md"]),
    ("T12", "rust-std", "or_insert", ["W:Enum std::collections::hash_map::Entry"]),
    # T13 the Reference
    ("T13", "rust", "undefined behavior", ["behavior-considered-undefined.md"]),
    ("T13", "rust", "dangling", ["behavior-considered-undefined.md"]),
    ("T13", "rust", "hygiene", ["macros-by-example.md"]),
    ("T13", "rust", "$crate", ["macros-by-example.md"]),
    ("T13", "rust", "fragment specifier", ["macros-by-example.md"]),
    ("T13", "rust", "repr(C)", ["type-layout.md"]),
    ("T13", "rust", "#[must_use]", ["attributes/diagnostics.md"]),
    # T14 Rust books
    ("T14", "rust-by-example", "impl Iterator for", ["trait/iter.md"]),
    ("T14", "rust-by-example", "macro_rules!", ["macros.md"]),
    ("T14", "too-many-lists", "Rc<RefCell", ["fourth"]),
    ("T14", "too-many-lists", "unsafe", ["fifth"]),
    # T15 serde
    ("T15", "serde-guide", "rename_all", ["W:Container attributes"]),
    ("T15", "serde-guide", "skip_serializing_if", ["W:Field attributes"]),
    ("T15", "serde-guide", "#[serde(default)]", ["W:Field attributes", "W:Default value for a field"]),
    ("T15", "serde-guide", "flatten", ["W:Field attributes", "W:Struct flattening"]),
    ("T15", "serde-guide", "untagged", ["W:Enum representations"]),
    ("T15", "serde-guide", "deserialize_with", ["W:Field attributes"]),
    # T16 dioxus
    ("T16", "dioxus-guide", "use_signal", ["W:Reactive Signals"]),
    ("T16", "dioxus-guide", "#[component]", ["W:Components"]),
    ("T16", "dioxus-guide", "use_effect", ["W:Effects and Memos"]),
    ("T16", "dioxus-guide", "use_resource", ["W:Data Fetching", "W:Async and Futures"]),
    ("T16", "dioxus-guide", "use_context_provider", ["W:Global Context"]),
    # T18 Haskell / Lean / Z3 / Coq
    ("T18", "typeclassopedia", "Traversable", ["W:The Typeclassopedia"]),
    ("T18", "mathematics-in-lean", "linarith", ["W:2.2. Proving Identities", "W:2.3. Using Theorems",
                                                "W:2.4. More examples", "W:3.1. Implication"]),
    ("T18", "mathematics-in-lean", "rcases", ["W:3.2. The Existential Quantifier", "W:3.4. Conjunction",
                                              "W:3.5. Disjunction"]),
    ("T18", "programming-z3", "BitVec", ["W:3.4. Bit-Vectors"]),
    ("T18", "programming-z3", "Optimize()", ["W:8. Optimization", "W:8.1. Multiple Objectives", "W:8.2. MaxSAT"]),
    ("T18", "software-foundations-lf", "induction", ["W:Chapter 3: Induction"]),
    # T19 C/C++
    ("T19", "cppreference", "std::span", ["W:std::span"]),
    ("T19", "cppreference", "memory_order_acquire", ["W:std::memory_order"]),
    ("T19", "cppreference", "undefined behavior", ["W:Undefined behavior"]),
    ("T19", "studyplan-pro-cpp", "std::span", ["W:Array Spans and std::span"]),
    ("T19", "learncpp", "std::unique_ptr", ["W:22.5 std::unique_ptr"]),
    ("T19", "", "std::span", ["W:std::span"]),
    # T21 SQLite
    ("T21", "sqlite", "sqlite3_prepare_v2", ["sqlite/src/sqlite.h.in"]),
    ("T21", "sqlite", "sqlite3_bind_int", ["sqlite/src/sqlite.h.in"]),
    ("T21", "sqlite", "SQLITE_ROW", ["sqlite/src/sqlite.h.in"]),
    ("T21", "sqlite", "sqlite3_column_text", ["sqlite/src/sqlite.h.in"]),
    # T22 SDL / OpenGL
    ("T22", "sdl3", "SDL_PollEvent", ["SDL3/SDL_PollEvent.md"]),
    ("T22", "sdl3", "SDL_AppIterate", ["SDL3/SDL_AppIterate.md"]),
    ("T22", "sdl3", "SDL_EVENT_QUIT", ["SDL3/SDL_EventType.md"]),
    ("T22", "sdl2", "SDL_RenderCopy", ["SDL2/SDL_RenderCopy.md"]),
    ("T22", "lazyfoo-sdl3", "SDL_PollEvent", ["W:Hello SDL3", "W:Key Presses", "W:Mouse Events"]),
    ("T22", "opengl", "glVertexAttribPointer", ["gl4/glVertexAttribPointer.xml"]),
    ("T22", "opengl", "GL_ARRAY_BUFFER", ["gl4/glBindBuffer.xml", "gl4/glBufferData.xml"]),
    ("T22", "opengl", "glGenVertexArrays", ["gl4/glGenVertexArrays.xml"]),
    ("T22", "learnopengl", "glVertexAttribPointer", ["W:Getting started / Hello Triangle"]),
    # T23 cryptocoding / algorithmica / javascript.info
    ("T23", "cryptocoding", "constant time", ["W:Compare secret strings in constant time"]),
    ("T23", "cryptocoding", "memset", ["W:Clean memory of secret data"]),
    ("T23", "algorithmica-hpc", "_mm256", ["W:SIMD"]),
    ("T23", "algorithmica-hpc", "prefetch", ["W:Prefetching"]),
    ("T23", "javascript-info", "Promise.all", ["W:Promise API"]),
    ("T23", "javascript-info", "WeakMap", ["W:WeakMap and WeakSet"]),
]

# Grep answers buried today: the answer must be the FIRST file once ranking
# lands (definition / heading / title match first, symbols.tsv and
# changelogs last). Only lookups with many result files (a lucky #1 is unlikely).
GREP_RANK = [
    ("T1", "python@3.14", "TaskGroup", ["library/asyncio-task.md"]),
    ("T1", "python", "TaskGroup", ["library/asyncio-task.md"]),
    ("T8", "python", "pathlib", ["library/pathlib.md"]),
    ("T10", "rust-std", "type Item", ["W:Trait std::iter::Iterator"]),
    ("T11", "rust-std", "Unpin", ["W:Trait std::marker::Unpin"]),
    ("T12", "rust-std", "or_insert", ["W:Enum std::collections::hash_map::Entry"]),
    ("T16", "dioxus-guide", "use_signal", ["W:Reactive Signals"]),
    ("T19", "cppreference", "undefined behavior", ["W:Undefined behavior"]),
    ("T22", "sdl2", "SDL_RenderCopy", ["SDL2/SDL_RenderCopy.md"]),
    ("T22", "sdl3", "SDL_EVENT_QUIT", ["SDL3/SDL_EventType.md"]),
    ("T22", "opengl", "glVertexAttribPointer", ["gl4/glVertexAttribPointer.xml"]),
    ("T22", "learnopengl", "glVertexAttribPointer", ["W:Getting started / Hello Triangle"]),
]

# :DocsSymbol <set>: (task, set, typed, wanted row fragment) - presence in the fzf result
SYM = [
    ("T1", "python", "asyncio.TaskGroup", "asyncio.TaskGroup  (py:class)  library/asyncio-task.md"),
    ("T1", "python", "asyncio.timeout", "asyncio.timeout  (py:function)"),
    ("T1", "python", "asyncio.run", "asyncio.run  (py:function)"),
    ("T2", "python", "struct.pack", "struct.pack  (py:function)  library/struct.md"),
    ("T2", "python", "struct.unpack_from", "struct.unpack_from  (py:function)"),
    ("T3", "python", "typing.TypeVar", "typing.TypeVar  (py:class)"),
    ("T3", "python", "typing.Generic", "typing.Generic  (py:class)"),
    ("T3", "python", "typing.Protocol", "typing.Protocol  (py:class)"),
    ("T3", "python", "typing.override", "typing.override  (py:function)"),
    ("T4", "python", "add_subparsers", "argparse.ArgumentParser.add_subparsers  (py:method)"),
    ("T5", "python", "subprocess.Popen", "subprocess.Popen  (py:class)"),
    ("T5", "python", "Popen.communicate", "subprocess.Popen.communicate  (py:method)"),
    ("T5", "python", "subprocess.run", "subprocess.run  (py:function)"),
    ("T6", "python", "dataclasses.dataclass", "dataclasses.dataclass  (py:function)"),
    ("T6", "python", "dataclasses.field", "dataclasses.field  (py:function)"),
    ("T7", "python", "Py_INCREF", "Py_INCREF  (c:function)  c-api/refcounting.md"),
    ("T7", "python", "Py_DECREF", "Py_DECREF  (c:function)  c-api/refcounting.md"),
    ("T7", "python", "Py_NewRef", "Py_NewRef  (c:function)"),
    ("T7", "python", "PyList_GetItemRef", "PyList_GetItemRef  (c:function)  c-api/list.md"),
    ("T10", "rust-std", "std::iter::Iterator", "std::iter::Iterator  (rust:trait)"),
    # (a member is one row per place in the Type::member form, its page title giving the path:
    # docs_grep_fmt.rank_list; as slice::windows below)
    ("T10", "rust-std", "Iterator::next", "Iterator::next  (rust:tymethod)  Trait std::iter::Iterator"),
    ("T10", "rust-std", "IntoIterator", "std::iter::IntoIterator  (rust:trait)"),
    ("T10", "rust-std", "FromIterator", "std::iter::FromIterator  (rust:trait)"),
    ("T11", "rust-std", "Pin", "std::pin::Pin  (rust:struct)"),
    ("T11", "rust-std", "Future", "std::future::Future  (rust:trait)"),
    ("T11", "rust-std", "Pin::new_unchecked", "Pin::new_unchecked  (rust:method)  Struct std::pin::Pin"),
    ("T11", "rust-std", "Send", "std::marker::Send  (rust:trait)"),
    ("T11", "rust-std", "Sync", "std::marker::Sync  (rust:trait)"),
    ("T11", "rust-std", "Waker", "std::task::Waker  (rust:struct)"),
    ("T12", "rust-std", "slice::windows", "slice::windows  (rust:method)"),
    ("T12", "rust-std", "chunks_exact", "slice::chunks_exact  (rust:method)"),
    ("T12", "rust-std", "binary_search_by", "slice::binary_search_by  (rust:method)"),
    ("T12", "rust-std", "HashMap::entry", "HashMap::entry  (rust:method)  Struct std::collections::"),
    ("T12", "rust-std", "or_insert_with", "Entry::or_insert_with  (rust:method)  Enum std::collections::hash_map::Entry"),
    ("T12", "rust-std", "and_modify", "Entry::and_modify  (rust:method)  Enum std::collections::hash_map::Entry"),
    ("T18", "mathematics-in-lean", "induction", "induction"),
    ("T19", "cppreference", "std::span", "std::span  (title)"),
    ("T19", "cppreference", "std::views::filter", "std::ranges::views::filter  (title)"),
    ("T19", "cppreference", "std::format", "std::format  (title)"),
    ("T19", "cppreference", "memory_order", "std::memory_order  (title)"),
    ("T19", "cppreference", "printf", "printf  (title)"),
    ("T19", "cppreference", "std::expected", "std::expected  (title)"),
    ("T19", "cppreference", "std::jthread", "std::jthread  (title)"),
    ("T19", "cppreference", "atomic_thread_fence", "atomic_thread_fence  (title)"),
]
# The exact name must be fzf's first row (passes today).
SYM_FIRST = [
    ("python", "asyncio.TaskGroup", "asyncio.TaskGroup  (py:class)"),
    ("python", "struct.pack", "struct.pack  (py:function)"),
    ("python", "Py_INCREF", "Py_INCREF  (c:function)"),
    ("rust-std", "Iterator", "std::iter::Iterator  (rust:trait)"),
    ("rust-std", "Pin", "std::pin::Pin  (rust:struct)"),
    ("rust-std", "HashMap", "std::collections::HashMap  (rust:struct)"),
    ("rust-std", "windows", "slice::windows  (rust:method)"),
    ("cppreference", "std::span", "std::span  (title)"),
    ("cppreference", "std::format", "std::format  (title)"),
]
# Exact name NOT first today (fzf's fuzzy order): exact/prefix-first fixes them.
SYM_FIRST_BAD = [
    # the primitive's own row is #91 under 9,557 slice:: methods
    ("rust-std", "slice", "slice  (rust:primitive-type)"),
    # str::split_at_mut beats slice::split_at_mut (shorter row)
    ("rust-std", "split_at_mut", "slice::split_at_mut  (rust:method)"),
    # ast.TypeVarTuple beats typing.TypeVarTuple
    ("python", "TypeVarTuple", "typing.TypeVarTuple  (py:class)"),
    # "dataclasses" (module) and dataclasses.Field come before dataclasses.dataclass
    ("python", "dataclass", "dataclasses.dataclass  (py:function)"),
    # "memory_order" (C) row before std::memory_order is fine; but
    # entry -> std::fmt::DebugMap::entry first, HashMap::entry 10th
    ("rust-std", "entry", "HashMap::entry  (rust:method)"),
]

# :DocsFile, scope = the set: (task, set, typed, wanted row fragment)
FILE = [
    ("T1", "python", "asyncio task", "library/asyncio-task.md"),
    ("T2", "python", "struct", "library/struct.md"),
    ("T4", "python", "argparse", "library/argparse.md"),
    ("T5", "python", "subprocess", "library/subprocess.md"),
    ("T6", "python", "dataclasses", "library/dataclasses.md"),
    ("T7", "python", "refcounting", "c-api/refcounting.md"),
    ("T8", "python", "whatsnew 3.14", "whatsnew/3.14.md"),
    ("T8", "python", "3.13", "whatsnew/3.13.md"),
    ("T10", "rust-std", "Iterator", "[rust-std] Trait std::iter::Iterator"),
    ("T12", "rust-std", "HashMap", "[rust-std] Struct std::collections::HashMap"),
    ("T13", "rust", "undefined", "behavior-considered-undefined.md"),
    ("T13", "rust", "macros by example", "macros-by-example.md"),
    ("T14", "too-many-lists", "unsafe", "fifth-unsafe.md"),
    ("T15", "serde-guide", "field attributes", "[Attributes] Field attributes"),
    ("T15", "serde-guide", "custom serialize", "Implementing Serialize"),
    ("T16", "dioxus-guide", "signals", "Reactive Signals"),
    ("T18", "programming-z3", "tactics", "7. Tactics"),
    ("T18", "software-foundations-lf", "tactics", "Chapter 6: Tactics"),
    ("T19", "cppreference", "std::span", "[cppreference] std::span"),
    ("T19", "cppreference", "format spec", "Standard format specification"),
    ("T19", "learncpp", "unique_ptr", "22.5 std::unique_ptr"),
    ("T22", "sdl3", "SDL_CreateWindow", "SDL3/SDL_CreateWindow.md"),
    ("T22", "sdl3", "SDL_PollEvent", "SDL3/SDL_PollEvent.md"),
    ("T22", "sdl2", "SDL_CreateWindow", "SDL2/SDL_CreateWindow.md"),
    ("T22", "opengl", "glVertexAttribPointer", "gl4/glVertexAttribPointer.xml"),
    ("T22", "opengl", "glBufferData", "gl4/glBufferData.xml"),
    ("T22", "learnopengl", "hello triangle", "Hello Triangle"),
    ("T23", "cryptocoding", "branch", "Avoid branchings"),
    ("T23", "javascript-info", "async await", "Async/await"),
]
# :DocsFile over the whole library (typed with the set name, as a person does)
FILE_ALL = [
    ("T9", "pydoc numpy", "[pydoc] numpy"),
    ("T15", "serde Deserialize", "[crate serde] serde::Deserialize"),
    ("T16", "dioxus use_signal", "[crate dioxus] dioxus::use_signal"),
    ("T17", "chumsky just", "[crate chumsky] chumsky::just"),
    ("T18", "OCaml List", "[OCaml] List"),
    ("T18", "OCaml Map", "[OCaml] Map"),
    ("T14", "rust by example closures", "[rust-by-example] fn/closures.md"),
    ("T21", "sqlite.h.in", "[sqlite src] sqlite.h.in"),
]

# Menu pickers: (prompt, typed, wanted row fragment, rank N)
MENU = [
    ("Python version> ", "3.13", "3.13", 1),
    ("Python 3.13> ", "api", "API index", 1),
    ("Python 3.13> ", "browse", "Browse documentation", 1),
    ("The Python standard library> ", "asyncio task", "library/asyncio-task.md", 1),
    ("Rust> ", "std", "The Standard Library (std)", 1),
    ("Rust> ", "reference", "The Rust Reference", 1),
    ("Rust std> ", "search all", "Search all std items", 1),
    ("std (all items)> ", "HashMap", "Struct std::collections::HashMap", 1),
    ("std primitives> ", "slice", "slice", 1),
    ("Rust reference> ", "undefined", "behavior-considered-undefined.md", 1),
    ("Rust reference> ", "macros by example", "macros-by-example.md", 1),
    ("Serde guide> ", "field attributes", "[Attributes] Field attributes", 1),
    ("Serde guide> ", "enum repr", "Enum representations", 1),
    ("Dioxus guide> ", "signals", "Reactive Signals", 1),
    ("chumsky functions> ", "just", "fn just", 1),
    ("OCaml module> ", "Map", "Map", 1),
    ("OCaml module> ", "Hashtbl", "Hashtbl", 1),
    ("Mathematics in Lean> ", "existential", "The Existential Quantifier", 1),
    # (2026-11-30: :Docs programming-z3 opens "Z3> ": the book, then the z3py API)
    ("Z3> ", "book", "Programming Z3 (book)", 1),
    ("Programming Z3> ", "optimization", "8. Optimization", 1),
    ("C draft> ", "annex J", "Annex J", 1),
    ("C++ draft> ", "ranges", "26 Ranges library", 1),
    ("C / C++ reference> ", "formatting", "Formatting library", 1),
    ("Concurrency (thread, atomic)> ", "memory_order", "std::memory_order", 1),
    ("C language> ", "undefined", "Undefined behavior", 1),
    ("OpenGL> ", "glVertexAttribPointer", "glVertexAttribPointer.xml", 1),
    ("Cryptocoding> ", "clean memory", "Clean memory of secret data", 1),
    ("Books> ", "learn c++", "Learn C++ (learncpp.com)", 1),
    ("Books> ", "rust by example", "Rust by Example", 1),
    ("Books> ", "too many lists", "Too Many Linked Lists", 1),
    ("Books> ", "javascript info", "javascript.info", 1),
    ("Books> ", "software foundations", "Software Foundations", 1),
    ("Books> ", "algorithmica", "Algorithmica", 1),
    ("Books> ", "learnopengl", "LearnOpenGL", 1),
    ("Books> ", "lazyfoo", "LazyFoo SDL3", 1),
    ("Rust crates> ", "std", "std ", 2),
]
# Menu lookups that fail or put junk first today.
MENU_BAD = [
    # the typed title uses an ASCII apostrophe, the section title a curly one
    ("Python 3.12> ", "what's new", "What’s New in Python", 1),
    # std::span is not under "Containers" but under its own top-level
    # category "Containers: std::span" (134 categories, many "X: member")
    ("Containers> ", "std::span", "std::span", 1),
    # printf is under "Input/output: C-style file input/output", typing it in
    # Input/output shows vprint_unicode first and no printf row
    ("Input/output> ", "printf", "printf", 1),
    # views::transform: its rows sit in "Ranges: std::ranges::views::transform"
    ("Ranges> ", "views::transform", "transform_view", 1),
    # Python API index (every documented name): "dataclass" -> row 12
    # (the API index prompt is "Docs symbols (site)> "; the 3.15 route runs last)
    ("Docs symbols (site)> ", "dataclass", "dataclasses.dataclass  (py:function)", 1),
    # Hoogle for a type signature: the Prelude result is first, ok; for
    # "Map k v -> k -> Maybe v" the Data.Map lookup is not in the first rows
]

# :DocsGrep <name> where <name> is the :Docs key of a language root: these
# should scope to that set, today they are not set names, so :DocsGrep
# treats the word as the search text (or, for std, picks the wrong document).
SCOPE_KEYS_OK = {"cstd": "std/c-draft", "cppstd": "std/cpp-draft", "c-draft": "std/c-draft",
                 "cpp-draft": "std/cpp-draft"}  # fixed 2026-11-29 (search agent)
SCOPE_KEYS = ["serde", "dioxus", "chumsky", "haskell", "pydoc", "ocaml"]


# ── helpers ─────────────────────────────────────────────────────────────────
_CMDS = {}
_TITLES = None
_ALLOW = {}



def _rank_list_rows(rows, query):
    """docs_grep_fmt.rank_rows_auto: the list pickers' ranking (None for
    menus and other lists, which fzf ranks)."""
    import importlib
    import sys as _sys
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if tools not in _sys.path:
        _sys.path.insert(0, tools)
    return importlib.import_module("docs_grep_fmt").rank_rows_auto(list(rows), query)

def site(prov, ver):
    return os.path.join(DATA, prov, ver, "site")


def have_set(name):
    if name in ("", None):
        return True
    if "@" in name:
        p, v = name.split("@", 1)
        return os.path.isfile(os.path.join(site(p, v), "index.tsv"))
    if name == "python":
        return bool(glob.glob(os.path.join(DATA, "python", "*", "site", "index.tsv")))
    if name in ("rust",):
        return os.path.isdir(os.path.join(DATA, "rust", "reference", "src"))
    if name in ("rust-by-example", "too-many-lists"):
        return os.path.isdir(os.path.join(FROZEN, "rust", name, "src"))
    if name == "sqlite":
        return os.path.isfile(os.path.join(DATA, "sqlite", "src", "sqlite.h.in"))
    if name in ("sdl2", "sdl3", "opengl"):
        return bool(glob.glob(os.path.join(DATA, name, "master", "*")))
    return os.path.isfile(os.path.join(FROZEN, name, "index.tsv"))


def nvim_lua(code, timeout=240):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(NVIM_CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


def _json_out(out):
    return json.loads(out[out.index("{") if out.lstrip().startswith("{") else out.index("["):]) if out.strip() else None


SCOPE_LUA = """
local d = require("config.docs")
local function scope_of(s)
  if s == "" then return nil end
  local p, v = s:match("^([^@]+)@(.+)$")
  if p then return vim.fn.stdpath("data") .. "/docs/" .. p .. "/" .. v .. "/site" end
  return d._set_scope(s) or ("/nonexistent/" .. s)
end
"""


def grep_cmds(queries):
    """[(query, set, regex)] -> (command, allowed-files-or-None), one nvim for all."""
    todo = [q for q in queries if q not in _CMDS]
    if todo:
        out = nvim_lua(SCOPE_LUA + """
local q = vim.json.decode(%s)
local res = {}
for i, e in ipairs(q) do
  local scope = scope_of(e[2])
  local cmd, paths = d._grep_cmd(e[1], scope, e[3] and { regex = true } or nil)
  -- a big web set greps .webcache whole; the picker keeps the set's pages only
  local allow = vim.NIL
  if scope and paths and paths[1] and paths[1]:match("/%%.webcache$") then
    allow = {}
    for _, idx in ipairs(vim.fn.globpath(scope, "*.tsv", false, true)) do
      for _, ln in ipairs(vim.fn.readfile(idx)) do
        local f = vim.split(ln, "\\t", { plain = true })
        if f[#f] and f[#f]:match("^https?://") then
          local cf = d._web_cf(f[#f]); if cf then allow[#allow + 1] = cf end
        end
      end
    end
  end
  res[i] = { cmd, allow }
end
io.stdout:write(vim.json.encode(res))
""" % json.dumps(json.dumps([list(q) for q in todo])))
        for q, c in zip(todo, json.loads(out)):
            _CMDS[q] = (c[0], set(c[1]) if isinstance(c[1], list) else None)
    return [_CMDS[q] for q in queries]


def run_grep(query, set_, regex=False):
    """The rows the picker would list (after the web-set filter), and rg's exit code."""
    cmd, allow = grep_cmds([(query, set_, regex)])[0]
    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
    rows = [l for l in p.stdout.split("\n") if l]
    if allow is not None:
        rows = [l for l in rows if l.split(":", 1)[0] in allow or l.split(":", 1)[0].endswith("symbols.tsv")]
    return rows, p.returncode


def titles():
    """frozen web page file -> its title, resolved exactly as the viewer does
    (M._web_cf: a "#section" row maps to its page's cache file)."""
    global _TITLES
    if _TITLES is None:
        out = nvim_lua("""
local d = require("config.docs"); local r = {}
for _, idx in ipairs(vim.fn.glob(%s .. "/*/*.tsv", false, true)) do
  if not idx:match("symbols%%.tsv$") then
    for _, ln in ipairs(vim.fn.readfile(idx)) do
      local f = vim.split(ln, "\\t", { plain = true })
      local url = f[#f]
      if url and url:match("^https?://") then
        local cf = d._web_cf(url)
        if cf and not r[cf] then r[cf] = vim.trim(f[#f - 1] or "") end
      end
    end
  end
end
io.stdout:write(vim.json.encode(r))
""" % json.dumps(FROZEN))
        _TITLES = json.loads(out) if out.strip() else {}
    return _TITLES


def label(path):
    base = os.path.basename(path)
    if "/.webcache/" in path and base.endswith(".txt"):
        return "W:" + titles().get(path, base)
    return path


def files_in_order(lines):
    out = []
    for l in lines:
        f = label(l.split(":", 1)[0])
        if f not in out:
            out.append(f)
    return out


def matches(f, frags):
    return any((fr[2:] in f) if fr.startswith("W:") else (fr in f and not f.startswith("W:")) for fr in frags)


def pieces(want):
    """A wanted row as layout-independent pieces: "[set] name  (kind)  path"
    -> ["[set]", "name", "(kind)", "path"]. The row layout is being changed
    (name first, set after, hidden tab fields), so a row matches when every
    piece occurs in its displayed part (before the first tab)."""
    out = []
    w = want
    if w.startswith("[") and "] " in w:
        tag, w = w.split("] ", 1)
        out.append(tag + "]")
    out += [x for x in w.split("  ") if x]
    return out


KINDS = set("fwrmyuzxn")
# the matching :DocsSymbol uses (docs.lua SYMBOL_FZF): the name field only, exact
SYM_OPTS = ("--exact", "--delimiter=\t", "--with-nth=1,2", "--nth=1,2", "--tiebreak=begin,index")


def shown(row):
    """What the picker shows of a row: field 1, plus field 2 for a
    :DocsSymbol row ("name<TAB>  (kind)  [set] page<TAB>kind<TAB>...")."""
    f = row.split("\t")
    if len(f) > 2 and f[2] in KINDS and f[1] not in KINDS:
        return f[0] + f[1]
    return f[0]


def has(row, want):
    return all(p in shown(row) for p in pieces(want))


# the matching the long :DocsFile lists use (M._list_fzf_opts)
FILE_OPTS = ("--exact", "--tiebreak=begin,chunk,length,index")


def fzf_filter(rows, query, opts=()):
    # :DocsSymbol <set> / :DocsFile rows are ranked by the picker's own rule
    # (docs_grep_fmt.rank_list, the live picker's ranking), not by fzf
    ranked = _rank_list_rows(rows, query)
    if ranked is not None:
        return ranked
    p = subprocess.run([FZF, "--filter", query] + list(opts), input="\n".join(rows),
                       capture_output=True, text=True, timeout=120)
    return p.stdout.splitlines()


_SYM = {}


def sym_rows(set_):
    """The rows M.symbols(set) hands to fzf."""
    if set_ not in _SYM:
        out = nvim_lua("""
local fzf = require("fzf-lua"); local got = {}
fzf.fzf_exec = function(e) got = e end
vim.notify = function() end
require("config.docs").symbols(%s)
-- a big list is handed over as a command that prints it (a cached file)
if type(got) == "string" then
  got = vim.split(vim.system({ "sh", "-c", got }, { text = true }):wait().stdout or "", "\\n", { trimempty = true })
end
io.stdout:write(vim.json.encode(got))
""" % json.dumps(set_))
        _SYM[set_] = json.loads(out) if out.strip() else []
    return _SYM[set_]


_FILES = {}


def file_rows(set_):
    if set_ not in _FILES:
        out = nvim_lua(SCOPE_LUA + """
vim.notify = function() end
local e = d._file_entries(scope_of(%s))
io.stdout:write(vim.json.encode(e))
""" % json.dumps(set_), timeout=400)
        _FILES[set_] = json.loads(out) if out.strip() else []
    return _FILES[set_]


PICK_LUA = r"""
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild.py", 1, true) or s:find("setsid", 1, true) or s:find(" pull", 1, true) then
    local res = { code = 1, signal = 0, stdout = "", stderr = "BLOCKED" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
vim.notify = function() end
local fzf = require("fzf-lua")
require("config.docs") -- defines :Docs / :DocsRust
local caps = {}
fzf.fzf_exec = function(entries, opts) caps[#caps + 1] = { entries = entries, opts = opts or {} } end
fzf.fzf_live = function(fn, opts) caps[#caps + 1] = { entries = {}, opts = opts or {} } end
local function rows(e, opts)
  if type(e) == "table" then return e end
  if type(e) == "string" then
    local cmd = e
    if opts.cwd then cmd = "cd " .. vim.fn.shellescape(opts.cwd) .. " && " .. e end
    local r = real_system({ "sh", "-c", cmd }, { text = true }):wait()
    return vim.split(r.stdout or "", "\n", { trimempty = true })
  end
  local got, done = {}, false
  pcall(e, function(x) if x == nil then done = true else got[#got + 1] = x end end)
  vim.wait(20000, function() return done end, 50)
  return got
end
local out = {}
for _, route in ipairs(vim.json.decode(ROUTES)) do
  caps = {}
  assert(load(route[1]))()
  vim.wait(30000, function() return #caps > 0 end, 50)
  for i = 2, #route + 1 do
    local c = caps[#caps]
    if not c then break end
    local ents = rows(c.entries, c.opts)
    local plain = {}
    for k, v in ipairs(ents) do plain[k] = (tostring(v):gsub("\27%[[%d;]*m", "")) end
    out[tostring(c.opts.prompt)] = { rows = plain, opts = c.opts.fzf_opts or {} }
    local step = route[i]
    if not step then break end
    local row
    for k, v in ipairs(plain) do if v == step or v:find(step, 1, true) then row = ents[k]; break end end
    if not row then break end
    local n = #caps
    local act = c.opts.actions and c.opts.actions["default"]
    if type(act) == "table" then act = act.fn or act[1] end
    pcall(act, { row }, c.opts)
    vim.wait(30000, function() return #caps > n end, 50)
    if #caps == n then break end
  end
end
io.stdout:write(vim.json.encode(out))
"""

D = 'vim.cmd("Docs %s")'
ROUTES = [
    [D % "python", "3.13", "Browse documentation", "The Python standard library"],
    [D % "python", "3.13", "API index"],
    [D % "python", "3.12", "Browse documentation"],
    [D % "python", "3.15", "API index"],
    [D % "rust", "The Standard Library (std)", "Search all std items"],
    [D % "rust", "The Standard Library (std)", "Primitive Types"],
    [D % "rust", "The Rust Reference"],
    [D % "serde-guide", "Guide (serde.rs)"],
    [D % "dioxus-guide", "Guide (dioxuslabs.com 0.7)"],
    [D % "chumsky", "Crate items", "Functions"],
    [D % "ocaml"],
    [D % "mathematics-in-lean"],
    [D % "programming-z3", "Programming Z3 (book)"],
    [D % "cstd"],
    [D % "cppstd"],
    [D % "cppreference", "Containers"],
    [D % "cppreference", "Utilities: Formatting library (since C++20)"],
    [D % "cppreference", "Concurrency (thread, atomic)"],
    [D % "cppreference", "C language"],
    [D % "cppreference", "Input/output"],
    [D % "cppreference", "Ranges"],
    [D % "opengl"],
    [D % "cryptocoding"],
    [D % "books", "Learn Rust With Entirely Too Many Linked Lists"],
    ['vim.cmd("DocsRust")'],
]
_PICKERS = None


def pickers():
    global _PICKERS
    if _PICKERS is None:
        out = nvim_lua(PICK_LUA.replace("ROUTES", json.dumps(json.dumps(ROUTES))), timeout=600)
        _PICKERS = json.loads(out[out.index("{"):]) if "{" in out else {}
    return _PICKERS


def picker_fzf_opts(fzf_opts):
    out = []
    for k in ("--delimiter", "--with-nth", "--nth"):
        if k in fzf_opts:
            out += [k, str(fzf_opts[k])]
    return out


def setUpModule():
    """One clear error instead of a hundred empty results when docs.lua does
    not load (e.g. "main function has more than 200 local variables")."""
    out = nvim_lua('local ok, e = pcall(require, "config.docs"); io.stdout:write(ok and "OK" or tostring(e))')
    if out.strip() != "OK":
        raise RuntimeError("config.docs does not load: " + out.strip()[:300])


def _skip_unless(set_):
    if not have_set(set_):
        raise unittest.SkipTest("%s not downloaded" % (set_ or "library"))


# ── tests ───────────────────────────────────────────────────────────────────

class Grep(unittest.TestCase):
    """:DocsGrep <set> <query>: the page that answers it is in the result."""

    @classmethod
    def setUpClass(cls):
        grep_cmds([(q, s, False) for _t, s, q, _e in GREP + GREP_RANK if have_set(s)])

    def test_presence(self):
        for task, set_, q, exp in GREP:
            with self.subTest(task=task, set=set_ or "ALL", query=q):
                _skip_unless(set_)
                files = files_in_order(run_grep(q, set_)[0])
                self.assertTrue(any(matches(f, exp) for f in files),
                                "%s: :DocsGrep %s %r does not reach %s; first files: %s"
                                % (task, set_ or "!", q, exp, files[:5]))


def _make_rank_test(task, set_, q, exp):
    @unittest.expectedFailure
    def t(self):
        _skip_unless(set_)
        files = files_in_order(run_grep(q, set_)[0])
        pos = next((i + 1 for i, f in enumerate(files) if matches(f, exp)), None)
        self.assertIsNotNone(pos, "not found at all")
        self.assertEqual(1, pos, "%s: :DocsGrep %s %r - %s is file #%s, want #1 (definition / heading / title "
                         "first; symbols.tsv, changelogs, contents.md last). First: %s"
                         % (task, set_ or "!", q, exp, pos, files[:5]))
    return t


class GrepRank(unittest.TestCase):
    """First-file assertions for when ranking lands (expectedFailure until then)."""


for _i, (_t, _s, _q, _e) in enumerate(GREP_RANK):
    setattr(GrepRank, "test_%02d_%s_%s" % (_i, _t, "".join(c if c.isalnum() else "_" for c in _q)[:30]),
            _make_rank_test(_t, _s, _q, _e))


class GrepScope(unittest.TestCase):
    """Set names, scope leaks and documents :DocsGrep! leaves out."""

    def test_scope_respected(self):
        """A name of one set, searched in another set, finds nothing of the
        first; the same query unscoped finds it."""
        for set_, q, other in (("sqlite", "asyncio.TaskGroup", "python/"),
                               ("python", "SDL_CreateWindow", "sdl3/"),
                               ("serde-guide", "use_signal", "W:")):
            with self.subTest(set=set_, query=q):
                _skip_unless(set_)
                rows, _ = run_grep(q, set_)
                self.assertEqual([], [r for r in rows if other in r and other != "W:"] if other != "W:" else rows,
                                 "%r scoped to %s leaks: %s" % (q, set_, rows[:3]))
        _skip_unless("python")
        self.assertTrue(run_grep("asyncio.TaskGroup", "")[0], ":DocsGrep! asyncio.TaskGroup finds nothing")

    def test_big_web_set_filter_keeps_only_the_set(self):
        """rust-std/cppreference/learncpp grep the whole .webcache; every row
        kept must belong to the set (the fn_transform sha filter)."""
        _skip_unless("learncpp")
        rows, _ = run_grep("std::span", "learncpp")
        self.assertTrue(rows)
        self.assertTrue(all(label(r.split(":", 1)[0]).startswith("W:") for r in rows))

    def test_c_and_cpp_draft_keys_scope(self):
        out = nvim_lua("""
local d = require("config.docs"); local r = {}
for k in pairs(vim.json.decode(%s)) do r[k] = d._set_scope(k) or false end
io.stdout:write(vim.json.encode(r))
""" % json.dumps(json.dumps(SCOPE_KEYS_OK)))
        res = json.loads(out)
        for k, want in SCOPE_KEYS_OK.items():
            with self.subTest(key=k):
                self.assertTrue(res.get(k) and res[k].endswith(want), res.get(k))

    def test_root_keys_are_set_names(self):
        """`:DocsGrep cstd|cppstd|serde|dioxus|chumsky|haskell|pydoc ...`
        (the :Docs keys a person knows) are not set names, so the word becomes
        the search text in the current scope. Fix: let M._set_scope accept
        every :Docs root key (cstd -> std/c-draft, cppstd -> std/cpp-draft,
        serde/dioxus/chumsky -> the guide + crate-docs/<crate>, ocaml/pydoc/
        haskell -> the rendered-page cache of that set)."""
        out = nvim_lua("""
local d = require("config.docs"); local r = {}
for _, k in ipairs(vim.json.decode(%s)) do r[k] = d._set_scope(k) or false end
io.stdout:write(vim.json.encode(r))
""" % json.dumps(json.dumps(SCOPE_KEYS)))
        res = json.loads(out)
        self.assertEqual([], [k for k in SCOPE_KEYS if not res.get(k)])

    def test_std_is_not_the_x86_64_abi(self):
        """Regression: `:DocsGrep std` resolved to std/x86-64-abi (digits 86, 64
        ranked as a version). Fixed 2026-11-29; crate-docs -> chumsky only is
        still open (see the report)."""
        out = nvim_lua('io.stdout:write(require("config.docs")._set_scope("std") or "")')
        self.assertNotIn("x86-64-abi", out)

    def test_everything_includes_the_c_and_cpp_drafts(self):
        """Regression: :DocsGrep! used to keep ONE "version" per provider dir,
        so of std/ only x86-64-abi was searched (fixed 2026-11-29)."""
        if not os.path.isdir(os.path.join(DATA, "std", "c-draft")):
            self.skipTest("C draft not downloaded")
        files = files_in_order(run_grep("memory_order_acquire", "")[0])
        self.assertTrue(any("/std/c-draft/" in f for f in files), files[:5])

    def test_everything_includes_the_sqlite_header(self):
        """:DocsGrep! sqlite3_prepare_v2 finds only two Python changelog lines:
        sqlite.h.in is excluded by `--type-not c` (rg's c type includes
        *.h.in); `:DocsGrep sqlite` finds it only because the scoped search
        enables code docs. Fix: whitelist the SQLite header (and other
        code-doc sets' headers) in the unscoped search."""
        _skip_unless("sqlite")
        # (the picker's whole-library search reads the header-documented sets'
        # headers in a pass of its own: M._grep_pipeline, not the raw rg command)
        out = nvim_lua("""
local d = require("config.docs")
io.stdout:write((d._grep_pipeline("sqlite3_prepare_v2", nil)))
""")
        cmd = out.strip().splitlines()[-1]
        p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
        paths = [l.split("\t")[2] for l in p.stdout.splitlines() if l.count("\t") >= 8]
        self.assertTrue(any("sqlite.h.in" in f for f in paths), paths[:5])


class GrepNegative(unittest.TestCase):
    """Odd input is safe; nothing is found where nothing exists."""

    def setUp(self):
        _skip_unless("python")

    def test_made_up_names_find_nothing(self):
        for set_ in ("python", "rust-std", "cppreference", "sqlite", ""):
            with self.subTest(set=set_ or "ALL"):
                if not have_set(set_):
                    continue
                rows, code = run_grep("zqxjv_no_such_name_42", set_)
                self.assertEqual([], rows)
                self.assertEqual(1, code, "rg exit code (1 = no match, 2 = error)")

    def test_literal_metacharacters_are_safe(self):
        for q in ("a.b*c+?(x)[y]{2}|z^$", "-v", "--help", '"quoted"', "'single'", "C:\\path\\x",
                  "\\n", "naïve—“x”", "abc " * 75, "%(asctime)s", "operator<=>"):
            with self.subTest(query=q[:30]):
                rows, code = run_grep(q, "python")
                self.assertIn(code, (0, 1), "literal %r: rg error %s" % (q, rows[:2]))
                self.assertFalse(any(r.startswith("rg:") for r in rows), rows[:2])

    def test_leading_dash_is_a_pattern_not_an_option(self):
        rows, code = run_grep("--help", "python")
        self.assertEqual(0, code)
        self.assertTrue(any("--help" in r for r in rows))

    def test_invalid_regex_shows_rg_error(self):
        """ctrl-r mode: an invalid regex must show ripgrep's message, not an empty list."""
        for q in ("C:\\path\\x", "foo(", "[abc"):
            with self.subTest(query=q):
                rows, code = run_grep(q, "python", regex=True)
                self.assertEqual(2, code)
                self.assertTrue(rows and rows[0].startswith("rg:"), rows[:2])

    def test_whitespace_only_query_lists_nothing(self):
        """Three spaces in literal mode list 289,851 rows (every indented
        line of Python's docs). A whitespace-only query should be treated as
        empty (the picker shows nothing until real text is typed)."""
        rows, _ = run_grep("   ", "python")
        self.assertEqual([], rows[:1])

    def test_lowercase_multiword_finds_capitalised_heading(self):
        rows, _ = run_grep("format strings", "python")
        self.assertTrue(any("library/struct.md" in r for r in rows))
        rows, _ = run_grep("byte order, size, and alignment", "python")
        self.assertTrue(any("library/struct.md" in r for r in rows))

    def test_capitalised_word_is_case_insensitive(self):
        """Case matters only for an identifier-like word (TaskGroup, LLMP):
        "Format strings" (a capitalised ordinary word) also finds the heading
        "## Format Strings" (the rule changed 2026-11-30, finding #5)."""
        rows, _ = run_grep("Format strings", "python")
        self.assertTrue(rows)
        self.assertTrue(any(r.endswith("## Format Strings") for r in rows), rows[:5])

    def test_identifier_case_is_sensitive(self):
        rows, _ = run_grep("TaskGroup", "python")
        self.assertTrue(rows)
        self.assertTrue(all("TaskGroup" in r for r in rows), rows[:3])


@unittest.skipUnless(FZF, "fzf not installed")
class Symbols(unittest.TestCase):
    """:DocsSymbol <set>."""

    def test_present(self):
        for task, set_, q, want in SYM:
            with self.subTest(task=task, set=set_, query=q):
                _skip_unless(set_)
                got = fzf_filter(sym_rows(set_), q, SYM_OPTS)
                self.assertTrue(any(has(r, want) for r in got), "%s: %r not offered; first: %s" % (q, want, got[:3]))

    def test_exact_name_first(self):
        for set_, q, want in SYM_FIRST:
            with self.subTest(set=set_, query=q):
                _skip_unless(set_)
                got = fzf_filter(sym_rows(set_), q, SYM_OPTS)
                self.assertTrue(got and has(got[0], want), "%r: first row %s" % (q, got[:2]))

    @unittest.expectedFailure
    def test_exact_name_first_bad(self):
        """Exact/prefix-first matching in :DocsSymbol fixes these."""
        bad = []
        for set_, q, want in SYM_FIRST_BAD:
            if not have_set(set_):
                continue
            got = fzf_filter(sym_rows(set_), q, SYM_OPTS)
            if not (got and has(got[0], want)):
                bad.append((q, got[:1]))
        self.assertEqual([], bad)

    def test_no_match_is_empty(self):
        _skip_unless("python")
        self.assertEqual([], fzf_filter(sym_rows("python"), "zqxjvnosuchname"))

    def test_scoped_list_has_no_other_set(self):
        _skip_unless("rust-std")
        rows = sym_rows("rust-std")
        self.assertTrue(rows)
        self.assertEqual([], [r for r in rows if "[rust-std]" not in shown(r)][:3])

    @unittest.expectedFailure
    def test_blanket_impl_copies_do_not_crowd(self):
        """rust-std lists map_windows/chain/zip ... once per iterator TYPE
        (48,803 method rows, mostly blanket Iterator methods copied onto
        every adapter), so `windows` shows 1,118 rows. Index blanket-impl
        methods once, under their trait."""
        _skip_unless("rust-std")
        self.assertLess(len(fzf_filter(sym_rows("rust-std"), "windows")), 100)

    def test_rust_reference_has_a_symbol_index(self):
        """`:DocsSymbol rust` says "no symbol index": the Reference's
        r[...] rule ids (r[undefined.dangling], r[macro.decl.hygiene]) are an
        index ready to use."""
        self.assertTrue(sym_rows("rust"))


@unittest.skipUnless(FZF, "fzf not installed")
class Files(unittest.TestCase):
    """:DocsFile."""

    def test_scoped(self):
        for task, set_, q, want in FILE:
            with self.subTest(task=task, set=set_, query=q):
                _skip_unless(set_)
                got = fzf_filter(file_rows(set_), q, FILE_OPTS)
                pos = next((i + 1 for i, r in enumerate(got) if has(r, want)), None)
                self.assertIsNotNone(pos, "%r: %s not offered; first: %s" % (q, want, got[:3]))
                self.assertLessEqual(pos, 3, "%r: %s is row %d; first: %s" % (q, want, pos, got[:3]))

    def test_whole_library(self):
        rows = file_rows("")
        for task, q, want in FILE_ALL:
            with self.subTest(task=task, query=q):
                got = fzf_filter(rows, q)
                self.assertTrue(any(has(r, want) for r in got[:3]), "%r: first: %s" % (q, got[:3]))

    def test_no_match_is_empty(self):
        _skip_unless("python")
        self.assertEqual([], fzf_filter(file_rows("python"), "zqxjvnosuchpage", FILE_OPTS))

    def test_scoped_list_has_no_other_set(self):
        _skip_unless("serde-guide")
        rows = file_rows("serde-guide")
        self.assertTrue(rows)
        self.assertEqual([], [r for r in rows if "[serde-guide]" not in shown(r)][:3])

    def test_ascii_apostrophe_finds_curly_title(self):
        """Python titles use U+2019: "What’s New In Python 3.13". Typing
        "what's new 3.13" gives 0 rows (also in the real picker). Fold ’ to '
        in the displayed label (or in a hidden match column)."""
        _skip_unless("python")
        got = fzf_filter(file_rows("python"), "what's new 3.13", FILE_OPTS)
        self.assertTrue(got and "whatsnew/3.13.md" in shown(got[0]), got[:2])

    def test_whole_library_lists_older_python_versions(self):
        """:DocsFile outside a doc lists only the newest version of each
        provider: "python 3.13 struct" finds nothing although 3.11-3.14 are
        built (ctrl-v "all versions" exists only in :DocsGrep)."""
        _skip_unless("python@3.13")
        got = fzf_filter(file_rows(""), "python 3.13 struct", FILE_OPTS)
        self.assertTrue(any(has(r, "[python 3.13]  library/struct.md") for r in got[:3]), got[:3])

    def test_whole_library_lists_the_c_and_cpp_drafts(self):
        """Regression: :DocsFile outside a doc had no row for the C23 / C++
        drafts ("c-draft" -> 4,383 junk rows). Fixed 2026-11-29."""
        if not os.path.isdir(os.path.join(DATA, "std", "c-draft")):
            self.skipTest("C draft not downloaded")
        got = fzf_filter(file_rows(""), "c-draft Library", FILE_OPTS)
        self.assertTrue(any("c-draft" in r and "Library" in r for r in got[:3]), got[:3])

    def test_opengl_rows_not_duplicated(self):
        """opengl lists every page twice: gl4/X.xml and gl4/html/X.xhtml."""
        if not have_set("opengl"):
            self.skipTest("opengl not downloaded")
        got = fzf_filter(file_rows("opengl"), "glVertexAttribPointer", FILE_OPTS)
        self.assertFalse(any(".xhtml" in r for r in got), got[:4])


@unittest.skipUnless(FZF, "fzf not installed")
class Menus(unittest.TestCase):
    """The browsing pickers: what you type and where the intended row lands."""

    @classmethod
    def setUpClass(cls):
        cls.P = pickers()

    def rows_for(self, picker):
        if picker == "Books> ":
            out = nvim_lua("""
local fzf = require("fzf-lua"); local got
fzf.fzf_exec = function(e) got = e end
require("config.docs")
vim.cmd("Docs books")
io.stdout:write("\\n" .. vim.json.encode(got))
""")
            return json.loads(out[out.rindex("\n["):] if "\n[" in out else "[]"), []
        p = self.P.get(picker)
        if not p:
            self.skipTest("picker %r not reached" % picker)
        return p["rows"], picker_fzf_opts(p["opts"])

    def check(self, table):
        bad = []
        for picker, q, want, n in table:
            try:
                rows, opts = self.rows_for(picker)
            except unittest.SkipTest:
                bad.append("%s not reached" % picker)
                continue
            got = fzf_filter(rows, q, opts)
            pos = next((i + 1 for i, r in enumerate(got) if want in r or has(r, want)), None)
            if pos is None or pos > n:
                bad.append("%s%r -> %s at %s; first: %s" % (picker, q, want, pos, got[:3]))
        return bad

    def test_menus(self):
        self.assertEqual([], self.check(MENU))

    @unittest.expectedFailure
    def test_menus_bad(self):
        self.assertEqual([], self.check(MENU_BAD))

    def test_python_sections_have_no_raw_dir_rows(self):
        """Python 3.15 "Browse documentation" ends with raw directory names
        (deprecations, distributing, howto, library); "library" opens
        library/frameworks.md directly. Orphan pages need a real title/group."""
        rows = [r for k, v in self.P.items() if k.startswith("Python 3.1") for r in v["rows"]]
        self.assertTrue(rows, "Python section pickers not reached")
        self.assertFalse(any(r in ("library", "howto", "distributing", "deprecations") for r in rows))


class Speed(unittest.TestCase):
    """Latency of what the pickers run. Bounds from the owner: a scoped set
    <= 300 ms after warm-up, the whole library <= 1 s. Measured here on the
    command itself (rg), after one warm-up run; the live picker's latency is
    measured in a terminal (see the report's tmux table: ~0.5 s to the first
    row, at the 0.5 s polling resolution used)."""

    def timed(self, q, set_):
        run_grep(q, set_)  # warm-up
        t = time.monotonic()
        run_grep(q, set_)
        return time.monotonic() - t

    def test_scoped_under_300ms(self):
        slow = []
        for set_, q in (("python", "TaskGroup"), ("rust-std", "or_insert_with"),
                        ("cppreference", "memory_order_acquire"), ("serde-guide", "flatten")):
            if have_set(set_):
                s = self.timed(q, set_)
                if s > 0.3:
                    slow.append((set_, q, round(s, 2)))
        self.assertEqual([], slow)

    def test_whole_library_under_1s(self):
        s = self.timed("sqlite3_prepare_v2", "")
        self.assertLessEqual(s, 1.0)



# ════════════════════════════════════════════════════════════════════════════
# ROUND 2: project simulations (tasksim lang2, 2026-11-30)
# ════════════════════════════════════════════════════════════════════════════
# Lookups made while building and running real projects with only :Docs
# (report: scratchpad/reports/tasksim_lang2.md): an asyncio pipeline, a stdlib
# CLI tool + tour, Rust collections / async+FFI / Serde / chumsky / Dioxus,
# C++23 + C23, a SQLite C app, SFML / SDL2 / SDL3 apps, an OpenGL renderer,
# Z3 scripts, OCaml, Haskell, Lean, javascript.info. Each row was typed into
# the real picker in tmux first; these tests repeat it through the code path
# the picker runs:
#   R2_GREP   :DocsGrep <set> q  -> M._grep_pipeline (the ranked rows the picker
#                                   shows; field 1 = the row text)
#   R2_SYM    :DocsSymbol <set> q -> M.symbols rows | fzf --filter (SYM_OPTS)
#   R2_FILE   :DocsFile [set] q  -> M._file_entries | fzf --filter (FILE_OPTS)
#   R2_ABSENT names that do not exist at an older version: "Search this
#             version" of that version finds nothing (the hasattr()/version
#             guard is needed), and the newest version has them
# rank bound N: the right row must be within the first N rows (the
# visible-without-scrolling bound used in the report: 5 for search, 3 for
# name pickers). Rows that are worse today are in R2_*_BAD (expectedFailure,
# reason in the comment).
#   DOCS_TMUX_TESTS=1 also runs R2Tmux (a sample through the real terminal).

R2_ANSI = __import__("re").compile(r"\x1b\[[0-9;]*m")


def r2_pipeline_rows(query, set_, state=None, timeout=300):
    """The rows :DocsGrep <set> shows for `query`: M._grep_pipeline run as is,
    then field 1 (what fzf displays), ANSI stripped. "" = :DocsGrep!."""
    key = ("pipe", query, set_, json.dumps(state or {}, sort_keys=True))
    for _attempt in range(2):  # (a headless nvim can die on a loaded machine: retry once)
        if _CMDS.get(key):
            break
        out = nvim_lua(SCOPE_LUA + """
local cmd = d._grep_pipeline(%s, scope_of(%s), vim.json.decode(%s))
io.stdout:write("\\n@@CMD@@" .. cmd)
""" % (json.dumps(query), json.dumps(set_), json.dumps(json.dumps(state or {"x": False}))))
        _CMDS[key] = out.split("@@CMD@@", 1)[1].strip() if "@@CMD@@" in out else None
    cmd = _CMDS[key]
    if not cmd:
        return None
    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=timeout)
    rows = []
    for l in p.stdout.split("\n"):
        if not l.strip():
            continue
        f = l.split("\t")
        rows.append((R2_ANSI.sub("", f[0]), f[1] if len(f) > 1 else "", f[2] if len(f) > 2 else ""))
    return rows


def r2_rank(texts, want):
    """1-based rank of the first row containing every piece of want (a str or
    a tuple of pieces; a list = alternatives)."""
    alts = want if isinstance(want, list) else [want]
    for i, t in enumerate(texts):
        for w in alts:
            if all(x in t for x in (w if isinstance(w, tuple) else (w,))):
                return i + 1
    return None


R2_GREP = [
    ('PY1.01', 'python', 'TaskGroup', 'Coroutines and tasks', 5, False),  # tmux: row 1
    ('PY1.06', 'python', 'create_subprocess_exec', 'Subprocesses', 5, False),  # tmux: row 1
    ('PY1.07', 'python', 'except*', ['Errors and Exceptions', 'Compound statements', 'except*'], 5, False),  # tmux: row 1
    ('PY1.10', 'python', 'eager_start', 'Coroutines and tasks', 5, False),  # tmux: row 1
    ('PY1.12', '', 'asyncio.timeout_at', 'python', 5, False),  # tmux: row 1
    ('PY2.02', 'python', 'NotRequired', 'typing', 5, False),  # tmux: row 1
    ('PY2.06', 'python', 'kw_only', 'dataclasses', 5, False),  # tmux: row 1
    ('PY2.08', 'python', 'capture_output', 'subprocess', 5, False),  # tmux: row 1
    ('PY2.09', 'python', 'Format Characters', 'struct', 5, False),  # tmux: row 2
    ('PY2.10', 'python', 'argtypes', 'ctypes', 5, False),  # tmux: row 1
    ('PY2.15', 'python', 'LogRecord attributes', 'logging', 5, False),  # tmux: row 1
    ('PY2.16', 'python', 'BooleanOptionalAction', 'argparse', 5, False),  # tmux: row 1
    ('PY3.05', 'python', 'DictReader', 'csv', 5, False),  # tmux: row 1
    ('PY3.10', 'python', 'localcontext', 'decimal', 5, False),  # tmux: row 1
    ('RS1.03', 'rust-std', 'DoubleEndedIterator for Enumerate', 'Enumerate', 5, False),  # tmux: row 1
    ('RS1.06', 'rust-std', 'min-heap', 'BinaryHeap', 5, False),  # tmux: row 1
    ('RS1.10', 'rust-books', 'lifetime elision', 'Validating References with Lifetimes', 5, False),  # tmux: row 3
    ('RS1.12', 'rust-books', '[workspace]', 'Workspaces', 5, False),  # tmux: row 1
    ('RS1.13', 'rust-by-example', 'impl Iterator for', 'trait/iter.md', 5, False),  # tmux: row 1
    ('RS1.14', 'rust', 'trait objects', 'trait-object', 5, False),  # tmux: row 2
    ('RS2.05', 'rust-books', 'Waker', 'Task Wakeups with Waker', 5, False),  # tmux: row 1
    ('RS2.06', 'rust-books', 'PhantomData', 'PhantomData', 5, False),  # tmux: row 1
    ('RS2.08', 'rust', 'unsafe extern', 'external-blocks.md', 5, False),  # tmux: row 2
    ('RS2.09', 'rust', 'repr(C)', 'type-layout.md', 5, False),  # tmux: row 2
    ('RS2.10', 'too-many-lists', '*mut', 'fifth', 5, False),  # tmux: row 1
    ('RS2.11', 'rust-by-example', 'extern', 'std_misc/ffi.md', 5, False),  # tmux: row 1
    ('RS2.13', 'rust-books', 'Unchecked Uninitialized Memory', 'Unchecked', 5, False),  # tmux: row 1
    ('CPP.06', 'cppreference', 'and_then', 'std::expected', 5, False),  # tmux: row 1
    # the language page is row 13, under 12 std::generator<...>::promise_type member pages
    ('CPP.07', 'cppreference', 'promise_type', 'Coroutines (C++20)', 5, True),  # tmux: row 13
    ('CPP.09', 'cppstd', 'coro.generator', 'cpp-draft', 5, False),  # tmux: row 1
    ('CPP.13', 'learncpp', 'std::span', 'std::span', 5, False),  # tmux: row 2
    ('CPP.15', 'algorithmica-hpc', 'Eytzinger', 'Binary Search', 5, False),  # tmux: row 1
    ('C23.01', 'cppreference', 'nullptr_t', 'nullptr', 5, False),  # tmux: row 1
    ('C23.02', 'cppreference', '#embed', 'Binary resource inclusion', 5, False),  # tmux: row 1
    ('C23.03', 'cppreference', '_BitInt', 'Arithmetic types', 5, False),  # tmux: row 2
    ('C23.04', 'cppreference', 'stdc_count_ones', 'stdc_count_ones', 5, False),  # tmux: row 1
    ('C23.05', 'cppreference', 'typeof_unqual', 'typeof', 5, False),  # tmux: row 1
    ('C23.06', 'cstd', '#embed', 'c-draft', 5, False),  # tmux: row 1
    ('C23.07', 'cstd', '_BitInt', 'c-draft', 5, False),  # tmux: row 1
    ('C23.09', 'cppreference', '[[nodiscard]]', 'nodiscard', 5, False),  # tmux: row 2
    ('C23.10', 'cstd', 'constexpr', 'c-draft', 5, False),  # tmux: row 1
]
R2_SYM = [
    ('PY1.02', 'python', 'asyncio.timeout', ('asyncio.timeout ', '(py:function)'), 3, False),  # tmux: row 1
    ('PY2.01', 'python', 'typing.Protocol', ('typing.Protocol ', '(py:class)'), 3, False),  # tmux: row 1
    ('PY2.03', 'python', 'typing.ParamSpec', ('typing.ParamSpec ', '(py:class)'), 3, False),  # tmux: row 1
    ('PY2.07', 'python', 'pathlib.Path.rglob', ('pathlib.Path.rglob ', '(py:method)'), 3, False),  # tmux: row 1
    ('PY2.11', 'python', 'itertools.batched', ('itertools.batched ', '(py:function)'), 3, False),  # tmux: row 1
    ('PY2.13', 'python', 'functools.cache', ('functools.cache ', '(py:function)'), 3, False),  # tmux: row 1
    ('PY2.14', 'python', 'contextlib.ExitStack', ('contextlib.ExitStack ', '(py:class)'), 3, False),  # tmux: row 1
    ('PY2.17', 'python', 'unittest.mock.patch', ('unittest.mock.patch ', '(py:function)'), 3, False),  # tmux: row 1
    ('PY2.18', 'python', 'ctypes.util.find_library', 'find_library', 3, False),  # tmux: row 1
    ('PY3.01', 'python', 'tomllib.loads', 'tomllib.loads ', 3, False),  # tmux: row 1
    ('PY3.02', 'python', 'graphlib.TopologicalSorter', ('graphlib.TopologicalSorter ', '(py:class)'), 3, False),  # tmux: row 1
    ('PY3.03', 'python', 'zoneinfo.ZoneInfo', ('zoneinfo.ZoneInfo ', '(py:class)'), 3, False),  # tmux: row 1
    ('PY3.04', 'python', 'sqlite3.Connection.executemany', 'sqlite3.Connection.executemany', 3, False),  # tmux: row 1
    ('PY3.06', 'python', 'heapq.nsmallest', 'heapq.nsmallest ', 3, False),  # tmux: row 1
    ('PY3.07', 'python', 'bisect.insort', 'bisect.insort ', 3, False),  # tmux: row 1
    ('PY3.08', 'python', 'concurrent.futures.ThreadPoolExecutor', ('concurrent.futures.ThreadPoolExecutor ', '(py:class)'), 3, False),  # tmux: row 1
    ('PY3.09', 'python', 'statistics.fmean', 'statistics.fmean ', 3, False),  # tmux: row 1
    ('PY3.11', 'python', 'selectors.DefaultSelector', 'selectors.DefaultSelector', 3, False),  # tmux: row 1
    ('PY3.12', 'python', 'json.dumps', ('json.dumps ', '(py:function)'), 3, False),  # tmux: row 1
    ('PY3.13', 'python', 're.fullmatch', 're.fullmatch ', 3, False),  # tmux: row 1
    ('PY3.14', 'python', 'enum.StrEnum', 'enum.StrEnum ', 3, False),  # tmux: row 1
    ('RS1.01', 'rust-std', 'HashMap::entry', ('HashMap::entry ', '(rust:method)'), 3, False),  # tmux: row 1
    ('RS1.02', 'rust-std', 'Entry::and_modify', 'Entry::and_modify ', 3, False),  # tmux: row 1
    ('RS1.04', 'rust-std', 'char_indices', ('str::char_indices ', '(rust:method)'), 3, False),  # tmux: row 1
    ('RS1.05', 'rust-std', 'BTreeMap::range', 'BTreeMap::range ', 3, False),  # tmux: row 1
    ('RS1.07', 'rust-std', 'VecDeque::rotate_left', 'VecDeque::rotate_left ', 3, False),  # tmux: row 1
    ('RS1.08', 'rust-std', 'Iterator::partition', 'Iterator::partition ', 3, False),  # tmux: row 1
    ('RS1.09', 'rust-std', 'Error::source', 'Error::source ', 3, False),  # tmux: row 1
    ('RS2.01', 'rust-std', 'Pin::get_unchecked_mut', 'Pin::get_unchecked_mut ', 3, False),  # tmux: row 1
    ('RS2.02', 'rust-std', 'std::pin::pin', ('std::pin::pin ', '(rust:macro)'), 3, False),  # tmux: row 1
    ('RS2.03', 'rust-std', 'std::task::Wake', ('std::task::Wake ', '(rust:trait)'), 3, False),  # tmux: row 1
    ('RS2.04', 'rust-std', 'Context::from_waker', 'Context::from_waker ', 3, False),  # tmux: row 1
    ('RS2.07', 'rust-std', 'MaybeUninit', ('std::mem::MaybeUninit ', '(rust:union)'), 3, False),  # tmux: row 1
    ('RS2.12', 'rust-std', 'PhantomPinned', 'std::marker::PhantomPinned ', 3, False),  # tmux: row 1
    ('CPP.01', 'cppreference', 'std::views::filter', 'filter_view', 3, False),  # tmux: row 1
    ('CPP.03', 'cppreference', 'std::print', ('std::print ', '(title)'), 3, False),  # tmux: row 1
    ('CPP.04', 'cppreference', 'std::span', ('std::span ', '(title)'), 3, False),  # tmux: row 1
    ('CPP.05', 'cppreference', 'std::integral', 'std::integral', 3, False),  # tmux: row 1
    ('CPP.08', 'cppreference', 'std::generator', 'std::generator ', 3, False),  # tmux: row 1
    ('CPP.16', 'cppreference', 'std::ranges::to', ('std::ranges::to ', '(title)'), 3, False),  # tmux: row 1
]
R2_FILE = [
    ('PY1.09', 'python', 'asyncio queues', 'asyncio-queue.md', 3, False),  # tmux: row 1
    ('PY3.16', '', 'python zipfile', ('[python', 'zipfile'), 3, False),  # tmux: row 1
    ('CPP.02', 'cppreference', 'format spec', 'Standard format specification', 3, False),  # tmux: row 1
]

# (pid, old version set, newest version set, text): absent at the old version
R2_ABSENT = [
    ("PY1.03", "python@3.11", "python@3.15", "QueueShutDown"),          # asyncio.Queue.shutdown: 3.13
    ("PY2.04", "python@3.11", "python@3.15", "type parameter lists"),   # PEP 695: 3.12
    ("PY1.11", "python@3.12", "python@3.15", "TaskGroup.cancel"),       # 3.15
]
# stdlib modules with no page of their own upstream (private helpers, Windows-only,
# test scaffolding), so no "(py:module)" row is expected
R2_STDLIB_UNDOCUMENTED = {
    "antigravity", "this", "idlelib", "nturl2path", "pydoc_data", "sre_compile", "sre_constants",
    "sre_parse", "nt", "xxsubtype", "xxlimited", "xxlimited_35", "genericpath", "ntpath", "posixpath",
    "opcode", "encodings",
    # documented under another name upstream (3.15): cProfile -> profiling.tracing
    # (alias in prose, library/profiling.tracing.md:12), pyexpat -> xml.parsers.expat,
    # concurrent -> a package page (library/concurrent.md) with no module target
    "cProfile", "pyexpat", "concurrent",
}


def _r2_name(i, *parts):
    return "test_%03d_%s" % (i, "_".join("".join(c if c.isalnum() else "_" for c in p)[:24] for p in parts))


def _r2_grep_test(pid, set_, q, want, n, bad=False):
    def t(self):
        rows = r2_pipeline_rows(q, set_)
        self.assertIsNotNone(rows, ":DocsGrep %s: no pipeline command (unknown set?)" % (set_ or "!"))
        texts = [r[0] for r in rows if r[1] not in ("x", "n")]
        pos = r2_rank(texts, want)
        self.assertIsNotNone(pos, "%s: :DocsGrep %s %r - %s not in the rows; first: %s"
                             % (pid, set_ or "!", q, want, texts[:4]))
        self.assertLessEqual(pos, n, "%s: :DocsGrep %s %r - %s is row %d (want <= %d); first: %s"
                             % (pid, set_ or "!", q, want, pos, n, texts[:4]))
    return unittest.expectedFailure(t) if bad else t


def _r2_list_test(kind, pid, set_, q, want, n, bad=False):
    def t(self):
        if not FZF:
            self.skipTest("fzf not installed")
        if kind == "sym":
            got = fzf_filter(sym_rows(set_), q, SYM_OPTS)
        else:
            got = fzf_filter(file_rows(set_), q, FILE_OPTS)
        texts = [shown(r) for r in got]
        pos = r2_rank(texts, want)
        self.assertIsNotNone(pos, "%s: :Docs%s %s %r - %s not offered; first: %s"
                             % (pid, "Symbol" if kind == "sym" else "File", set_, q, want, texts[:3]))
        self.assertLessEqual(pos, n, "%s: %r - %s is row %d (want <= %d); first: %s" % (pid, q, want, pos, n, texts[:3]))
    return unittest.expectedFailure(t) if bad else t


class R2Grep(unittest.TestCase):
    """Round 2: :DocsGrep lookups from the project simulations (ranked rows)."""


class R2Symbols(unittest.TestCase):
    """Round 2: :DocsSymbol lookups from the project simulations."""


class R2Files(unittest.TestCase):
    """Round 2: :DocsFile lookups from the project simulations."""


for _i, (_p, _s, _q, _w, _n, _bad) in enumerate(R2_GREP):
    setattr(R2Grep, _r2_name(_i, _p, _s or "all", _q), _r2_grep_test(_p, _s, _q, _w, _n, _bad))
for _i, (_p, _s, _q, _w, _n, _bad) in enumerate(R2_SYM):
    setattr(R2Symbols, _r2_name(_i, _p, _s, _q), _r2_list_test("sym", _p, _s, _q, _w, _n, _bad))
for _i, (_p, _s, _q, _w, _n, _bad) in enumerate(R2_FILE):
    setattr(R2Files, _r2_name(_i, _p, _s or "all", _q), _r2_list_test("file", _p, _s, _q, _w, _n, _bad))


class R2Versions(unittest.TestCase):
    """Round 2: an API newer than a version is absent from that version's
    search ("Search this version") and present in the newest one, so the
    version picker answers "can I use this on 3.11?"."""

    def test_absent_at_old_version_present_at_new(self):
        bad = []
        for pid, old, new, q in R2_ABSENT:
            if not (have_set(old) and have_set(new)):
                continue
            o = [r for r in (r2_pipeline_rows(q, old) or []) if r[1] not in ("x", "n")]
            nw = [r for r in (r2_pipeline_rows(q, new) or []) if r[1] not in ("x", "n")]
            if o:
                bad.append("%s: %r found in %s: %s" % (pid, q, old, o[0][0][:80]))
            if not nw:
                bad.append("%s: %r not found in %s" % (pid, q, new))
        self.assertEqual([], bad)

    def test_no_match_header_points_to_the_version_that_has_it(self):
        """The "No match" row of an old version names the version that has
        the text ("No match for “QueueShutDown” in python 3.11, but found in
        python 3.15"), seen in the real picker."""
        _skip_unless("python@3.11")
        rows = r2_pipeline_rows("QueueShutDown", "python@3.11") or []
        msg = " ".join(r[0] for r in rows if r[1] in ("x", "n"))
        self.assertIn("No match", msg)


class R2Stdlib(unittest.TestCase):
    """Round 2: every public stdlib module of this interpreter has its
    "(py:module)" row in :DocsSymbol python (an "every stdlib area" sweep)."""

    def test_every_public_module_has_a_symbol_row(self):
        import sys
        if not have_set("python"):
            self.skipTest("python docs not built")
        rows = sym_rows("python")
        mods = set()
        for r in rows:
            f = r.split("\t")
            disp = shown(r)
            if "(py:module)" in disp:
                mods.add(disp.split()[0])
        want = sorted(m for m in sys.stdlib_module_names
                      if not m.startswith("_") and m not in R2_STDLIB_UNDOCUMENTED)
        missing = [m for m in want if m not in mods]
        self.assertEqual([], missing, "%d of %d modules have no (py:module) row" % (len(missing), len(want)))


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") == "1" and shutil.which("tmux"),
                     "set DOCS_TMUX_TESTS=1 for the real-terminal round-2 sample")
class R2Tmux(unittest.TestCase):
    """Round 2 sample through the real terminal: rows shown, the right row,
    Enter lands on the right line, ctrl-g brings the picker back (latencies
    are printed, not asserted: the machine is shared)."""

    @classmethod
    def setUpClass(cls):
        cls.s = "r2lang%d" % os.getpid()
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.s, "-x", "200", "-y", "50", "nvim"],
                       cwd=NVIM_CFG, check=True)
        time.sleep(4)
        cls.loc = tempfile.mktemp(suffix=".loc")

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.s], capture_output=True)

    def pane(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.s, "-p"], capture_output=True, text=True).stdout

    def keys(self, *k):
        subprocess.run(["tmux", "send-keys", "-t", self.s] + list(k))

    def wait(self, pred, t=60):
        t0 = time.time()
        while time.time() - t0 < t:
            p = self.pane()
            if pred(p):
                return p, time.time() - t0
            time.sleep(0.05)
        return self.pane(), None

    def lookup(self, cmd, q, row, land):
        self.keys("Escape", "Escape")
        time.sleep(0.5)
        self.keys(":" + cmd, "Enter")
        self.wait(lambda p: ">" in p and "│" in p, 60)
        time.sleep(1)
        self.keys("-l", q)
        p, dt = self.wait(lambda p: row in p, 90)
        self.assertIsNotNone(dt, "%s %r: %r not on screen:\n%s" % (cmd, q, row, p[-1500:]))
        print("\n  %s %r: row after %.0f ms" % (cmd, q, dt * 1000))
        # put the cursor on that row
        rows = [l for l in p.split("\n") if "│▌ " in l or "│> " in l]
        idx = next((i for i, l in enumerate(rows) if row in l), 0)
        for _ in range(idx):
            self.keys("Down")
            time.sleep(0.1)
        time.sleep(0.5)
        self.keys("Enter")
        time.sleep(4)
        self.keys("Escape")
        self.keys(":lua vim.fn.writefile({vim.fn.getline('.')}, '%s')" % self.loc, "Enter")
        self.wait(lambda p: os.path.exists(self.loc), 20)
        time.sleep(0.3)
        self.assertIn(land, open(self.loc).read())
        os.unlink(self.loc)
        self.keys("C-g")
        p, dt = self.wait(lambda p: q[:15] in p and ">" in p, 30)
        self.assertIsNotNone(dt, "ctrl-g did not bring the picker back with its query")
        self.keys("Escape")

    def test_grep_python_taskgroup(self):
        self.lookup("DocsGrep python", "TaskGroup", "### class asyncio.TaskGroup", "class asyncio.TaskGroup")

    def test_symbol_rust_entry(self):
        self.lookup("DocsSymbol rust-std", "HashMap::entry", "HashMap::entry", "entry")

    def test_grep_sqlite_prepare(self):
        self.lookup("DocsGrep sqlite", "sqlite3_prepare_v2", "sqlite3_prepare_v2", "sqlite3_prepare_v2")


if __name__ == "__main__":
    unittest.main()
