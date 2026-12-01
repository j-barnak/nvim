A PCIe 3.0 x8 [host bus adapter](https://en.wikipedia.org/wiki/Host_bus_adapter)

Various slots on a [computer motherboard](https://en.wikipedia.org/wiki/Computer_motherboard), from top to bottom:

- PCI Express x4
- PCI Express x16
- PCI Express x1
- PCI Express x16
- [Conventional PCI](https://en.wikipedia.org/wiki/Conventional_PCI) (32-bit, 5 V)

**PCI Express** (**Peripheral Component Interconnect Express**), officially abbreviated as **PCIe**,[^2] is a high-speed standard used to connect hardware components inside computers. It is designed to replace older [expansion bus](https://en.wikipedia.org/wiki/Expansion_bus) standards such as [PCI](https://en.wikipedia.org/wiki/Peripheral_Component_Interconnect), [PCI-X](https://en.wikipedia.org/wiki/PCI-X) and [AGP](https://en.wikipedia.org/wiki/Accelerated_Graphics_Port). Developed and maintained by the [PCI-SIG](https://en.wikipedia.org/wiki/PCI-SIG) (PCI Special Interest Group), PCIe is commonly used to connect [graphics cards](https://en.wikipedia.org/wiki/Graphics_card), [sound cards](https://en.wikipedia.org/wiki/Sound_card), [Wi-Fi](https://en.wikipedia.org/wiki/Wi-Fi) and [Ethernet](https://en.wikipedia.org/wiki/Ethernet) adapters, and storage devices such as [solid-state drives](https://en.wikipedia.org/wiki/Solid-state_drive) and [hard disk drives](https://en.wikipedia.org/wiki/Hard_disk_drive).[^3]

Compared to earlier standards, PCIe supports faster data transfer, uses fewer pins, takes up less space, and allows devices to be added or removed while the computer is running ([hot swapping](https://en.wikipedia.org/wiki/Hot_swapping)). It also includes better error detection and supports newer features like [I/O virtualization](https://en.wikipedia.org/wiki/I/O_virtualization) for advanced computing needs.

PCIe connections are made through *lanes*, which are pairs of conductors that send and receive data. Devices can use one or more lanes depending on how much data they need to transfer. PCIe technology is also used in laptop expansion cards (like [ExpressCard](https://en.wikipedia.org/wiki/ExpressCard)) and in storage connectors such as [M.2](https://en.wikipedia.org/wiki/M.2), [U.2](https://en.wikipedia.org/wiki/U.2), and [SATA Express](https://en.wikipedia.org/wiki/SATA_Express).

## Architecture

Example of the PCI Express topology:  
white "junction boxes" represent PCI Express device downstream ports. The gray ones represent upstream ports.

PCI Express x1 card containing a PCI Express switch (covered by a small [heat sink](https://en.wikipedia.org/wiki/Heat_sink)), which creates multiple endpoints out of one endpoint and lets multiple devices share it

The PCIe slots on a motherboard are often labeled with the number of PCIe lanes they have. Sometimes what may seem like a large slot may only have a few lanes. For instance, a x16 slot with only 4 PCIe lanes (bottom slot) is quite common.

Conceptually, the PCI Express bus is a high-speed [serial](https://en.wikipedia.org/wiki/Serial_communication) replacement of the older PCI/PCI-X bus. One of the key differences between the PCI Express bus and the older PCI is the bus topology; PCI uses a shared [parallel](https://en.wikipedia.org/wiki/Parallel_communications) [bus](https://en.wikipedia.org/wiki/Bus_(computing)) architecture, in which the PCI host and all devices share a common set of address, data, and control lines. In contrast, PCI Express is based on point-to-point [topology](https://en.wikipedia.org/wiki/Network_topology), with separate [serial](https://en.wikipedia.org/wiki/Serial_communication) links connecting every device to the [root complex](https://en.wikipedia.org/wiki/Root_complex) (host). Because of its shared bus topology, access to the older PCI bus is arbitrated (in the case of multiple masters), and limited to one master at a time, in a single direction. Furthermore, the older PCI clocking scheme limits the bus clock to the slowest peripheral on the bus (regardless of the devices involved in the bus transaction). In contrast, a PCI Express bus link supports [full-duplex](https://en.wikipedia.org/wiki/Full-duplexed) communication between any two endpoints, with no inherent limitation on concurrent access across multiple endpoints.

In terms of bus protocol, PCI Express communication is encapsulated in packets. The work of packetizing and de-packetizing data and status-message traffic is handled by the transaction layer of the PCI Express port (described later). Radical differences in electrical signaling and bus protocol require the use of a different mechanical form factor and expansion connectors (and thus, new motherboards and new adapter boards); PCI slots and PCI Express slots are not interchangeable. At the software level, PCI Express preserves [backward compatibility](https://en.wikipedia.org/wiki/Backward_compatibility) with PCI; legacy PCI system software can detect and configure newer PCI Express devices without explicit support for the PCI Express standard, though new PCI Express features are inaccessible.

The PCI Express link between two devices can vary in size from one to 16 [lanes](#Lane). In a multi-lane link, the packet data is striped across lanes, and peak data throughput scales with the overall link width. The lane count is automatically negotiated during device initialization and can be restricted by either endpoint. For example, a single-lane PCI Express (x1) card can be inserted into a multi-lane slot (x4, x8, etc.), and the initialization cycle auto-negotiates the highest mutually supported lane count. The link can dynamically down-configure itself to use fewer lanes, providing a failure tolerance in case bad or unreliable lanes are present. The PCI Express standard defines link widths of x1, x2, x4, x8, and x16. Up to and including PCIe 5.0, x12, and x32 links were defined as well but virtually never used. This allows the PCI Express bus to serve both cost-sensitive applications where high throughput is not needed, and performance-critical applications such as 3D graphics, networking ([10 Gigabit Ethernet](https://en.wikipedia.org/wiki/10_Gigabit_Ethernet) or multiport [Gigabit Ethernet](https://en.wikipedia.org/wiki/Gigabit_Ethernet)), and enterprise storage ([SAS](https://en.wikipedia.org/wiki/Serial_attached_SCSI) or [Fibre Channel](https://en.wikipedia.org/wiki/Fibre_Channel)). Slots and connectors are only defined for a subset of these widths, with link widths in between using the next larger physical slot size.

## Hardware protocol summary

The PCIe link is built around dedicated unidirectional couples of serial (1-bit), point-to-point connections known as *lanes*. This is in sharp contrast to the earlier PCI connection, which is a bus-based system where all the devices share the same bidirectional, 32-bit or 64-bit parallel bus.

PCI Express is a [layered protocol](https://en.wikipedia.org/wiki/Layered_protocol), consisting of a *[transaction layer](#Transaction_layer)*, a *[data link layer](#Data_link_layer)*, and a *[physical layer](#Physical_layer)*. The Data Link Layer is subdivided to include a [media access control](https://en.wikipedia.org/wiki/Media_access_control) (MAC) sublayer. The Physical Layer is subdivided into logical and electrical sublayers. The Physical logical-sublayer contains a physical coding sublayer (PCS). The terms are borrowed from the [IEEE 802](https://en.wikipedia.org/wiki/IEEE_802) networking protocol model.

### Efficiency of the link

As for any network-like communication links, some of the raw bandwidth is consumed by protocol overhead:

A PCIe 1.x lane for example offers a data rate on top of the physical layer of 250 MB/s (simplex). This is due to a 2.5 GT/s bit rate multiplied by the efficiency of the 8b/10b line code (see [#Comparison table](#Comparison_table)). This is not the payload bandwidth but the physical layer bandwidth – a PCIe lane has to carry additional information for full functionality.

**Gen 2 Transaction Layer Packet**

| Layer | PHY | Data Link Layer | Transaction |  |  | Data Link Layer | PHY |
|----|----|----|----|----|----|----|----|
| Data | Start | Sequence | Header | Payload | ECRC | LCRC | End |
| Size (Bytes) | 1 | 2 | 12 or 16 | 0 to 4096 | 4 (optional) | 4 | 1 |

The Gen2 overhead is then 20, 24, or 28 bytes per transaction.

**Gen 3 Transaction Layer Packet**

| Layer | PHY | Data Link Layer | Transaction Layer |  |  | Data Link Layer |
|----|----|----|----|----|----|----|
| Data | Start | Sequence | Header | Payload | ECRC | LCRC |
| Size (Bytes) | 4 | 2 | 12 or 16 | 0 to 4096 | 4 (optional) | 4 |

The Gen3 overhead is then 22, 26 or 30 bytes per transaction.

The Packet Efficiency = Payload/(Payload + Overhead) for a 128 byte payload is 86%, and 98% for a 1024 byte payload. For small accesses like register settings (4 bytes), the efficiency drops as low as 16%. That said, most PCIe config registers reside in a DMA region mapped to the CPU's control registers and require no bus access.

The maximum payload size (MPS) is set on all devices based on smallest maximum on any device in the chain. If one device has an MPS of 128 bytes, *all* devices of the tree must set their MPS to 128 bytes. In this case the bus will have a maximum efficiency of 86% for writes.

## See also

- [Active State Power Management](https://en.wikipedia.org/wiki/Active_State_Power_Management) (ASPM)
- [Peripheral Component Interconnect](https://en.wikipedia.org/wiki/Peripheral_Component_Interconnect) (PCI)
- [PCI configuration space](https://en.wikipedia.org/wiki/PCI_configuration_space)
- [PCI-X](https://en.wikipedia.org/wiki/PCI-X) (PCI Extended)
- [PCI/104-Express](https://en.wikipedia.org/wiki/PCI/104-Express)
- [PCIe/104](https://en.wikipedia.org/wiki/PCIe/104)
- [Root complex](https://en.wikipedia.org/wiki/Root_complex)
- [Serial Digital Video Out](https://en.wikipedia.org/wiki/Serial_Digital_Video_Out) (SDVO)
- [List of device bit rates § Main buses](https://en.wikipedia.org/wiki/List_of_device_bit_rates#Main_buses)
- [UCIe](https://en.wikipedia.org/wiki/UCIe)
- [Compute Express Link](https://en.wikipedia.org/wiki/Compute_Express_Link) (CXL)

## Notes

1.  Switches can create multiple endpoints out of one to allow sharing it with multiple devices.
2.  The card's [Serial ATA power connector](https://en.wikipedia.org/wiki/Serial_ATA#Standard_connector) is present because the USB 3.0 ports require more power than the PCI Express bus can supply. More often, a [4-pin Molex power connector](https://en.wikipedia.org/wiki/Molex_connector#Disk_drive) is used.

## References

[^1]: [*IBM Power 770 and 780 Technical Overview and Introduction*](https://books.google.com/books?id=ZjyrAgAAQBAJ&dq=pcie+dual+simplex&pg=PA69). IBM Redbooks. 6 June 2013. [ISBN](https://en.wikipedia.org/wiki/ISBN_(identifier)) [978-0-7384-5121-3](https://en.wikipedia.org/wiki/Special:BookSources/978-0-7384-5121-3).

[^2]: Mayhew, D.; Krishnan, V. (August 2003). "PCI express and advanced switching: Evolutionary path to building next generation interconnects". *11th Symposium on High Performance Interconnects, 2003. Proceedings*. pp. 21–29. [doi](https://en.wikipedia.org/wiki/Doi_(identifier)):[10.1109/CONECT.2003.1231473](https://doi.org/10.1109%2FCONECT.2003.1231473). [ISBN](https://en.wikipedia.org/wiki/ISBN_(identifier)) [0-7695-2012-X](https://en.wikipedia.org/wiki/Special:BookSources/0-7695-2012-X). [S2CID](https://en.wikipedia.org/wiki/S2CID_(identifier)) [7456382](https://api.semanticscholar.org/CorpusID:7456382).

[^3]: ["Definition of PCI Express"](https://www.pcmag.com/encyclopedia/term/48998/pci-express). *PCMag*.

## External links

- Media related to [PCIe](https://commons.wikimedia.org/wiki/Category:PCIe) at Wikimedia Commons
- [PCI-SIG Specifications](https://pcisig.com/specifications)
