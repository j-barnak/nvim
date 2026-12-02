# 3 Methodology

Adding a custom board in QEMU can sometimes be difficult because even if QEMU already supports a lot of different CPU, hardware peripherals and devices, it may lacks the one you need to get your board correctly emulated. It is then important to do a quick inventory of the components required to emulate a target board and determine those that are not currently supported by QEMU and would require some effort to be successfully emulated. A great knowledge of the hardware that needs to be emulated is required in order to precisely determine which components need to be added to QEMU and the amount of effort required to do so.

We will focus on a tiny board we (Quarkslab) designed and use for hardware reverse-engineering purpose and use it as an example throughout this article to illustrate the different steps required to get such a custom board emulated with QEMU.

## 3.1 Introducing Quarkslab’s Lil’Board

Quarkslab designed and produced a tiny board to be used in trainings and its Hardware Capture the Flag events, the *Lil’Board*. This board is based upon a tiny but powerful Microchip SAMD21 microcontroller, an external SPI flash chip and a simple power circuit based on a low-dropout voltage regulator. The board exposes a number of pin headers connected to the main components.

The SAMD21 microcontroller does not require an external oscillator but only some decoupling capacitors, and is still able to communicate over USB thanks to its USB clock recovery feature. This makes the board very simple to analyze and emulate.

## 3.2 Hardware overview

From an hardware perspective, this board relies on an *SAMD21* microcontroller and a *W25Q16JV* SPI Flash chip from *Winbond*. The firmware running on the SAMD21 microcontroller can read and write the content of the Flash chip, but also communicate with the user through a dedicated USART (*Univeral Syncrhonous/Asynchronous Receiver/Transmitter*). Fig [5](#fig-5) summarizes the main components that need to be emulated to run a basic firmware:

![Fig. 4](media/tame-the-qemu-sstic-2024-p011-80-147.jpg)
**Fig. 4.** Quarkslab Lil’board

- **SAMD21**: the microcontroller (*MCU*) this board is based on, that runs a dedicated firmware and interacts with the external SPI Flash.
- **W25Q16**: the SPI Flash chip that contains a defined quantity of information and can be accessed by the *MCU*.
- **CPU**: SAMD21’s core CPU, an ARM Cortex-M0+ CPU
- **SRAM**: static RAM used by the CPU to operate
- **FLASH**: SAMD21 internal Flash memory in which the firmware is stored
- **GPIO**: SAMD21’s input/output hardware peripheral that controls the *MCU* inputs and outputs (defined as `PORT` in the documentation but renamed here for more readability)
- **SERCOM**: SAMD21’s serial communication hardware peripheral that allows the *MCU* to communicate with other external electronics components including SPI Flash chips and USART-compatible devices.

Note that Microchip’s SAMD21 *MCU* may also require other core hardware peripherals that are required by the firmware’s bootstrap code in charge of initializing the *MCU* but that are not listed here for simplicity. They will be detailed later in this document.

## 3.3 Determining the missing bricks and their dependencies

In order to emulate a full electronic board, we need to make sure that every single required component is supported. Based on our hardware specification, QEMU already provides the following components:

- A Cortex-M0+ ARM CPU supporting the ARM v6m instruction set, as required by the SAMD21 *MCU*
- A compatible SPI Flash in the form of the *M25P80* SSI slave device (not exactly our *W25Q16JV* chip but it provides others that are fully compatible with the Flash read/write operations)

![Fig. 5](media/tame-the-qemu-sstic-2024-p012-80-147.png)
**Fig. 5.** Overview of our custom board architecture

That means we will need to add the following components to QEMU:

- SAMD21’s core peripherals (system controller, power controller and clock controller)
- SAMD21’s *GPIO* and *SERCOM* hardware peripherals
- SAMD21 *MCU* using an off-the-shelf ARM Cortex-M0+ CPU with its associated *NVIC* and our newly implemented *GPIO* and *SERCOM* peripherals
- Our custom board that uses our newly implemented SAMD21 MCU and an off-the-shelf SPI Flash chip

## 3.4 Planning the implementation

One may be tempted to add the required components from bottom to top, starting with SAMD21 core peripherals and its others hardware peripherals and finishing up with the custom board component, but its highly discouraged because of the way memory is managed under QEMU. In QEMU, each memory-mapped object uses its own part of memory that belongs to its parent object and therefore this parent object needs to be defined before in order to test the child object implementation.

We will then start by creating a skeleton for our custom board, with absolutely no CPU or memory at the beginning, and will populate this board with its different components as we add them in QEMU. Doing so will let us define a global memory space for our board and split it among the different components, from top to bottom. It will also ease the development and testing process as we will be able to use our board form the start and debug with QEMU (and GDB) to investigate any error or bug we may encounter.

Based on the various components we previously identified, this is how we plan to implement our custom board:

1. We add our custom board in QEMU by creating a simple skeleton and modifying the build system to include it during compilation
2. We implement our SAMD21 *MCU* object type by creating a simple Cortex-M0+ ARM CPU and by adding memory regions dedicated to SRAM and FLASH
3. We add the capability to load a firmware to our custom board, writing its content into the newly created FLASH memory region
4. We then implement the core controllers as new object types for our SAMD21 *MCU*: a system controller, a clock controller and a power controller that will have their own memory region assigned
5. Once the core controllers implemented, we define a new object type for our *SERCOM* hardware peripheral that supports both USART and SPI protocols, allowing this peripheral to be connected to QEMU’s standard serial input/output and offering a dedicated synchronous serial interface (*SSI*)
6. We define a new object type for our *GPIO* hardware peripheral
7. We update our *MCU* implementation in order to add all of the *SERCOM* hardware interfaces and the *GPIO* peripheral
8. We update our custom board implementation to use our latest version of *MCU*, create an external SPI Flash and connect it to our *MCU*

This plan has been designed for our board, depending on its hardware and the missing pieces that need to be implemented. Boards that use standard components such as an already supported SoC like the *nRF51822* for instance or other well-known devices that can be plugged to a QEMU *SSI* bus may be easily implemented and will not require as much development as ours.
