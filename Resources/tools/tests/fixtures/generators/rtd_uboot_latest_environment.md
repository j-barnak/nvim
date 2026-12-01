# Environment Variables

## Old-style C environment

Traditionally, the default environment is created in *include/env_default.h*, and can be augmented by various *CONFIG* defines. See that file for details. In particular you can define *CFG_EXTRA_ENV_SETTINGS* in your board file to add environment variables.

Board maintainers are encouraged to migrate to the text-based environment as it is easier to maintain. The distro-board script still requires the old-style environments, so use [Standard Boot](https://docs.u-boot.org/en/latest/develop/bootstd/index.html) instead.

If both the text-based environment file and the old-style C environment are defined, the variables from the old-style C environment will override those set in the text-based environment file.

## Image locations

The following image location variables contain the location of images used in booting. The “Image” column gives the role of the image and is not an environment variable name. The other columns are environment variable names. “File Name” gives the name of the file on a TFTP server, “RAM Address” gives the location in RAM the image will be loaded to, and “Flash Location” gives the image’s address in NOR flash or offset in NAND flash.

*Note* - these variables don’t have to be defined for all boards, some boards currently use other variables for these purposes, and some boards use these variables for other purposes.

Also note that most of these variables are just a commonly used set of variable names, used in some other variable definitions, but are not hard-coded anywhere in U-Boot code.

| Image            | File Name   | RAM Address    | Flash Location |
|------------------|-------------|----------------|----------------|
| Linux kernel     | bootfile    | kernel_addr_r  | kernel_addr    |
| device tree blob | fdtfile     | fdt_addr_r     | fdt_addr       |
| ramdisk          | ramdiskfile | ramdisk_addr_r | ramdisk_addr   |

When setting the RAM addresses for *kernel_addr_r*, *fdt_addr_r* and *ramdisk_addr_r* there are several types of constraints to keep in mind. The one type of constraint is payload requirement. For example, a device tree MUST be loaded at an 8-byte aligned address as that is what the specification requires. In a similar manner, the operating system may define restrictions on where in memory space payloads can be. This is documented for example in Linux, with both the [Booting ARM Linux](https://www.kernel.org/doc/html/latest/arch/arm/booting.html) and [Booting AArch64 Linux](https://www.kernel.org/doc/html/latest/arch/arm64/booting.html) documents. Finally, there are practical constraints. We do not know the size of a given payload a user will use but each payload must not overlap or it will corrupt the other payload. A similar problem can happen when a payload ends up being in the OS BSS area. For these reasons we need to ensure our default values here are both unlikely to lead to failure to boot and sufficiently explained so that they can be optimized for boot time or adjusted for smaller memory configurations.

On different architectures we will have different constraints. It is important that we follow whatever documented requirements are available to best ensure forward compatibility. What follows are examples to highlight how to provide reasonable default values in different cases.

## Automatically updated variables

The following environment variables may be used and automatically updated by the network boot commands (“bootp”, “dhcp” and “rarpboot”), depending the information provided by your boot server:

| Variable | Notes |
|----|----|
| bootfile | see above |
| dnsip | IP address of your Domain Name Server |
| dnsip2 | IP address of your secondary Domain Name Server |
| gatewayip | IP address of the Gateway (Router) to use |
| hostname | Target hostname |
| ipaddr | See above |
| netmask | Subnet Mask |
| rootpath | Pathname of the root filesystem on the NFS server |
| serverip | see above |
| ipaddrN | IP address for interface N (>0) (NET_LWIP dhcp only) |
| netmaskN | Subnet mask for interface N (>0) (NET_LWIP dhcp only) |
| gatewayipN | IP address of the Gateway for interface N (>0) (NET_LWIP dhcp only) |

## Special environment variables

There are two special Environment Variables:

- **serial#**

  contains hardware identification information such as type string and/or serial number

- **ethaddr**

  Ethernet address. If CONFIG_REGEX=y, also eth*addr (where * is an integer).

These variables can be set only once (usually during manufacturing of the board). U-Boot refuses to delete or overwrite these variables once they have been set, unless CONFIG_ENV_OVERWRITE is enabled in the board configuration.

Also:

- **ver**

  Contains the U-Boot version string as printed with the “version” command. This variable is readonly (see CONFIG_VERSION_VARIABLE).

Please note that changes to some configuration parameters may take only effect after the next boot (yes, that’s just like Windows).
