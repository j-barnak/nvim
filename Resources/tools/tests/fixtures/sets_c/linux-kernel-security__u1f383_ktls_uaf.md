# Analysis of CVE-2025-37756, an UAF Vulnerability in Linux KTLS

Sep 3, 2025

There are several kernelCTF slots targeting the TLS subsystem. Since I had previously reviewed KTLS during my kernelCTF research on lts-6.6.71 and found nothing, I decided to analyze them and write this post as my side notes.

The patch commit of this vulnerability can be found [here](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/net/tls?id=5071a1e606b30c0c11278d3c6620cd6a24724cf6), and it was fixed in LTS 6.6.88.

## 1. TLS Initialization

Through the `SYS_setsockopt` system call with the `TCP_ULP` socket option, an already-connected TCP socket can be configured to use an **Upper Layer Protocol (ULP)**. One of the supported ULPs enabled by default is **TLS**.

During the initialization of TLS, the `proto` [1] and `proto_ops` [2] fields of the TCP socket are updated to point to TLS-specific handlers.

``` c
static int tls_init(struct sock *sk)
{
    struct tls_context *ctx;
    int rc = 0;

    update_sk_prot(sk, ctx); // <--------------
    // [...]
}

void update_sk_prot(struct sock *sk, struct tls_context *ctx)
{
    int ip_ver = sk->sk_family == AF_INET6 ? TLSV6 : TLSV4;

    WRITE_ONCE(sk->sk_prot, // [1]
           &tls_prots[ip_ver][ctx->tx_conf][ctx->rx_conf]);
    WRITE_ONCE(sk->sk_socket->ops, // [2]
           &tls_proto_ops[ip_ver][ctx->tx_conf][ctx->rx_conf]);
}
```

When a device receives a packet, it is passed to the TLS receive handler, `tls_strp_read_sock()`, for processing.

``` plaintext
#0  tls_strp_read_sock
#1  tls_strp_check_rcv
#2  tls_data_ready
#3  tcp_data_queue
#4  tcp_rcv_established
#5  tcp_v4_do_rcv
#6  tcp_v4_rcv
#7  ip_protocol_deliver_rcu
#8  ip_local_deliver_finish
#9  __netif_receive_skb_one_core
#10 __netif_receive_skb
#11 process_backlog
#12 __napi_poll
#13 napi_poll
#14 net_rx_action
#15 handle_softirqs
#16 do_softirq
```

However, even though the socket state is updated to `SS_UNCONNECTED`, the socket fops are **not reverted** and continue to point to the TLS handlers. In addition, the TLS resources are **not released** by the TCP disconnect handler. Together, these inconsistencies form the root cause of the vulnerability.

As noted in the maintainer’s commit, fully supporting TLS disconnection is hard. Instead, the fix introduces a dedicated disconnect handler that simply **disallows disconnects on TLS sockets**.

``` diff
+static int tls_disconnect(struct sock *sk, int flags)
+{
+    return -EOPNOTSUPP;
+}

static void build_protos(struct proto prot[TLS_NUM_CONFIG][TLS_NUM_CONFIG],
             const struct proto *base)
{
    prot[TLS_BASE][TLS_BASE] = *base;
    prot[TLS_BASE][TLS_BASE].setsockopt    = tls_setsockopt;
    prot[TLS_BASE][TLS_BASE].getsockopt    = tls_getsockopt;
+   prot[TLS_BASE][TLS_BASE].disconnect    = tls_disconnect;
    prot[TLS_BASE][TLS_BASE].close        = tls_sk_proto_close;
}
```

So what happens if a TLS socket is forced to disconnect? Since no disconnect handler was originally defined, triggering a disconnect will fall back to the TCP disconnect handler `tcp_disconnect()`.

``` plaintext
pwndbg> p sk->__sk_common.skc_prot->disconnect
$1 = (int (*)(struct sock *, int)) 0xffffffff822163e0 <tcp_disconnect>
```

You can find the poc [here](https://u1f383.github.io/assets/cve-2025-37756-poc.c).

## 5. Others

During debugging, I observed that when data is sent separately, it can still end up being stored in the same skb object. This process is called **coalescing**. The corresponding call trace is shown below:

``` plaintext
#0  skb_try_coalesce
#1  tcp_try_coalesce
#2  tcp_queue_rcv
#3  tcp_rcv_established
#4  tcp_v4_do_rcv
#5  tcp_v4_rcv
```

Under certain conditions, coalescing attempts to **merge adjacent and compatible skb objects** instead of allocating a new skb.
