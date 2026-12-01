# Binder transactions in the bowels of the Linux Kernel

Written by Jean-Baptiste Cayrou - 14/12/2018 - in Systems

Binder is the main IPC/RPC (Inter-Process Communication) system in Android. It allows applications to communicate with each other and it is the base of several important mechanisms in the Android environment. For instance, Android services are built on top of Binder.  
Message exchanged with Binder are called binder transactions, they can transport simple data such as integers but also process more complex structures like file descriptors, memory buffers or weak/strong references on objects.

There are a lot of interesting Binder documentations available on the Internet but quite few details on how messages are translated from a process to another. This article tries to describe how Binder handles messages and performs translations of complex objects (file descriptors, pointers) between different processes. For this, a binder transaction will be followed from userland to the binder kernel.

## Binder in Userland

Before exploring how the Binder kernel module works, let's see how a transaction is prepared in the userland, in the case of a call to an Android Service.

### Android Service Overview

Services are Android components that run in background and provide features to others applications. Some of them are part of the Android framework, but installed applications can expose their own features as well. When an application wants to expose a new service, it first registers to the "Service Manager" **(1)** which contains and updates a list of all running services. Later, a client asks an handle to the ServiceManager **(2)** to communicate with this service and be able to call exposed functions **(3)**.

![binder_overview](https://www.synacktiv.com/sites/default/files/inline-images/binder_overview.webp)

Service Interaction

Since Android 8.0, there are three differents Binder domains. Each domain has its own service manager and is accessible with the corresponding device located in `/dev/`. There are one device per Binder domain as described in the following table :

![binder_domain](https://www.synacktiv.com/sites/default/files/inline-images/binder_domain.webp)

Binder domains, extract from Android documentation website

The serialization step is done with the Parcel classes which provides functions to read and write data in a Binder message. There are two differents Parcel classes :

- The `/dev/binder` and `/dev/vndbinder` domains are based on AIDL description language and use the Parcel defined in [`frameworks/native/include/binder/Parcel.h`](http://Androidxref.com/9.0.0_r3/xref/frameworks/native/include/binder/Parcel.h). This Parcel allows to send **basic types** and **file descriptors**. As example, the following code is an extract of the default proxy implementation of the command `SHELL_COMMAND_TRANSACTION`. The command prepares and writes file descriptors of standard input, output and error streams which are used by remote services.

``` java
    // Extract from frameworks/base/core/java/Android/os/Binder.java
    public void shellCommand(FileDescriptor in, FileDescriptor out, FileDescriptor err,
            String[] args, ShellCallback callback,
            ResultReceiver resultReceiver) throws RemoteException {
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        data.writeFileDescriptor(in);
        data.writeFileDescriptor(out);
        data.writeFileDescriptor(err);
        data.writeStringArray(args);
        ShellCallback.writeToParcel(callback, data);
        resultReceiver.writeToParcel(data, 0);
        try {
            transact(SHELL_COMMAND_TRANSACTION, data, reply, 0);
            reply.readException();
        } finally {
            data.recycle();
            reply.recycle();
        }
    }
```

- The `/dev/hwbinder` domain uses another Parcel implemented in [`system/libhwbinder/include/hwbinder/Parcel.h`](http://Androidxref.com/9.0.0_r3/xref/system/libhwbinder/include/hwbinder/Parcel.h) and based on the previous one. This Parcel implementation allows to send **data buffers** like C structures. Data buffers can be nested and contain pointers to other structures. In the following example the structure `hild_memory` structure contains an embedded structure (`hild_string`) and a memory pointer (`mHandle`):

``` cpp
    // Extract from  system/libhidl/transport/include/hidl/HidlBinderSupport.h

    // ---------------------- hidl_memory
    status_t readEmbeddedFromParcel(const hidl_memory &memory, const Parcel &parcel, size_t parentHandle, size_t parentOffset);

    status_t writeEmbeddedToParcel(const hidl_memory &memory, Parcel *parcel, size_t parentHandle, size_t parentOffset);


    // [...]

    // Extract from system/libhidl/base/include/hidl/HidlSupport.h
    struct hidl_memory {
        // ...
        private:
            hidl_handle mHandle     __attribute__ ((aligned(8)));
            uint64_t    mSize       __attribute__ ((aligned(8)));
            hidl_string mName       __attribute__ ((aligned(8)));
    };
```

The different binder objects can be described as following :

- **BINDER_TYPE_BINDER** and **BINDER_TYPE_WEAK_BINDER** : These types are strong and weak references to a local object.
- **BINDER_TYPE_HANDLE** and **BINDER_TYPE_WEAK_HANDLE** : These types are strong and weak references to a remote object.
- **BINDER_TYPE_FD** : This type is used to send a file descriptor number. This is often used to send a ashmem shared memory to transfert a large amount of data. Indeed, binder transaction messages are limited to 1 MB. However any file descriptor types can be used (File, Sockets, stdin, etc).
- **BINDER_TYPE_FDA** : Object describing an array of file descriptors.
- **BINDER_TYPE_PTR** : Object used to send a buffer using a memory address and its size.
