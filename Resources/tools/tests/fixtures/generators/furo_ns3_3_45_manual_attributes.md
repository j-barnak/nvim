# 2.4. Configuration and Attributes

In *ns-3* simulations, there are two main aspects to configuration:

- The simulation topology and how objects are connected.
- The values used by the models instantiated in the topology.

This chapter focuses on the second item above: how the many values in use in *ns-3* are organized, documented, and modifiable by *ns-3* users. The *ns-3* attribute system is also the underpinning of how traces and statistics are gathered in the simulator.

In the course of this chapter we will discuss the various ways to set or modify the values used by *ns-3* model objects. In increasing order of specificity, these are:

| Method | Scope |
|----|----|
| Default Attribute values set when Attributes are defined in `GetTypeId()`. | Affect all instances of the class. |
| `CommandLine` `Config::SetDefault()` `ConfigStore` | Affect all future instances. |
| `ObjectFactory` | Affects all instances created with the factory. |
| Helper methods with (string/ AttributeValue) parameter pairs | Affects all instances created by the helper. |
| `MyClass::SetX()` `Object::SetAttribute()` `Config::Set()` | Alters this particular instance. Generally this is the only form which can be scheduled to alter an instance once the simulation is running. |

By “specificity” we mean that methods in later rows in the table override the values set by, and typically affect fewer instances than, earlier methods.

Before delving into details of the attribute value system, it will help to review some basic properties of class `Object`.

### 2.4.1.1. Smart Pointers

As introduced in the *ns-3* tutorial, *ns-3* objects are memory managed by a [reference counting smart pointer implementation](http://en.wikipedia.org/wiki/Smart_pointer), class `Ptr`.

Smart pointers are used extensively in the *ns-3* APIs, to avoid passing references to heap-allocated objects that may cause memory leaks. For most basic usage (syntax), treat a smart pointer like a regular pointer:

``` cpp
Ptr<WifiNetDevice> nd = ...;
nd->CallSomeFunction();
// etc.
```

So how do you get a smart pointer to an object, as in the first line of this example?

#### 2.4.1.1.1. CreateObject

As we discussed above in [Memory management and class Ptr](https://www.nsnam.org/docs/release/3.45/manual/html/object-model.html#memory-management-and-class-ptr), at the lowest-level API, objects of type `Object` are not instantiated using `operator new` as usual but instead by a templated function called `CreateObject()`.

A typical way to create such an object is as follows:

``` cpp
Ptr<WifiNetDevice> nd = CreateObject<WifiNetDevice>();
```

You can think of this as being functionally equivalent to:

``` cpp
WifiNetDevice* nd = new WifiNetDevice();
```

Objects that derive from `Object` must be allocated on the heap using `CreateObject()`. Those deriving from `ObjectBase`, such as *ns-3* helper functions and packet headers and trailers, can be allocated on the stack.

In some scripts, you may not see a lot of `CreateObject()` calls in the code; this is because there are some helper objects in effect that are doing the `CreateObject()` calls for you.

#### 2.4.2.4.2. Config Namespace Path

An alternative way to get at the attribute is to use the configuration namespace. Here, this attribute resides on a known path in this namespace; this approach is useful if one doesn’t have access to the underlying pointers and would like to configure a specific attribute with a single statement.

``` cpp
Config::Set("/NodeList/0/DeviceList/0/TxQueue/MaxSize",
            StringValue("25p"));
txQueue->GetAttribute("MaxSize", limit);
NS_LOG_INFO("4.  txQueue limit changed through namespace: "
            << limit.Get());
```

The configuration path often has the form of `".../<container name>/<index>/.../<attribute>/<attribute>"` to refer to a specific instance by index of an object in the container. In this case the first container is the list of all `Node`s; the second container is the list of all `NetDevice`s on the chosen `Node`. Finally, the configuration path usually ends with a succession of member attributes, in this case the `"MaxSize"` attribute of the `"TxQueue"` of the chosen `NetDevice`.

We could have also used wildcards to set this value for all nodes and all net devices(which in this simple example has the same effect as the previous `Config::Set()`):

``` cpp
Config::Set("/NodeList/*/DeviceList/*/TxQueue/MaxSize",
            StringValue("15p"));
txQueue->GetAttribute("MaxSize", limit);
NS_LOG_INFO("5.  txQueue limit changed through wildcarded namespace: "
            << limit.Get());
```

If you run this program from the command line, you should see the following output corresponding to the steps we took above:

``` bash
$ ./ns3 run main-attribute-value
1.  dtq limit: 80p
2.  txQueue limit: 80p
3.  txQueue limit changed: 60p
4.  txQueue limit changed through namespace: 25p
5.  txQueue limit changed through wildcarded namespace: 15p
```

### 2.4.4.5. ConfigStore GUI

There is a GTK-based front end for the ConfigStore. This allows users to use a GUI to access and change variables.

Some screenshots are presented here. They are the result of using GtkConfig on `src/lte/examples/lena-dual-stripe.cc` after `Simulator::Run()`.

![gtk-config-lena-dual-stripe-device-view.png](https://www.nsnam.org/docs/release/3.45/manual/html/_images/gtk-config-lena-dual-stripe-device-view.png)

![gtk-config-lena-dual-stripe-eNB-tx-power.png](https://www.nsnam.org/docs/release/3.45/manual/html/_images/gtk-config-lena-dual-stripe-eNB-tx-power.png)

To use this feature, one must install `libgtk-3-dev`; an example Ubuntu installation command is:

``` bash
$ sudo apt-get install libgtk-3-dev
```

On a MacOS it is possible to install GTK-3 using [Homebrew](https://brew.sh). The installation command is:

``` bash
$ brew install gtk+3 adwaita-icon-theme
```

To check whether it is configured or not, check the output of the step:

``` bash
$ ./ns3 configure --enable-examples --enable-tests

---- Summary of optional NS-3 features:
Python Bindings               : enabled
Python API Scanning Support   : enabled
NS-3 Click Integration        : enabled
GtkConfigStore                : not enabled (library 'gtk+-3.0 >= 3.0' not found)
```

In the above example, it was not enabled, so it cannot be used until a suitable version is installed and:

``` bash
$ ./ns3 configure --enable-examples --enable-tests
$ ./ns3
```

is rerun.

Usage is almost the same as the non-GTK-based version, but there are no `ConfigStore` attributes involved:

``` cpp
// Invoke just before entering Simulator::Run()
GtkConfigStore config;
config.ConfigureDefaults();
config.ConfigureAttributes();
```

Now, when you run the script, a GUI should pop up, allowing you to open menus of attributes on different nodes/objects, and then launch the simulation execution when you are done.

Note that “launch the simulation” means to proceed with the simulation script. If GtkConfigStore has been called after `Simulator::Run()` the simulation will not be started again - it will just end.
