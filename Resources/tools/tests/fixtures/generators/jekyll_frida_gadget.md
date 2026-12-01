# Gadget

Frida’s Gadget is a shared library meant to be loaded by programs to be instrumented when the [Injected](https://frida.re/docs/modes/#injected) mode of operation isn’t suitable.

This may be done in a variety of ways, for example:

- Modifying the source code of the program
- Patching it or one of its libraries, e.g. by using a tool like [insert_dylib](https://github.com/Tyilo/insert_dylib)
- Using a dynamic linker feature like *LD_PRELOAD* or *DYLD_INSERT_LIBRARIES*

Gadget gets kickstarted as soon as the dynamic linker executes its constructor function.

It supports four different interactions depending on your use-case, where the [Listen](#listen) interaction is the default. You can override this by adding a configuration file. The file should be named exactly like the Gadget binary but with *.config* as its file extension. So for example if you named the binary *FridaGadget.dylib* you would name the config file *FridaGadget.config*.

Note that you can name the Gadget binary whatever you want, which is useful for dodging anti-Frida detection schemes that look for a loaded library with “Frida” in its name.

It’s also worth noting that when using Xcode to add a .config to an iOS app, you might find that it’s inclined to put *FridaGadget.dylib* in a subdirectory named “Frameworks”, and the “.config” in the directory above it – next to the app’s executable and any resource files. Because of this, Gadget will also look for the .config in the parent directory in this case. But only if it’s put in a directory named “Frameworks”.

On Android, the package manager will only copy files from a non-debuggable application’s `/lib` directory if their name matches the following conditions:

- It starts with the prefix `lib`
- It ends with the suffix `.so`
- It’s `gdbserver`

Frida is well aware of this limitation and will accept a config file with those changes. Example:

``` plaintext
lib
└── arm64-v8a
    ├── libgadget.config.so
    ├── libgadget.so
```

For more information, please check [this article](https://lief.quarkslab.com/doc/latest/tutorials/09_frida_lief.html#id9).

The config file should be a UTF-8 encoded text file with a JSON object as its root. It supports four different keys at the root level:

- `interaction`: object describing which interaction to use. It defaults to the [Listen](#listen) interaction.

- `teardown`: string specifying either `minimal` or `full`, stating how much cleanup to perform when the library gets unloaded. The default is `minimal`, which means we don’t shut down internal threads and free allocated memory and OS resources. This is fine if Gadget’s lifetime is linked to the program itself. Specify `full` if you intend to unload it at some point.

- `runtime`: string specifying either `default`, `qjs`, or `v8`, letting you override the default JavaScript runtime used.

- `code_signing`: string specifying either `optional` or `required`, making it possible to run on a jailed iOS device without a debugger attached by setting this to `required`. The default is `optional`, which means Frida will assume that it is possible to modify existing code in memory and run unsigned code, both without getting killed by the kernel. Setting this to `required` also means the Interceptor API is unavailable. So on a jailed iOS device the only way to use the Interceptor API is if a debugger is attached prior to Gadget being loaded. Note that it is sufficient to just launch the app with a debugger, it does not have to remain attached as the relaxed code-signing state is sticky once set.

## Supported interaction types

1.  [Listen](#listen)
2.  [Connect](#connect)
3.  [Script](#script)
4.  [ScriptDirectory](#scriptdirectory)

## Script

Sometimes it is useful to apply some instrumentation in a fully autonomous manner, by just loading a script from the filesystem before the program’s entrypoint is executed.

Here’s the minimal configuration needed:

``` json
{
  "interaction": {
    "type": "script",
    "path": "/home/oleavr/explore.js"
  }
}
```

Where *explore.js* contains the following skeleton:

``` js
rpc.exports = {
  init(stage, parameters) {
    console.log('[init]', stage, JSON.stringify(parameters));

    Interceptor.attach(Module.getGlobalExportByName('open'), {
      onEnter(args) {
        const path = args[0].readUtf8String();
        console.log('open("' + path + '")');
      }
    });
  },
  dispose() {
    console.log('[dispose]');
  }
};
```

> [!NOTE] Using the language bridges
> As of Frida 17.0.0 the language bridges are no longer bundled with the runtime. Scripts that use `Java.perform()` must therefore `import Java from 'frida-java-bridge'` (and likewise for `frida-objc-bridge` and `frida-swift-bridge`), then be processed by a bundler such as [frida-compile](https://frida.re/docs/bridges/).

The [rpc.exports](https://frida.re/docs/javascript-api/#rpc) part is actually optional, and is useful when your script needs to be aware of its lifecycle.

Gadget calls your `init()` method and waits for it to return before letting the program execute its entrypoint. This means you can return a *Promise* if you need to do something asynchronous, e.g. [Socket.connect()](https://frida.re/docs/javascript-api/#socket), and guarantees that you won’t miss any early calls. The first argument, `stage`, is a string specifying either `early` or `late`, useful for knowing if Gadget was just loaded, or the script is being reloaded. More on the latter topic below. The second argument, `parameters`, is the object optionally specified in the configuration file, or an empty object if not. This is useful for parameterising your scripts.

You may also expose a `dispose()` method if you need to perform some explicit cleanup when the script is unloaded. This typically happens because the process exits, the Gadget is unloaded, or your script get unloaded before a new version is loaded from disk.

For debugging you can use *console.log()*, *console.warn()*, and *console.error()*, which will print to *stdout*/*stderr*.

Supported configuration keys are:

- `path`: string specifying the filesystem path to the script to load. May also be a path relative to where the Gadget binary resides. Specifying a relative path on iOS will first look for the script relative to the app’s Documents directory. This means you can use iTunes file sharing to upload an updated version of the script, or update it by vending the whole container through AFC, which is allowed for debuggable apps. This is especially useful together with `"on_change": "reload"`. This key does not have a default value and must be provided.

- `parameters`: object containing arbitrary configuration data that you would like to pass to the `init()` RPC method. Defaults to an empty object.

- `on_change`: string specifying either `ignore` or `reload`, where `ignore` means the script will be loaded exactly once, and `reload` means Gadget will monitor the file and reload the script anytime it changes. The default is `ignore`, but `reload` is highly recommended during development.
