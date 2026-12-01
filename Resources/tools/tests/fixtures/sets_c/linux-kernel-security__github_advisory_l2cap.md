### Summary

There is an infoleak vulnerability in the Linux kernel's `net/bluetooth/l2cap_core.c`'s `l2cap_parse_conf_req` function which can be used to leak kernel pointers remotely.

The bug was introduced in [commit 42dceae](https://github.com/torvalds/linux/commit/42dceae2819b5ac6fc9a0d414ae05a8960e2a1d9) (version: 3.0.0, date: 2011-Oct-17).

### Severity

Moderate - The leak in Bluetooth L2CAP handling can be used to leak kernel pointers remotely.

### Proof of Concept

The bug can be triggered remotely on a KASAN-enabled kernel with the PoC below. Tested on Ubuntu 22.04, precondition: HighSpeed support needs to be enabled via e.g. `btmgmt hs on`

[Commit 42dceae](https://github.com/torvalds/linux/commit/42dceae2819b5ac6fc9a0d414ae05a8960e2a1d9) added parsing `Extended Flow Specification` option in `L2CAP Config Request`, which uses a local `struct l2cap_conf_efs efs` on the stack which is normally initialized with data sent remotely (and `remote_efs` is set to 1). This structure is also written back to the remote client (as a confirmation of successful configuration change).

The problem is [this code path](https://github.com/torvalds/linux/blob/725737e7c21d2d25a4312c2aaa82a52bd03e3126/net/bluetooth/l2cap_core.c#L3765) checks the `FLAG_EFS_ENABLE` channel flag instead of the `remote_efs` variable to decide if the `l2cap_conf_efs efs` struct should be used or not and it is possible to set the `FLAG_EFS_ENABLE` flag without actually sending EFS configuration data and in this case the uninitialized `l2cap_conf_efs efs` struct will be sent back to the remote client thus leaking information about kernel memory contents, including kernel pointers.

``` c
static int l2cap_parse_conf_req(...)
{
    struct l2cap_conf_efs efs; // not initialized
    u8 remote_efs = 0;
    ...

        case L2CAP_CONF_EFS: // path not taken
        ...
            remote_efs = 1;
            memcpy(&efs, (void *) val, olen);
            break;
    ...

        switch (chan->mode) {
        case L2CAP_MODE_STREAMING:
        case L2CAP_MODE_ERTM:
        ...
            if (remote_efs) { // path not taken
                if (__l2cap_efs_supported(chan->conn))
                    set_bit(FLAG_EFS_ENABLE, &chan->flags); // invalid expectation: FLAG_EFS_ENABLE is set only if remote_efs is true
                else
                    return -ECONNREFUSED;
             }
             ...

                 if (test_bit(FLAG_EFS_ENABLE, &chan->flags)) {
                     ...
                     // leaks uninitialized efs variable
                     l2cap_add_conf_opt(&ptr, L2CAP_CONF_EFS,
                         sizeof(efs), (unsigned long) &efs, endptr - ptr);
                 }
```

The `FLAG_EFS_ENABLE` flag [can also be set](https://github.com/torvalds/linux/blob/725737e7c21d2d25a4312c2aaa82a52bd03e3126/net/bluetooth/l2cap_core.c#L3481) on the channel at other places by [satisfying the requirements](https://github.com/torvalds/linux/blob/725737e7c21d2d25a4312c2aaa82a52bd03e3126/net/bluetooth/l2cap_core.c#L3359) of `__l2cap_efs_supported`:

``` c
static inline bool __l2cap_efs_supported(struct l2cap_conn *conn)
{
        return ((conn->local_fixed_chan & L2CAP_FC_A2MP) &&
                (conn->feat_mask & L2CAP_FEAT_EXT_FLOW));
}
```

1.  `L2CAP_FC_A2MP` local channel availability: this requires `HCI_HS_ENABLED` to be [enabled](https://github.com/torvalds/linux/blob/725737e7c21d2d25a4312c2aaa82a52bd03e3126/net/bluetooth/l2cap_core.c#L7784) which can be achieved via the BT management interface, by e.g. calling `btmgmt hs on` (it is off by default on the systems used for testing)

2.  `L2CAP_FEAT_EXT_FLOW` feature mask: which can be [turned on](https://github.com/torvalds/linux/blob/725737e7c21d2d25a4312c2aaa82a52bd03e3126/net/bluetooth/l2cap_core.c#L4788) via the `L2CAP_INFO_RSP` command.

To actually set the `FLAG_EFS_ENABLE` flag `l2cap_build_conf_req` needs to be called, which can be done e.g. via the L2CAP_CONN_RSP command.

**Sample Packet of Leaked Information**

```
02 00 21 2F 00 2B 00 01 00 05 01 27 00 03 00 00
00 00 00 01 02 A0 02 04 09 03 00 00 D0 07 E0 2E
00 00 06 10 21 ED BF 8E FF FF FF FF 80 00 E3 8D
FF FF FF FF 00 00 00 00 00 00 00 00 00 00 00 00
```

The following pointers were confirmed to be valid addresses from the kernel space:

```
21 ED BF 8E FF FF FF FF = 0xffffffff8ebfed21
80 00 E3 8D FF FF FF FF = 0xffffffff8de30080
```

### Patch

The vulnerability was fixed by also checking if `remote_efs` is true in commit [b1a2cd5](https://github.com/torvalds/linux/commit/b1a2cd50c0357f243b7435a732b4e62ba3157a2e).

### Timeline

**Date reported**: 10/06/2022  
**Date fixed**: 10/26/2022  
**Date disclosed**: 11/28/2022
