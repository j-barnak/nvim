# Arm System emulator

QEMU can emulate both 32-bit and 64-bit Arm CPUs. Use the `qemu-system-aarch64` executable to simulate a 64-bit Arm machine. You can use either `qemu-system-arm` or `qemu-system-aarch64` to simulate a 32-bit Arm machine: in general, command lines that work for `qemu-system-arm` will behave the same when used with `qemu-system-aarch64`.

QEMU has generally good support for Arm guests. It has support for nearly fifty different machines. The reason we support so many is that Arm hardware is much more widely varying than x86 hardware. Arm CPUs are generally built into “system-on-chip” (SoC) designs created by many different companies with different devices, and these SoCs are then built into machines which can vary still further even if they use the same SoC. Even with fifty boards QEMU does not cover more than a small fraction of the Arm hardware ecosystem.

The situation for 64-bit Arm is fairly similar, except that we don’t implement so many different machines.

As well as the more common “A-profile” CPUs (which have MMUs and will run Linux) QEMU also supports “M-profile” CPUs such as the Cortex-M0, Cortex-M4 and Cortex-M33 (which are microcontrollers used in very embedded boards). For most boards the CPU type is fixed (matching what the hardware has), so typically you don’t need to specify the CPU type by hand, except for special cases like the `virt` board.

## Choosing a board model

For QEMU’s Arm system emulation, you must specify which board model you want to use with the `-M` or `--machine` option; there is no default.

Because Arm systems differ so much and in fundamental ways, typically operating system or firmware images intended to run on one machine will not run at all on any other. This is often surprising for new users who are used to the x86 world where every system looks like a standard PC. (Once the kernel has booted, most userspace software cares much less about the detail of the hardware.)

If you already have a system image or a kernel that works on hardware and you want to boot with QEMU, check whether QEMU lists that machine in its `-machine help` output. If it is listed, then you can probably use that board model. If it is not listed, then unfortunately your image will almost certainly not boot on QEMU. (You might be able to extract the filesystem and use that with a different kernel which boots on a system that QEMU does emulate.)

If you don’t care about reproducing the idiosyncrasies of a particular bit of hardware, such as small amount of RAM, no PCI or other hard disk, etc., and just want to run Linux, the best option is to use the `virt` board. This is a platform which doesn’t correspond to any real hardware and is designed for use in virtual machines. You’ll need to compile Linux with a suitable configuration for running on the `virt` board. `virt` supports PCI, virtio, recent CPUs and large amounts of RAM. It also supports 64-bit CPUs.

## Board-specific documentation

- [Analog Devices max78000 board (`max78000fthr`)](https://www.qemu.org/docs/master/system/arm/max78000.html)
- [Arm Integrator/CP (`integratorcp`)](https://www.qemu.org/docs/master/system/arm/integratorcp.html)
- [Arm MPS2 and MPS3 boards (`mps2-an385`, `mps2-an386`, `mps2-an500`, `mps2-an505`, `mps2-an511`, `mps2-an521`, `mps3-an524`, `mps3-an536`, `mps3-an547`, `mps3-an555`)](https://www.qemu.org/docs/master/system/arm/mps2.html)
- [Arm Musca boards (`musca-a`, `musca-b1`)](https://www.qemu.org/docs/master/system/arm/musca.html)
- [Arm Realview boards (`realview-eb`, `realview-eb-mpcore`, `realview-pb-a8`, `realview-pbx-a9`)](https://www.qemu.org/docs/master/system/arm/realview.html)
- [Arm Server Base System Architecture Reference board (`sbsa-ref`)](https://www.qemu.org/docs/master/system/arm/sbsa.html)
- [Arm Versatile boards (`versatileab`, `versatilepb`)](https://www.qemu.org/docs/master/system/arm/versatile.html)
- [Arm Versatile Express boards (`vexpress-a9`, `vexpress-a15`)](https://www.qemu.org/docs/master/system/arm/vexpress.html)
- [Aspeed family boards](https://www.qemu.org/docs/master/system/arm/aspeed.html)
- [Aspeed 2700 family boards (`ast2700-evb`, `ast2700fc`)](https://www.qemu.org/docs/master/system/arm/aspeed.html#aspeed-2700-family-boards-ast2700-evb-ast2700fc)
- [Aspeed Bridge IC and Platform Root of Trust processor family boards (`ast1030-evb`, `ast1040-evb`, `ast1060-evb`, `ast1080-evb`)](https://www.qemu.org/docs/master/system/arm/aspeed.html#aspeed-bridge-ic-and-platform-root-of-trust-processor-family-boards-ast1030-evb-ast1040-evb-ast1060-evb-ast1080-evb)
- [Banana Pi BPI-M2U (`bpim2u`)](https://www.qemu.org/docs/master/system/arm/bananapi_m2u.html)
- [B-L475E-IOT01A IoT Node (`b-l475e-iot01a`)](https://www.qemu.org/docs/master/system/arm/b-l475e-iot01a.html)
- [Boundary Devices SABRE Lite (`sabrelite`)](https://www.qemu.org/docs/master/system/arm/sabrelite.html)
- [Canon A1100 (`canon-a1100`)](https://www.qemu.org/docs/master/system/arm/digic.html)
- [Cubietech Cubieboard (`cubieboard`)](https://www.qemu.org/docs/master/system/arm/cubieboard.html)
- [Emcraft SmartFusion2 SOM kit (`emcraft-sf2`)](https://www.qemu.org/docs/master/system/arm/emcraft-sf2.html)
- [Exynos4 boards (`nuri`, `smdkc210`)](https://www.qemu.org/docs/master/system/arm/exynos.html)
- [Kyoto Microcomputer KZM-ARM11-01 (`kzm`)](https://www.qemu.org/docs/master/system/arm/kzm.html)
- [Nordic nRF boards (`microbit`)](https://www.qemu.org/docs/master/system/arm/nrf.html)
- [Nuvoton iBMC boards (`kudo-bmc`, `mori-bmc`, `npcm750-evb`, `quanta-gbs-bmc`, `quanta-gsj`, `npcm845-evb`)](https://www.qemu.org/docs/master/system/arm/nuvoton.html)
- [NXP i.MX25 PDK board (`imx25-pdk`)](https://www.qemu.org/docs/master/system/arm/imx25-pdk.html)
- [NXP MCIMX6UL-EVK (`mcimx6ul-evk`)](https://www.qemu.org/docs/master/system/arm/mcimx6ul-evk.html)
- [NXP MCIMX7D Sabre (`mcimx7d-sabre`)](https://www.qemu.org/docs/master/system/arm/mcimx7d-sabre.html)
- [NXP i.MX 8M Plus and i.MX 8M Mini Evaluation Kits (`imx8mp-evk`, `imx8mm-evk`)](https://www.qemu.org/docs/master/system/arm/imx8m.html)
- [Orange Pi PC (`orangepi-pc`)](https://www.qemu.org/docs/master/system/arm/orangepi.html)
- [Raspberry Pi boards (`raspi0`, `raspi1ap`, `raspi2b`, `raspi3ap`, `raspi3b`, `raspi4b`)](https://www.qemu.org/docs/master/system/arm/raspi.html)
- [Sharp Zaurus SL-5500 (`collie`)](https://www.qemu.org/docs/master/system/arm/collie.html)
- [Siemens SX1 (`sx1`, `sx1-v1`)](https://www.qemu.org/docs/master/system/arm/sx1.html)
- [Stellaris boards (`lm3s6965evb`, `lm3s811evb`)](https://www.qemu.org/docs/master/system/arm/stellaris.html)
- [STMicroelectronics STM32 boards (`netduino2`, `netduinoplus2`, `olimex-stm32-h405`, `stm32vldiscovery`)](https://www.qemu.org/docs/master/system/arm/stm32.html)
- [‘virt’ generic virtual platform (`virt`)](https://www.qemu.org/docs/master/system/arm/virt.html)
- [VMApple machine emulation](https://www.qemu.org/docs/master/system/arm/vmapple.html)
- [Xen Device Emulation Backend (`xenpvh`)](https://www.qemu.org/docs/master/system/arm/xenpvh.html)
- [AMD Versal Virt (`amd-versal-virt`, `amd-versal2-virt`)](https://www.qemu.org/docs/master/system/arm/xlnx-versal-virt.html)
- [Xilinx Zynq board (`xilinx-zynq-a9`)](https://www.qemu.org/docs/master/system/arm/xlnx-zynq.html)
- [Xilinx ZynqMP ZCU102 (`xlnx-zcu102`)](https://www.qemu.org/docs/master/system/arm/xlnx-zcu102.html)

## Emulated CPU architecture support

- [A-profile CPU architecture support](https://www.qemu.org/docs/master/system/arm/emulation.html)
- [R-profile CPU architecture support](https://www.qemu.org/docs/master/system/arm/emulation.html#r-profile-cpu-architecture-support)
- [M-profile CPU architecture support](https://www.qemu.org/docs/master/system/arm/emulation.html#m-profile-cpu-architecture-support)

## Arm CPU features

- [Arm CPU Features](https://www.qemu.org/docs/master/system/arm/cpu-features.html)
- [CPU Feature Probing](https://www.qemu.org/docs/master/system/arm/cpu-features.html#cpu-feature-probing)
  - [A note about CPU feature dependencies](https://www.qemu.org/docs/master/system/arm/cpu-features.html#a-note-about-cpu-feature-dependencies)
  - [A note about CPU models and KVM](https://www.qemu.org/docs/master/system/arm/cpu-features.html#a-note-about-cpu-models-and-kvm)
- [Using CPU Features](https://www.qemu.org/docs/master/system/arm/cpu-features.html#using-cpu-features)
- [KVM VCPU Features](https://www.qemu.org/docs/master/system/arm/cpu-features.html#kvm-vcpu-features)
- [TCG VCPU Features](https://www.qemu.org/docs/master/system/arm/cpu-features.html#tcg-vcpu-features)
- [SVE CPU Properties](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sve-cpu-properties)
  - [SVE CPU Property Dependencies and Constraints](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sve-cpu-property-dependencies-and-constraints)
  - [SVE CPU Property Parsing Semantics](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sve-cpu-property-parsing-semantics)
  - [SVE CPU Property Examples](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sve-cpu-property-examples)
  - [SVE CPU Property Recommendations](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sve-cpu-property-recommendations)
  - [SME CPU Property Examples](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sme-cpu-property-examples)
  - [SVE User-mode Default Vector Length Property](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sve-user-mode-default-vector-length-property)
- [SME CPU Properties](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sme-cpu-properties)
  - [SME User-mode Default Vector Length Property](https://www.qemu.org/docs/master/system/arm/cpu-features.html#sme-user-mode-default-vector-length-property)
- [RME CPU Properties](https://www.qemu.org/docs/master/system/arm/cpu-features.html#rme-cpu-properties)
  - [RME Level 0 GPT Size Property](https://www.qemu.org/docs/master/system/arm/cpu-features.html#rme-level-0-gpt-size-property)
