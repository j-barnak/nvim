# NAME

podman-network-create - Create a Podman network

# SYNOPSIS

**podman network create** [*options*] [*name*]

# DESCRIPTION

Create a network configuration for use with Podman. By default, Podman creates a bridge connection. A *Macvlan* connection can be created with the *-d macvlan* option. A parent device for macvlan or ipvlan can be designated with the *-o parent=`<device>`* or *--interface-name=`<device>`* option.

If no options are provided, Podman assigns a free subnet and name for the network.

Upon completion of creating the network, Podman displays the name of the newly added network.

# OPTIONS

## **--disable-dns**

Disables the DNS plugin for this network which if enabled, can perform container to container name resolution. It is only supported with the `bridge` driver, for other drivers it is always disabled.

## **--driver**, **-d**=*driver*

Driver to manage the network. Currently `bridge`, `macvlan` and `ipvlan` are supported. Defaults to `bridge`. When running rootless, the `macvlan` and `ipvlan` drivers have no access to the host network interfaces because rootless networking requires a separate network namespace.

The netavark backend allows the use of so-called *netavark plugins*, see the [plugin-API.md](https://github.com/containers/netavark/blob/main/plugin-API.md) documentation in netavark. The binary must be placed in a specified directory so Podman can discover it, this list is set in `netavark_plugin_dirs` in **[containers.conf(5)](https://github.com/containers/common/blob/main/docs/containers.conf.5.md)** under the `[network]` section.

The name of the plugin can then be used as driver to create a network for your plugin. The list of all supported drivers and plugins can be seen with `podman info --format {{.Plugins.Network}}`.

Note that the `macvlan` and `ipvlan` drivers do not support port forwarding. Support for port forwarding with a plugin depends on the implementation of the plugin.

## **--opt**, **-o**=*option*

Set driver specific options.

All drivers accept the `mtu`, `metric`, and `no_default_route` options.

- `mtu`: Sets the Maximum Transmission Unit (MTU) and takes an integer value.
- `metric` Sets the Route Metric for the default route created in every container joined to this network. Accepts a positive integer value. Can only be used with the Netavark network backend.
- `no_default_route`: If set to `true`, Podman will not automatically add a default route to subnets. Routes can still be added manually by creating a custom route using `--route`.

Additionally the `bridge` driver supports the following options:

- `vlan`: This option assigns a VLAN tag and enables vlan_filtering. Defaults to none.
- `isolate`: This option isolates bridge networks from other bridge networks. Must be set as `isolate=<value>` (a value is required; bare `isolate` is invalid). Defaults to `strict`. Supported values:
  - `strict`: Block traffic to and from all other bridge networks. This is the default when the option is omitted.

  - `true`: Block traffic only between networks that also have isolation enabled (`true` or `strict`).

  - `false`: Do not isolate the network; allow traffic to other bridge networks. Use this to restore the pre-Podman 6 / Netavark 2 behavior.
- `com.docker.network.bridge.name`: This option assigns the given name to the created Linux Bridge
- `com.docker.network.driver.mtu`: Sets the Maximum Transmission Unit (MTU) and takes an integer value.
- `vrf`: This option assigns a Virtual Routing and Forwarding (VRF) routing table to the bridge interface. It accepts the VRF name and defaults to none. Can only be used with the Netavark network backend.
- `mode`: This option sets the specified bridge mode on the interface. Defaults to `managed`. Supported values:
  - `managed`: Podman creates and deletes the bridge and changes sysctls of it. It adds firewall rules to masquerade outgoing traffic, as well as setup port forwarding for incoming traffic using DNAT.

  - `unmanaged`: Podman uses an existing bridge. It must exist by the time you want to start a container which uses the network. There will be no NAT or port forwarding, even if such options were passed while creating the container.

The `macvlan` and `ipvlan` drivers support the following options:

- `parent`: The host device which is used for the macvlan interface. Defaults to the default route interface.
- `mode`: This option sets the specified ip/macvlan mode on the interface.
  - Supported values for `macvlan` are `bridge`, `private`, `vepa`, `passthru`. Defaults to `bridge`.

  - Supported values for `ipvlan` are `l2`, `l3`, `l3s`. Defaults to `l2`.

Additionally the `macvlan` driver supports the `bclim` option:

- `bclim`: Set the threshold for broadcast queueing. Must be a 32 bit integer. Setting this value to `-1` disables broadcast queueing altogether.

## **--subnet**=*subnet*

The subnet in CIDR notation. Can be specified multiple times to allocate more than one subnet for this network.

The argument order of the **--subnet**, **--gateway** and **--ip-range** options must match.

This is useful to set a static IPv4 and IPv6 subnet.

# EXAMPLES

Create a network with no options.

```
$ podman network create
podman2
```

Create a network named *newnet* that uses *192.5.0.0/16* for its subnet.

```
$ podman network create --subnet 192.5.0.0/16 newnet
newnet
```

Create an IPv6 network named *newnetv6* with a subnet of *2001:db8::/64*.

```
$ podman network create --subnet 2001:db8::/64 --ipv6 newnetv6
newnetv6
```

Create a network named *newnet* that uses *192.168.33.0/24* and defines a gateway as *192.168.33.3*.

```
$ podman network create --subnet 192.168.33.0/24 --gateway 192.168.33.3 newnet
newnet
```

Create a network that uses a *192.168.55.0/24* subnet and has an IP address range of *192.168.55.129 - 192.168.55.254*.

```
$ podman network create --subnet 192.168.55.0/24 --ip-range 192.168.55.128/25
podman5
```

Create a network with a static IPv4 and IPv6 subnet and set a gateway.

```
$ podman network create --subnet 192.168.55.0/24 --gateway 192.168.55.3 --subnet fd52:2a5a:747e:3acd::/64 --gateway fd52:2a5a:747e:3acd::10
podman4
```

Create a network with a static subnet and a static route.

```
$ podman network create --subnet 192.168.33.0/24 --route 10.1.0.0/24,192.168.33.10 newnet
```

Create a network with a static subnet and a static route without a default route.

```
$ podman network create --subnet 192.168.33.0/24 --route 10.1.0.0/24,192.168.33.10 --opt no_default_route=true newnet
```

Create a bridge network without isolation from other bridge networks (isolation defaults to `strict`). The option must be given as `key=value`.

```
$ podman network create --opt isolate=false mynet
mynet
```

Create a network with a route type blackhole. This means the traffic to the destination subnet will be dropped silently.

```
$ podman network create --route 10.1.0.0/24,blackhole --opt no_default_route=true newnet
```

Create a Macvlan based network using the host interface eth0. Macvlan networks can only be used as root.

```
$ sudo podman network create -d macvlan -o parent=eth0 --subnet 192.5.0.0/16 newnet
newnet
```

# SEE ALSO

**[podman(1)](https://docs.podman.io/en/latest/markdown/podman.1.html)**, **[podman-network(1)](https://docs.podman.io/en/latest/markdown/podman-network.1.html)**, **[podman-network-inspect(1)](https://docs.podman.io/en/latest/markdown/podman-network-inspect.1.html)**, **[podman-network-ls(1)](https://docs.podman.io/en/latest/markdown/podman-network-ls.1.html)**, **[containers.conf(5)](https://github.com/containers/common/blob/main/docs/containers.conf.5.md)**
