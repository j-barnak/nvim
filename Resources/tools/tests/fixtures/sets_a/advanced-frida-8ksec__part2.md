## Introduction

In this blog post, we will explore the message objects in two popular chat applications: Signal and Telegram. We’ll take similar technical approaches to analyze them, and also learn how to inspect Swift strings, which differ from typical object types.

Get ready for a straightforward yet insightful exploration into the world of chat application components.

The steps that we will take are:

- Run `frida-trace` to try to find interesting methods/functions

- After we identified the potential methods/functions we will inspects their arguments

- We will try to make the sense of the data

- Write a Frida script for it

- Test to see that the script works correctly

## Signal

### Tracing

The first thing that we want to do is use the app and trace the methods/functions that are called using `frida-trace` tool. First, let’s try to find all the ObjC classes that contain `message` inside of them.

To filter on the ObjC methods we can use `-m` flag.

After running frida-trace we can see that we have no methods that match our criteria *[*message* *].

Once we change our criteria to match `*[*Message* *]` we can see that we have started tracing `19224` functions. We can also see that we are getting a lot of these `copyWithZone` so we will exclude those. We can exclude ObjC methods using `-M` flag.

![frida-trace output showing 19224 traced Message methods with copyWithZone calls](https://www.8ksec.io/images/blog/frida2-2.webp)

Our final command is:

``` bash
frida-trace -U Signal -m "*[*Message* *]" -M "*[* copyWithZone:]"
```

![frida-trace output with copyWithZone excluded, showing filtered Message method calls](https://www.8ksec.io/images/blog/frida2-3.webp)

Once the chat is open and we receive the message, we can see a bunch of these `-[MFMessageInfo copyMessageInfo]` calls being made. Let’s now quickly analyze this class to see whether we have anything interesting in there.

To examine it, we will create a new object of `MFMessageInfo` class and we will examine its own methods (not the ones from parent class).

To create a new object of this class, we will call

``` bash
[[MFMessageInfo alloc] init].
```

In Frida, this is equivalent to the

``` plaintext
ObjC.classes.MSFMessageInfo.alloc().init().
```

Once we have the ObjC object, we can examine its own methods using `$ownMethods` attribute which is exposed by Frida.

![Frida showing $ownMethods of MFMessageInfo class listing all instance methods](https://www.8ksec.io/images/blog/frida2-4.webp)

After taking a look at this, we can see that it has a bunch of interesting methods but not the raw message content. So, let’s exclude this method as well. The `frida-trace` command now looks like this:

``` bash
frida-trace -U Signal -m "*[*Message* *]" -M "*[* copyWithZone:]" -M "-[MFMessageInfo copyMessageInfo]"
```

![frida-trace output showing TSMessage body method calls after excluding MFMessageInfo copyMessageInfo](https://www.8ksec.io/images/blog/frida2-5.webp)

After we have excluded `-[MFMessageInfo copyMessageInfo]` we can see that we are getting some `TSMessage` class methods being called and we can see that we have `body` inside of it, which looks promising.

### Inspecting arguments

Before we try to inspect the argument let’s talk briefly about how are methods actually called in ObjC.

## objc_msgSend

Every method call, for example `[SomeClass methodName]` is actually called `objc_msgSend` function provided to us by ObjC runtime.

`objc_msgSend` accepts 3 arguments:

- pointer to object
- selector (`SEL`) or method name which is basically `const char[]`
- arguments to pass to the method

Our `[SomeClass methodName]` looks something like:

``` bash
objc_msgSend(SomeClass, methodName)
```

If the method accepts some arguments, lets say `[SomeClass hello:@”8ksec”]`, this would look like:

`objc_msgSend(SomeClass, hello, “8ksec”)`

So, when we are intercepting ObjC methods using Frida, we are actually intercepting on these objc_msgSend calls.

By knowing that information we can conclude the following:

- `args[0]` is a object
- `args[1]` is a SEL or method name
- `args[2:]` are the arguments passed to the method

### Writing Frida Script

After we have quickly described `objc_msgSend`, our script should to the following:

- Intercept on `[TSMessage body]`
- Write `args[0]` to confirm that we are working indeed with `TSMessage`
- Write `args[1]` to confirm that we are working indeed with `body` selector
- Examine its return value

One thing to keep in mind is that if we know that the pointer points to ObjC object, we can cast it to ObjC object by using `ObjC.Object` functionality inside the Frida. That way we can access its *ivars* (instance variables) and call methods.

``` javascript
let messageBody = ObjC.classes.TSMessage["- body"].implementation;
Interceptor.attach(messageBody, {
    onEnter(args) {
        // convert to ObjC.Object
        var obj = ObjC.Object(args[0]);
        // gets its name
        var objName = obj.$className;
        // since selector is const char[], we can read it using
        // Memory.readUtf8String
        var sel = Memory.readUtf8String(args[1]);
        console.log(`-[${objName} ${sel}]`);
    },
    onLeave(retval) {
        // convert return value from the method to ObjC.Object
        var body = ObjC.Object(retval);
        console.log(`body: ${body}`);
    }
});
```

### Running the Frida Script

*Output of the Frida script:*

![Frida script output showing TSIncomingMessage body interception with method selector and return value](https://www.8ksec.io/images/blog/frida2-6.webp)

*Inside Signal application:*

![Signal iOS app showing the received test message being intercepted](https://www.8ksec.io/images/blog/frida2-7.png)
