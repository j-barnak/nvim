# JavaScript API

## Getting started

To be more productive, we highly recommend using our **[TypeScript](https://www.typescriptlang.org/)** bindings. This means you get code completion, type checking, inline docs, refactoring tools, etc.

Here’s a short teaser video showing the editor experience:

[![Frida TypeScript demo](https://i.ytimg.com/vi/9cr4gOPFN4o/sddefault.jpg)](https://youtu.be/9cr4gOPFN4o)

Clone **[this repo](https://github.com/oleavr/frida-agent-example)** to get started.

## Table of contents

1.  **Runtime information**
    1.  [Frida](#frida)
    2.  [Script](#script)
2.  **Process, Thread, Module and Memory**
    1.  [Thread](#thread)
    2.  [Process](#process)
    3.  [Module](#module)
    4.  [ModuleMap](#modulemap)
    5.  [Memory](#memory)
    6.  [MemoryAccessMonitor](#memoryaccessmonitor)
    7.  [CModule](#cmodule)
    8.  [RustModule](#rustmodule)
    9.  [ApiResolver](#apiresolver)
    10. [DebugSymbol](#debugsymbol)
    11. [Kernel](#kernel)
3.  **Data Types, Function and Callback**
    1.  [Int64](#int64)
    2.  [UInt64](#uint64)
    3.  [NativePointer](#nativepointer)
    4.  [ArrayBuffer](#arraybuffer)
    5.  [NativeFunction](#nativefunction)
    6.  [NativeCallback](#nativecallback)
    7.  [SystemFunction](#systemfunction)
4.  **Network**
    1.  [Socket](#socket)
    2.  [SocketListener](#socketlistener)
    3.  [SocketConnection](#socketconnection)
5.  **File and Stream**
    1.  [File](#file)
    2.  [IOStream](#iostream)
    3.  [InputStream](#inputstream)
    4.  [OutputStream](#outputstream)
    5.  [UnixInputStream](#unixinputstream)
    6.  [UnixOutputStream](#unixoutputstream)
    7.  [Win32InputStream](#win32inputstream)
    8.  [Win32OutputStream](#win32outputstream)
6.  **Database**
    1.  [SqliteDatabase](#sqlitedatabase)
    2.  [SqliteStatement](#sqlitestatement)
7.  **Instrumentation**
    1.  [Interceptor](#interceptor)
    2.  [Stalker](#stalker)
    3.  [ObjC](#objc)
    4.  [Java](#java)
8.  **CPU Instruction**
    1.  [Instruction](#instruction)
    2.  [ControlFlowGraph](#controlflowgraph)
    3.  [X86Writer](#x86writer)
    4.  [X86Relocator](#x86relocator)
    5.  [x86 enum types](#x86-enum-types)
    6.  [ArmWriter](#armwriter)
    7.  [ArmRelocator](#armrelocator)
    8.  [ThumbWriter](#thumbwriter)
    9.  [ThumbRelocator](#thumbrelocator)
    10. [ARM enum types](#arm-enum-types)
    11. [Arm64Writer](#arm64writer)
    12. [Arm64Relocator](#arm64relocator)
    13. [AArch64 enum types](#aarch64-enum-types)
    14. [MipsWriter](#mipswriter)
    15. [MipsRelocator](#mipsrelocator)
    16. [MIPS enum types](#mips-enum-types)
9.  **Other**
    1.  [Console](#console)
    2.  [Hexdump](#hexdump)
    3.  [Checksum](#checksum)
    4.  [Shorthand](#shorthand)
    5.  [Communication between host and injected process](#communication-between-host-and-injected-process)
    6.  [Timing events](#timing-events)
    7.  [Garbage collection](#garbage-collection)
    8.  [Worker](#worker)
    9.  [Cloak](#cloak)
    10. [Profiler](#profiler)
    11. [Sampler](#sampler)
    12. [CycleSampler](#cycle-sampler)
    13. [BusyCycleSampler](#busy-cycle-sampler)
    14. [WallClockSampler](#wall-clock-sampler)
    15. [UserTimeSampler](#user-time-sampler)
    16. [MallocCountSampler](#malloc-count-sampler)
    17. [CallCountSampler](#call-count-sampler)

------------------------------------------------------------------------

## Runtime information

### Frida

- `Frida.version`: property containing the current Frida version, as a string.

- `Frida.heapSize`: dynamic property containing the current size of Frida’s private heap, shared by all scripts and Frida’s own runtime. This is useful for keeping an eye on how much memory your instrumentation is using out of the total consumed by the hosting process.

### Script

- `Script.runtime`: string property containing the runtime being used. Either `QJS` or `V8`.

- `Script.evaluate(name, source)`: evaluates the given JavaScript string `source` in the global scope, where `name` is a string specifying the script’s name, e.g. `/plugins/tty.js`. The provided name is a UNIX-style virtual filesystem path used in future stack traces.

  Useful for agents that want to support loading user-provided scripts inside their own script. The two benefits over simply using `eval()` is that the script filename can be provided, and source maps are supported — both inline and through [`Script.registerSourceMap()`](#script-registersourcemap).

  Returns the resulting value of the evaluated code.

- `Script.load(name, source)`: compiles and evaluates the given JavaScript string `source` as an ES module, where `name` is a string specifying the module’s name, e.g. `/plugins/screenshot.js`. The provided name is a UNIX-style virtual filesystem path used in future stack traces, and is visible to other modules, which may import it, either statically or dynamically.

  Useful for agents that want to support loading user-provided scripts inside their own script. This API offers the same benefits over `eval()` as [`Script.evaluate()`](#script-evaluate), in addition to encapsulating the user-provided code in its own ES module. This means values may be exported, and subsequently imported by other modules. The parent script may also export values that can be imported from the loaded child script. This requires that the parent uses the new ES module bundle format used by newer versions of frida-compile.

  Returns a *Promise* that resolves to the module’s namespace object.

- `Script.registerSourceMap(name, json)`: registers a source map for the specified script `name`, given as a string with a UNIX-style virtual filesystem path, e.g. `/plugins/screenshot.js`. The source map `json` is a string containing the raw JSON representation of the source map.

  Should ideally be called before the given script gets loaded, so stack traces created during load can make use of the source map.

- `Script.nextTick(func[, ...params])`: runs `func` on the next tick, i.e. when the current native thread exits the JavaScript runtime. Any additional `params` are passed to it.

- `Script.pin()`: temporarily prevents the current script from being unloaded. This is reference-counted, so there must be one matching *unpin()* happening at a later point. Typically used in the callback of *bindWeak()* when you need to schedule cleanup on another thread.

- `Script.unpin()`: reverses a previous *pin()* so the current script may be unloaded.

- `Script.bindWeak(value, fn)`: monitors `value` and calls the `fn` callback as soon as `value` has been garbage-collected, or the script is about to get unloaded. Returns an ID that you can pass to [`Script.unbindWeak()`](#unbindweak) for explicit cleanup.

  This API is useful if you’re building a language-binding, where you need to free native resources when a JS value is no longer needed.

- `Script.unbindWeak(id)`: stops monitoring the value passed to `Script.bindWeak(value, fn)`, and call the `fn` callback immediately.

- `Script.setGlobalAccessHandler(handler | null)`: installs or uninstalls a handler that is used to resolve attempts to access non-existent global variables. Useful for implementing a REPL where unknown identifiers may be fetched lazily from a database.

  The `handler` is an object containing two properties:

  - `enumerate()`: queries which additional globals exist. Must return an array of strings.
  - `get(property)`: retrieves the value for the given property.

### Module

Objects returned by e.g. [`Module.load()`](#module-load) and [`Process.enumerateModules()`](#process-enumeratemodules).

- `name`: canonical module name as a string

- `version`: module version as a string, or `null` if not available

- `base`: base address as a [`NativePointer`](#nativepointer)

- `size`: size in bytes

- `path`: full filesystem path as a string

- `ensureInitialized()`: ensures that the module initializers have been run. This is important during early instrumentation, i.e. run early in the process lifetime, to be able to safely interact with APIs. One such use-case is interacting with **[ObjC](#objc)** classes provided by a given module.

- `enumerateImports()`: enumerates imports of module, returning an array of objects containing the following properties:

  - `type`: string specifying either `function` or `variable`
  - `name`: import name as a string
  - `module`: module name as a string
  - `address`: absolute address as a [`NativePointer`](#nativepointer)
  - `slot`: memory location where the import is stored, as a [`NativePointer`](#nativepointer)

  Only the `name` field is guaranteed to be present for all imports. The platform-specific backend will do its best to resolve the other fields even beyond what the native metadata provides, but there is no guarantee that it will succeed.

- `enumerateExports()`: enumerates exports of module, returning an array of objects containing the following properties:

  - `type`: string specifying either `function` or `variable`
  - `name`: export name as a string
  - `address`: absolute address as a [`NativePointer`](#nativepointer)

- `enumerateSymbols()`: enumerates symbols of module, returning an array of objects containing the following properties:

  - `isGlobal`: boolean specifying whether symbol is globally visible
  - `type`: string specifying one of:
    - unknown
    - section
    - undefined (Mach-O)
    - absolute (Mach-O)
    - prebound-undefined (Mach-O)
    - indirect (Mach-O)
    - object (ELF)
    - function (ELF)
    - file (ELF)
    - common (ELF)
    - tls (ELF)
  - `section`: if present, is an object containing:
    - `id`: string containing section index, segment name (if applicable) and section name – same format as [r2](https://radare.org/r/)’s section IDs
    - `protection`: protection like in [`Process.enumerateRanges()`](#process-enumerateranges)
  - `name`: symbol name as a string
  - `address`: absolute address as a [`NativePointer`](#nativepointer)
  - `size`: if present, a number specifying the symbol’s size in bytes

> [!NOTE] enumerateSymbols() is only available on i/macOS and Linux-based OSes
> We would love to support this on the other platforms too, so if you find this useful and would like to help out, please get in touch. You may also find the **[DebugSymbol](#debugsymbol)** API adequate, depending on your use-case.

### CModule

- `new CModule(code[, symbols, options])`: creates a new C module from the provided `code`, either a string containing the C source code to compile, or an ArrayBuffer containing a precompiled shared library. The C module gets mapped into memory and becomes fully accessible to JavaScript.

  Useful for implementing hot callbacks, e.g. for **[Interceptor](#interceptor)** and **[Stalker](#stalker)**, but also useful when needing to start new threads in order to call functions in a tight loop, e.g. for fuzzing purposes.

  Global functions are automatically exported as **[NativePointer](#nativepointer)** properties named exactly like in the C source code. This means you can pass them to **[Interceptor](#interceptor)** and **[Stalker](#stalker)**, or call them using **[NativePointer](#nativepointer)**.

  In addition to accessing a curated subset of Gum, GLib, and standard C APIs, the code being mapped in can also communicate with JavaScript through the `symbols` exposed to it. This is the optional second argument, an object specifying additional symbol names and their **[NativePointer](#nativepointer)** values, each of which will be plugged in at creation. This may for example be one or more memory blocks allocated using **[Memory.alloc()](#memory-alloc)**, and/or **[NativeCallback](#nativecallback)** values for receiving callbacks from the C module.

  To perform initialization and cleanup, you may define functions with the following names and signatures:

  - `void init (void)`
  - `void finalize (void)`

  Note that all data is read-only, so writable globals should be declared *extern*, allocated using e.g. **[Memory.alloc()](#memory-alloc)**, and passed in as symbols through the constructor’s second argument.

  The optional third argument, `options`, is an object that may be used to specify which toolchain to use, e.g.: `{ toolchain: 'external' }`. Supported values are:

  - `internal`: use TinyCC, which is statically linked into the runtime. Never touches the filesystem and works even in sandboxed processes. The generated code is however not optimized, as TinyCC optimizes for small compiler footprint and short compilation times.
  - `external`: use toolchain provided by the target system, assuming it is accessible to the process we’re executing inside.
  - `any`: same as `internal` if [`Process.arch`](#process-arch) is supported by TinyCC, and `external` otherwise. This is the default behavior if left unspecified.

- `dispose()`: eagerly unmaps the module from memory. Useful for short-lived modules when waiting for a future garbage collection isn’t desirable.

- `builtins`: an object specifying builtins present when constructing a CModule from C source code. This is typically used by a scaffolding tool such as `frida-create` in order to set up a build environment that matches what CModule uses. The exact contents depends on the [`Process.arch`](#process-arch) and Frida version, but may look something like the following:

  ``` plaintext
  {
    defines: {
      'GLIB_SIZEOF_VOID_P': '8',
      'G_GINT16_MODIFIER': '"h"',
      'G_GINT32_MODIFIER': '""',
      'G_GINT64_MODIFIER': '"ll"',
      'G_GSIZE_MODIFIER': '"l"',
      'G_GSSIZE_MODIFIER': '"l"',
      'HAVE_I386': true
    },
    headers: {
      'gum/arch-x86/gumx86writer.h': '…',
      'gum/gumdefs.h': '…',
      'gum/guminterceptor.h': '…',
      'gum/gummemory.h': '…',
      'gum/gummetalarray.h': '…',
      'gum/gummetalhash.h': '…',
      'gum/gummodulemap.h': '…',
      'gum/gumprocess.h': '…',
      'gum/gumspinlock.h': '…',
      'gum/gumstalker.h': '…',
      'glib.h': '…',
      'json-glib/json-glib.h': '…',
      'capstone.h': '…'
    }
  }
  ```

#### Examples

``` js
const cm = new CModule(`
#include <stdio.h>

void hello(void) {
  printf("Hello World from CModule\\n");
}
`);

console.log(JSON.stringify(cm));

const hello = new NativeFunction(cm.hello, 'void', []);
hello();
```

Which you might load using Frida’s REPL:

``` sh
$ frida -p 0 -l example.js
```

(The REPL monitors the file on disk and reloads the script on change.)

You can then type `hello()` in the REPL to call the C function.

For prototyping we recommend using the Frida REPL’s built-in CModule support:

``` sh
$ frida -p 0 -C example.c
```

You may also add `-l example.js` to load some JavaScript next to it. The JavaScript code may use the global variable named `cm` to access the CModule object, but only after [`rpc.exports.init()`](#rpc-exports) has been called, so perform any initialization depending on the CModule there. You may also inject symbols by assigning to the global object named `cs`, but this must be done *before* [`rpc.exports.init()`](#rpc-exports) gets called.

Here’s an example:

![CModule REPL example](https://pbs.twimg.com/media/EEyxQzwXoAAqoAw?format=jpg&name=small)

More details on CModule can be found in the **[Frida 12.7 release notes](https://frida.re/news/2019/09/18/frida-12-7-released/)**.

### Interceptor

- `Interceptor.attach(target, callbacks[, data])`: intercept calls to function at `target`. This is a [`NativePointer`](#nativepointer) specifying the address of the function you would like to intercept calls to. Note that on 32-bit ARM this address must have its least significant bit set to 0 for ARM functions, and 1 for Thumb functions. Frida takes care of this detail for you if you get the address from a Frida API (for example [`Module#getExportByName()`](#module-getexportbyname)).

  The `target` may also be an object with a `target` property containing the address, alongside one or more [instrumentation options](#interceptor-instrumentation-options) that control how the inline hook is set up. The same goes for [`replace()`](#interceptor-replace) and `replaceFast()`.

  The `callbacks` argument is an object containing one or more of:

  - `onEnter(args)`: callback function given one argument `args` that can be used to read or write arguments as an array of [`NativePointer`](#nativepointer) objects. {: #interceptor-onenter}

  - `onLeave(retval)`: callback function given one argument `retval` that is a [`NativePointer`](#nativepointer)-derived object containing the raw return value. You may call `retval.replace(1337)` to replace the return value with the integer `1337`, or `retval.replace(ptr("0x1234"))` to replace with a pointer. Note that this object is recycled across *onLeave* calls, so do not store and use it outside your callback. Make a deep copy if you need to store the contained value, e.g.: `ptr(retval.toString())`.

  In case the hooked function is very hot, `onEnter` and `onLeave` may be [`NativePointer`](#nativepointer) values pointing at native C functions compiled using **[CModule](#cmodule)**. Their signatures are:

  - `void onEnter (GumInvocationContext * ic)`

  - `void onLeave (GumInvocationContext * ic)`

  In such cases, the third optional argument `data` may be a [`NativePointer`](#nativepointer) accessible through `gum_invocation_context_get_listener_function_data()`.

  You may also intercept arbitrary instructions by passing a function instead of the `callbacks` object. This function has the same signature as `onEnter`, but the `args` argument passed to it will only give you sensible values if the intercepted instruction is at the beginning of a function or at a point where registers/stack have not yet deviated from that point.

  Just like above, this function may also be implemented in C by specifying a [`NativePointer`](#nativepointer) instead of a function.

  Returns a listener object that you can call `detach()` on.

  Note that these functions will be invoked with `this` bound to a per-invocation (thread-local) object where you can store arbitrary data, which is useful if you want to read an argument in `onEnter` and act on it in `onLeave`.

  For example:

``` js
const libc = Process.getModuleByName('libc.so');
Interceptor.attach(libc.getExportByName('read'), {
  onEnter(args) {
    this.fileDescriptor = args[0].toInt32();
  },
  onLeave(retval) {
    if (retval.toInt32() > 0) {
      /* do something with this.fileDescriptor */
    }
  }
});
```

- Additionally, the object contains some useful properties:

  - `returnAddress`: return address as a **[NativePointer](#nativepointer)**

  - `context`: object with the keys `pc` and `sp`, which are **[NativePointer](#nativepointer)** objects specifying EIP/RIP/PC and ESP/RSP/SP, respectively, for ia32/x64/arm. Other processor-specific keys are also available, e.g. `eax`, `rax`, `r0`, `x0`, etc. You may also update register values by assigning to these keys.

  - `errno`: (UNIX) current errno value (you may replace it)

  - `lastError`: (Windows) current OS error value (you may replace it)

  - `threadId`: OS thread ID

  - `depth`: call depth of relative to other invocations

  For example:

``` js
Interceptor.attach(Module.getGlobalExportByName('read'), {
  onEnter(args) {
    console.log('Context information:');
    console.log('Context  : ' + JSON.stringify(this.context));
    console.log('Return   : ' + this.returnAddress);
    console.log('ThreadId : ' + this.threadId);
    console.log('Depth    : ' + this.depth);
    console.log('Errornr  : ' + this.err);

    // Save arguments for processing in onLeave.
    this.fd = args[0].toInt32();
    this.buf = args[1];
    this.count = args[2].toInt32();
  },
  onLeave(result) {
    console.log('----------')
    // Show argument 1 (buf), saved during onEnter.
    const numBytes = result.toInt32();
    if (numBytes > 0) {
      console.log(hexdump(this.buf, { length: numBytes, ansi: true }));
    }
    console.log('Result   : ' + numBytes);
  }
})
```

> [!NOTE] Performance considerations
> The callbacks provided have a significant impact on performance. If you only need to inspect arguments but do not care about the return value, or the other way around, make sure you omit the callback that you don't need; i.e. avoid putting your logic in *onEnter* and leaving *onLeave* in there as an empty callback.
>
> On an iPhone 5S the base overhead when providing just *onEnter* might be something like 6 microseconds, and 11 microseconds with both *onEnter* and *onLeave* provided.
>
> Also be careful about intercepting calls to functions that are called a bazillion times per second; while **[send()](#communication-send)** is asynchronous, the total overhead of sending a single message is not optimized for high frequencies, so that means Frida leaves it up to you to batch multiple values into a single **[send()](#communication-send)**-call, based on whether low delay or high throughput is desired.
>
> However when hooking hot functions you may use Interceptor in conjunction with **[CModule](#cmodule)** to implement the callbacks in C.

- `Interceptor.detachAll()`: detach all previously attached callbacks.

- `Interceptor.replace(target, replacement[, data])`: replace function at `target` with implementation at `replacement`. This is typically used if you want to fully or partially replace an existing function’s implementation.

  Use [`NativeCallback`](#nativecallback) to implement a `replacement` in JavaScript.

  In case the replaced function is very hot, you may implement `replacement` in C using **[CModule](#cmodule)**. You may then also specify the third optional argument `data`, which is a [`NativePointer`](#nativepointer) accessible through `gum_invocation_context_get_listener_function_data()`. Use `gum_interceptor_get_current_invocation()` to get hold of the `GumInvocationContext *`.

  Note that `replacement` will be kept alive until [`Interceptor#revert`](#interceptor-revert) is called.

  If you want to chain to the original implementation you can synchronously call `target` through a [`NativeFunction`](#nativefunction) inside your implementation, which will bypass and go directly to the original implementation.

  Here’s an example:

- `new ObjC.Object(handle[, protocol])`: create a JavaScript binding given the existing object at `handle` (a **[NativePointer](#nativepointer)**). You may also specify the `protocol` argument if you’d like to treat `handle` as an object implementing a certain protocol only.

``` js
Interceptor.attach(myFunction.implementation, {
  onEnter(args) {
    // ObjC: args[0] = self, args[1] = selector, args[2-n] = arguments
    const myString = new ObjC.Object(args[2]);
    console.log("String argument: " + myString.toString());
  }
});
```

> This object has some special properties:
>
> - `$kind`: string specifying either `instance`, `class` or `meta-class`
> - `$super`: an **[ObjC.Object](#objc-object)** instance used for chaining up to super-class method implementations
> - `$superClass`: super-class as an **[ObjC.Object](#objc-object)** instance
> - `$class`: class of this object as an **[ObjC.Object](#objc-object)** instance
> - `$className`: string containing the class name of this object
> - `$moduleName`: string containing the module path of this object
> - `$protocols`: object mapping protocol name to [`ObjC.Protocol`](#objc-protocol) instance for each of the protocols that this object conforms to
> - `$methods`: array containing native method names exposed by this object’s class and parent classes
> - `$ownMethods`: array containing native method names exposed by this object’s class, not including parent classes
> - `$ivars`: object mapping each instance variable name to its current value, allowing you to read and write each through access and assignment
>
> There is also an `equals(other)` method for checking whether two instances refer to the same underlying object.
>
> Note that all method wrappers provide a `clone(options)` API to create a new method wrapper with custom **[NativeFunction](#nativefunction)** options.

- `new ObjC.Protocol(handle)`: create a JavaScript binding given the existing protocol at `handle` (a **[NativePointer](#nativepointer)**).

- `new ObjC.Block(target[, options])`: create a JavaScript binding given the existing block at `target` (a **[NativePointer](#nativepointer)**), or, to define a new block, `target` should be an object specifying the type signature and JavaScript function to call whenever the block is invoked. The function is specified with an `implementation` key, and the signature is specified either through a `types` key, or through the `retType` and `argTypes` keys. See [`ObjC.registerClass()`](#objc-registerclass) for details.

  Note that if an existing block lacks signature metadata, you may call `declare(signature)`, where `signature` is an object with either a `types` key, or `retType` and `argTypes` keys, as described above.

  You may also provide an `options` object with the same options as supported by **[NativeFunction](#nativefunction)**, e.g. to pass `traps: 'all'` in order to [`Stalker.follow()`](#stalker-follow) the execution when calling the block.

  The most common use-case is hooking an existing block, which for a block expecting two arguments would look something like:

Sampler that counts the number of calls to functions of your choosing.

- `new CallCountSampler(functions)`: creates a CallCountSampler that samples the number of calls to `functions`, an array of [`NativePointer`](#nativepointer) values specifying the functions to count the number of calls to.
