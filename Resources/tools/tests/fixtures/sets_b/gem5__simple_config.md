**authors:** Jason Lowe-Power  
**last edited:** 2026-10-21 13:59:59 +0000

# Creating a simple configuration script

This chapter of the tutorial will walk you through how to set up a simple simulation script for gem5 and to run gem5 for the first time. It’s assumed that you’ve completed the first chapter of the tutorial and have successfully built gem5 with an executable `build/ALL/gem5.opt`.

Our configuration script is going to model a very simple system. We’ll have just one simple CPU core. This CPU core will be connected to a system-wide memory bus. And we’ll have a single DDR3 memory channel, also connected to the memory bus.

## gem5 configuration scripts

The gem5 binary takes, as a parameter, a Python script which sets up and executes the simulation. In this script, you create a system to simulate, create all of the components of the system, and specify all of the parameters for the system components. Then, from the script, you can begin the simulation.

There are a number of example configuration scripts that ship with gem5 in `configs/examples`. The scripts most relevant to a beginner to gem5 are located in `configs/examples/gem5-library`. These are scripts that are intended to be used with the gem5 standard library, which provides components that can be connected together to form a complete system.

------------------------------------------------------------------------

> **An aside on SimObjects**
>
> gem5’s modular design is built around the **SimObject** type. Most of the components in the simulated system are SimObjects: CPUs, caches, memory controllers, buses, etc. gem5 exports all of these objects from their `C++` implementation to python. Thus, from the python configuration script you can create any SimObject, set its parameters, and specify the interactions between SimObjects.
>
> See [SimObject details](http://doxygen.gem5.org/release/current/classgem5_1_1SimObject.html#details) for more information.

------------------------------------------------------------------------

# Setting up a configuration script for gem5 v24.1

**Notice: The content of this section is taken from part 1, section 2 of the 2024 gem5 bootcamp. The slides for the bootcamp can be found [here](https://bootcamp.gem5.org/#01-Introduction/02-getting-started)**

Let’s start by creating a new config file and opening it:

``` bash
mkdir configs/tutorial/part1/
touch configs/tutorial/part1/simple.py
```

This is just a normal python file that will be executed by the embedded python in the gem5 executable. Therefore, you can use any features and libraries available in python.

To set up a basic configuration script, we can start by adding our imports:

``` python
from gem5.prebuilt.demo.x86_demo_board import X86DemoBoard
from gem5.resources.resource import obtain_resource
from gem5.simulate.simulator import Simulator
```

Next, add a board to your script:

``` python
board = X86DemoBoard()
```

The X86DemoBoard is a prebuilt board that doesn’t require further configuration and can be used as a complete system as-is. It is not recommended for use in research, however.

The source can be found in the gem5 repository at [src/python/gem5/prebuilt/demo/x86_demo_board.py](https://github.com/gem5/gem5/blob/stable/src/python/gem5/prebuilt/demo/x86_demo_board.py)

It has the following properties:

- 3GiB DualChannelDDR4_2400 memory
- A 2 core processor using gem5’s `TIMING` model
- A private L1, shared L2 cache hierarchy with 64 KiB data and instruction caches and a 8MiB L2 cache.

As of gem5 v24.1, the X86DemoBoard can support both SE (system emulation) and FS (full system) simulations.

Next, let’s set a workload to run on the board:

------------------------------------------------------------------------

> **An aside on gem5 ports**
>
> To connect memory system components together, gem5 uses a port abstraction. Each memory object can have two kinds of ports, *request ports* and *response ports*. Requests are sent from a request port to a response port, and responses are sent from a response port to a request port. When connecting ports, you must connect a request port to a response port.
>
> Connecting ports together is easy to do from the python configuration files. You can simply set the request port `=` to the response port and they will be connected. For instance:
>
> ``` python
> system.cpu.icache_port = system.l1_cache.cpu_side
> ```
>
> In this example, the cpu’s `icache_port` is a request port, and the cache’s `cpu_side` is a response port. The request port and the response port can be on either side of the `=` and the same connection will be made. After making the connection, the requestor can send requests to the responder. There is a lot of magic going on behind the scenes to set up the connection, the details of which are unimportant to most users.
>
> Another notable kind of magic of the `=` of two ports in a gem5 Python configuration is that, it is allowed to have one port on one side, and an array of ports on the other side. For example:
>
> ``` python
> system.cpu.icache_port = system.membus.cpu_side_ports
> ```
>
> In this example, the cpu’s `icache_port` is a request port, and the membus’s `cpu_side_ports` is an array of response ports. In this case, a new response port is spawned on the `cpu_side_ports`, and this newly created port will be connected to the request port.
>
> We will discuss ports and MemObject in more detail in the [MemObject chapter](http://www.gem5.org/documentation/learning_gem5/part2/memoryobject/).

------------------------------------------------------------------------

Next, we need to connect up a few other ports to make sure that our system will function correctly. We need to create an I/O controller on the CPU and connect it to the memory bus. Also, we need to connect a special port in the system up to the membus. This port is a functional-only port to allow the system to read and write memory.

Connecting the PIO and interrupt ports to the memory bus is an x86-specific requirement. Other ISAs (e.g., ARM) do not require these 3 extra lines.

``` plaintext
system.cpu.createInterruptController()
system.cpu.interrupts[0].pio = system.membus.mem_side_ports
system.cpu.interrupts[0].int_requestor = system.membus.cpu_side_ports
system.cpu.interrupts[0].int_responder = system.membus.mem_side_ports

system.system_port = system.membus.cpu_side_ports
```

Next, we need to create a memory controller and connect it to the membus. For this system, we’ll use a simple DDR3 controller and it will be responsible for the entire memory range of our system.

``` plaintext
system.mem_ctrl = MemCtrl()
system.mem_ctrl.dram = DDR3_1600_8x8()
system.mem_ctrl.dram.range = system.mem_ranges[0]
system.mem_ctrl.port = system.membus.mem_side_ports
```

All gem5 BaseCPU’s take the naming format `{ISA}{Type}CPU`. Ergo, if we wanted a RISCV Minor CPU we’d use `RiscvMinorCPU`.

The Valid ISAs are:

- Riscv
- Arm
- X86
- Sparc
- Power
- Mips

The CPU types are:

- AtomicSimpleCPU
- O3CPU
- TimingSimpleCPu
- KvmCPU
- MinorCPU

Next, we will add caches to our configuration file to model a more complex system.
