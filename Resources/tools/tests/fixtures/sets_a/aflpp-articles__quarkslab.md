Posted Thu 27 April 2023  
Author [Eric Le Guevel](https://blog.quarkslab.com/author/eric-le-guevel.html)  
Category [Android](https://blog.quarkslab.com/category/android.html)  
Tags [Android](https://blog.quarkslab.com/tag/android.html), [fuzzing](https://blog.quarkslab.com/tag/fuzzing.html), [Frida](https://blog.quarkslab.com/tag/frida.html), [2023](https://blog.quarkslab.com/tag/2023.html)

------------------------------------------------------------------------

This article is about greybox fuzzing of userland targets that can be encountered in Android using AFL++ and its Frida mode. We also discuss how to target JNI functions, to test the native features invoked by Java code.

------------------------------------------------------------------------

## Introduction

We detail here a convenient way to do greybox[^1] fuzzing on native Android binaries. Several approaches exist, mainly:

- fuzz directly on the Android system;
- fuzz by emulating all or part of the Android system.

The method discussed here allows to fuzz directly on the Android device. To do so, the AFL++[^2] fuzzer is chosen. Greybox fuzzing requires binary instrumentation to use coverage and improve the fuzzer's effectiveness. AFL++ offers a [Frida mode](https://github.com/AFLplusplus/AFLplusplus/tree/stable/frida_mode), which makes that possible. It is this mode used/tested in the article.

To download all the code associated with the article:

```
$ git clone git@github.com:quarkslab/android-fuzzing.git
```

First, we will see how to set up a fuzzing solution in the simple case of a standard native function, then, we detail a methodology to fuzz JNI functions in a second time.

## The FuzzMe app

The qb.blogfuzz application used to evaluate the fuzzing solution has a native library whose main function is `fuzzMe`:

```
void fuzzMe(const jbyte *buffer, jsize length) {
  void (*crashMe)() = nullptr;

  if (length < 16)
    return;

    /* Quarksl4bfuzzMe! */
  if (buffer[0] == 'Q')
    if (buffer[1] == 'u')
      if (buffer[2] == 'a')
        if (buffer[3] == 'r')
          if (buffer[4] == 'k')
            if (buffer[5] == 's')
              if (buffer[6] == 'l')
                if (buffer[7] == '4')
                  if (buffer[8] == 'b')
                    if (buffer[9] == 'f')
                      if (buffer[10] == 'u')
                        if (buffer[11] == 'z')
                          if (buffer[12] == 'z')
                            if (buffer[13] == 'M')
                              if (buffer[14] == 'e')
                                if (buffer[15] == '!')
                                  crashMe();
}
```

This function simply evaluates the first 16 bytes of the buffer passed as parameter by using a nested conditional structure, which allows to evaluate if our fuzzer benefits from the coverage feedback:

Here, the configuration of the fuzzer is essentially done in the [afl.js](https://github.com/quarkslab/android-fuzzing/blob/main/native/afl.js) script, which allows us to dynamically configure the entry point of the fuzzer and the elements necessary for the persistence loop:

```
const pStartAddr = DebugSymbol.fromName("fuzz_one_input").address;

// [...]

Afl.setPersistentAddress(pStartAddr);
Afl.setEntryPoint(pStartAddr);
```

It is not necessary to configure explicitly the end address of the persistence loop because by default it corresponds to the return of the `fuzz_one_input` function. Anyway, being able to retrieve elements dynamically is one of the really valuable advantages of the mode.

## Conclusion

This study shows that AFL++ is perfectly suited for greybox fuzzing in Android and that the Frida mode offers a valuable configuration flexibility. This solution allows to fuzz especially JNI functions with relatively little effort.

We also see that the more the target is linked to Java elements, the worse the performance:

| Target                                        | Execution speed |
|-----------------------------------------------|-----------------|
| Standard native function                      | ~10k/sec        |
| Weakly linked JNI function                    | ~9k/sec         |
| Strongly linked JNI function                  | ~5k/sec         |
| Strongly linked JNI function (with Java hook) | ~3.5k/sec       |

Other greybox fuzzing solutions for Android using AFL++ exist, for example the fpicker-aflpp-android[^9] project, which allows to fuzz in the context of an application and brings some facilities for the creation of harnesses. The *AFL++ on Android with QEMU support*[^10] article proposes an alternate solution using the QEMU mode.

Anyway, we hope that this article will bring you the necessary elements and give you ideas to start fuzzing on Android following our approach.

## Changelog

- 2023-05-02: Add another [methodology](#another-method) to bypass `Thread.sleep` in the case of the strongly linked JNI function.

## References

[^1]: As only the compiled binary is available, we have to instrument it to get the coverage feedback.

[^2]: The AFL++ project [on GitHub](https://github.com/AFLplusplus/AFLplusplus)

[^3]: The AFL++ Frida mode JS API [on GitHub](https://github.com/AFLplusplus/AFLplusplus/blob/stable/frida_mode/Scripting.md)

[^4]: Frida CModule [on Frida documentation](https://frida.re/docs/javascript-api/#cmodule)

[^5]: The aarch64 calling convention [in ARM documentation](https://developer.arm.com/documentation/102374/0101/Procedure-Call-Standard)

[^6]: The JNI invocation API [on the Oracle documentation](https://docs.oracle.com/javase/8/docs/technotes/guides/jni/spec/invocation.html)

[^7]: Usage of JNI invocation API [in AOSP sources](https://android.googlesource.com/platform/art/+/07798c2e898a8c3344cac123f9873a50ad2e075d/dalvikvm/dalvikvm.cc#109)

[^8]: [Creating a Java VM from Android Native Code](https://calebfenton.github.io/2017/04/05/creating_java_vm_from_android_native_code/) article by [@Caleb Fenton](https://twitter.com/caleb_fenton)

[^9]: The fpicker-aflpp-android project [on GitHub](https://github.com/marcinguy/fpicker-aflpp-android)

[^10]: The [AFL++ on Android with QEMU support](https://alephsecurity.com/2021/11/16/fuzzing-qemu-android/) article by [@Gr33nh4t](https://alephsecurity.com/authors/itaig)
