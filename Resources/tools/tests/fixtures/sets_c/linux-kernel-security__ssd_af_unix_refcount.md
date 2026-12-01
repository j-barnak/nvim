# LPE via refcount imbalance in the af_unix of Ubuntu’s Kernel

- [October 28, 2025](https://ssd-disclosure.com/2025/10/28/)
- [SSD Secure Disclosure technical team](https://ssd-disclosure.com/author/ssd-secure-disclosure-technical-team/)
- [Vulnerability publication](https://ssd-disclosure.com/category/vulnerability-publication/)

##### Affected Versions

- Ubuntu 24.04.2 with the kernel 6.8.0-60-generic

##### **Vendor Response**

The vendor has released an updated kernel on the 18th of September

##### Credit

The vulnerability was disclosed during our TyphoonPWN 2025 Linux category and won first place.

##### Vulnerability Details

The vulnerability is caused by a refcount imbalance issue in the af_unix subsystem of Ubuntu’s kernel.

The af_unix subsystem allows users to send fds across processes.

The relevant code is listed as follows:

```
static int queue_oob(struct socket *sock, struct msghdr *msg, struct sock *other,
             struct scm_cookie *scm, bool fds_sent)
{
    ...
    skb = sock_alloc_send_skb(sock->sk, 1, msg->msg_flags & MSG_DONTWAIT, &err);
    ...
    skb_put(skb, 1);
    skb_get(skb); <--- this is what Ubuntu removes
    ...
    WRITE_ONCE(ousk->oob_skb, skb);
    ...
}

void unix_gc(void)
{
    ...
    list_for_each_entry(u, &gc_candidates, link) {
        ...
        if (u->oob_skb) {
            kfree_skb(u->oob_skb);
            u->oob_skb = NULL;
        }
    }
    ...
}

static void unix_release_sock(struct sock *sk, int embrion)
{
    ...
    while ((skb = skb_dequeue(&sk->sk_receive_queue)) != NULL) {
        ...
        kfree_skb(skb);
    }
    ...
}
```

##### Exploitation

###### Reliable UAF

Notice that both `unix_gc` and `unix_release_sock` can happen after we close the af_unix socket.

We need a way to separate the invocation of these two functions so that we can do our exploitation, which usually takes some time.

My approach is to force GC right after closing the af_unix socket by sending another af_unix packet.

```
static int unix_dgram_sendmsg(...)
{
    ...
    wait_for_unix_gc();
    ...
    err = skb_copy_datagram_from_iter(skb, 0, &msg->msg_iter, len);
    ...
}

#define UNIX_INFLIGHT_TRIGGER_GC 16000
void wait_for_unix_gc(void)
{
    if (READ_ONCE(unix_tot_inflight) > UNIX_INFLIGHT_TRIGGER_GC && !READ_ONCE(gc_in_progress))
        unix_gc();
    ...
}
```

##### Exploit

```
# Makefile
all:
	gcc -D_FILE_OFFSET_BITS=64 fusefs.c `pkg-config fuse --cflags --libs` -o fusefs
	gcc -static -o poc poc.c utils.c -lm

clean:
	rm poc
	rm fusefs
```
