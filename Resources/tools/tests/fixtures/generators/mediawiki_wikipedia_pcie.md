**PCI Express** (**Peripheral Component Interconnect Express**), officially abbreviated as **PCIe**, is a high-speed standard used to connect hardware components inside computers. It is designed to replace older [expansion bus](https://en.wikipedia.org/wiki/Expansion_bus) standards such as [PCI](https://en.wikipedia.org/wiki/Peripheral_Component_Interconnect), [PCI-X](https://en.wikipedia.org/wiki/PCI-X) and [AGP](https://en.wikipedia.org/wiki/Accelerated_Graphics_Port). Developed and maintained by the [PCI-SIG](https://en.wikipedia.org/wiki/PCI-SIG) (PCI Special Interest Group), PCIe is commonly used to connect [graphics cards](https://en.wikipedia.org/wiki/Graphics_card), [sound cards](https://en.wikipedia.org/wiki/Sound_card), [Wi-Fi](https://en.wikipedia.org/wiki/Wi-Fi) and [Ethernet](https://en.wikipedia.org/wiki/Ethernet) adapters, and storage devices such as [solid-state drives](https://en.wikipedia.org/wiki/Solid-state_drive) and [hard disk drives](https://en.wikipedia.org/wiki/Hard_disk_drive).

### Lane

A lane is composed of two [differential signaling](https://en.wikipedia.org/wiki/Differential_signaling) pairs, with one pair for receiving data and the other for transmitting. Thus, each lane is composed of four wires or [signal traces](https://en.wikipedia.org/wiki/Signal_trace). Conceptually, each lane is used as a [full-duplex](https://en.wikipedia.org/wiki/Full-duplex) [byte stream](https://en.wikipedia.org/wiki/Byte_stream), transporting data packets in eight-bit "byte" format simultaneously in both directions between endpoints of a link. Physical PCI Express links may contain 1, 4, 8 or 16 lanes. Lane counts are written with an "x" prefix (for example, "x8" represents an eight-lane card or slot), with x16 being the largest size in common use. Lane sizes are also referred to via the terms "width" or "by" e.g., an eight-lane slot could be referred to as a "by 8" or as "8 lanes wide."

## History and revisions

### Comparison table

**PCI Express link performance**

| Version | Year | Line code |  | Transfer rate (per lane)[^i][^ii] | Throughput ([GB/s](https://en.wikipedia.org/wiki/GB/s))[^i][^iii] x1 | Throughput ([GB/s](https://en.wikipedia.org/wiki/GB/s))[^i][^iii] x2 | Throughput ([GB/s](https://en.wikipedia.org/wiki/GB/s))[^i][^iii] x4 | Throughput ([GB/s](https://en.wikipedia.org/wiki/GB/s))[^i][^iii] x8 | Throughput ([GB/s](https://en.wikipedia.org/wiki/GB/s))[^i][^iii] x16 |
|----|----|----|----|----|----|----|----|----|----|
| 1.0 | 2003 | [NRZ](https://en.wikipedia.org/wiki/Non-return-to-zero) | [8b/10b](https://en.wikipedia.org/wiki/8b/10b) | 2.5 [GT/s](https://en.wikipedia.org/wiki/GT/s) | 0.25 | 0.5 | 1 | 2 | 4 |
| 2.0 | 2007 | [NRZ](https://en.wikipedia.org/wiki/Non-return-to-zero) | [8b/10b](https://en.wikipedia.org/wiki/8b/10b) | 5.0 GT/s | 0.5 | 1 | 2 | 4 | 8 |
| 3.0 | 2010 | [NRZ](https://en.wikipedia.org/wiki/Non-return-to-zero) | [128b/130b](https://en.wikipedia.org/wiki/128b/130b) | 8.0 GT/s | 0.985 | 1.969 | 3.938 | 7.877 | 15.754 |
| 4.0 | 2017 | [NRZ](https://en.wikipedia.org/wiki/Non-return-to-zero) | [128b/130b](https://en.wikipedia.org/wiki/128b/130b) | 16.0 GT/s | 1.969 | 3.938 | 7.877 | 15.754 | 31.508 |
| 5.0 | 2019 | [NRZ](https://en.wikipedia.org/wiki/Non-return-to-zero) | [128b/130b](https://en.wikipedia.org/wiki/128b/130b) | 32.0 GT/s | 3.938 | 7.877 | 15.754 | 31.508 | 63.015 |
| 6.0 | 2022 (first implemented 2025) | [PAM-4](https://en.wikipedia.org/wiki/PAM-4) [FEC](https://en.wikipedia.org/wiki/Forward_error_correction) | 1b/1b 242B/256B [FLIT](https://en.wikipedia.org/wiki/Flit_(computer_networking)) | 64.0 GT/s | 7.563 | 15.125 | 30.25 | 60.5 | 121 |
| 7.0 | 2025 (specification released) | [PAM-4](https://en.wikipedia.org/wiki/PAM-4) [FEC](https://en.wikipedia.org/wiki/Forward_error_correction) | 1b/1b 242B/256B [FLIT](https://en.wikipedia.org/wiki/Flit_(computer_networking)) | 128.0 GT/s | 15.125 | 30.25 | 60.5 | 121 | 242 |
| 8.0 | *2028* *(planned)* | [PAM-4](https://en.wikipedia.org/wiki/PAM-4) [FEC](https://en.wikipedia.org/wiki/Forward_error_correction) | 1b/1b 242B/256B [FLIT](https://en.wikipedia.org/wiki/Flit_(computer_networking)) | 256.0 GT/s | 30.25 | 60.5 | 121 | 242 | 484 |

**Notes**

[^i]: In each direction (each lane is a dual simplex channel).

[^ii]: Transfer rate refers to the encoded serial bit rate; 2.5 GT/s means 2.5 Gbit/s serial data rate.

[^iii]: Throughput indicates the usable bandwidth (i.e. only including the payload, not the 8b/10b, 128b/130b, or 242B/256B encoding overhead). The PCIe 1.0 transfer rate of 2.5 GT/s per lane means a 2.5 Gbit/s serial bit rate; after applying a 8b/10b encoding, this corresponds to a useful throughput of 2.0 Gbit/s = 250 MB/s.
